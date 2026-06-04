"""
回填脚本 v2：从智联搜索 API 补全 experience/education/skills

原理：
1. Playwright 获取 Cookie（搜索页 Cookie 可通用于搜索 API）
2. 对每个城市+常用技术关键词组合调用搜索 API
3. 匹配返回结果中的 job number 到数据库记录
4. 更新 NULL 字段
"""
import asyncio, sys, json, re, random, time
from typing import Optional, Dict, Set

sys.path.insert(0, '/root/projects/job_analysis_platform')
from storage.database import db_manager
from storage.models import Job
from sqlalchemy import or_

# 城市名→ID映射
CITY_ID_MAP = {
    '北京': 530, '上海': 538, '广州': 763, '深圳': 765,
    '杭州': 653, '成都': 801, '武汉': 736, '西安': 854,
    '南京': 635, '天津': 531, '重庆': 551, '长沙': 749,
    '郑州': 719, '青岛': 703, '厦门': 682, '合肥': 664,
    '大连': 600, '宁波': 654, '无锡': 636, '东莞': 659,
    '济南': 702, '福州': 689, '沈阳': 599, '苏州': 639,
}

# 常用搜索关键词（覆盖主要技术岗位）
COMMON_KEYWORDS = [
    'Python', 'Java', '前端', 'C++', 'Go', '数据分析',
    '测试', '运维', '产品经理', 'UI设计', '运营', '销售',
    '人力资源', '会计', '行政', 'PHP', 'Android', 'iOS',
    '算法', '人工智能', '大数据', '云计算', '安全', '嵌入式',
    '硬件', '机械', '电气', '土木', '建筑', '化工',
]


async def backfill(max_records: int = 10000):
    """回填主函数"""
    # Step 1: 获取待回填的 job numbers（一次性加载）
    print('=== Step 1: 加载待回填职位 ===')
    with db_manager.get_session() as session:
        jobs = session.query(Job).filter(
            Job.url.like('%zhaopin.com%'),
            Job.url.isnot(None),
            Job.url != '',
            or_(Job.experience.is_(None), Job.education.is_(None), Job.skills.is_(None))
        ).order_by(Job.id).limit(max_records).all()

    if not jobs:
        print('没有需要回填的职位。')
        return

    # 提取 job number → DB ID 映射（会话内提取数据）
    job_map: Dict[str, tuple] = {}
    for j in jobs:
        url = str(j.url) if j.url else ''
        jid = int(j.id)
        title = str(j.title) if j.title else ''
        m = re.search(r'/([A-Z0-9]{20,40})\.htm', url)
        if m:
            job_map[m.group(1)] = (jid, title)

    print(f'待回填记录: {len(jobs)} | 有效job number: {len(job_map)}')

    # 待更新的 job number 集合（完成后移除）
    pending_numbers: Set[str] = set(job_map.keys())

    # Step 2: Playwright 获取 Cookie
    print('\n=== Step 2: Playwright 获取 Cookie ===')
    from playwright.async_api import async_playwright
    import aiohttp

    USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=['--disable-blink-features=AutomationControlled', '--no-sandbox', '--disable-gpu'],
        )
        context = await browser.new_context(
            user_agent=USER_AGENT,
            viewport={'width': 1920, 'height': 1080},
            locale='zh-CN',
        )
        page = await context.new_page()
        await page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            window.chrome = { runtime: {} };
        """)
        await page.goto('https://sou.zhaopin.com/', wait_until='domcontentloaded', timeout=60000)
        await page.wait_for_timeout(3000)
        cookies = await context.cookies()
        cookie_str = '; '.join(f"{c['name']}={c['value']}" for c in cookies)
        await context.close()
        await browser.close()

    print(f'获取 {len(cookies)} 个 Cookie, 开始搜索回填...\n')

    # Step 3: 按城市+关键词搜索并回填
    headers = {
        'User-Agent': USER_AGENT,
        'Accept': 'application/json, text/plain, */*',
        'Cookie': cookie_str,
        'Referer': 'https://sou.zhaopin.com/',
    }

    API_HOST = 'https://fe-api.zhaopin.com'
    API_SEARCH = '/c/i/sou'
    PAGE_SIZE = 60

    stats = {'searched': 0, 'found': 0, 'updated': 0, 'api_errors': 0}

    async with aiohttp.ClientSession() as session:
        sem = asyncio.Semaphore(3)

        async def search_city_keyword(city_name: str, city_id: int, keyword: str):
            """搜索一个城市+关键词组合，回填匹配的记录"""
            nonlocal pending_numbers
            if not pending_numbers:
                return  # 全部填完，提前结束

            async with sem:
                await asyncio.sleep(random.uniform(1.0, 3.0))

                params = {
                    'kw': keyword,
                    'cityId': str(city_id),
                    'pageSize': str(PAGE_SIZE),
                    'pageIndex': '1',
                }
                url = f'{API_HOST}{API_SEARCH}'

                try:
                    async with session.get(url, params=params, headers=headers, timeout=15, ssl=False) as resp:
                        if resp.status != 200:
                            stats['api_errors'] += 1
                            return
                        data = await resp.json()
                except Exception:
                    stats['api_errors'] += 1
                    return

                stats['searched'] += 1
                results = data.get('data', {}).get('results', [])
                if not results:
                    return

                batch_updates = []
                for item in results:
                    job_number = item.get('number', '')
                    if job_number not in pending_numbers:
                        continue

                    jid, title = job_map[job_number]

                    # 提取字段
                    exp_info = item.get('workingExp') or item.get('workExperience') or {}
                    experience = exp_info.get('name') if isinstance(exp_info, dict) else item.get('experience')

                    edu_info = item.get('eduLevel') or item.get('education') or {}
                    education = edu_info.get('name') if isinstance(edu_info, dict) else item.get('education')

                    company_info = item.get('company') or {}
                    csize = {}
                    if isinstance(company_info, dict):
                        csize = company_info.get('size', {}) or {}
                    company_size = csize.get('name') if isinstance(csize, dict) else None

                    itype = item.get('industryType') or {}
                    industry = itype.get('name') if isinstance(itype, dict) else None

                    job_tags = item.get('jobTags') or item.get('jobTagList') or []
                    skills_text = None
                    if isinstance(job_tags, list) and job_tags:
                        tag_names = []
                        for t in job_tags[:15]:
                            if isinstance(t, dict):
                                tag_names.append(str(t.get('name', t)))
                            elif isinstance(t, str):
                                tag_names.append(t)
                        if tag_names:
                            skills_text = ','.join(tag_names)

                    # 收集更新
                    updates = {}
                    if experience:
                        updates['experience'] = experience
                    if education:
                        updates['education'] = education
                    if company_size:
                        updates['company_size'] = company_size
                    if industry:
                        updates['industry'] = industry
                    if skills_text:
                        updates['skills'] = skills_text

                    if updates:
                        batch_updates.append((jid, updates))

                # 批量更新数据库
                if batch_updates:
                    try:
                        with db_manager.get_session() as db_sess:
                            id_set = {uid for uid, _ in batch_updates}
                            db_jobs = {j.id: j for j in db_sess.query(Job).filter(Job.id.in_(id_set)).all()}
                            for uid, updates in batch_updates:
                                job = db_jobs.get(uid)
                                if job:
                                    for key, val in updates.items():
                                        if hasattr(job, key) and getattr(job, key) is None:
                                            setattr(job, key, val)
                            db_sess.commit()
                            stats['updated'] += len(batch_updates)
                            # 从待处理集合中移除
                            for uid, _ in batch_updates:
                                number_to_remove = None
                                for num, (jid2, _) in job_map.items():
                                    if jid2 == uid:
                                        number_to_remove = num
                                        break
                                if number_to_remove:
                                    pending_numbers.discard(number_to_remove)
                    except Exception as e:
                        print(f'  批量更新失败: {e}')

                if batch_updates:
                    print(f'  [{city_name}][{keyword}] 匹配{len(batch_updates)}条 '
                          f'| 已填:{stats["updated"]} | 剩余:{len(pending_numbers)}')

        # 先获取数据库中有哪些城市
        with db_manager.get_session() as session:
            from sqlalchemy import distinct, func
            cities = session.query(Job.city).filter(
                Job.url.like('%zhaopin.com%'),
                Job.city.isnot(None),
                or_(Job.experience.is_(None), Job.education.is_(None), Job.skills.is_(None))
            ).distinct().all()
            db_cities = [c[0] for c in cities if c[0] in CITY_ID_MAP]

        print(f'数据库中有待回填城市: {db_cities}')
        print(f'搜索关键词: {COMMON_KEYWORDS}')
        print(f'总搜索组合: {len(db_cities) * len(COMMON_KEYWORDS)}')

        # 生成所有搜索任务
        tasks = []
        for city_name in db_cities:
            for kw in COMMON_KEYWORDS[:10]:  # 先用10个最常用关键词
                tasks.append(search_city_keyword(city_name, CITY_ID_MAP[city_name], kw))

        # 分批执行
        batch_size = 20
        for i in range(0, len(tasks), batch_size):
            batch = tasks[i:i + batch_size]
            await asyncio.gather(*batch)
            if stats['searched'] > 0 and stats['searched'] % 50 == 0:
                print(f'  进度: 已搜索{stats["searched"]}次, '
                      f'已更新{stats["updated"]}条, 剩余{len(pending_numbers)}条')
            if not pending_numbers:
                print('全部补全完成!')
                break

    print(f'\n====== 回填完成 ======')
    print(f'搜索次数: {stats["searched"]}')
    print(f'更新记录: {stats["updated"]}')
    print(f'API错误: {stats["api_errors"]}')
    print(f'仍缺失: {len(pending_numbers)}')


if __name__ == '__main__':
    asyncio.run(backfill(max_records=5000))

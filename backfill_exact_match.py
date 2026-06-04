"""
回填脚本 v4：用职位标题中的关键词精确搜索

原理：从每个NULL职位的标题中提取搜索词（如"Python爬虫"→"Python爬虫"），
      用精确关键词搜索，提高匹配率。
"""
import asyncio, sys, json, re, random
from typing import Dict, Set, List
from collections import Counter

sys.path.insert(0, '/root/projects/job_analysis_platform')
from storage.database import db_manager
from storage.models import Job
from sqlalchemy import or_

CITY_ID_MAP = {
    '北京': 530, '上海': 538, '广州': 763, '深圳': 765,
    '杭州': 653, '成都': 801, '武汉': 736, '西安': 854,
    '南京': 635, '天津': 531, '重庆': 551, '长沙': 749,
    '郑州': 719, '青岛': 703, '厦门': 682, '合肥': 664,
    '大连': 600, '宁波': 654, '无锡': 636, '东莞': 659,
    '济南': 702, '福州': 689, '沈阳': 599, '苏州': 639,
}


def extract_keywords_from_titles(jobs_data: List[tuple]) -> List[str]:
    """从职位标题中提取高频搜索关键词"""
    # 提取所有标题中的技术/岗位词
    tech_patterns = [
        'Python', 'Java', '前端', 'C++', 'Go', 'PHP', 'Android', 'iOS',
        'React', 'Vue', 'Node', 'Flutter', '.NET', 'C#', 'Ruby', 'Rust',
        '数据分析', '算法', '人工智能', '大数据', '云计算', '运维', '测试',
        '嵌入式', '安全', '区块链', 'DevOps', 'Django', 'Flask', 'Spring',
        '产品经理', 'UI', 'UX', '运营', '销售', '会计', '人力资源', '行政',
        'Odoo', '爬虫', '量化', '后端', '前端', '全栈', 'H5', '小程序',
        'PCB', 'PLC', '硬件', '机械', '电气', '土木', '建筑', '化工',
    ]

    keyword_counts = Counter()
    for jid, title, city in jobs_data:
        for pattern in tech_patterns:
            if pattern.lower() in title.lower():
                keyword_counts[pattern] += 1

    # 返回前30个最常见的关键词
    top = [kw for kw, _ in keyword_counts.most_common(40)]
    print(f'  标题高频词TOP10: {top[:10]}')
    return top


async def backfill(max_records: int = 3000):
    """主函数"""
    # === Step 1: 加载 ===
    print('Step 1: 加载待回填职位...')
    with db_manager.get_session() as session:
        jobs = session.query(Job).filter(
            Job.url.like('%zhaopin.com%'),
            Job.url.isnot(None), Job.url != '',
            or_(Job.experience.is_(None), Job.education.is_(None), Job.skills.is_(None))
        ).order_by(Job.id).limit(max_records).all()

        job_map = {}  # job_number → (id, title, city)
        for j in jobs:
            m = re.search(r'/([A-Z0-9]{20,40})\.htm', str(j.url))
            if m:
                job_map[m.group(1)] = (j.id, str(j.title or ''), str(j.city or ''))

        # 获取城市列表
        cities_set = set()
        for _, _, city in job_map.values():
            if city in CITY_ID_MAP:
                cities_set.add(city)

    jobs_data = list(job_map.values())
    keywords = extract_keywords_from_titles(jobs_data)
    pending_numbers: Set[str] = set(job_map.keys())

    print(f'  待回填: {len(jobs)}条 | 有效job number: {len(job_map)}')
    print(f'  城市数: {len(cities_set)} | 关键词数: {len(keywords)}')

    # === Step 2: Cookie ===
    print('Step 2: Playwright 获取 Cookie...')
    from playwright.async_api import async_playwright
    import aiohttp

    UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=['--no-sandbox', '--disable-gpu'],
        )
        ctx = await browser.new_context(user_agent=UA, viewport={'width': 1920, 'height': 1080}, locale='zh-CN')
        page = await ctx.new_page()
        await page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
        """)
        await page.goto('https://sou.zhaopin.com/', wait_until='domcontentloaded', timeout=30000)
        await page.wait_for_timeout(3000)
        cookies = await ctx.cookies()
        cookie_str = '; '.join(f"{c['name']}={c['value']}" for c in cookies)
        await ctx.close()
        await browser.close()

    print(f'  Cookie: {len(cookies)}个')

    # === Step 3: 搜索回填（多页）===
    headers = {
        'User-Agent': UA,
        'Accept': 'application/json, text/plain, */*',
        'Cookie': cookie_str,
        'Referer': 'https://sou.zhaopin.com/',
    }

    API = 'https://fe-api.zhaopin.com/c/i/sou'
    stats = {'api_calls': 0, 'errors': 0, 'updated': 0}
    sem = asyncio.Semaphore(3)

    async def search_pages(session, city_name, city_id, keyword, max_pages=3):
        """搜索多页并回填"""
        nonlocal pending_numbers
        if not pending_numbers:
            return

        async with sem:
            for page_idx in range(1, max_pages + 1):
                if not pending_numbers:
                    break
                await asyncio.sleep(random.uniform(0.3, 1.0))
                params = {'kw': keyword, 'cityId': str(city_id), 'pageSize': '60', 'pageIndex': str(page_idx)}

                try:
                    async with session.get(API, params=params, headers=headers, timeout=15, ssl=False) as resp:
                        if resp.status != 200:
                            stats['errors'] += 1
                            break
                        data = await resp.json()
                except Exception:
                    stats['errors'] += 1
                    break

                stats['api_calls'] += 1
                results = data.get('data', {}).get('results', [])
                if not results:
                    break

                batch = []
                for item in results:
                    jnum = item.get('number', '')
                    if jnum not in pending_numbers:
                        continue
                    jid, title, city = job_map[jnum]
                    updates = {}

                    we = item.get('workingExp') or {}
                    exp = we.get('name') if isinstance(we, dict) else item.get('experience')
                    if exp:
                        updates['experience'] = str(exp)

                    el = item.get('eduLevel') or {}
                    edu = el.get('name') if isinstance(el, dict) else item.get('education')
                    if edu:
                        updates['education'] = str(edu)

                    ci = item.get('company') or {}
                    cs = ci.get('size', {}) if isinstance(ci, dict) else {}
                    csize = cs.get('name') if isinstance(cs, dict) else None
                    if csize:
                        updates['company_size'] = str(csize)

                    itype = item.get('industryType') or {}
                    ind = itype.get('name') if isinstance(itype, dict) else None
                    if ind:
                        updates['industry'] = str(ind)

                    tags = item.get('jobTags') or []
                    if isinstance(tags, list) and tags:
                        tag_names = [str(t.get('name', t)) if isinstance(t, dict) else str(t) for t in tags[:15]]
                        updates['skills'] = ','.join(tag_names)

                    if updates:
                        batch.append((jid, updates))

                if batch:
                    try:
                        with db_manager.get_session() as db_sess:
                            ids = {uid for uid, _ in batch}
                            db_jobs = {j.id: j for j in db_sess.query(Job).filter(Job.id.in_(ids)).all()}
                            for uid, upd in batch:
                                j = db_jobs.get(uid)
                                if j:
                                    for k, v in upd.items():
                                        if hasattr(j, k) and getattr(j, k) is None:
                                            setattr(j, k, v)
                            db_sess.commit()
                            stats['updated'] += len(batch)
                            for uid, _ in batch:
                                for num, (jid2, _, _) in job_map.items():
                                    if jid2 == uid:
                                        pending_numbers.discard(num)
                                        break
                    except Exception as e:
                        print(f'  DB错误: {e}')

                if batch:
                    print(f'  [{city_name}][{keyword}]p{page_idx} +{len(batch)} | 总计:{stats["updated"]} | 剩余:{len(pending_numbers)}')

    # === 执行 ===
    print(f'\nStep 3: 搜索回填 ({len(cities_set)*len(keywords)} 组合 x 3页)...\n')
    async with aiohttp.ClientSession() as session:
        all_tasks = []
        for city in cities_set:
            for kw in keywords:
                all_tasks.append(search_pages(session, city, CITY_ID_MAP[city], kw, max_pages=3))

        for i in range(0, len(all_tasks), 12):
            batch = all_tasks[i:i+12]
            await asyncio.gather(*batch)
            if not pending_numbers:
                break

    # === 结果 ===
    print(f'\n====== 完成 ======')
    print(f'API调用: {stats["api_calls"]} | 错误: {stats["errors"]}')
    print(f'更新: {stats["updated"]} | 剩余: {len(pending_numbers)}')

    # 查看剩余的是什么
    if pending_numbers:
        print(f'\n剩余{len(pending_numbers)}条样本:')
        remaining = list(pending_numbers)[:5]
        for num in remaining:
            jid, title, city = job_map[num]
            print(f'  {title[:50]} [{city}]')

    with db_manager.get_session() as session:
        filled = session.query(Job).filter(
            Job.url.like('%zhaopin.com%'),
            Job.experience.isnot(None),
            Job.education.isnot(None),
            Job.skills.isnot(None)
        ).count()
        print(f'\n当前已补全总数: {filled}')


if __name__ == '__main__':
    asyncio.run(backfill(max_records=3000))

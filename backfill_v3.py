"""
回填脚本 v3：从智联搜索 API 补全 experience/education/skills/industry/company_size

原理：搜索 API (fe-api.zhaopin.com/c/i/sou) 无 EdgeOne 防护，返回完整职位数据。
      用 Playwright Cookie + aiohttp 调用 API，按 job number 匹配数据库记录并更新。
"""
import asyncio, sys, json, re, random
from typing import Dict, Set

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

COMMON_KEYWORDS = [
    'Python', 'Java', '前端', 'C++', 'Go', '数据分析',
    '测试', '运维', 'PHP', 'Android', 'iOS',
    '算法', '人工智能', '大数据', '云计算', '安全', '嵌入式',
    'C#', '.NET', 'Node.js', 'React', 'Vue', 'Flutter',
    '产品经理', 'UI设计', '运营', '销售', '会计', '行政',
    '人力资源', '新媒体', '客服', '物流', '采购',
]


async def backfill(max_records: int = 5000):
    """主函数"""
    # === Step 1: 加载待回填数据 ===
    print('Step 1: 加载待回填职位...')
    with db_manager.get_session() as session:
        jobs = session.query(Job).filter(
            Job.url.like('%zhaopin.com%'),
            Job.url.isnot(None), Job.url != '',
            or_(Job.experience.is_(None), Job.education.is_(None), Job.skills.is_(None))
        ).order_by(Job.id).limit(max_records).all()

        # 会话内提取所有数据
        job_map = {}  # job_number → (id, title)
        for j in jobs:
            m = re.search(r'/([A-Z0-9]{20,40})\.htm', str(j.url))
            if m:
                job_map[m.group(1)] = (j.id, str(j.title or ''))

        cities = session.query(Job.city).filter(
            Job.url.like('%zhaopin.com%'), Job.city.isnot(None),
            or_(Job.experience.is_(None), Job.education.is_(None), Job.skills.is_(None))
        ).distinct().all()
        db_cities = [c[0] for c in cities if c[0] in CITY_ID_MAP]

    print(f'  待回填: {len(jobs)}条 | 有效job number: {len(job_map)} | 涉及城市: {len(db_cities)}')
    pending_numbers: Set[str] = set(job_map.keys())

    # === Step 2: Playwright Cookie ===
    print('Step 2: Playwright 获取 Cookie...')
    from playwright.async_api import async_playwright
    import aiohttp

    UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=['--no-sandbox', '--disable-gpu', '--disable-blink-features=AutomationControlled'],
        )
        ctx = await browser.new_context(user_agent=UA, viewport={'width': 1920, 'height': 1080}, locale='zh-CN')
        page = await ctx.new_page()
        await page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            window.chrome = { runtime: {} };
        """)
        await page.goto('https://sou.zhaopin.com/', wait_until='domcontentloaded', timeout=30000)
        await page.wait_for_timeout(3000)
        cookies = await ctx.cookies()
        cookie_str = '; '.join(f"{c['name']}={c['value']}" for c in cookies)
        await ctx.close()
        await browser.close()

    print(f'  Cookie数: {len(cookies)}')

    # === Step 3: 搜索并回填 ===
    headers = {
        'User-Agent': UA,
        'Accept': 'application/json, text/plain, */*',
        'Cookie': cookie_str,
        'Referer': 'https://sou.zhaopin.com/',
    }

    API = 'https://fe-api.zhaopin.com/c/i/sou'
    stats = {'api_calls': 0, 'found': 0, 'updated': 0, 'errors': 0}
    sem = asyncio.Semaphore(3)

    async def do_search(session, city_name, city_id, keyword):
        """搜索并回填匹配的记录"""
        nonlocal pending_numbers
        if not pending_numbers:
            return

        async with sem:
            await asyncio.sleep(random.uniform(0.5, 1.5))
            params = {'kw': keyword, 'cityId': str(city_id), 'pageSize': '60', 'pageIndex': '1'}

            try:
                async with session.get(API, params=params, headers=headers, timeout=15, ssl=False) as resp:
                    if resp.status != 200:
                        stats['errors'] += 1
                        return
                    data = await resp.json()
            except Exception:
                stats['errors'] += 1
                return

            stats['api_calls'] += 1
            results = data.get('data', {}).get('results', [])
            if not results:
                return

            batch = []
            for item in results:
                jnum = item.get('number', '')
                if jnum not in pending_numbers:
                    continue
                jid, title = job_map[jnum]
                updates = {}

                # 经验
                we = item.get('workingExp') or item.get('workExperience') or {}
                exp = we.get('name') if isinstance(we, dict) else item.get('experience')
                if exp:
                    updates['experience'] = str(exp)

                # 学历
                el = item.get('eduLevel') or item.get('education') or {}
                edu = el.get('name') if isinstance(el, dict) else item.get('education')
                if edu:
                    updates['education'] = str(edu)

                # 公司规模
                ci = item.get('company') or {}
                cs = ci.get('size', {}) if isinstance(ci, dict) else {}
                csize = cs.get('name') if isinstance(cs, dict) else None
                if csize:
                    updates['company_size'] = str(csize)

                # 行业
                itype = item.get('industryType') or {}
                ind = itype.get('name') if isinstance(itype, dict) else None
                if ind:
                    updates['industry'] = str(ind)

                # 技能标签
                tags = item.get('jobTags') or item.get('jobTagList') or []
                if isinstance(tags, list) and tags:
                    tag_names = [str(t.get('name', t)) if isinstance(t, dict) else str(t) for t in tags[:15]]
                    updates['skills'] = ','.join(tag_names)

                if updates:
                    batch.append((jid, updates))

            # 批量写入DB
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
                        stats['found'] += len(batch)
                        # 从待处理移除
                        for uid, _ in batch:
                            for num, (jid2, _) in job_map.items():
                                if jid2 == uid:
                                    pending_numbers.discard(num)
                                    break
                except Exception as e:
                    print(f'  DB错误: {e}')

            if batch:
                print(f'  [{city_name}][{keyword}] 匹配{len(batch)}条 | 累计更新:{stats["updated"]} | 剩余:{len(pending_numbers)}')

    # === 执行所有搜索 ===
    print(f'\nStep 3: 搜索回填 ({len(db_cities)*len(COMMON_KEYWORDS)} 组合)...\n')
    async with aiohttp.ClientSession() as session:
        all_tasks = []
        for city in db_cities:
            for kw in COMMON_KEYWORDS:
                all_tasks.append(do_search(session, city, CITY_ID_MAP[city], kw))

        # 分批执行
        for i in range(0, len(all_tasks), 15):
            batch = all_tasks[i:i+15]
            await asyncio.gather(*batch)
            if not pending_numbers:
                break
            if stats['api_calls'] % 30 == 0:
                print(f'  --- 进度: API调用{stats["api_calls"]}, 更新{stats["updated"]}条 ---')

    print(f'\n====== 完成 ======')
    print(f'API调用: {stats["api_calls"]} | 错误: {stats["errors"]}')
    print(f'匹配: {stats["found"]} | 更新: {stats["updated"]} | 剩余: {len(pending_numbers)}')


if __name__ == '__main__':
    asyncio.run(backfill(max_records=5000))

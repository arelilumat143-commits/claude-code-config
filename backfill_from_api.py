"""
回填脚本：从智联搜索API补全已有记录的 experience/education/skills 等字段

原理：
1. 现有爬虫 async_zhilian_crawler.py 的搜索API能获取完整的 experience/education 数据
2. 数据库记录的 URL 中包含职位编号 (job number)
3. 使用 Playwright 获取 Cookie → 通过 aiohttp 调用搜索API → 匹配已有的职位记录 → 更新NULL字段
"""

import asyncio, sys, json, re, random, time
from typing import Optional, Dict

sys.path.insert(0, '/root/projects/job_analysis_platform')

from storage.database import db_manager
from storage.models import Job
from sqlalchemy import or_


async def backfill(city: str = None, limit: int = 500):
    """回填主函数"""
    from playwright.async_api import async_playwright
    import aiohttp

    # Step 1: 获取需要回填的职位
    with db_manager.get_session() as session:
        q = session.query(Job).filter(
            Job.url.like('%zhaopin.com%'),
            Job.url.isnot(None),
            Job.url != '',
            or_(Job.experience.is_(None), Job.education.is_(None), Job.skills.is_(None))
        ).order_by(Job.id)
        if city:
            q = q.filter(Job.city == city)
        q = q.limit(limit)
        jobs = q.all()
        jobs_data = [(j.id, j.url, j.title, j.city) for j in jobs]

    if not jobs_data:
        print('没有需要回填的职位。')
        return

    print(f'待回填: {len(jobs_data)} 条')

    # Step 2: 提取 job number
    job_map = {}
    for jid, url, title, jcity in jobs_data:
        m = re.search(r'/([A-Z0-9]{20,40})\.htm', url)
        if m:
            job_map[m.group(1)] = (jid, title, jcity)

    print(f'提取到 {len(job_map)} 个 job number')

    # Step 3: Playwright 获取 Cookie
    print('启动 Playwright 获取 Cookie...')
    USER_AGENTS = [
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    ]

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=['--disable-blink-features=AutomationControlled', '--no-sandbox', '--disable-gpu'],
        )
        context = await browser.new_context(
            user_agent=random.choice(USER_AGENTS),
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

        # 也获取 x-zp- 开头的关键header
        zp_headers = {}
        for c in cookies:
            if c['name'].startswith('x-zp-'):
                zp_headers[c['name']] = c['value']

        await context.close()
        await browser.close()

    print(f'获取到 Cookie ({len(cookies)} 个)')

    # Step 4: 尝试直接调用详情页API（可能仍然404，但值得一试）
    headers = {
        'User-Agent': random.choice(USER_AGENTS),
        'Accept': 'application/json, text/plain, */*',
        'Cookie': cookie_str,
        'Referer': 'https://sou.zhaopin.com/',
    }

    updated = 0
    failed = 0

    # 尝试搜索API来匹配job number
    # 智联搜索API: https://fe-api.zhaopin.com/c/i/sou
    # 参数: kw=关键词, cityId=城市ID, pageSize=60

    # 更实用的方法：按城市+关键词分组去搜索
    # 先从数据库中提取现有的城市+关键词组合
    with db_manager.get_session() as session:
        from sqlalchemy import distinct
        city_kw_pairs = session.query(
            Job.city, Job.keyword
        ).filter(
            Job.url.like('%zhaopin.com%'),
            or_(Job.experience.is_(None), Job.education.is_(None), Job.skills.is_(None))
        ).distinct().limit(20).all()

    print(f'\n按城市+关键词搜索回填 (TOP20组合)...')

    # 城市名称→ID映射
    CITY_ID_MAP = {
        '北京': 530, '上海': 538, '广州': 763, '深圳': 765,
        '杭州': 653, '成都': 801, '武汉': 736, '西安': 854,
        '南京': 635, '天津': 531, '重庆': 551, '长沙': 749,
        '郑州': 719, '青岛': 703, '厦门': 682, '合肥': 664,
        '大连': 600, '宁波': 654, '无锡': 636, '东莞': 659,
        '济南': 702, '福州': 689, '沈阳': 599,
    }

    API_HOST = 'https://fe-api.zhaopin.com'
    API_SEARCH = '/c/i/sou'
    PAGE_SIZE = 60

    async with aiohttp.ClientSession() as session:
        sem = asyncio.Semaphore(3)

        async def search_and_update(city_name, keyword):
            nonlocal updated, failed
            city_id = CITY_ID_MAP.get(city_name, 530)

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
                            print(f'  [{city_name}][{keyword}] API状态码: {resp.status}')
                            return
                        data = await resp.json()
                except Exception as e:
                    print(f'  [{city_name}][{keyword}] 请求失败: {e}')
                    return

                results = data.get('data', {}).get('results', [])
                if not results:
                    return

                batch_found = 0
                batch_updated = 0

                for item in results:
                    job_number = item.get('number', '')
                    if job_number in job_map:
                        jid, title, jcity = job_map[job_number]
                        batch_found += 1

                        # 提取字段
                        exp_info = item.get('workingExp') or item.get('workExperience') or {}
                        experience = exp_info.get('name') if isinstance(exp_info, dict) else None

                        edu_info = item.get('eduLevel') or item.get('education') or {}
                        education = edu_info.get('name') if isinstance(edu_info, dict) else None

                        company_info = item.get('company') or {}
                        company_size_info = company_info.get('size', {}) if isinstance(company_info, dict) else {}
                        company_size = company_size_info.get('name') if isinstance(company_size_info, dict) else None

                        industry_info = item.get('industryType') or company_info.get('industry', {})
                        industry = industry_info.get('name') if isinstance(industry_info, dict) else None

                        skills_list = item.get('jobTags') or item.get('skills') or []
                        if isinstance(skills_list, list) and skills_list:
                            skills_text = ','.join(str(s.get('name', s)) if isinstance(s, dict) else str(s) for s in skills_list[:15])
                        else:
                            skills_text = None

                        # 更新数据库
                        if experience or education or skills_text:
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

                            try:
                                with db_manager.get_session() as db_sess:
                                    job = db_sess.query(Job).filter(Job.id == jid).first()
                                    if job:
                                        for key, val in updates.items():
                                            if hasattr(job, key) and getattr(job, key) is None:
                                                setattr(job, key, val)
                                        db_sess.commit()
                                        batch_updated += 1
                            except Exception as e:
                                print(f'    更新失败 ID={jid}: {e}')

                if batch_found > 0:
                    print(f'  [{city_name}][{keyword}] 找到{batch_found}条, 更新{batch_updated}条')

        # 执行搜索
        tasks = []
        for city_name, keyword in city_kw_pairs:
            if keyword and city_name:
                tasks.append(search_and_update(city_name, keyword))

        await asyncio.gather(*tasks)

    print(f'\n回填完成: 共更新 {updated} 条')


if __name__ == '__main__':
    asyncio.run(backfill(limit=500))

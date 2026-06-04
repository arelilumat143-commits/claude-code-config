"""
监控智联网站的 network 请求，找到可用的详情数据API
"""
import asyncio, sys, json, time

async def main():
    from playwright.async_api import async_playwright
    import random

    UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'

    # 收集所有网络请求
    api_calls = []

    async def on_request(request):
        url = request.url
        # 只关注API请求
        if 'api' in url.lower() or 'fe-api' in url or 'c/i/' in url or 'json' in url:
            api_calls.append({
                'url': url,
                'method': request.method,
                'headers': dict(request.headers),
            })

    async def on_response(response):
        url = response.url
        if 'api' in url.lower() or 'fe-api' in url or 'c/i/' in url:
            # 找到匹配的请求并添加响应信息
            for call in api_calls:
                if call['url'] == url and 'status' not in call:
                    call['status'] = response.status
                    try:
                        body = await response.text()
                        call['body_len'] = len(body)
                        call['body_preview'] = body[:300]
                    except:
                        pass

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=['--no-sandbox', '--disable-gpu', '--disable-blink-features=AutomationControlled'],
        )
        ctx = await browser.new_context(
            user_agent=UA,
            viewport={'width': 1920, 'height': 1080},
            locale='zh-CN',
        )
        page = await ctx.new_page()

        # 监听网络请求
        page.on('request', on_request)
        page.on('response', on_response)

        # Step 1: 访问搜索页
        print('Step 1: 访问搜索页...')
        await page.goto('https://sou.zhaopin.com/?kw=Python&cityId=530', wait_until='networkidle', timeout=60000)
        await page.wait_for_timeout(5000)

        print(f'\n捕获到 {len(api_calls)} 个API请求:\n')

        # 分类打印API
        for call in api_calls:
            url = call['url']
            status = call.get('status', '?')
            body_len = call.get('body_len', 0)
            preview = call.get('body_preview', '')[:150]
            print(f'  [{status}] {url[:120]}')
            if preview and 'error' not in preview.lower():
                print(f'        → {preview}')
            print()

        await ctx.close()
        await browser.close()

asyncio.run(main())

"""分析智联招聘详情页HTML结构"""
from bs4 import BeautifulSoup
import json, re

html = open('/tmp/zhilian_sample.html', 'r', encoding='utf-8').read()
soup = BeautifulSoup(html, 'lxml')

# 1. 找JSON-LD
print('=== JSON-LD 结构化数据 ===')
for script in soup.find_all('script', type='application/ld+json'):
    try:
        data = json.loads(script.string)
        print(json.dumps(data, ensure_ascii=False, indent=2)[:3000])
    except Exception as e:
        print(f'解析失败: {e}')

# 2. 所有script的type
print('\n=== script标签type属性 ===')
for script in soup.find_all('script'):
    stype = script.get('type', '')
    slen = len(script.string) if script.string else 0
    if slen > 1000:
        print(f'type="{stype}" | len={slen}')

# 3. 搜索关键字段名
print('\n=== 搜索关键字段在script中 ===')
for script in soup.find_all('script'):
    if not script.string or len(script.string) < 500:
        continue
    s = script.string
    for kw in ['experience', 'education', 'skills', 'qualification',
               'industry', 'companySize', 'companyType', 'workExperience',
               'eduLevel', 'jobName', 'baseSalary', 'companyName',
               'qualification', 'educationLevel', 'recruitNumber',
               'workingExp', 'requiredEducation']:
        if kw in s:
            pos = s.find(kw)
            ctx = s[max(0,pos-80):pos+200]
            # 清理换行
            ctx = ' '.join(ctx.split())
            print(f'  [{kw}] ...{ctx}...')

# 4. 页面中class包含"item"的元素（可能有结构化数据）
print('\n=== class包含detail/item/condition的元素 ===')
for cls_pat in ['detail', 'item', 'condition', 'info', 'base', 'require', 'desc']:
    for el in soup.select(f'[class*="{cls_pat}"]'):
        text = el.get_text(strip=True)
        if 5 < len(text) < 100 and any(kw in text for kw in ['经验', '学历', '本科', '大专', '年', '规模', '性质']):
            cls = el.get('class', [])
            tag = el.name
            print(f'  <{tag} class={cls}> {text[:120]}')

# 5. 搜索包含"1-3年"、"本科"等字的独立元素
print('\n=== 包含经验/学历值的独立元素 ===')
for el in soup.find_all(['span', 'div', 'li', 'p', 'dt', 'dd']):
    text = el.get_text(strip=True)
    # 经验模式
    if re.search(r'^\d+[-\~]\d+年$', text) or re.search(r'^不限$', text):
        if re.search(r'经验|年', text):
            cls = el.get('class', [])
            print(f'  经验元素: <{el.name} class={cls}> {text}')
    # 学历模式
    if text in ['本科', '大专', '硕士', '博士', '高中', '中专', '不限', '初中及以下']:
        cls = el.get('class', [])
        parent_cls = el.parent.get('class', []) if el.parent else []
        print(f'  学历元素: <{el.name} class={cls}> {text} | 父级class={parent_cls}')
    # 公司规模
    if '人以上' in text or '人以下' in text:
        cls = el.get('class', [])
        print(f'  规模元素: <{el.name} class={cls}> {text}')

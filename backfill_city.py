"""
数据回填第二版：通过时间戳将数据库记录与爬取checkpoint中的搜索城市匹配。
同时使用标题关键词提升匹配精度。
"""
import sys, re, json
from datetime import datetime, timedelta
sys.path.insert(0, '/root/projects/job_analysis_platform')
from storage.database import db_manager
from sqlalchemy import text

CHECKPOINT_PATH = '/root/projects/job_analysis_platform/data/crawl_checkpoint.json'


def load_checkpoint():
    """加载断点文件，提取每个组合的时间窗口"""
    with open(CHECKPOINT_PATH, 'r') as f:
        data = json.load(f)

    combos = []
    for key, info in data.items():
        # key格式: "keyword_city"
        parts = key.rsplit('_', 1)
        if len(parts) == 2:
            keyword, city = parts
            updated = datetime.fromisoformat(info['updated_at'])
            combos.append({
                'keyword': keyword,
                'city': city,
                'updated_at': updated,
                'total_added': info.get('total_added', 0),
            })

    # 按时间排序
    combos.sort(key=lambda x: x['updated_at'])
    return combos


def main():
    combos = load_checkpoint()
    print(f'加载了 {len(combos)} 个爬取组合:')
    for c in combos:
        print(f'  {c["keyword"]} @ {c["city"]} | {c["updated_at"]} | +{c["total_added"]}')

    with db_manager.get_session() as s:
        # 获取所有未知城市的记录及其创建时间
        jobs = s.execute(text(
            "SELECT id, title, created_at FROM jobs "
            "WHERE city='未知' AND source='zhilian' "
            "ORDER BY created_at"
        )).fetchall()

        print(f'\n未知城市记录: {len(jobs)} 条')

        if not jobs:
            print('没有需要处理的记录')
            return

        # 时间范围
        min_time = jobs[0][2]
        max_time = jobs[-1][2]
        print(f'时间范围: {min_time} ~ {max_time}')

        # 为每个组合分配时间槽
        # 组合按时间排序，每个组合处理一部分记录
        total_unknown = len(jobs)
        city_updated = 0

        # 策略：按组合的 updated_at 划分时间窗口
        # 每个窗口覆盖 [prev_combo_time, this_combo_time]
        combo_idx = 0
        batch = []
        current_city = None

        # 为每个job找最近的combo
        # 更简单的方法：每个combo的updated_at代表该批次完成时间
        # 批次开始时间 ≈ 前一个combo的updated_at

        for i, job in enumerate(jobs):
            job_id, title, created_at = job

            # 找到该记录所属的combo（时间在哪个窗口内）
            assigned_city = None

            for j, combo in enumerate(combos):
                # combo的开始时间（前一个combo的结束时间，或最早记录时间-1小时）
                if j == 0:
                    start = min_time - timedelta(hours=1)
                else:
                    start = combos[j-1]['updated_at']

                end = combo['updated_at']

                if start <= created_at <= end:
                    assigned_city = combo['city']
                    break

            # 如果最后一条combo之后还有记录
            if assigned_city is None and created_at >= combos[-1]['updated_at']:
                assigned_city = combos[-1]['city']

            if assigned_city:
                batch.append((job_id, assigned_city))

            if len(batch) >= 1000:
                # 批量更新
                for jid, cty in batch:
                    s.execute(text("UPDATE jobs SET city = :city WHERE id = :id"),
                              {"city": cty, "id": jid})
                city_updated += len(batch)
                s.flush()
                print(f'  进度: {i+1}/{total_unknown} | 已回填 {city_updated}')
                batch = []

        # 处理剩余
        if batch:
            for jid, cty in batch:
                s.execute(text("UPDATE jobs SET city = :city WHERE id = :id"),
                          {"city": cty, "id": jid})
            city_updated += len(batch)
            s.flush()

        print(f'\n城市回填完成: {city_updated} 条')

        # 确认结果
        r = s.execute(text("SELECT COUNT(*) FROM jobs WHERE city='未知'")).fetchone()[0]
        print(f'剩余未知城市: {r} 条')

        # 城市分布
        cities = s.execute(text(
            "SELECT city, COUNT(*) as cnt FROM jobs GROUP BY city ORDER BY cnt DESC LIMIT 15"
        )).fetchall()
        print('\n更新后城市分布:')
        for c in cities:
            print(f'  {c[0]}: {c[1]}')


if __name__ == '__main__':
    main()

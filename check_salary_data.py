"""检查薪资预测可用的数据维度"""
import sys
sys.path.insert(0, '/root/projects/job_analysis_platform')
from storage.database import db_manager
from sqlalchemy import text

with db_manager.get_session() as s:
    r = s.execute(text(
        "SELECT COUNT(*) as total, "
        "SUM(CASE WHEN salary_min > 0 AND salary_max > 0 THEN 1 ELSE 0 END) as has_salary, "
        "SUM(CASE WHEN experience IS NOT NULL THEN 1 ELSE 0 END) as has_exp, "
        "SUM(CASE WHEN education IS NOT NULL THEN 1 ELSE 0 END) as has_edu, "
        "SUM(CASE WHEN city != '未知' THEN 1 ELSE 0 END) as has_city, "
        "SUM(CASE WHEN industry IS NOT NULL AND industry != '' THEN 1 ELSE 0 END) as has_industry, "
        "SUM(CASE WHEN skills IS NOT NULL THEN 1 ELSE 0 END) as has_skills, "
        "SUM(CASE WHEN company_size IS NOT NULL THEN 1 ELSE 0 END) as has_size, "
        "SUM(CASE WHEN company_type IS NOT NULL THEN 1 ELSE 0 END) as has_type "
        "FROM jobs"
    )).fetchone()
    print(f'总记录: {r[0]}')
    print(f'有薪资: {r[1]}')
    print(f'有经验: {r[2]}')
    print(f'有学历: {r[3]}')
    print(f'有城市(非未知): {r[4]}')
    print(f'有行业: {r[5]}')
    print(f'有技能: {r[6]}')
    print(f'有公司规模: {r[7]}')
    print(f'有公司类型: {r[8]}')

    r2 = s.execute(text(
        "SELECT COUNT(*) FROM jobs "
        "WHERE salary_min > 0 AND salary_max > 0 "
        "AND experience IS NOT NULL "
        "AND city != '未知'"
    )).fetchone()[0]
    print(f'\n同时有薪资+经验+城市(非未知): {r2}')

    sizes = s.execute(text(
        "SELECT company_size, COUNT(*) FROM jobs "
        "WHERE company_size IS NOT NULL AND company_size != '' "
        "GROUP BY company_size ORDER BY COUNT(*) DESC LIMIT 10"
    )).fetchall()
    print('\n公司规模分布:')
    for sz in sizes:
        print(f'  {sz[0]}: {sz[1]}')

    types = s.execute(text(
        "SELECT company_type, COUNT(*) FROM jobs "
        "WHERE company_type IS NOT NULL AND company_type != '' "
        "GROUP BY company_type ORDER BY COUNT(*) DESC LIMIT 10"
    )).fetchall()
    print('\n公司类型分布:')
    for t in types:
        print(f'  {t[0]}: {t[1]}')

"""对 app.py 进行三项升级的修改脚本：
1. 数据管理页增加智能搜索筛选
2. AI 报告重写为数据驱动分析
3. 修复 load_jobs 缓存清除函数
"""
import sys

TARGET = '/root/projects/job_analysis_platform/web/app.py'

with open(TARGET, 'r', encoding='utf-8') as f:
    content = f.read()

changes = 0

# ============================================================
# 修改 1：替换 load_jobs 为支持筛选的版本
# ============================================================
old_load_jobs = """def load_jobs() -> list[dict[str, Any]]:
    \"\"\"从数据库加载全部职位（缓存 60 秒）。\"\"\"
    return db_manager.get_all_jobs()


def clear_jobs_cache() -> None:
    \"\"\"清除职位数据缓存。\"\"\"
    load_jobs.clear()"""

new_load_jobs = """_jobs_cache: list[dict[str, Any]] | None = None

def load_jobs(use_cache: bool = True) -> list[dict[str, Any]]:
    \"\"\"从数据库加载全部职位。\"\"\"
    global _jobs_cache
    if use_cache and _jobs_cache is not None:
        return _jobs_cache
    _jobs_cache = db_manager.get_all_jobs()
    return _jobs_cache


def clear_jobs_cache() -> None:
    \"\"\"清除职位数据缓存。\"\"\"
    global _jobs_cache
    _jobs_cache = None


def filter_jobs(
    jobs: list[dict[str, Any]],
    keyword: str = \"\",
    city: str = \"全部\",
    experience: str = \"全部\",
    salary_min: float | None = None,
    salary_max: float | None = None,
) -> list[dict[str, Any]]:
    \"\"\"多条件筛选职位列表，支持关键词搜索标题/公司/技能。\"\"\"
    result = jobs

    # 关键词搜索（标题、公司、技能）
    if keyword.strip():
        kw = keyword.strip().lower()
        result = [
            j for j in result
            if kw in str(j.get(\"title\", \"\")).lower()
            or kw in str(j.get(\"company\", \"\")).lower()
            or kw in str(j.get(\"skills\", \"\")).lower()
            or kw in str(j.get(\"description\", \"\")).lower()
        ]

    # 城市筛选
    if city and city != \"全部\":
        result = [
            j for j in result
            if str(j.get(\"city\", \"\")).replace(\"市\", \"\") == city.replace(\"市\", \"\")
        ]

    # 经验筛选
    if experience and experience != \"全部\":
        result = [j for j in result if j.get(\"experience\") == experience]

    # 薪资范围筛选
    if salary_min is not None:
        result = [
            j for j in result
            if j.get(\"salary_min\") and float(j[\"salary_min\"]) >= salary_min
        ]
    if salary_max is not None:
        result = [
            j for j in result
            if j.get(\"salary_max\") and float(j[\"salary_max\"]) <= salary_max
        ]

    return result"""

if old_load_jobs in content:
    content = content.replace(old_load_jobs, new_load_jobs)
    changes += 1
    print('load_jobs 替换成功')
else:
    print('WARNING: load_jobs 未找到')

# ============================================================
# 修改 2：替换整页数据管理（增加搜索筛选）
# ============================================================
old_data_mgmt_start = 'def page_data_management() -> None:\n    """数据管理：查看、清洗与示例数据导入。"""\n    st.markdown("""\n    <div class="page-hero">\n        <div class="page-title">数据管理</div>\n        <div class="page-subtitle">职位数据的清洗、导入与维护，确保分析数据质量</div>\n    </div>\n    """, unsafe_allow_html=True)\n\n    # ── 操作区 ──'

# Find the end of page_data_management (before _seed_sample_jobs)
old_data_mgmt_end = """    st.markdown('</div>', unsafe_allow_html=True)


def _seed_sample_jobs()"""

new_page_data_management = '''def page_data_management() -> None:
    """数据管理：搜索筛选、查看、清洗与示例数据导入。"""
    st.markdown("""
    <div class="page-hero">
        <div class="page-title">数据管理</div>
        <div class="page-subtitle">智能搜索筛选职位数据，支持关键词、城市、经验、薪资区间等多维度过滤</div>
    </div>
    """, unsafe_allow_html=True)

    jobs = load_jobs()

    # ── 搜索筛选区 ──
    st.markdown('<div class="content-card">', unsafe_allow_html=True)
    st.markdown("##### 🔍 智能搜索筛选")

    col_kw, col_city, col_exp = st.columns(3)
    with col_kw:
        keyword = st.text_input(
            "关键词搜索",
            placeholder="输入职位、公司、技能关键词...",
            help="搜索范围：职位标题、公司名称、技能标签、职位描述"
        )
    with col_city:
        all_cities = sorted(set(
            str(j.get("city", "")).replace("市", "")
            for j in jobs if j.get("city") and j["city"] != "未知"
        ))
        city_options = ["全部"] + all_cities
        city_select = st.selectbox("城市", city_options)
    with col_exp:
        all_exp = sorted(set(
            j.get("experience") for j in jobs
            if j.get("experience") is not None
        ))
        exp_options = ["全部"] + all_exp
        exp_select = st.selectbox("经验要求", exp_options)

    col_sal1, col_sal2, col_info = st.columns(3)
    with col_sal1:
        sal_min = st.number_input("最低薪资 (K/月)", min_value=0.0, value=0.0, step=1.0)
    with col_sal2:
        sal_max = st.number_input("最高薪资 (K/月)", min_value=0.0, value=100.0, step=1.0)
    with col_info:
        # 实时显示筛选结果数
        filtered = filter_jobs(
            jobs, keyword=keyword, city=city_select,
            experience=exp_select,
            salary_min=sal_min if sal_min > 0 else None,
            salary_max=sal_max if sal_max < 100 else None,
        )
        has_salary = sum(1 for j in filtered if j.get("salary_min") and j["salary_min"] > 0)
        st.markdown(f"""
        <div style="text-align:center; padding-top:8px;">
            <div style="font-size:2rem; font-weight:600; color:#5B8DEF;">{len(filtered)}</div>
            <div style="font-size:0.75rem; color:#8E8E93;">筛选结果</div>
            <div style="font-size:0.7rem; color:#AEAEB2;">{has_salary} 条有薪资</div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown('</div>', unsafe_allow_html=True)

    # ── 操作区 ──
    st.markdown('<div class="content-card">', unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3)

    with c1:
        st.markdown("##### 数据清洗")
        st.caption("标准化薪资、城市、技能等字段")
        if st.button("执行数据清洗", type="primary", width='stretch'):
            try:
                with st.spinner("正在清洗数据..."):
                    stats = data_cleaner.clean_all()
                clear_jobs_cache()
                job_recommender.refresh_index()
                st.success(
                    f"处理 {stats['processed']} 条 | 新增 {stats['added']} | 更新 {stats['updated']}"
                )
            except Exception as exc:
                st.error(f"清洗失败: {exc}")

    with c2:
        st.markdown("##### 示例数据")
        st.caption("快速导入 5 条演示职位")
        if st.button("导入示例数据", width='stretch'):
            _seed_sample_jobs()
            clear_jobs_cache()
            job_recommender.refresh_index()
            st.success("示例数据已导入")
            st.rerun()

    with c3:
        st.markdown("##### 数据库信息")
        st.caption(f"类型 `{settings.database.backend.upper()}`")
        st.caption(f"库名 `{settings.database.mysql_database}`")
        st.caption(f"地址 `{settings.database.mysql_host}:{settings.database.mysql_port}`")

    st.markdown('</div>', unsafe_allow_html=True)

    # ── 筛选结果表格 ──
    st.markdown('<div class="content-card">', unsafe_allow_html=True)
    st.markdown(f"##### 职位数据（总 {len(jobs)} 条，筛选 {len(filtered)} 条）")

    if filtered:
        df = pd.DataFrame(filtered)
        display_cols = [
            c for c in ["title", "company", "city", "salary_min", "salary_max",
                        "experience", "education", "source"]
            if c in df.columns
        ]
        # 格式化薪资列
        if "salary_min" in df.columns:
            df["薪资(K)"] = df.apply(
                lambda r: f"{r.get('salary_min', '-')}~{r.get('salary_max', '-')}"
                if r.get("salary_min") and r.get("salary_max") and r["salary_min"] > 0
                else "面议", axis=1
            )
        st.dataframe(df[display_cols], width='stretch', hide_index=True)
    else:
        st.info("没有匹配的职位数据，请调整筛选条件。")
    st.markdown('</div>', unsafe_allow_html=True)


def _seed_sample_jobs()'''

# Replace
if old_data_mgmt_start in content and old_data_mgmt_end in content:
    idx_start = content.find(old_data_mgmt_start)
    idx_end = content.find(old_data_mgmt_end)
    content = content[:idx_start] + new_page_data_management + content[idx_end + len(old_data_mgmt_end):]
    changes += 1
    print('数据管理页面替换成功')
else:
    print('WARNING: 数据管理页面未找到')

# ============================================================
# 修改 3：重写 AI 报告为数据驱动
# ============================================================
old_report_start = '''def _build_ai_report(jobs: list[dict[str, Any]]) -> str:
    """根据当前数据构建 Markdown 格式分析报告。"""
    metrics = compute_overview_metrics(jobs)
    lines = [
        f"# 招聘数据分析报告",
        f"",
        f"> 生成时间: {datetime.now():%Y-%m-%d %H:%M:%S}  ",
        f"> 数据库: `{settings.database.backend}`  ",
        f"",
        f"## 一、数据概览",
        f"",
        f"| 指标 | 数值 |",
        f"|------|------|",
        f"| 总职位数 | {metrics['total_jobs']} |",
        f"| 平均薪资 (K/月) | {metrics['avg_salary']} |",
        f"| 热门城市 | {metrics['top_city']} |",
        f"| 热门技能 | {metrics['top_skill']} |",
        f"",
    ]

    if jobs:
        freq = skill_analyzer.get_skills_frequency(top_n=5)
        lines.append("## 二、技能洞察")
        lines.append("")
        for skill, count in freq.most_common(5):
            lines.append(f"- **{skill}**: 出现 {count} 次")
        lines.append("")

        trending = skill_analyzer.get_trending_skills(top_n=5)
        if trending:
            lines.append("### 趋势技能")
            lines.append("")
            for item in trending:
                lines.append(
                    f"- {item['skill']}（评分 {item['score']}，近期 {item['recent_count']} 条）"
                )
            lines.append("")

        if salary_predictor.is_trained or _try_load_model():
            lines.append("## 三、薪资模型")
            lines.append("")
            if salary_predictor.metrics:
                m = salary_predictor.metrics
                lines.append(f"- R²: {m.get('r2', 0):.4f}")
                lines.append(f"- MAE: {m.get('mae', 0):.2f} K/月")
                lines.append(f"- RMSE: {m.get('rmse', 0):.2f} K/月")
            lines.append("")

    lines.extend([
        "## 四、建议与结论",
        "",
        "1. 关注高频技能组合，优化团队技术栈规划。",
        "2. 结合城市薪资分布制定有竞争力的薪酬策略。",
        "3. 定期执行数据清洗，保持分析结果准确性。",
        "4. 利用岗位推荐模块匹配候选人画像与开放职位。",
        "",
        "---",
        "*本报告由招聘数据分析平台自动生成。*",
    ])
    return "\\n".join(lines)'''

new_report = '''def _build_ai_report(jobs: list[dict[str, Any]]) -> str:
    """数据驱动的 Markdown 分析报告，所有结论从实际数据中计算得出。"""
    metrics = compute_overview_metrics(jobs)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    lines = [
        f"# 招聘数据分析报告",
        f"",
        f"> 生成时间: {now_str}  ",
        f"> 数据库引擎: `{settings.database.backend.upper()}`  ",
        f"> 职位总数: {metrics['total_jobs']}  ",
        f"",
        f"---",
        f"",
        f"## 一、数据全景",
        f"",
        f"| 指标 | 数值 | 说明 |",
        f"|------|------|------|",
        f"| 总职位数 | {metrics['total_jobs']} | 全平台累计采集 |",
        f"| 平均月薪 | {metrics['avg_salary']} K | 所有有薪资数据的职位均值 |",
        f"| 第一热门城市 | {metrics['top_city']} | 职位数量最多 |",
        f"| 第一热门技能 | {metrics['top_skill']} | 出现频率最高 |",
        f"",
    ]

    # ---- 城市分布分析 ----
    city_counts = Counter(
        str(j.get("city") or "未知") for j in jobs
    )
    top_cities = city_counts.most_common(5)
    if top_cities:
        lines.append("### 城市分布 TOP 5")
        lines.append("")
        lines.append("| 城市 | 职位数 | 占比 |")
        lines.append("|------|--------|------|")
        total = max(city_counts.total(), 1)
        for city, cnt in top_cities:
            pct = cnt / total * 100
            lines.append(f"| {city} | {cnt} | {pct:.1f}% |")
        lines.append("")

    # ---- 薪资分析 ----
    salaries = []
    for j in jobs:
        mid = _salary_mid(j)
        if mid is not None:
            salaries.append(mid)
    if salaries:
        salaries.sort()
        p25 = salaries[len(salaries) // 4]
        p50 = salaries[len(salaries) // 2]
        p75 = salaries[len(salaries) * 3 // 4]
        avg_sal = sum(salaries) / len(salaries)
        lines.append("### 薪资分布")
        lines.append("")
        lines.append("| 指标 | 数值 (K/月) |")
        lines.append("|------|-------------|")
        lines.append(f"| 最低 | {min(salaries):.1f} |")
        lines.append(f"| 25分位 | {p25:.1f} |")
        lines.append(f"| 中位数 | {p50:.1f} |")
        lines.append(f"| 75分位 | {p75:.1f} |")
        lines.append(f"| 最高 | {max(salaries):.1f} |")
        lines.append(f"| 平均 | {avg_sal:.1f} |")
        lines.append("")

        # 经验-薪资关系
        exp_salary: dict[str, list[float]] = {}
        for j in jobs:
            exp = j.get("experience")
            mid = _salary_mid(j)
            if exp and mid:
                exp_salary.setdefault(str(exp), []).append(mid)
        if len(exp_salary) > 1:
            lines.append("### 经验与薪资关系")
            lines.append("")
            lines.append("| 经验要求 | 平均薪资 (K/月) | 样本数 |")
            lines.append("|----------|----------------|--------|")
            for exp in ["应届生", "1年以内", "1-3年", "3-5年", "5-10年", "10年以上"]:
                vals = exp_salary.get(exp, [])
                if vals:
                    lines.append(f"| {exp} | {sum(vals)/len(vals):.1f} | {len(vals)} |")
            lines.append("")

    # ---- 技能洞察 ----
    if jobs:
        freq = skill_analyzer.get_skills_frequency(top_n=10)
        if freq:
            lines.append("## 二、技能市场洞察")
            lines.append("")
            lines.append("### 高频技能 TOP 10")
            lines.append("")
            lines.append("| 排名 | 技能 | 出现次数 |")
            lines.append("|------|------|----------|")
            for rank, (skill, count) in enumerate(freq.most_common(10), 1):
                lines.append(f"| {rank} | **{skill}** | {count} |")
            lines.append("")

            # 技能组合分析
            top_skills = [s for s, _ in freq.most_common(15)]
            pairs = skill_analyzer.get_skill_associations(min_support=0.01, min_confidence=0.3)
            if pairs:
                lines.append("### 技能共现关系（强关联）")
                lines.append("")
                lines.append("| 技能组合 | 支持度 | 置信度 | 提升度 |")
                lines.append("|----------|--------|--------|--------|")
                for pair in pairs[:8]:
                    lines.append(
                        f"| {pair['antecedent']} + {pair['consequent']} "
                        f"| {pair['support']:.2%} "
                        f"| {pair['confidence']:.2%} "
                        f"| {pair['lift']:.1f}x |"
                    )
                lines.append("")

        # 趋势技能
        trending = skill_analyzer.get_trending_skills(top_n=8)
        if trending:
            lines.append("### 上升趋势技能")
            lines.append("")
            for item in trending:
                direction = "↗" if item['score'] > 0.5 else "→"
                lines.append(
                    f"- {direction} **{item['skill']}** "
                    f"— 近期 {item['recent_count']} 条，趋势评分 {item['score']:.2f}"
                )
            lines.append("")

    # ---- 薪资模型 ----
    if salary_predictor.is_trained or _try_load_model():
        lines.append("## 三、薪资预测模型 (XGBoost v2)")
        lines.append("")
        if salary_predictor.metrics:
            m = salary_predictor.metrics
            lines.append("| 指标 | 数值 |")
            lines.append("|------|------|")
            lines.append(f"| R² (决定系数) | {m.get('r2', 0):.4f} |")
            lines.append(f"| MAE (平均绝对误差) | {m.get('mae', 0):.2f} K/月 |")
            lines.append(f"| RMSE (均方根误差) | {m.get('rmse', 0):.2f} K/月 |")
            lines.append(f"| 训练样本数 | {int(m.get('train_size', 0))} |")
            lines.append(f"| 特征维度 | {m.get('n_features', '-')} |")
            if m.get('cv_mae_mean', 0) > 0:
                lines.append(f"| 交叉验证 MAE | {m['cv_mae_mean']:.2f} ± {m['cv_mae_std']:.2f} K/月 |")
            lines.append("")

            # 特征重要性
            try:
                importance = salary_predictor.get_feature_importance(top_n=8)
                if importance:
                    lines.append("### 关键影响因素")
                    lines.append("")
                    for fi in importance:
                        name = fi['feature'].replace('tfidf_', '').replace('skill_', '')
                        lines.append(f"- **{name}**: 权重 {fi['importance']:.4f}")
                    lines.append("")
            except Exception:
                pass

    # ---- 数据驱动建议 ----
    lines.append("## 四、数据洞察与建议")
    lines.append("")

    insight_num = 1

    # 城市集中度
    if city_counts:
        top1_pct = city_counts.most_common(1)[0][1] / max(city_counts.total(), 1) * 100
        if top1_pct > 50:
            lines.append(f"{insight_num}. **城市集中度高**：{city_counts.most_common(1)[0][0]} "
                         f"占全部职位的 {top1_pct:.0f}%，建议关注其他城市的市场机会。")
            insight_num += 1

    # 薪资跨度
    if salaries and len(salaries) > 10:
        span = max(salaries) - min(salaries)
        if span > 50:
            lines.append(f"{insight_num}. **薪资跨度大**：最低 {min(salaries):.0f}K 到最高 "
                         f"{max(salaries):.0f}K，差距 {span:.0f}K。"
                         f"中位数 {p50:.0f}K 可作为定薪参考基准。")
            insight_num += 1

    # 技能趋势
    if trending:
        hot_skills = [t['skill'] for t in trending[:3]]
        lines.append(f"{insight_num}. **热门技能方向**：{', '.join(hot_skills)} "
                     f"呈上升趋势，建议团队重点关注这些技术栈的储备。")
        insight_num += 1

    # 模型评估
    if salary_predictor.is_trained and salary_predictor.metrics:
        r2 = salary_predictor.metrics.get('r2', 0)
        mae = salary_predictor.metrics.get('mae', 0)
        if r2 > 0.3:
            lines.append(f"{insight_num}. **薪资模型可用**：R²={r2:.2f}，MAE={mae:.1f}K/月。"
                         f"可用于新职位的薪资区间预估，辅助招聘定价决策。")
            insight_num += 1

    # 数据质量
    quality_issues = []
    unknown_city = sum(1 for j in jobs if j.get("city") == "未知")
    no_exp = sum(1 for j in jobs if j.get("experience") is None)
    no_salary = sum(1 for j in jobs if not (j.get("salary_min") and j["salary_min"] > 0))
    if unknown_city > len(jobs) * 0.3:
        quality_issues.append(f"城市信息缺失 {unknown_city} 条")
    if no_exp > len(jobs) * 0.3:
        quality_issues.append(f"经验信息缺失 {no_exp} 条")
    if no_salary > len(jobs) * 0.5:
        quality_issues.append(f"薪资信息缺失 {no_salary} 条")
    if quality_issues:
        lines.append(f"{insight_num}. **数据质量提示**：{'、'.join(quality_issues)}。"
                     f"建议扩大爬取范围并启用详情页抓取以提升数据完整度。")
        insight_num += 1

    if insight_num == 1:
        lines.append("数据量尚不足以生成统计显著的建议，请继续扩充数据。")

    lines.extend([
        "",
        "---",
        "",
        f"*报告由招聘数据分析平台自动生成 | {now_str}*",
        "",
        "> 本报告所有数据来源于平台数据库，分析结论由内置模块（技能NLP、薪资XGBoost模型、岗位推荐引擎）驱动。",
        "> 后续可接入大语言模型 API 以生成更具洞察深度和叙述性的自然语言分析。",
    ])
    return "\\n".join(lines)'''

if old_report_start in content:
    idx_start = content.find(old_report_start)
    # Find end of function (next `\ndef `)
    idx_end = content.find('\n\ndef _try_load_model', idx_start)
    if idx_end < 0:
        idx_end = content.find('\n\ndef _try_load_model', idx_start)
    content = content[:idx_start] + new_report + content[idx_end:]
    changes += 1
    print('AI报告替换成功')
else:
    print('WARNING: AI报告函数未找到')

# ============================================================
# 修改 4：更新 page_overview 中 clear_jobs_cache 调用
# ============================================================
# clear_jobs_cache 现在用了 global 变量，调用方式不变无需改

# 写回
with open(TARGET, 'w', encoding='utf-8') as f:
    f.write(content)

print(f'\n共完成 {changes}/3 处修改')

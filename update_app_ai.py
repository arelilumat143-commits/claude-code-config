"""Update app.py with AI report enhancer integration"""
TARGET = '/root/projects/job_analysis_platform/web/app.py'

with open(TARGET, 'r', encoding='utf-8') as f:
    content = f.read()

# ---- 1. Add import ----
old_import = "from analysis.skill_nlp import skill_analyzer"
new_import = (
    "from analysis.skill_nlp import skill_analyzer\n"
    "from analysis.ai_report_enhancer import (\n"
    "    is_ai_available, get_provider_name,\n"
    "    generate_ai_report, collect_report_stats,\n"
    "    collect_skill_stats, collect_model_stats,\n"
    ")"
)

if old_import in content and new_import not in content:
    content = content.replace(old_import, new_import)
    print('[OK] Import added')

# ---- 2. Update page subtitle ----
old_desc = '<div class="page-subtitle">自动汇总平台数据与分析结果，一键生成可下载的 Markdown 分析报告</div>'
new_desc = '<div class="page-subtitle">自动汇总平台数据，可选接入免费大模型 API 生成深度智能分析报告</div>'
if old_desc in content:
    content = content.replace(old_desc, new_desc)
    print('[OK] Page subtitle updated')

# ---- 3. Update button area ----
old_btn = (
    '    c_btn, c_info = st.columns([1, 3])\n'
    '    with c_btn:\n'
    '        gen_clicked = st.button("生成报告", type="primary", width=\'stretch\')\n'
    '    with c_info:\n'
    '        st.caption("基于当前数据库内容，自动调用各分析模块汇总生成结构化报告。")'
)

new_btn = (
    '    c_btn, c_info = st.columns([1, 3])\n'
    '    with c_btn:\n'
    '        gen_clicked = st.button("生成报告", type="primary", width=\'stretch\')\n'
    '    with c_info:\n'
    '        if is_ai_available():\n'
    '            st.caption(f"当前使用 **{get_provider_name()}** AI 模型生成深度分析报告。")\n'
    '        else:\n'
    '            st.caption(\n'
    '                "使用本地模板引擎生成报告。"\n'
    '                "配置免费 AI API（如硅基流动）可获得更深入的市场洞察。"\n'
    '            )\n'
    '\n'
    '    # AI 配置提示\n'
    '    if not is_ai_available():\n'
    '        with st.expander("配置 AI 增强（可选，免费）"):\n'
    '            st.markdown("""\n'
    '            接入大模型 API 后，报告将包含更深度的市场洞察和趋势分析。\n'
    '\n'
    '            **推荐免费方案：**\n'
    '            - [硅基流动](https://siliconflow.cn) — 手机号注册，送免费额度，聚合 DeepSeek/Qwen 等模型\n'
    '            - [DeepSeek](https://platform.deepseek.com) — 手机号注册，有免费额度\n'
    '\n'
    '            **配置方法：** 在项目根目录创建 `.env` 文件：\n'
    '            ```bash\n'
    '            AI_API_PROVIDER=siliconflow\n'
    '            AI_API_KEY=你的API_KEY\n'
    '            ```\n'
    '            支持平台：`siliconflow` / `deepseek` / `openai` / `gemini`\n'
    '            """)'
)

if old_btn in content:
    content = content.replace(old_btn, new_btn)
    print('[OK] Button area updated')
else:
    print('[WARN] Button area not found')

# ---- 4. Update report generation logic ----
old_gen = (
    '    if gen_clicked:\n'
    '        with st.spinner("正在汇总分析结果..."):\n'
    '            report = _build_ai_report(jobs)\n'
    '\n'
    '        st.markdown(\'<div class="report-box">\', unsafe_allow_html=True)\n'
    '        st.markdown(report)\n'
    '        st.markdown(\'</div>\', unsafe_allow_html=True)\n'
    '\n'
    '        st.download_button(\n'
    '            "下载报告 (Markdown)",\n'
    '            data=report,\n'
    '            file_name=f"招聘分析报告_{datetime.now():%Y%m%d_%H%M}.md",\n'
    '            mime="text/markdown",\n'
    '            type="primary",\n'
    '        )\n'
    '\n'
    '    if not gen_clicked:\n'
    '        st.markdown("""\n'
    '        <div class="guide-card">\n'
    '            <p>点击上方「生成报告」按钮，系统将自动拉取当前数据库中的所有职位数据，\n'
    '            调用技能 NLP、薪资预测等分析模块，生成一份包含数据概览、技能洞察、模型指标的 Markdown 报告。</p>\n'
    '        </div>\n'
    '        """, unsafe_allow_html=True)'
)

new_gen = (
    '    if gen_clicked:\n'
    '        with st.spinner("正在汇总分析结果..."):\n'
    '            report = _build_ai_report(jobs)\n'
    '\n'
    '        # 如果配置了 AI API，额外生成 AI 深度分析\n'
    '        if is_ai_available():\n'
    '            with st.spinner("正在调用 AI 模型生成深度分析..."):\n'
    '                try:\n'
    '                    stats = collect_report_stats(jobs)\n'
    '                    collect_skill_stats(stats)\n'
    '                    collect_model_stats(stats)\n'
    '                    ai_section = generate_ai_report(stats)\n'
    '                    if ai_section:\n'
    '                        report += "\\n\\n---\\n\\n## 五、AI 深度分析\\n\\n"\n'
    '                        report += f"> 以下内容由 **{get_provider_name()}** 大模型自动生成\\n\\n"\n'
    '                        report += ai_section\n'
    '                except Exception as exc:\n'
    '                    st.warning(f"AI 分析生成失败（不影响基础报告）: {exc}")\n'
    '\n'
    '        st.markdown(\'<div class="report-box">\', unsafe_allow_html=True)\n'
    '        st.markdown(report)\n'
    '        st.markdown(\'</div>\', unsafe_allow_html=True)\n'
    '\n'
    '        st.download_button(\n'
    '            "下载报告 (Markdown)",\n'
    '            data=report,\n'
    '            file_name=f"招聘分析报告_{datetime.now():%Y%m%d_%H%M}.md",\n'
    '            mime="text/markdown",\n'
    '            type="primary",\n'
    '        )\n'
    '\n'
    '    if not gen_clicked:\n'
    '        st.markdown("""\n'
    '        <div class="guide-card">\n'
    '            <p>点击上方「生成报告」按钮，系统将自动拉取当前数据库中的所有职位数据，\n'
    '            调用技能 NLP、薪资预测等分析模块，生成结构化 Markdown 报告。</p>\n'
    '            <p style="margin-top:8px;">配置免费 AI API 后，还将自动生成由大模型驱动的深度市场洞察分析。</p>\n'
    '        </div>\n'
    '        """, unsafe_allow_html=True)'
)

if old_gen in content:
    content = content.replace(old_gen, new_gen)
    print('[OK] Report generation updated')
else:
    print('[WARN] Report generation not found')

# Write back
with open(TARGET, 'w', encoding='utf-8') as f:
    f.write(content)

print('Done - app.py AI integration complete')

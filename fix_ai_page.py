"""Replace AI report page with simplified API key input"""
TARGET = '/root/projects/job_analysis_platform/web/app.py'
with open(TARGET, 'r', encoding='utf-8') as f:
    content = f.read()

old_start = 'def page_ai_report(jobs: list[dict[str, Any]]) -> None:'
old_end = 'def _build_ai_report'

idx_start = content.find(old_start)
idx_end = content.find(old_end, idx_start)

if idx_start < 0 or idx_end < 0:
    print(f'ERROR: start={idx_start}, end={idx_end}')
    exit(1)

new_page = '''def page_ai_report(jobs: list[dict[str, Any]]) -> None:
    """AI 智能报告 — 支持直接输入 API Key 启用大模型深度分析。"""
    st.markdown("""
    <div class="page-hero">
        <div class="page-title">AI 智能报告</div>
        <div class="page-subtitle">自动汇总平台数据，填入大模型 API Key 即可生成深度智能分析报告</div>
    </div>
    """, unsafe_allow_html=True)

    # ── API Key 配置区 ──
    if "ai_api_key" not in st.session_state:
        st.session_state.ai_api_key = ""
    if "ai_api_provider" not in st.session_state:
        st.session_state.ai_api_provider = "siliconflow"

    with st.expander("API 配置（粘贴 Key 即可启用 AI 深度分析）", expanded=not is_ai_available()):
        c1, c2 = st.columns([3, 1])
        with c1:
            api_key = st.text_input(
                "API Key",
                value=st.session_state.ai_api_key,
                type="password",
                placeholder="粘贴你的 API Key，如 sk-xxxxxxxx",
                help="支持硅基流动、DeepSeek、OpenAI 等平台的 API Key"
            )
        with c2:
            provider = st.selectbox(
                "平台",
                ["siliconflow", "deepseek", "openai", "gemini"],
                index=0,
                help="API Key 对应的平台"
            )

        if api_key and api_key != st.session_state.ai_api_key:
            st.session_state.ai_api_key = api_key
            st.session_state.ai_api_provider = provider
            import os
            os.environ["AI_API_PROVIDER"] = provider
            os.environ["AI_API_KEY"] = api_key
            st.success(f"API Key 已设置，平台: {provider}")
            st.rerun()

        if st.session_state.ai_api_key:
            st.caption(
                f"当前平台: **{get_provider_name()}** "
                f"| Key: {st.session_state.ai_api_key[:8]}..."
            )
        else:
            st.caption("未配置 API Key，将使用本地模板引擎。")
            st.markdown("""
            **免费获取 API Key：**
            - [硅基流动](https://siliconflow.cn) — 手机号注册即送额度（推荐）
            - [DeepSeek](https://platform.deepseek.com) — 手机号注册有免费额度
            """)

    # ── 生成按钮 ──
    st.markdown('<div style="height:16px;"></div>', unsafe_allow_html=True)

    c_btn, c_info = st.columns([1, 3])
    with c_btn:
        gen_clicked = st.button("生成报告", type="primary", width='stretch')
    with c_info:
        if is_ai_available():
            st.caption(f"将使用 **{get_provider_name()}** 大模型生成深度分析。")
        else:
            st.caption("将使用本地模板引擎生成基础报告。填入 API Key 可启用 AI 深度分析。")

    if gen_clicked:
        with st.spinner("正在汇总分析结果..."):
            report = _build_ai_report(jobs)

        # 如果配置了 AI API，额外生成 AI 深度分析
        if is_ai_available():
            with st.spinner("正在调用 AI 模型生成深度分析..."):
                try:
                    stats = collect_report_stats(jobs)
                    collect_skill_stats(stats)
                    collect_model_stats(stats)
                    ai_section = generate_ai_report(stats)
                    if ai_section:
                        report += "\\n\\n---\\n\\n## 五、AI 深度分析\\n\\n"
                        report += f"> 以下内容由 **{get_provider_name()}** 大模型自动生成\\n\\n"
                        report += ai_section
                except Exception as exc:
                    st.warning(f"AI 分析生成失败（不影响基础报告）: {exc}")

        st.markdown('<div class="report-box">', unsafe_allow_html=True)
        st.markdown(report)
        st.markdown('</div>', unsafe_allow_html=True)

        st.download_button(
            "下载报告 (Markdown)",
            data=report,
            file_name=f"招聘分析报告_{datetime.now():%Y%m%d_%H%M}.md",
            mime="text/markdown",
            type="primary",
        )

    if not gen_clicked:
        st.markdown("""
        <div class="guide-card">
            <p>点击上方「生成报告」按钮生成结构化分析报告。
            填入大模型 API Key 后，系统将额外调用 AI 进行深度市场洞察分析。</p>
        </div>
        """, unsafe_allow_html=True)


'''

content = content[:idx_start] + new_page + content[idx_end:]
with open(TARGET, 'w', encoding='utf-8') as f:
    f.write(content)
print('Done - AI page simplified')

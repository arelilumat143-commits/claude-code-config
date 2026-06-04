@echo off
chcp 65001 >nul
title Claude Code - DeepSeek 永久稳定版

:: 1. 强制杀掉所有 Claude 进程（防止残留）
taskkill /f /im claude.exe >nul 2>&1

:: 2. 彻底清空所有代理（最核心）
set HTTP_PROXY=
set HTTPS_PROXY=
set ALL_PROXY=
set NO_PROXY=

:: 3. DeepSeek 固定配置
set ANTHROPIC_BASE_URL=https://api.deepseek.com/anthropic
set ANTHROPIC_AUTH_TOKEN=sk-37feba24b5844d6fa0eed11006d88f71
set ANTHROPIC_MODEL=deepseek-v4-pro

:: 4. 彻底禁用更新 & 禁用非必要网络请求
set DISABLE_AUTOUPDATER=1
set DISABLE_UPDATES=1
set CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1

:: 5. 进入目录并启动
cd /d "D:\claude code"
claude

pause
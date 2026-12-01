@echo off
cd /d "%~dp0"
title Qingmao - Authoritative Server
echo ============================================================
echo   青茅山 - 权威服务端
echo   本窗口不要关闭; 关掉服务就停了
echo ============================================================
echo.
where node >nul 2>nul
if errorlevel 1 (
  echo [X] 没检测到 Node.js。请安装 Node.js 22.5 以上版本:
  echo     https://nodejs.org/
  echo     装完重新双击本文件。
  echo.
  pause
  exit /b 1
)
for /f "delims=" %%v in ('node -v') do echo Node 版本: %%v
echo.
echo 联机客户端: http://127.0.0.1:8787/client.html
echo 审核放行:   双击同目录的 "审核放行.bat"
echo 停止服务:   在本窗口按 Ctrl+C
echo.
node server/index.js
echo.
echo 服务端已退出。
pause

@echo off
title Qingmao - Launch Online Client
cd /d "%~dp0"
where node >nul 2>nul
if errorlevel 1 (
  echo [提示] 未检测到 Node.js, 请先安装 Node.js 22.5 及以上版本。
  echo        (服务端用到内置 node:sqlite, 低版本跑不起来)
  echo        安装完成后再双击本文件; 服务端与客户端都需要它。
  echo.
  pause
  exit /b 1
)
if not exist "server\index.js" (
  echo [提示] 未找到 server\index.js, 请把本文件放在青茅山包根目录。
  echo.
  pause
  exit /b 1
)
echo 正在启动权威服务端 (端口 8787) ...
start "青茅山服务端" /min cmd /c "node server\index.js & pause"
rem 等服务端监听后再打开浏览器
ping -n 3 127.0.0.1 >nul
echo 正在打开联机客户端 ...
start "" "http://127.0.0.1:8787/client.html"
echo.
echo 已打开。邀请码默认: QINGMAO-2026
echo 若页面仍是旧版, 请按 Ctrl+F5 强制刷新 (服务端已禁用缓存)。
echo 关闭服务端: 关掉那个最小化的 "青茅山服务端" 黑窗口即可。
echo.
timeout /t 8 >nul

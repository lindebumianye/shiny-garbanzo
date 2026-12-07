@echo off
title Qingmao - Delete Account
cd /d "%~dp0"
echo ============================================================
echo   删除指定账号 (账号 / 角色档 / 昵称占用 / 交易记录)
echo   需要服务端正在运行; 邀请码与其他账号不受影响
echo   若服务端没开, 请先双击 "打开联机客户端.bat"
echo ============================================================
echo.
where node >nul 2>nul
if errorlevel 1 (
  echo [X] 没检测到 Node.js, 请先安装: https://nodejs.org/
  echo.
  pause
  exit /b 1
)
echo 【当前账号列表】
node server\admin.js list
if errorlevel 1 (
  echo.
  echo [提示] 读不到账号, 多半是服务端没启动。
  echo        请先双击 "打开联机客户端.bat", 保持服务端窗口开着再试。
  echo.
  pause
  exit /b 1
)
echo.
echo ------------------------------------------------------------
set "AID="
set /p "AID=输入要删除的 account_id (直接回车则取消): "
if "%AID%"=="" goto :cancel
echo.
node server\admin.js del "%AID%"
echo.
echo 【删除后剩余账号】
node server\admin.js list
echo.
pause
exit /b 0
:cancel
echo 已取消, 没有删除任何账号。
echo.
pause
exit /b 0

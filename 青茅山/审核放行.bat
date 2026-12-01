@echo off
cd /d "%~dp0"
title Qingmao - Account Approval
echo ============================================================
echo   青茅山 - 账号审核
echo   请先双击 "启动服务端.bat", 并保持那个窗口开着
echo ============================================================
echo.
where node >nul 2>nul
if errorlevel 1 (
  echo [X] 没检测到 Node.js, 请先安装: https://nodejs.org/
  echo.
  pause
  exit /b 1
)
echo 【当前账号与待审核】
node server/admin.js list
echo.
echo ------------------------------------------------------------
echo 也可以在浏览器里直接放行 (更快):
echo   http://127.0.0.1:8787/admin/approve?id=你的account_id
echo ------------------------------------------------------------
echo.
set "AID="
set /p "AID=输入要放行的 account_id (直接回车则退出): "
if "%AID%"=="" goto :end
echo.
node server/admin.js approve "%AID%"
echo.
echo 放行完成 - 回到浏览器刷新页面, 重新点 "连接并登录"。
echo.
:end
pause

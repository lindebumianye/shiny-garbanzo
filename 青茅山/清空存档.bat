@echo off
title Qingmao - Clear All Saves
cd /d "%~dp0"
echo ============================================================
echo   清空全部账号与角色存档 (server\data)
echo   邀请码 server\codes.json 保留, 不会被删除
echo   请先关闭服务端窗口再执行本脚本
echo ============================================================
echo.
set "YN="
set /p "YN=确认清空全部存档? 输入 Y 继续, 直接回车取消: "
if /i not "%YN%"=="Y" goto :cancel
if exist "server\data" (
  del /q /f "server\data\*.db" 2>nul
  del /q /f "server\data\*.db-wal" 2>nul
  del /q /f "server\data\*.db-shm" 2>nul
  del /q /f "server\data\*.snapshot.json" 2>nul
  del /q /f "server\data\*.snapshot.json.tmp" 2>nul
)
echo.
echo 已清空。下次登录会重新创建账号与角色档。
echo 浏览器端无本地存档; 若页面仍是旧版, 请 Ctrl+F5 强制刷新。
echo.
pause
exit /b 0
:cancel
echo 已取消, 存档未改动。
echo.
pause
exit /b 0

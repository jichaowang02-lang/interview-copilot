@echo off
chcp 65001 >nul
cd /d %~dp0
echo 正在启动 面试宝典...
.venv\Scripts\python.exe main.py
echo.
echo 程序已退出。若上方有报错，截图发我。
pause

@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 run.py
) else (
    python run.py
)
if errorlevel 1 (
    echo.
    echo 启动失败。请安装 Python 3.10 或以上版本，并确认命令行可以运行 python。
    pause
)

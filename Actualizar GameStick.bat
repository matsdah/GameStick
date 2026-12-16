@echo off
chcp 65001 >nul
py "%~dp0pc\gamestick.py" %*
pause

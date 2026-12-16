@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0pc\gamestick.ps1" -Modo Actualizar %*
pause

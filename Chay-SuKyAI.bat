@echo off
title Su Ky AI Studio
chcp 65001 > nul
cd /d "%~dp0"

echo =======================================================
echo    🐉 Đang khởi động Sử Ký AI (HistoriX Studio)...
echo =======================================================
echo.
python desktop_app.py
pause

@echo off
title Auto-Proposal Launcher
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_server.ps1"
if %errorlevel% neq 0 (
    echo.
    echo [!] Terjadi kesalahan saat menjalankan sistem. Periksa pesan di atas.
    pause
)
exit
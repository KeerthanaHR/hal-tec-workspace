@echo off
cd /d "%~dp0"
title HAL TEC Form Generator LAN Server
echo Starting the offline LAN website...
echo.
python server.py
echo.
echo The server has stopped. Press any key to close this window.
pause >nul

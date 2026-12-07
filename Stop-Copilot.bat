@echo off
rem Double-click to stop the Copilot servers and the AI model (the database keeps its data).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\stop_all.ps1" %*
echo.
pause

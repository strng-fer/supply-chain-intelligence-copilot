@echo off
rem Double-click to start Supply Chain Intelligence Copilot (demo, synthetic data).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_all.ps1" %*
echo.
pause

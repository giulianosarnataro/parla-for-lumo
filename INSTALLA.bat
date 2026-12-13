@echo off
rem Parla: installazione o aggiornamento completo (doppio clic)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_windows.ps1" %*
echo.
pause

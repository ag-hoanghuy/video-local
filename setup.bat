@echo off
rem Cai dat mot lan. "setup.bat full" de tai them Wan 2.2 14B va Qwen Image Edit, "setup.bat edit" chi them Qwen Image Edit, "setup.bat nomodels" de khong tai model.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" %*
echo.
pause

@echo off
rem Mo AI Video Studio tren trinh duyet. Tu bat ComfyUI va Ollama neu chua chay.
cd /d "%~dp0"
set "PATH=%~dp0capsule-cinema\.venv\Scripts;%~dp0rea-video\.venv\Scripts;%PATH%"
set PYTHONUTF8=1
chcp 65001 >nul
set "PY=%~dp0capsule-cinema\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Chua cai. Chay setup.bat truoc.
  pause
  exit /b 1
)
"%PY%" -c "import starlette, uvicorn, yaml, PIL, numpy" 2>nul || "%PY%" -m pip install -r studio\requirements.txt
where ollama >nul 2>nul && (ollama list >nul 2>nul || start "" /min ollama serve)
if exist "ComfyUI\.venv\Scripts\python.exe" (
  curl -s -o nul -m 3 http://127.0.0.1:8188/system_stats || start "ComfyUI" /min "%~dp0start-comfyui.bat"
)
"%PY%" -m studio.server %*
pause

@echo off
rem Bat ComfyUI (may tao anh/video). De cua so nay chay trong luc lam viec.
cd /d "%~dp0ComfyUI"
if not exist ".venv\Scripts\python.exe" (
  echo Chua cai. Chay setup.bat truoc.
  pause
  exit /b 1
)
where ollama >nul 2>nul && (ollama list >nul 2>nul || start "" /min ollama serve)
".venv\Scripts\python.exe" main.py --listen 127.0.0.1 --port 8188
pause

@echo off
rem Mo cua so lenh da co san rea-video va python cua capsule-cinema.
cd /d "%~dp0"
set "PATH=%~dp0capsule-cinema\.venv\Scripts;%~dp0rea-video\.venv\Scripts;%PATH%"
set PYTHONUTF8=1
chcp 65001 >nul
echo video-local: rea-video, python (capsule-cinema), ffmpeg, ollama da san sang.
echo   rea-video --help
echo   python tools\check_comfyui.py --run
echo   python tools\make_first_frames.py ^<thu muc rea-video^> --ref anh_nhan_vat.png
echo   python tools\make_voice.py ^<thu muc rea-video^> --giong nu   (hoac --engine vieneu --giong "Hai Dang")
echo Xem README.md de biet cac buoc lam lai video.
cmd /k

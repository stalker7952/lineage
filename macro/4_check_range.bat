@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [4단계] 지금 화면에 위험 거리 원을 그려 range.png 로 저장합니다.
python tools\show_range.py
start "" range.png
pause

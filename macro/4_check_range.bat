@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [4단계] 지금 화면에 위험 거리 원을 그려 range.png 로 저장합니다.
python tools\show_range.py
if exist range.png (start "" range.png) else (echo. & echo range.png 를 만들지 못했습니다. 위에 나온 글자를 캡처해서 보내 주세요.)
pause

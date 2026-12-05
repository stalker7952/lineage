@echo off
chcp 65001 >nul
cd /d "%~dp0"
set /p NAME=무시할 그림 이름(영어나 숫자, 예: monster1)을 입력하고 Enter: 
echo 뜬 창에서 잘못 잡히는 그림을 드래그하고 Enter 를 누르세요.
python tools\save_mark.py %NAME% --ignore
pause

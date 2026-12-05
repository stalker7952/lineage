@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 게임 화면에 등록할 혈맹 마크가 보이는 상태에서 실행하세요.
set /p NAME=마크 이름(영어나 숫자, 예: mark1)을 입력하고 Enter: 
echo 뜬 창에서 마크를 딱 맞게 드래그하고 Enter 를 누르세요. (2배로 크게 보입니다)
python tools\save_mark.py %NAME%
echo 등록 끝. 5번을 다시 실행하면 적용됩니다.
pause

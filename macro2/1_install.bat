@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1단계] 필요한 파이썬 부품을 설치합니다...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
echo.
echo 설치가 끝났습니다. 빨간 ERROR 글자가 없으면 성공입니다.
pause

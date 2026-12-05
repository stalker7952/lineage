@echo off
chcp 65001 >nul
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
cd /d "%~dp0"
echo [2단계] 3초 뒤 게임 창을 앞으로 가져와 F7을 한 번 누릅니다.
echo 텔레포트가 되면 성공입니다.
python escape.py --test
pause

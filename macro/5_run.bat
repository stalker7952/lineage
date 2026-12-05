@echo off
chcp 65001 >nul
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
cd /d "%~dp0"
echo [5단계] 감시를 시작합니다. 멈추려면 이 창에서 Ctrl+C 또는 마우스를 화면 왼쪽 위 끝으로.
python escape.py
pause

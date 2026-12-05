@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [5단계] 감시를 시작합니다. 멈추려면 이 창에서 Ctrl+C 또는 마우스를 화면 왼쪽 위 끝으로.
python escape.py
pause

@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [3단계] HP를 제대로 읽는지 확인합니다. 게임 HP%%와 비슷하면 성공입니다.
python tools\hp_check.py
pause

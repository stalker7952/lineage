@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 코마 버프 아이콘을 찾는지 확인합니다.
python tools\buff_check.py
pause

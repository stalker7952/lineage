@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 등록된 혈맹 마크 목록을 marks_list.png 로 만듭니다.
python tools\list_marks.py
if exist marks_list.png start "" marks_list.png
pause

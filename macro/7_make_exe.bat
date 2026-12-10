@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo exe 파일을 만듭니다. 몇 분 걸립니다.
echo 필요한 부품을 먼저 설치합니다...
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --hidden-import mss --hidden-import cv2 --hidden-import numpy --hidden-import pydirectinput --hidden-import win32clipboard --hidden-import win32event --hidden-import winerror --clean --onedir --windowed --uac-admin --name LineageTeleport --icon "%~dp0icon.ico" --distpath . --workpath build_tmp --specpath build_tmp gui.py
if exist "LineageTeleport\LineageTeleport.exe" (
  echo.
  echo 완성: macro\LineageTeleport\LineageTeleport.exe
  echo 바탕화면에 바로가기를 만들어 두면 편합니다. exe 를 다른 곳으로 옮기지 마세요.
) else (
  echo 실패했습니다. 위 메시지를 스샷으로 보내 주세요.
)
pause

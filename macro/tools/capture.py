"""게임 창 안쪽을 그대로 저장한다 (버튼 사진 만들 때 사용).

사용: python tools/capture.py   → screenshot_시간.png 저장
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2

import imgio

import window

cfg = json.load(open("config.json", encoding="utf-8"))
hwnd = window.find_window(cfg["window_title_contains"])
if not hwnd:
    print("창을 못 찾았습니다. 열린 창:", *window.list_windows(), sep="\n  ")
    sys.exit(1)
img = window.capture(hwnd)
name = time.strftime("screenshot_%H%M%S.png")
imgio.imwrite(name, img)
print(f"저장: {name}  크기: {img.shape[1]}x{img.shape[0]}")

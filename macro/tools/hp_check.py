"""HP 바 위치가 맞는지 확인한다. 읽은 HP%를 보여 주고, 읽은 위치를 초록 선으로 그린 사진을 저장한다.

사용: python tools/hp_check.py   → 나온 %가 게임 HP%와 비슷하면 OK.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2

import imgio

import detect
import window

cfg = json.load(open("escape_config.json", encoding="utf-8"))
hwnd = window.find_window(cfg["window_title_contains"])
if not hwnd:
    print("창을 못 찾았습니다.")
    sys.exit(1)
img = window.capture(hwnd)
h = cfg["hp"]
print(f"창 크기: {img.shape[1]}x{img.shape[0]}   읽은 HP: {detect.hp_percent(img, h):.0f}%")
mark = img.copy()
cv2.line(mark, (h["bar_x_start"], h["bar_y"]), (h["bar_x_end"], h["bar_y"]), (0, 255, 0), 1)
imgio.imwrite("hp_check.png", mark)
print("hp_check.png 에 초록 선이 HP 바 위에 그려졌는지 확인하세요.")

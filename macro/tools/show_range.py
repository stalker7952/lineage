"""지금 게임 화면에 '내 위치'와 '위험 거리' 원을 그려서 range.png 로 저장한다.

사용: python tools/show_range.py
  - 빨간 점이 내 캐릭터 위에 있는지 확인 → 아니면 escape_config.json 의 my_position 수정
  - 빨간 원 안에 다른 유저가 들어오면 F7 → 원 크기는 danger_radius 로 조절
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2

import imgio

import window

cfg = json.load(open("escape_config.json", encoding="utf-8"))
cm = cfg["clan_mark"]
hwnd = window.find_window(cfg["window_title_contains"])
if not hwnd:
    print("창을 못 찾았습니다.")
    sys.exit(1)
window.move_console_away(hwnd)
window.bring_to_front(hwnd)
import time
time.sleep(0.5)
img = window.capture(hwnd)
c = tuple(cm["my_position"])
cv2.circle(img, c, 4, (0, 0, 255), -1)
cv2.circle(img, c, cm["ignore_radius"], (0, 255, 255), 1)
cv2.circle(img, c, cm["danger_radius"], (0, 0, 255), 2)
imgio.imwrite("range.png", img)
print(os.path.abspath("range.png"), "저장. 빨간 원 = 위험 거리, 노란 원 = 내 마크라서 무시하는 범위")

"""마우스가 게임 창 안쪽 어디에 있는지 좌표를 1초마다 보여 준다 (숏컷 위치 잴 때 사용).

사용: python tools/pos.py   → 마우스를 숏컷 위에 올려 두고 숫자를 읽기. Ctrl+C로 종료.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import win32api

import window

cfg = json.load(open("config.json", encoding="utf-8"))
hwnd = window.find_window(cfg["window_title_contains"])
if not hwnd:
    print("창을 못 찾았습니다. 열린 창:", *window.list_windows(), sep="\n  ")
    sys.exit(1)
try:
    while True:
        mx, my = win32api.GetCursorPos()
        left, top, w, h = window.client_rect(hwnd)
        print(f"창 안 좌표: ({mx - left}, {my - top})   창 크기: {w}x{h}", flush=True)
        time.sleep(1)
except KeyboardInterrupt:
    pass

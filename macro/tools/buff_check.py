"""지금 화면에서 코마 버프 아이콘을 찾는지 확인한다.

사용: python tools/buff_check.py   → '있음'이 나오면 정상. 버프가 없을 때 실행하면 '없음'이 나와야 함.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import detect
import imgio
import window

cfg = json.load(open("escape_config.json", encoding="utf-8"))
bf = cfg["buff"]
hwnd = window.find_window(cfg["window_title_contains"])
if not hwnd:
    print("창을 못 찾았습니다.")
    sys.exit(1)
window.move_console_away(hwnd)
window.bring_to_front(hwnd)
import time
time.sleep(0.5)
sc = detect.buff_score(window.capture(hwnd), imgio.imread(bf["icon"]), bf)
print(f"버프 아이콘 일치도 {sc:.2f} (기준 {bf['threshold']}) → {'있음' if sc >= bf['threshold'] else '없음'}")

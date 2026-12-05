"""게임 화면을 찍고, 마우스로 혈맹 마크를 네모로 감싸서 사진으로 저장한다.

사용: python tools/save_mark.py 이름
  1) 다른 유저 머리 위에 혈맹 마크가 보일 때 실행
  2) 뜬 창에서 마크만 딱 맞게 드래그 → Enter (취소는 c)
  3) templates/clans/이름.png 로 저장됨
작게 보이면 안 되니 창이 2배로 확대되어 뜨니 그대로 드래그하면 됩니다.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2

import window

name = sys.argv[1] if len(sys.argv) > 1 else "mark"
cfg = json.load(open("escape_config.json", encoding="utf-8"))
hwnd = window.find_window(cfg["window_title_contains"])
if not hwnd:
    print("창을 못 찾았습니다.")
    sys.exit(1)
img = window.capture(hwnd)
cv2.imwrite(f"screen_{name}.png", img)

Z = 2
big = cv2.resize(img, None, fx=Z, fy=Z, interpolation=cv2.INTER_NEAREST)
x, y, w, h = cv2.selectROI("마크를 드래그하고 Enter", big, showCrosshair=False)
cv2.destroyAllWindows()
if w == 0 or h == 0:
    print("취소했습니다.")
    sys.exit(0)
crop = img[y // Z:(y + h) // Z, x // Z:(x + w) // Z]
out = os.path.join(cfg["clan_mark"]["folder"], f"{name}.png")
cv2.imwrite(out, crop)
print(f"저장: {out}  크기: {crop.shape[1]}x{crop.shape[0]}")

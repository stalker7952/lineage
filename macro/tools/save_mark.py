"""게임 화면을 찍고, 마우스로 혈맹 마크를 네모로 감싸서 사진으로 저장한다.

사용: python tools/save_mark.py 이름          → 혈맹 마크로 등록 (보이면 텔레포트)
      python tools/save_mark.py 이름 --ignore → 무시할 그림으로 등록 (마크로 잘못 잡히는 몬스터 등)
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

import imgio

import window

hwnd_arg = None
if "--hwnd" in sys.argv:  # 버튼 창에서 고른 창
    k = sys.argv.index("--hwnd")
    hwnd_arg = int(sys.argv[k + 1])
    del sys.argv[k:k + 2]
args = [a for a in sys.argv[1:] if a not in ("--ignore", "--friend")]
friend = "--friend" in sys.argv  # 우리 혈맹 마크 (반응 안 함)
name = args[0] if args else "mark"
ignore = "--ignore" in sys.argv
cfg = json.load(open("escape_config.json", encoding="utf-8"))
hwnd = hwnd_arg or window.find_window(cfg["window_title_contains"])
if not hwnd:
    print("창을 못 찾았습니다.")
    sys.exit(1)
window.move_console_away(hwnd)
window.bring_to_front(hwnd)
import time
time.sleep(0.5)
img = window.capture(hwnd)
imgio.imwrite(f"screen_{name}.png", img)

Z = 2
big = cv2.resize(img, None, fx=Z, fy=Z, interpolation=cv2.INTER_NEAREST)
WIN = "Drag box, then Enter"
cv2.namedWindow(WIN, cv2.WINDOW_AUTOSIZE)
try:
    cv2.setWindowProperty(WIN, cv2.WND_PROP_TOPMOST, 1)  # 게임 창 뒤에 숨지 않게 맨 앞으로
except Exception:
    pass
x, y, w, h = cv2.selectROI(WIN, big, showCrosshair=False)
cv2.destroyAllWindows()
if w == 0 or h == 0:
    print("취소했습니다.")
    sys.exit(0)
crop = img[y // Z:(y + h) // Z, x // Z:(x + w) // Z]
folder = cfg["any_mark"]["ignore_folder"] if ignore else cfg["clan_mark"]["folder"]
if friend:
    folder = cfg["clan_mark"].get("friend_folder", "templates/friends")
os.makedirs(folder, exist_ok=True)
out = os.path.join(folder, f"{name}.png")
imgio.imwrite(out, crop)
print(f"저장: {out}  크기: {crop.shape[1]}x{crop.shape[0]}")

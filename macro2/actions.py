"""마우스 클릭과 키 입력. 게임에서도 먹히도록 pydirectinput(DirectInput 방식)을 쓴다."""
import time

import pydirectinput

from window import to_screen

pydirectinput.PAUSE = 0.01
pydirectinput.FAILSAFE = True  # 마우스를 화면 왼쪽 위 끝으로 옮기면 즉시 멈춤


def click(hwnd, x, y):
    sx, sy = to_screen(hwnd, x, y)
    pydirectinput.moveTo(sx, sy)
    time.sleep(0.1)
    pydirectinput.click()


def double_click(hwnd, x, y):
    sx, sy = to_screen(hwnd, x, y)
    pydirectinput.moveTo(sx, sy)
    time.sleep(0.1)
    pydirectinput.doubleClick()


def press(key):
    pydirectinput.keyDown(key)
    time.sleep(0.03)
    pydirectinput.keyUp(key)


def hotkey(keys):
    """예: ["alt", "g"] → Alt를 누른 채 G."""
    for k in keys:
        pydirectinput.keyDown(k)
        time.sleep(0.05)
    for k in reversed(keys):
        pydirectinput.keyUp(k)
        time.sleep(0.05)

"""게임 채팅창에 글자(명령어)를 넣고 Enter. 예: ".전체멘트 끔"

한글은 키보드로 한 글자씩 치기 어려워서 두 가지 방법 중 하나를 쓴다 (escape_config.json 의 chat_method):
  "paste"   : 클립보드에 글을 넣고 Ctrl+V 로 붙여넣기 (기본)
  "imechar" : 게임 창에 글자를 직접 보냄 (붙여넣기가 안 되는 게임용)
"""
import time

import win32api
import win32clipboard
import win32con
import win32gui

import actions
import window

WM_IME_CHAR = 0x0286


def _set_clipboard(text):
    for _ in range(5):
        try:
            win32clipboard.OpenClipboard()
            break
        except Exception:
            time.sleep(0.05)
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
    finally:
        win32clipboard.CloseClipboard()


def send_lines(hwnd, lines, method="paste", gap=0.4, log=print):
    def do(_k):
        for line in lines:
            if method == "imechar":
                for ch in line:
                    win32api.SendMessage(hwnd, WM_IME_CHAR if ord(ch) > 127 else win32con.WM_CHAR, ord(ch), 0)
                    time.sleep(0.02)
            else:
                _set_clipboard(line)
                time.sleep(0.05)
                actions.hotkey(["ctrl", "v"])
            time.sleep(0.15)
            actions.press("enter")
            log(f"입력: {line}")
            time.sleep(gap)
    window.press_in(hwnd, None, do)

"""게임 채팅창에 글자(명령어)를 넣고 Enter. 예: ".전체멘트 끔"

방법 (escape_config.json 의 chat_method):
  "keys"    : 한글 입력기를 한글 모드로 바꾸고, 사람이 치듯 두벌식 자판 키를 하나씩 누름 (기본)
              예: "전" = ㅈ ㅓ ㄴ = W J S 키
  "imechar" : 게임 창에 글자를 직접 보냄
  "paste"   : 클립보드 + Ctrl+V (리니지는 Ctrl+V 가 다른 창을 열어서 안 씀)
"""
import ctypes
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


# 두벌식 자판: 한글 자모 → 누를 키 (대문자는 Shift)
CHO = "r R s e E f a q Q t T d w W c z x v g".split()
JUNG = "k o i O j p u P h hk ho hl y n nj np nl b m ml l".split()
JONG = [""] + "r R rt s sw sg e f fr fa fq ft fx fv fg a q qt t T d w c z x v g".split()

WM_IME_CONTROL = 0x0283
IMC_GETCONVERSIONMODE, IMC_SETCONVERSIONMODE = 0x0001, 0x0002
IMC_GETOPENSTATUS, IMC_SETOPENSTATUS = 0x0005, 0x0006
IME_CMODE_HANGUL = 0x0001


def to_keys(text):
    """'.전체멘트 끔' → 누를 키 목록 ['.', 'w','j','s', ...]"""
    out = []
    for ch in text:
        c = ord(ch)
        if 0xAC00 <= c <= 0xD7A3:
            c -= 0xAC00
            out += list(CHO[c // 588] + JUNG[(c % 588) // 28] + JONG[c % 28])
        elif ch == " ":
            out.append("space")
        else:
            out.append(ch)
    return out


def _ime_wnd(hwnd):
    return ctypes.windll.imm32.ImmGetDefaultIMEWnd(hwnd)


def set_hangul(hwnd, on):
    """게임 창의 입력기를 한글(on=True) / 영문 모드로. 예전 상태를 돌려줌."""
    ime = _ime_wnd(hwnd)
    if not ime:
        return None
    old = win32api.SendMessage(ime, WM_IME_CONTROL, IMC_GETCONVERSIONMODE, 0)
    if on:
        win32api.SendMessage(ime, WM_IME_CONTROL, IMC_SETOPENSTATUS, 1)
        new = old | IME_CMODE_HANGUL
    else:
        new = old & ~IME_CMODE_HANGUL
    win32api.SendMessage(ime, WM_IME_CONTROL, IMC_SETCONVERSIONMODE, new)
    time.sleep(0.05)
    return old


def _type_keys(keys):
    for k in keys:
        if len(k) == 1 and k.isupper():
            actions.hotkey(["shift", k.lower()])
        else:
            actions.press(k)
        time.sleep(0.03)


def send_lines(hwnd, lines, method="keys", gap=0.4, log=print):
    def do(_k):
        old = set_hangul(hwnd, True) if method == "keys" else None
        for line in lines:
            if method == "keys":
                _type_keys(to_keys(line))
            elif method == "imechar":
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
        if old is not None:  # 입력기 모드를 원래대로
            win32api.SendMessage(_ime_wnd(hwnd), WM_IME_CONTROL, IMC_SETCONVERSIONMODE, old)
    window.press_in(hwnd, None, do)

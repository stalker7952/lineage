"""게임 창 찾기, 앞으로 가져오기, 창 안쪽 화면 캡처."""
import ctypes
import time

import mss
import numpy as np
import win32con
import win32gui

# 화면 배율(125% 등)이 있어도 좌표가 맞도록 설정
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    ctypes.windll.user32.SetProcessDPIAware()


def find_window(title_part):
    """창 제목에 title_part가 들어간 첫 번째 창의 핸들을 돌려준다."""
    found = []

    def cb(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and title_part.lower() in win32gui.GetWindowText(hwnd).lower():
            found.append(hwnd)

    win32gui.EnumWindows(cb, None)
    return found[0] if found else None


def find_windows(title_part):
    """제목에 title_part가 들어간 창 전부를 왼쪽에 있는 것부터 [(hwnd, 왼쪽 x, 위 y), ...]로."""
    found = []

    def cb(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and title_part.lower() in win32gui.GetWindowText(hwnd).lower():
            l, t, _r, _b = win32gui.GetWindowRect(hwnd)
            found.append((hwnd, l, t))

    win32gui.EnumWindows(cb, None)
    return sorted(found, key=lambda f: (f[1], f[2]))


_key_lock = None


def key_lock():
    """매크로 2개가 동시에 키를 누르면 엉뚱한 창에 들어갈 수 있어서, 한 번에 하나만 누르게 하는 자물쇠."""
    global _key_lock
    if _key_lock is None:
        import win32event
        _key_lock = win32event.CreateMutex(None, False, "LineageMacroKeyLock")
    return _key_lock


def press_in(hwnd, key, press_fn):
    """hwnd 창을 맨 앞으로 가져온 뒤 key를 누른다. 다른 매크로와 겹치지 않게 자물쇠를 잡고 한다."""
    import win32event
    lock = key_lock()
    win32event.WaitForSingleObject(lock, 3000)
    try:
        for _ in range(3):
            if win32gui.GetForegroundWindow() == hwnd:
                break
            bring_to_front(hwnd)
        press_fn(key)
        time.sleep(0.05)
    finally:
        win32event.ReleaseMutex(lock)


def list_windows():
    titles = []

    def cb(hwnd, _):
        t = win32gui.GetWindowText(hwnd)
        if win32gui.IsWindowVisible(hwnd) and t.strip():
            titles.append(t)

    win32gui.EnumWindows(cb, None)
    return titles


def client_rect(hwnd):
    """창 안쪽(테두리·제목줄 제외) 영역의 화면 좌표 (left, top, width, height)."""
    _, _, w, h = win32gui.GetClientRect(hwnd)
    left, top = win32gui.ClientToScreen(hwnd, (0, 0))
    return left, top, w, h


def bring_to_front(hwnd):
    """게임 창을 맨 앞으로. Windows가 막아도 프로그램이 멈추지 않게 여러 방법을 차례로 시도한다."""
    u32 = ctypes.windll.user32
    try:
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    except Exception:
        pass
    for _ in range(3):
        if u32.GetForegroundWindow() == hwnd:
            break
        if u32.SetForegroundWindow(hwnd):  # ctypes 로 부르면 실패해도 오류를 내지 않고 0만 돌려줌
            break
        # Windows가 막을 때: Alt 키를 한 번 눌렀다 떼고, 지금 앞에 있는 창의 입력에 잠깐 붙어서 다시 시도
        u32.keybd_event(0x12, 0, 0, 0)
        u32.keybd_event(0x12, 0, 2, 0)
        try:
            fg = u32.GetForegroundWindow()
            me = ctypes.windll.kernel32.GetCurrentThreadId()
            other = u32.GetWindowThreadProcessId(fg, None)
            u32.AttachThreadInput(me, other, True)
            u32.BringWindowToTop(hwnd)
            u32.SetForegroundWindow(hwnd)
            u32.AttachThreadInput(me, other, False)
        except Exception:
            pass
        time.sleep(0.05)
    time.sleep(0.05)


_sct = None


def capture(hwnd):
    """창 안쪽 화면을 BGR 이미지(numpy 배열)로 돌려준다.
    화면 찍는 도구(mss)를 매번 새로 만들면 느려서 한 번 만든 것을 계속 쓴다."""
    global _sct
    if _sct is None:
        _sct = mss.mss()
    left, top, w, h = client_rect(hwnd)
    img = np.array(_sct.grab({"left": left, "top": top, "width": w, "height": h}))
    return np.ascontiguousarray(img[:, :, :3])  # OpenCV 그리기 함수가 쓸 수 있게 연속 배열로


def to_screen(hwnd, x, y):
    """창 안쪽 좌표 (x, y)를 모니터 전체 좌표로 바꾼다."""
    left, top, _, _ = client_rect(hwnd)
    return left + x, top + y


def move_console_away(game_hwnd):
    """이 프로그램의 검은 창을 게임 창과 겹치지 않는 곳(게임 창 오른쪽, 자리가 없으면 아래)으로 옮긴다."""
    con = ctypes.windll.kernel32.GetConsoleWindow()
    if not con or not game_hwnd:
        return
    gl, gt, gr, gb = win32gui.GetWindowRect(game_hwnd)
    cl, ct, cr, cb = win32gui.GetWindowRect(con)
    cw, ch = min(cr - cl, 700), min(cb - ct, 400)
    sw = ctypes.windll.user32.GetSystemMetrics(0)
    sh = ctypes.windll.user32.GetSystemMetrics(1)
    if gr + cw <= sw:
        x, y = gr + 10, gt
    elif gl - cw >= 0:
        x, y = gl - cw - 10, gt
    else:
        x, y = gl, min(gb + 10, sh - ch)
    win32gui.MoveWindow(con, x, y, cw, ch, True)

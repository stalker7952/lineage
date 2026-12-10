"""강남 서버 자동 복귀 매크로 창 (게임 창마다 하나씩 띄워서 씀).

게임 창이 2개면 exe 를 두 번 실행 → 각각 1번 창, 2번 창을 맡고 그 창 바로 아래에 붙는다.
"""
import ctypes
import json
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk

FROZEN = getattr(sys, "frozen", False)  # exe로 만들어 실행 중인지
# exe여도 설정·마크 사진은 exe 옆(macro 폴더)에 있는 것을 쓴다 → 마크 추가·설정 변경이 그대로 됨
HERE = os.path.dirname(sys.executable if FROZEN else os.path.abspath(__file__))
if FROZEN and not os.path.exists(os.path.join(HERE, "config.json")):
    HERE = os.path.dirname(HERE)  # exe가 macro\LineageTeleport\ 안에 있으면 한 칸 위가 macro 폴더
os.chdir(HERE)
sys.path.insert(0, HERE)

try:  # 게임 창 위치와 이 창 위치를 같은 기준(실제 화면 점)으로 맞춤
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

NO_WINDOW = 0x08000000  # 검은 창 없이 실행 (CREATE_NO_WINDOW)
W, H = 800, 220  # 이 창 크기 (게임 창 아래에 들어가게 작게)


def python_exe():
    """pythonw.exe로 이 창을 띄웠어도 매크로는 python.exe로 돌린다 (글자 출력을 받아야 해서)."""
    exe = sys.executable
    if exe.lower().endswith("pythonw.exe"):
        cand = exe[:-len("pythonw.exe")] + "python.exe"
        if os.path.exists(cand):
            return cand
    return exe


def claim(hwnd):
    """이 리니지 창을 내가 맡았다고 표시 (다른 매크로 창이 같은 창을 고르지 않게). 이미 누가 맡았으면 None."""
    import win32api
    import win32event
    import winerror
    h = win32event.CreateMutex(None, True, f"GangnamMacroWin_{hwnd}")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        win32api.CloseHandle(h)
        return None
    return h


def taken(hwnd):
    import win32api
    import win32event
    try:
        h = win32event.OpenMutex(0x00100000, False, f"GangnamMacroWin_{hwnd}")  # SYNCHRONIZE
        win32api.CloseHandle(h)
        return True
    except Exception:
        return False


class App:
    def __init__(self, root):
        self.root = root
        self.proc = None
        self.q = queue.Queue()
        self.cfg = json.load(open("config.json", encoding="utf-8"))
        self.wins = []
        self.hwnd, self.num, self.claim_h = None, 0, None

        root.title("강남 자동 복귀")
        root.geometry(f"{W}x{H}")
        root.minsize(500, 150)
        font = ("맑은 고딕", 9)
        bfont = ("맑은 고딕", 10, "bold")

        bar = tk.Frame(root)
        bar.pack(side="bottom", fill="x", padx=4, pady=(2, 4))
        opt = tk.Frame(root)
        opt.pack(side="bottom", fill="x", padx=4)
        self.btn_start = tk.Button(bar, text="▶ 시작", font=bfont, bg="#2e7d32", fg="white",
                                   activebackground="#388e3c", command=self.start)
        self.btn_stop = tk.Button(bar, text="■ 정지", font=bfont, bg="#c62828", fg="white",
                                  activebackground="#d32f2f", command=self.stop, state="disabled")
        for b in (self.btn_start, self.btn_stop):
            b.pack(side="left", expand=True, fill="x", padx=2)

        tk.Label(opt, text="맡을 창:", font=font).pack(side="left")
        self.combo = ttk.Combobox(opt, state="readonly", width=12, font=font)
        self.combo.bind("<<ComboboxSelected>>", self.on_pick)
        self.combo.pack(side="left", padx=2)
        self.btn_find = tk.Button(opt, text="창 찾기", font=font, command=self.refresh)
        self.btn_find.pack(side="left", padx=2)
        tk.Label(opt, text="마을 대기:", font=font).pack(side="left", padx=(10, 0))
        self.wait_n = tk.Spinbox(opt, from_=0, to=3600, increment=30, width=5, font=font)
        self.wait_n.delete(0, "end")
        self.wait_n.insert(0, str(self.cfg.get("wait_in_town_sec", 300)))
        self.wait_n.pack(side="left")
        tk.Label(opt, text="초", font=font).pack(side="left")
        tk.Button(opt, text="설명서", font=font, command=self.open_manual).pack(side="left", padx=6)
        self.status = tk.Label(opt, text="● 정지됨", font=("맑은 고딕", 9, "bold"), fg="#888")
        self.status.pack(side="right", padx=4)

        self.text = scrolledtext.ScrolledText(root, font=font, state="disabled", wrap="word", height=5,
                                              bg="#111", fg="#ddd", insertbackground="#ddd")
        self.text.pack(fill="both", expand=True, padx=4, pady=(4, 2))
        self.text.tag_config("info", foreground="#7fd1ff")
        self.text.tag_config("warn", foreground="#ff6b6b")

        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.refresh(first=True)
        self.root.after(100, self.poll)

    # ---------- 게임 창 고르기 ----------
    def refresh(self, first=False):
        import window
        if self.proc and self.proc.poll() is None:
            self.write("실행 중에는 창을 바꿀 수 없습니다. 정지 후 바꾸세요.", "info")
            return
        self.wins = window.find_windows(self.cfg["window_title_contains"])
        if not self.wins:
            self.combo["values"] = ["게임 창 없음 - 게임을 켜고 [창 찾기]"]
            self.combo.current(0)
            self.write("게임 창을 못 찾았습니다. 게임을 켠 뒤 [창 찾기]를 누르세요.", "info")
            return
        names = []
        for i, (h, x, y) in enumerate(self.wins):
            side = "왼쪽" if i == 0 else ("오른쪽" if i == len(self.wins) - 1 else "가운데")
            mark = " (사용 중)" if (taken(h) and h != self.hwnd) else ""
            names.append(f"{i + 1}번 ({side}){mark}" if len(self.wins) > 1 else "게임 창")
        self.combo["values"] = names
        pick = next((i for i, w in enumerate(self.wins) if w[0] == self.hwnd), None)
        if pick is None:
            pick = next((i for i, w in enumerate(self.wins) if not taken(w[0])), 0)
        self.combo.current(pick)
        self.select(pick)
        if first:
            self.write("[▶ 시작]을 누르면 켜집니다. 마을에서 시작하면 바로 .자 설정부터 합니다.", "info")

    def on_pick(self, _e=None):
        if self.proc and self.proc.poll() is None:
            self.write("실행 중에는 창을 바꿀 수 없습니다. 정지 후 바꾸세요.", "info")
            self.combo.current(self.num - 1)
            return
        self.select(self.combo.current())

    def select(self, i):
        import win32api
        if i < 0 or i >= len(self.wins):
            return
        h = self.wins[i][0]
        if h == self.hwnd:
            self.place_under_game()
            return
        if taken(h):
            self.write(f"{i + 1}번 창은 다른 매크로 창이 맡고 있습니다. 다른 창을 고르세요.", "info")
            return
        if self.claim_h:
            win32api.CloseHandle(self.claim_h)
        self.claim_h = claim(h)
        self.hwnd, self.num = h, i + 1
        self.root.title(f"강남 자동 복귀 - {self.num}번 창" if len(self.wins) > 1 else "강남 자동 복귀")
        self.write(f"{self.combo.get()}을(를) 맡습니다.", "info")
        self.place_under_game()

    def place_under_game(self):
        try:
            import win32gui
            gl, gt, gr, gb = win32gui.GetWindowRect(self.hwnd)
            sh = self.root.winfo_screenheight()
            h = max(150, min(H, sh - gb - 90))
            w = int((gr - gl) * 0.85)
            self.root.geometry(f"{w}x{h}+{gl}+{gb}")
        except Exception:
            pass

    # ---------- 메시지 ----------
    def write(self, msg, tag=None):
        self.text.configure(state="normal")
        if tag is None and ("[주의]" in msg or "사망" in msg):
            tag = "warn"
        self.text.insert("end", msg.rstrip() + "\n", tag)
        lines = int(self.text.index("end-1c").split(".")[0])
        if lines > 2000:
            self.text.delete("1.0", f"{lines - 1500}.0")
        self.text.see("end")
        self.text.configure(state="disabled")

    def poll(self):
        try:
            while True:
                kind, data = self.q.get_nowait()
                if kind == "line":
                    self.write(data)
                elif kind == "end":
                    self.on_end()
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def run(self, args):
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        cmd = [sys.executable, "--run"] + args if FROZEN else [python_exe(), "-u"] + args
        p = subprocess.Popen(cmd, cwd=HERE, env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             creationflags=NO_WINDOW if os.name == "nt" else 0)

        def reader():
            for raw in p.stdout:
                try:
                    line = raw.decode("utf-8")
                except UnicodeDecodeError:
                    line = raw.decode("cp949", "replace")
                self.q.put(("line", line))
            p.wait()
            self.q.put(("end", p.returncode))

        threading.Thread(target=reader, daemon=True).start()
        return p

    # ---------- 시작 / 정지 ----------
    def start(self):
        if self.proc and self.proc.poll() is None:
            return
        if not self.hwnd:
            self.write("게임 창이 없습니다. 게임을 켠 뒤 [창 찾기]를 누르세요.", "info")
            return
        try:
            wait = max(0, int(self.wait_n.get()))
        except ValueError:
            wait = 300
        self.save_wait(wait)
        self.write("─" * 30, "info")
        self.proc = self.run(["auto.py", "--hwnd", str(self.hwnd), "--tag", f"win{self.num}", "--wait", str(wait)])
        for w in (self.btn_start, self.combo, self.btn_find, self.wait_n):
            w.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.status.configure(text="● 실행 중", fg="#2e7d32")

    def stop(self, quiet=False):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            if not quiet:
                self.write("정지했습니다.", "info")

    def on_end(self):
        self.btn_start.configure(state="normal")
        self.combo.configure(state="readonly")
        self.btn_find.configure(state="normal")
        self.wait_n.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        self.status.configure(text="● 정지됨", fg="#888")

    def save_wait(self, n):
        """대기 시간을 기억 → 다음에 켤 때 그 숫자로 시작."""
        try:
            path = os.path.join(HERE, "config.json")
            cfg = json.load(open(path, encoding="utf-8"))
            if cfg.get("wait_in_town_sec") != n:
                cfg["wait_in_town_sec"] = n
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(cfg, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def open_manual(self):
        try:
            os.startfile(os.path.join(HERE, "0_START_HERE.txt"))
        except Exception as ex:
            self.write(f"설명서를 못 열었습니다: {ex}", "info")

    def on_close(self):
        if self.proc and self.proc.poll() is None:
            if not messagebox.askyesno("닫기", "매크로가 켜져 있습니다. 끄고 닫을까요?"):
                return
            self.stop(quiet=True)
        self.root.destroy()


def run_script():
    """exe 안에서 매크로(auto.py)를 돌린다: 실행파일 --run 파일 [옵션...]"""
    import runpy
    k = sys.argv.index("--run")
    path = os.path.join(HERE, sys.argv[k + 1])
    sys.argv = [path] + sys.argv[k + 2:]
    for s in (sys.stdout, sys.stderr):  # exe에서도 한글이 안 깨지게 utf-8로 내보냄
        try:
            s.reconfigure(encoding="utf-8", line_buffering=True)
        except Exception:
            pass
    if sys.stdout is None:  # 창 모드 exe는 출력이 없을 수 있어서 버튼 창으로 가는 통로에 직접 연결
        try:
            import msvcrt

            import win32api
            fd = msvcrt.open_osfhandle(win32api.GetStdHandle(-11), os.O_WRONLY)
            sys.stdout = sys.stderr = os.fdopen(fd, "w", encoding="utf-8", buffering=1)
        except Exception:
            pass
    runpy.run_path(path, run_name="__main__")


if os.environ.get("LINEAGE_MACRO_NEVER_SET"):  # exe 만들 때 필요한 부품을 같이 넣으라는 표시 (실행은 안 됨)
    import actions, auto, imgio, window  # noqa
    import cv2, mss, numpy, pydirectinput, win32api, win32clipboard, win32con, win32event, win32gui, winerror  # noqa
    import chat  # noqa


if __name__ == "__main__":
    if "--run" in sys.argv:
        run_script()
        sys.exit(0)
    root = tk.Tk()
    try:
        root.iconbitmap(default=os.path.join(HERE, "icon.ico"))
    except Exception:
        pass
    App(root)
    root.mainloop()

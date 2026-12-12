"""자동 텔레포트 매크로 창 (리니지 창마다 하나씩 띄워서 씀).

위: 메시지 창
아래: 감시할 창 고르기, [시작] [정지] [혈맹 마크 추가]

실행은 6_GUI.bat (관리자 권한으로 자동 실행. F7이 게임에 들어가려면 관리자 권한 필요)
리니지 창이 2개면 6_GUI.bat 을 두 번 실행 → 각각 1번 창, 2번 창을 자동으로 맡고 그 창 바로 아래에 붙는다.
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
if FROZEN and not os.path.exists(os.path.join(HERE, "escape_config.json")):
    HERE = os.path.dirname(HERE)  # exe가 macro\LineageTeleport\ 안에 있으면 한 칸 위가 macro 폴더
os.chdir(HERE)
sys.path.insert(0, HERE)

try:  # 게임 창 위치와 이 창 위치를 같은 기준(실제 화면 점)으로 맞춤
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

NO_WINDOW = 0x08000000  # 검은 창 없이 실행 (CREATE_NO_WINDOW)
W, H = 800, 245  # 이 창 크기 (게임 창 아래에 들어가게 작게)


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
    h = win32event.CreateMutex(None, True, f"LineageMacroWin_{hwnd}")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        win32api.CloseHandle(h)
        return None
    return h


def taken(hwnd):
    import win32api
    import win32event
    try:
        h = win32event.OpenMutex(0x00100000, False, f"LineageMacroWin_{hwnd}")  # SYNCHRONIZE
        win32api.CloseHandle(h)
        return True
    except Exception:
        return False


class App:
    def __init__(self, root):
        self.root = root
        self.proc = None       # 자동 텔레포트(escape.py) 실행 중인 것
        self.mark_proc = None  # 마크 추가(save_mark.py) 실행 중인 것
        self.q = queue.Queue()
        self.cfg = json.load(open("escape_config.json", encoding="utf-8"))
        self.wins = []         # [(hwnd, x, y)] 왼쪽부터
        self.hwnd, self.num, self.claim_h = None, 0, None

        root.title("리니지 자동 텔레포트")
        root.geometry(f"{W}x{H}")
        root.minsize(500, 150)
        font = ("맑은 고딕", 9)
        bfont = ("맑은 고딕", 10, "bold")

        # 아래쪽을 먼저 놓아야 창이 작아도 버튼이 안 잘림
        bar = tk.Frame(root)    # 맨 아래 줄: 버튼
        bar.pack(side="bottom", fill="x", padx=4, pady=(2, 4))
        opt = tk.Frame(root)    # 그 위 줄: 창 고르기
        opt.pack(side="bottom", fill="x", padx=4)
        opt2 = tk.Frame(root)   # 그 위 줄: 죽으면 자동 복귀
        opt2.pack(side="bottom", fill="x", padx=4)
        self.btn_start = tk.Button(bar, text="▶ 자동 텔레포트 시작", font=bfont, bg="#2e7d32", fg="white",
                                   activebackground="#388e3c", command=self.start)
        self.btn_stop = tk.Button(bar, text="■ 정지", font=bfont, bg="#c62828", fg="white",
                                  activebackground="#d32f2f", command=self.stop, state="disabled")
        self.btn_mark = tk.Button(bar, text="+ 혈맹 마크 추가", font=bfont, bg="#1565c0", fg="white",
                                  activebackground="#1976d2", command=self.add_mark)
        self.btn_chat = tk.Button(bar, text="⌨ 멘트·이펙트 끔", font=bfont, bg="#6a1b9a", fg="white",
                                  activebackground="#7b1fa2", command=self.send_chat)
        for b in (self.btn_start, self.btn_stop, self.btn_mark, self.btn_chat):
            b.pack(side="left", expand=True, fill="x", padx=2)

        tk.Label(opt, text="감시할 창:", font=font).pack(side="left")
        self.combo = ttk.Combobox(opt, state="readonly", width=12, font=font)
        self.combo.bind("<<ComboboxSelected>>", self.on_pick)
        self.combo.pack(side="left", padx=2)
        self.btn_find = tk.Button(opt, text="창 찾기", font=font, command=self.refresh)
        self.btn_find.pack(side="left", padx=2)
        self.my_doll = tk.BooleanVar(value=False)
        self.chk = tk.Checkbutton(opt, text="내 인형 보라색", variable=self.my_doll, font=font)
        self.chk.pack(side="left", padx=4)
        self.btn_friend = tk.Button(opt, text="우리 혈맹 마크", font=font, command=lambda: self.add_mark(friend=True))
        self.btn_friend.pack(side="left", padx=2)
        tk.Button(opt, text="설명서", font=font, command=self.open_manual).pack(side="left", padx=2)
        tk.Label(opt2, text="자동 복귀(죽음):", font=font).pack(side="left")
        self.ret = ttk.Combobox(opt2, state="readonly", width=10, font=font,
                                values=["끔", "기감 1층", "기감 4층"])
        self.ret.current(0)
        self.ret.pack(side="left", padx=2)
        self.sell = tk.BooleanVar(value=False)
        self.chk_sell = tk.Checkbutton(opt2, text="할파스", variable=self.sell, font=font)
        self.chk_sell.pack(side="left", padx=(8, 0))
        self.sell_n = tk.Spinbox(opt2, from_=100, to=9999, increment=100, width=5, font=font)
        self.sell_n.delete(0, "end")
        self.sell_n.insert(0, str(self.cfg.get("auto_return", {}).get("sell_over_default", 600)))
        self.sell_n.pack(side="left")
        tk.Label(opt2, text="개 넘으면 팔기", font=font).pack(side="left")
        self.status = tk.Label(opt, text="● 정지됨", font=("맑은 고딕", 9, "bold"), fg="#888")
        self.status.pack(side="right", padx=4)

        self.text = scrolledtext.ScrolledText(root, font=font, state="disabled", wrap="word", height=5,
                                              bg="#111", fg="#ddd", insertbackground="#ddd")
        self.text.pack(fill="both", expand=True, padx=4, pady=(4, 2))
        self.text.tag_config("tp", foreground="#ff6b6b")
        self.text.tag_config("info", foreground="#7fd1ff")

        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.refresh(first=True)
        self.root.after(100, self.poll)

    # ---------- 리니지 창 고르기 ----------
    def refresh(self, first=False):
        import window
        if self.proc and self.proc.poll() is None:
            self.write("감시 중에는 창을 바꿀 수 없습니다. 정지 후 바꾸세요.", "info")
            return
        self.wins = window.find_windows(self.cfg["window_title_contains"])
        if not self.wins:
            self.combo["values"] = ["리니지 창 없음 - 게임을 켜고 [창 찾기]"]
            self.combo.current(0)
            self.write("리니지 창을 못 찾았습니다. 게임을 켠 뒤 [창 찾기]를 누르세요.", "info")
            return
        names = []
        for i, (h, x, y) in enumerate(self.wins):
            side = "왼쪽" if i == 0 else ("오른쪽" if i == len(self.wins) - 1 else "가운데")
            mark = " (사용 중)" if (taken(h) and h != self.hwnd) else ""
            names.append(f"{i + 1}번 ({side}){mark}" if len(self.wins) > 1 else "리니지 창")
        self.combo["values"] = names
        # 지금 맡은 창이 있으면 그대로, 없으면 아무도 안 맡은 첫 창
        pick = next((i for i, w in enumerate(self.wins) if w[0] == self.hwnd), None)
        if pick is None:
            pick = next((i for i, w in enumerate(self.wins) if not taken(w[0])), 0)
        self.combo.current(pick)
        self.select(pick)
        if first:
            self.write("[▶ 시작]을 누르면 자동 텔레포트가 켜집니다.", "info")
            self.write("마크 추가: 게임에 새 혈맹 마크가 보일 때 누르고, 뜬 창에서 마크를 드래그 → Enter", "info")

    def on_pick(self, _e=None):
        if self.proc and self.proc.poll() is None:
            self.write("감시 중에는 창을 바꿀 수 없습니다. 정지 후 바꾸세요.", "info")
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
        self.root.title(f"자동 텔레포트 - {self.num}번 창" if len(self.wins) > 1 else "리니지 자동 텔레포트")
        self.write(f"{self.combo.get()}을(를) 감시합니다.", "info")
        self.place_under_game()

    def place_under_game(self):
        """고른 게임 창 바로 아래에, 게임 창과 같은 너비로 붙인다."""
        try:
            import win32gui
            gl, gt, gr, gb = win32gui.GetWindowRect(self.hwnd)
            sh = self.root.winfo_screenheight()
            h = max(150, min(H, sh - gb - 90))  # 제목줄·작업 표시줄 자리는 남김
            w = int((gr - gl) * 0.85)
            self.root.geometry(f"{w}x{h}+{gl}+{gb}")
        except Exception:
            pass

    # ---------- 메시지 ----------
    def write(self, msg, tag=None):
        self.text.configure(state="normal")
        if tag is None and ("텔레포트" in msg and "→" in msg):
            tag = "tp"
        self.text.insert("end", msg.rstrip() + "\n", tag)
        lines = int(self.text.index("end-1c").split(".")[0])
        if lines > 2000:  # 너무 길어지면 오래된 줄 지움
            self.text.delete("1.0", f"{lines - 1500}.0")
        self.text.see("end")
        self.text.configure(state="disabled")

    def poll(self):
        try:
            while True:
                kind, data = self.q.get_nowait()
                if kind == "line":
                    self.write(data)
                elif kind == "escape_end":
                    self.on_escape_end()
                elif kind == "mark_end":
                    self.on_mark_end(data)
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def run(self, args, end_kind):
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        # exe면 자기 자신을 "--run 파일" 로 한 번 더 실행 (파이썬이 따로 없어도 됨)
        cmd = [sys.executable, "--run"] + args if FROZEN else [python_exe(), "-u"] + args
        p = subprocess.Popen(cmd, cwd=HERE, env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             creationflags=NO_WINDOW if os.name == "nt" else 0)

        def reader():
            for raw in p.stdout:
                try:
                    line = raw.decode("utf-8")
                except UnicodeDecodeError:
                    line = raw.decode("cp949", "replace")  # 혹시 윈도우 기본 한글 형식으로 오면
                self.q.put(("line", line))
            p.wait()
            self.q.put((end_kind, p.returncode))

        threading.Thread(target=reader, daemon=True).start()
        return p

    # ---------- 자동 텔레포트 ----------
    def start(self):
        if self.proc and self.proc.poll() is None:
            return
        if not self.hwnd:
            self.write("감시할 리니지 창이 없습니다. 게임을 켠 뒤 [창 찾기]를 누르세요.", "info")
            return
        self.write("─" * 30, "info")
        args = ["escape.py", "--hwnd", str(self.hwnd), "--tag", f"win{self.num}"]
        if self.my_doll.get():
            args.append("--my-purple-doll")
            self.write("내 인형이 보라색: 내 캐릭터 가까이 있는 보라색 인형 1마리는 무시합니다.", "info")
        r = self.ret.current()
        if r > 0:
            args += ["--auto-return", ["", "1f", "4f"][r]]
            if self.sell.get():
                try:
                    n = max(1, int(self.sell_n.get()))
                    self.save_sell_default(n)
                except ValueError:
                    n = 600
                args += ["--sell-over", str(n)]
        elif self.sell.get():
            self.write("할파스 팔기는 '죽으면 자동 복귀'에서 사냥터를 골라야 켜집니다.", "info")
        self.proc = self.run(args, "escape_end")
        for w in (self.btn_start, self.combo, self.btn_find, self.chk, self.ret, self.chk_sell, self.sell_n):
            w.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.status.configure(text="● 감시 중", fg="#2e7d32")

    def stop(self, quiet=False):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            if not quiet:
                self.write("정지했습니다.", "info")

    def on_escape_end(self):
        self.btn_start.configure(state="normal")
        self.combo.configure(state="readonly")
        self.btn_find.configure(state="normal")
        self.chk.configure(state="normal")
        self.ret.configure(state="readonly")
        self.chk_sell.configure(state="normal")
        self.sell_n.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        self.status.configure(text="● 정지됨", fg="#888")

    # ---------- 마크 추가 ----------
    def add_mark(self, friend=False):
        if self.mark_proc and self.mark_proc.poll() is None:
            return
        if not self.hwnd:
            return
        name = time.strftime(("friend_" if friend else "mark_") + "%m%d_%H%M%S")
        if friend:
            self.write("우리 혈맹 마크 등록: 내 캐릭터 머리 위 마크를 드래그 → Enter. 이 마크에는 반응하지 않게 됩니다.", "info")
        self.was_running = bool(self.proc and self.proc.poll() is None)
        self.write("마크 추가: 게임 화면을 찍습니다. 뜬 창에서 마크를 딱 맞게 드래그 → Enter (취소: c)", "info")
        self.btn_mark.configure(state="disabled")
        self.mark_proc = self.run(["tools/save_mark.py", name, "--hwnd", str(self.hwnd)] + (["--friend"] if friend else []),
                                  "mark_end")

    def on_mark_end(self, code):
        self.btn_mark.configure(state="normal")
        self.root.lift()
        if code == 0 and self.was_running:
            # 새 마크를 읽도록 매크로를 다시 시작
            self.write("새 마크를 적용하려고 다시 시작합니다.", "info")
            self.stop(quiet=True)
            self.root.after(500, self.start)

    def save_sell_default(self, n):
        """할파스 기준 숫자를 기억 → 다음에 켤 때 그 숫자로 시작."""
        try:
            path = os.path.join(HERE, "escape_config.json")
            cfg = json.load(open(path, encoding="utf-8"))
            if cfg.setdefault("auto_return", {}).get("sell_over_default") != n:
                cfg["auto_return"]["sell_over_default"] = n
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(cfg, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def send_chat(self):
        """게임 채팅창에 명령어들을 차례로 입력 (escape_config.json 의 chat_commands)."""
        if not self.hwnd:
            self.write("리니지 창이 없습니다. [창 찾기]를 누르세요.", "info")
            return
        cfg = json.load(open(os.path.join(HERE, "escape_config.json"), encoding="utf-8"))
        lines = cfg.get("chat_commands", [".중앙멘트 끔", ".루팅멘트 끔", ".이펙트 끔", ".혈마크 켬"])
        method = cfg.get("chat_method", "keys")
        self.btn_chat.configure(state="disabled")

        def work():
            try:
                import chat
                chat.send_lines(self.hwnd, lines, method, log=lambda m: self.q.put(("line", m)))
                self.q.put(("line", "명령어 입력 끝"))
            except Exception as ex:
                self.q.put(("line", f"명령어 입력 실패: {ex}"))
            self.root.after(0, lambda: self.btn_chat.configure(state="normal"))

        threading.Thread(target=work, daemon=True).start()

    def open_manual(self):
        path = os.path.join(HERE, "0_START_HERE.txt")
        try:
            os.startfile(path)  # 메모장으로 열림
        except Exception as ex:
            self.write(f"설명서를 못 열었습니다: {ex}", "info")

    def on_close(self):
        if self.proc and self.proc.poll() is None:
            if not messagebox.askyesno("닫기", "자동 텔레포트가 켜져 있습니다. 끄고 닫을까요?"):
                return
            self.stop(quiet=True)
        if self.mark_proc and self.mark_proc.poll() is None:
            self.mark_proc.terminate()
        self.root.destroy()


def run_script():
    """exe 안에서 매크로(escape.py)나 마크 추가(tools/save_mark.py)를 돌린다: 실행파일 --run 파일 [옵션...]"""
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
    import actions, detect, imgio, window  # noqa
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

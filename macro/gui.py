"""자동 텔레포트 매크로 창.

위: 메시지 창 (매크로가 하는 일이 계속 표시됨)
아래: [자동 텔레포트 시작] [정지] [혈맹 마크 추가] 버튼

실행은 6_GUI.bat (관리자 권한으로 자동 실행됨. F7이 게임에 들어가려면 관리자 권한 필요)
"""
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, scrolledtext

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)

NO_WINDOW = 0x08000000  # 검은 창 없이 실행 (CREATE_NO_WINDOW)


def python_exe():
    """pythonw.exe로 이 창을 띄웠어도 매크로는 python.exe로 돌린다 (글자 출력을 받아야 해서)."""
    exe = sys.executable
    if exe.lower().endswith("pythonw.exe"):
        cand = exe[:-len("pythonw.exe")] + "python.exe"
        if os.path.exists(cand):
            return cand
    return exe


class App:
    def __init__(self, root):
        self.root = root
        self.proc = None       # 자동 텔레포트(escape.py) 실행 중인 것
        self.mark_proc = None  # 마크 추가(save_mark.py) 실행 중인 것
        self.q = queue.Queue()

        root.title("리니지 자동 텔레포트")
        root.geometry("560x430")
        root.minsize(420, 300)
        font = ("맑은 고딕", 10)

        # 아래쪽(버튼, 상태 줄)을 먼저 놓아야 창이 작아도 버튼이 안 잘림
        # 아래: 버튼
        bar = tk.Frame(root)
        bar.pack(side="bottom", fill="x", padx=6, pady=(3, 8))
        bfont = ("맑은 고딕", 11, "bold")
        self.btn_start = tk.Button(bar, text="▶ 자동 텔레포트 시작", font=bfont, bg="#2e7d32", fg="white",
                                   activebackground="#388e3c", command=self.start)
        self.btn_stop = tk.Button(bar, text="■ 정지", font=bfont, bg="#c62828", fg="white",
                                  activebackground="#d32f2f", command=self.stop, state="disabled")
        self.btn_mark = tk.Button(bar, text="＋ 혈맹 마크 추가", font=bfont, bg="#1565c0", fg="white",
                                  activebackground="#1976d2", command=self.add_mark)
        for b in (self.btn_start, self.btn_stop, self.btn_mark):
            b.pack(side="left", expand=True, fill="x", padx=3, ipady=6)

        # 상태 줄
        self.status = tk.Label(root, text="● 정지됨", font=("맑은 고딕", 10, "bold"), fg="#888", anchor="w")
        self.status.pack(side="bottom", fill="x", padx=8)

        # 위: 메시지 창
        self.text = scrolledtext.ScrolledText(root, font=font, state="disabled", wrap="word", height=8,
                                              bg="#111", fg="#ddd", insertbackground="#ddd")
        self.text.pack(fill="both", expand=True, padx=6, pady=(6, 3))
        self.text.tag_config("tp", foreground="#ff6b6b")
        self.text.tag_config("info", foreground="#7fd1ff")

        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.place_next_to_game()
        self.write("시작 버튼을 누르면 자동 텔레포트가 켜집니다.", "info")
        self.write("마크 추가: 게임 화면에 새 혈맹 마크가 보일 때 누르고, 뜬 창에서 마크를 드래그 → Enter", "info")
        self.root.after(100, self.poll)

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
        p = subprocess.Popen([python_exe(), "-u"] + args, cwd=HERE, env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             creationflags=NO_WINDOW if os.name == "nt" else 0)

        def reader():
            for raw in p.stdout:
                self.q.put(("line", raw.decode("utf-8", "replace")))
            p.wait()
            self.q.put((end_kind, p.returncode))

        threading.Thread(target=reader, daemon=True).start()
        return p

    # ---------- 자동 텔레포트 ----------
    def start(self):
        if self.proc and self.proc.poll() is None:
            return
        self.write("─" * 30, "info")
        self.proc = self.run(["escape.py"], "escape_end")
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.status.configure(text="● 감시 중 (자동 텔레포트 켜짐)", fg="#2e7d32")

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
        self.btn_stop.configure(state="disabled")
        self.status.configure(text="● 정지됨", fg="#888")

    # ---------- 마크 추가 ----------
    def add_mark(self):
        if self.mark_proc and self.mark_proc.poll() is None:
            return
        name = time.strftime("mark_%m%d_%H%M%S")
        self.was_running = bool(self.proc and self.proc.poll() is None)
        self.write(f"마크 추가: 게임 화면을 찍습니다. 뜬 창에서 마크를 딱 맞게 드래그 → Enter (취소: c)", "info")
        self.btn_mark.configure(state="disabled")
        self.mark_proc = self.run(["tools/save_mark.py", name], "mark_end")

    def on_mark_end(self, code):
        self.btn_mark.configure(state="normal")
        self.root.lift()
        if code == 0 and self.was_running:
            # 새 마크를 읽도록 매크로를 다시 시작
            self.write("새 마크를 적용하려고 자동 텔레포트를 다시 시작합니다.", "info")
            self.stop(quiet=True)
            self.root.after(500, self.start)

    # ---------- 창 위치·닫기 ----------
    def place_next_to_game(self):
        """게임 창 오른쪽(자리가 없으면 왼쪽, 아래)에 이 창을 둔다. 게임 화면을 가리지 않게."""
        try:
            import json

            import win32gui

            import window
            cfg = json.load(open("escape_config.json", encoding="utf-8"))
            hwnd = window.find_window(cfg["window_title_contains"])
            if not hwnd:
                return
            gl, gt, gr, gb = win32gui.GetWindowRect(hwnd)
            sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            w, h = 560, 430
            if gr + w + 10 <= sw:
                x, y = gr + 10, gt
            elif gl - w - 10 >= 0:
                x, y = gl - w - 10, gt
            else:
                x, y = gl, min(gb + 10, sh - h - 40)
            self.root.geometry(f"{w}x{h}+{x}+{y}")
        except Exception:
            pass

    def on_close(self):
        if self.proc and self.proc.poll() is None:
            if not messagebox.askyesno("닫기", "자동 텔레포트가 켜져 있습니다. 끄고 닫을까요?"):
                return
            self.stop(quiet=True)
        if self.mark_proc and self.mark_proc.poll() is None:
            self.mark_proc.terminate()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()

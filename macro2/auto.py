"""강남 서버 자동 사냥 복귀 매크로.

죽으면:  Restart 클릭
마을에서: .자 설정(버프 ON, 물약 ON, 90%, 신속 강력 체력 회복제) → 대기 → F9 F10 F11 → F12(사냥터) → Alt+G
사냥터에서: 아무것도 안 하고 죽는지만 본다.

실행: python auto.py --hwnd 창번호 [--wait 초] [--tag win1]
"""
import argparse
import json
import os
import sys
import time

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

import actions  # noqa: E402
import chat  # noqa: E402
import imgio  # noqa: E402
import window  # noqa: E402


def log(msg):
    print(time.strftime("[%H:%M:%S] ") + msg, flush=True)


def tpl(name):
    img = imgio.imread(os.path.join(HERE, "templates", name))
    if img is None:
        log(f"[주의] 그림 파일이 없습니다: templates\\{name}")
    return img


class Bot:
    def __init__(self, cfg, hwnd, wait_sec, tag):
        self.cfg, self.hwnd, self.wait_sec = cfg, hwnd, wait_sec
        self.restart = tpl("restart.png")
        self.town = tpl("town.png")
        m = imgio.imread(os.path.join(HERE, "templates", "town_mask.png"))
        self.town_mask = cv2.cvtColor(m, cv2.COLOR_BGR2GRAY) if m is not None else None
        self.on, self.off = tpl("on.png"), tpl("off.png")
        self.shot_dir = os.path.join(HERE, "logs", tag)
        os.makedirs(self.shot_dir, exist_ok=True)

    # ---------- 화면 보기 ----------
    def grab(self):
        return window.capture(self.hwnd)

    def save(self, img, name):
        try:
            imgio.imwrite(os.path.join(self.shot_dir, time.strftime("%m%d_%H%M%S_") + name + ".jpg"), img)
        except Exception:
            pass

    def dead(self, img):
        """Restart 버튼이 보이면 그 가운데 좌표, 아니면 None."""
        r = cv2.matchTemplate(img, self.restart, cv2.TM_CCOEFF_NORMED)
        _, v, _, p = cv2.minMaxLoc(r)
        if v >= self.cfg["restart_threshold"]:
            h, w = self.restart.shape[:2]
            return p[0] + w // 2, p[1] + h // 2
        return None

    def in_town(self, img):
        """왼쪽 아래 지역 이름이 '기란 마을'이면 True."""
        s = img[440:485, 0:180]
        r = cv2.matchTemplate(s, self.town, cv2.TM_CCOEFF_NORMED, mask=self.town_mask)
        r[~np.isfinite(r)] = 0
        return float(r.max()) >= self.cfg["town_threshold"]

    def onoff(self, img, row_y):
        """.자 창의 한 줄이 ON/OFF 중 무엇인지. 창이 없으면 None. ('on'|'off', 글자 가운데 x, y)"""
        x0 = self.cfg["settings_pos"]["row_x"]
        s = img[row_y:row_y + 30, x0:x0 + 80]
        best = None
        for name, t in (("on", self.on), ("off", self.off)):
            r = cv2.matchTemplate(s, t, cv2.TM_CCOEFF_NORMED)
            _, v, _, p = cv2.minMaxLoc(r)
            if best is None or v > best[0]:
                h, w = t.shape[:2]
                best = (v, name, x0 + p[0] + w // 2, row_y + p[1] + h // 2)
        if best[0] < self.cfg["onoff_threshold"]:
            return None
        return best[1:]

    # ---------- 누르기 ----------
    def click(self, x, y):
        def do(_k):
            actions.click(self.hwnd, x, y)
        window.press_in(self.hwnd, None, do)

    def key(self, k):
        window.press_in(self.hwnd, k, actions.press)

    def hotkey(self, keys):
        window.press_in(self.hwnd, keys, actions.hotkey)

    # ---------- 단계 ----------
    def do_restart(self, pos):
        log("사망 감지 → Restart 클릭")
        self.save(self.grab(), "dead")
        for _ in range(20):
            self.click(*pos)
            time.sleep(3)
            img = self.grab()
            p = self.dead(img)
            if not p:
                break
            pos = p
        # 마을 화면이 뜰 때까지 기다림 (화면 밖으로 나갔다 들어옴)
        for _ in range(60):
            img = self.grab()
            if self.in_town(img):
                log("마을 도착")
                return True
            time.sleep(1)
        log("리스타트 후 마을을 못 알아봤습니다. 계속 살펴봅니다.")
        return False

    def settings(self):
        """.자 창을 열고 버프 ON, 물약 ON, 90%, 물약 선택 후 닫기."""
        sp = self.cfg["settings_pos"]
        for attempt in range(1, 4):
            chat.send_lines(self.hwnd, [self.cfg["settings_command"]], self.cfg.get("chat_method", "keys"), log=lambda m: None)
            time.sleep(1.5)
            img = self.grab()
            b, p = self.onoff(img, sp["buff_row_y"]), self.onoff(img, sp["potion_row_y"])
            if not b or not p:
                log(f".자 창이 안 보입니다 ({attempt}/3) → 다시 입력")
                self.save(img, "no_settings")
                self.key("esc")
                time.sleep(1)
                continue
            log(f".자 창: 버프 {b[0].upper()}, 물약 {p[0].upper()}")
            if b[0] == "off":
                log("자동 버프 OFF → ON 클릭")
                self.click(b[1], b[2])
                time.sleep(1)
            if p[0] == "off":
                log("자동 물약 OFF → ON 클릭")
                self.click(p[1], p[2])
                time.sleep(1)
            log("물약 회복 구간 90% 클릭")
            self.click(*sp["pct90"])
            time.sleep(1)
            log("물약 선택: 신속 강력 체력 회복제 클릭")
            self.click(*sp["potion"])
            time.sleep(1)
            img = self.grab()
            b, p = self.onoff(img, sp["buff_row_y"]), self.onoff(img, sp["potion_row_y"])
            if b and p and b[0] == "on" and p[0] == "on":
                log(".자 설정 완료 (버프 ON, 물약 ON) → 창 닫기")
                self.click(*sp["close"])
                time.sleep(1)
                return True
            log(f"설정 확인 실패 (버프 {b[0] if b else '?'}, 물약 {p[0] if p else '?'}) → 다시")
            self.save(img, "settings_fail")
            self.click(*sp["close"])
            time.sleep(1)
        log("[주의] .자 설정을 3번 실패했습니다. 그래도 다음 단계로 갑니다.")
        return False

    def wait_town(self):
        n = int(self.wait_sec)
        if n <= 0:
            return True
        log(f"마을에서 {n // 60}분 {n % 60}초 기다립니다")
        end = time.time() + n
        last = None
        while True:
            left = int(end - time.time())
            if left <= 0:
                break
            if left % 30 == 0 and left != last and left != n:
                log(f"남은 대기 {left // 60}:{left % 60:02d}")
                last = left
            # 기다리는 동안 죽으면 처음부터
            if int(time.time()) % 3 == 0:
                img = self.grab()
                if self.dead(img):
                    return False
            time.sleep(0.5)
        log("대기 끝")
        return True

    def buffs(self):
        keys = self.cfg["buff_keys"]
        gap = self.cfg["buff_key_gap_sec"]
        for i, k in enumerate(keys):
            log(f"버프 {k.upper()}")
            self.key(k)
            if i < len(keys) - 1:
                time.sleep(gap)
        time.sleep(gap)

    def go_hunt(self):
        k = self.cfg["hunt_key"]
        for attempt in range(1, 6):
            log(f"사냥터 이동 {k.upper()}" + (f" ({attempt}번째)" if attempt > 1 else ""))
            self.key(k)
            for _ in range(20):
                time.sleep(0.5)
                img = self.grab()
                if self.dead(img):
                    return False
                if not self.in_town(img):
                    time.sleep(1.5)  # 화면이 다 뜰 때까지
                    log("사냥터 도착 → ALT+G 자동 사냥 시작")
                    self.hotkey(self.cfg["hunt_hotkey"])
                    return True
        log("[주의] 사냥터로 이동이 안 됩니다. 처음부터 다시 합니다.")
        self.save(self.grab(), "no_move")
        return False

    def town_flow(self):
        self.settings()
        if not self.wait_town():
            return
        self.buffs()
        if self.go_hunt():
            log("사냥 중 → 죽는지 지켜봅니다")

    # ---------- 반복 ----------
    def run(self):
        log("시작: 죽으면 Restart → .자 설정 → 대기 → 버프 → 사냥터 → ALT+G")
        log(f"대기 {self.wait_sec}초, 버프 키 {' '.join(k.upper() for k in self.cfg['buff_keys'])}, "
            f"사냥터 키 {self.cfg['hunt_key'].upper()}")
        cmds = self.cfg.get("start_commands", [])
        if cmds:
            try:
                chat.send_lines(self.hwnd, cmds, self.cfg.get("chat_method", "keys"), log=log)
            except Exception as ex:
                log(f"[주의] 시작 명령어 입력 실패: {ex}")
            time.sleep(0.5)
        self.first = True
        while True:
            if not win_alive(self.hwnd):
                log("게임 창이 닫혔습니다. 멈춥니다.")
                return
            try:
                self.step()
            except Exception as ex:  # 한 번 실패해도 매크로가 꺼지지 않고 다시 시도
                log(f"[주의] 오류가 났습니다 ({ex}). 3초 뒤 다시 시도합니다.")
                time.sleep(3)
            time.sleep(0.5)

    def step(self):
        img = self.grab()
        pos = self.dead(img)
        if pos:
            self.first = False
            self.do_restart(pos)
            img = self.grab()
        if self.in_town(img):
            if self.first:
                log("시작할 때 마을에 있음 → 바로 진행합니다")
            self.first = False
            self.town_flow()
        elif self.first:
            log("사냥터에 있음 → 죽는지 지켜봅니다")
        self.first = False


def win_alive(hwnd):
    import win32gui
    return bool(win32gui.IsWindow(hwnd))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hwnd", type=int)
    ap.add_argument("--wait", type=int)
    ap.add_argument("--tag", default="win1")
    a = ap.parse_args()
    cfg = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
    hwnd = a.hwnd or window.find_window(cfg["window_title_contains"])
    if not hwnd:
        log("게임 창을 못 찾았습니다.")
        return
    wait = a.wait if a.wait is not None else cfg["wait_in_town_sec"]
    Bot(cfg, hwnd, wait, a.tag).run()


if __name__ == "__main__":
    main()

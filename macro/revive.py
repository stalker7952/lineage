"""죽으면: 리스타트 → (자동) 초급 던전 NPC 클릭 → 기감 1층/4층 → Alt+G 자동 사냥.

화면에서 그림을 찾아 클릭한다. 그림은 templates/places 폴더에 있다.
"""
import os
import time

import cv2
import numpy as np

import actions
import window

P = "templates/places"
PLACES = {"town": "town_giran", "1f": "giran_prison_1f", "4f": "giran_prison_4f"}
NAMES = {"town": "기란 마을", "1f": "기감 1층", "4f": "기감 4층"}


def _load(name, masked=False):
    t = cv2.imread(os.path.join(P, name + ".png"))
    if not masked:
        return t, None
    m = cv2.imread(os.path.join(P, name + "_mask.png"))
    return t, m


class Revive:
    def __init__(self, cfg, target, hwnd, log):
        self.cfg, self.target, self.hwnd, self.log = cfg, target, hwnd, log
        self.restart = _load("restart_btn")[0]
        self.npc = _load("npc_beginner", True)
        self.menu = _load("menu_" + target)[0] if target else None
        self.places = {k: _load(v, True) for k, v in PLACES.items()}

    # ---------- 화면에서 찾기 ----------
    @staticmethod
    def _find(screen, tpl, mask=None, box=None):
        x0, y0, x1, y1 = box or (0, 0, screen.shape[1], screen.shape[0])
        area = screen[y0:y1, x0:x1]
        if area.shape[0] < tpl.shape[0] or area.shape[1] < tpl.shape[1]:
            return 0.0, (0, 0)
        r = cv2.matchTemplate(area, tpl, cv2.TM_CCOEFF_NORMED, mask=mask)
        r[~np.isfinite(r)] = 0
        _, v, _, p = cv2.minMaxLoc(r)
        return float(v), (p[0] + x0, p[1] + y0)

    def dead(self, screen):
        """리스타트 버튼이 보이면 그 가운데 좌표, 아니면 None."""
        v, (x, y) = self._find(screen, self.restart, box=self.cfg.get("restart_box", [200, 40, 600, 300]))
        if v >= self.cfg.get("restart_threshold", 0.85):
            h, w = self.restart.shape[:2]
            return x + w // 2, y + h // 2
        return None

    def place(self, screen):
        """왼쪽 아래 지역 이름으로 지금 어디인지: 'town' / '1f' / '4f' / None"""
        box = (0, 440, 180, 485)
        best, bv = None, 0.0
        for k, (t, m) in self.places.items():
            v, _ = self._find(screen, t, m, box)
            if v > bv:
                best, bv = k, v
        return best if bv >= self.cfg.get("place_threshold", 0.8) else None

    def find_npc(self, screen):
        t, m = self.npc
        v, (x, y) = self._find(screen, t, m, (0, 40, 800, 450))
        if v >= self.cfg.get("npc_threshold", 0.85):
            ox, oy = self.cfg.get("npc_click_offset", [46, 42])
            return x + ox, y + oy
        return None

    @staticmethod
    def _green(img):
        """메뉴 글자(초록색)만 흰색으로. 마우스를 올려 글자가 밝아져도 모양은 같아서 찾을 수 있음."""
        a = img.astype(np.int16)
        return (((a[..., 1] - a[..., 2]) > 40) & (a[..., 1] > 90)).astype(np.uint8) * 255

    def find_menu(self, screen):
        x0, y0, x1, y1 = self.cfg.get("menu_box", [0, 30, 400, 300])
        area = self._green(screen[y0:y1, x0:x1])
        r = cv2.matchTemplate(area, self._green(self.menu), cv2.TM_CCOEFF_NORMED)
        r[~np.isfinite(r)] = 0
        _, v, _, p = cv2.minMaxLoc(r)
        x, y = p[0] + x0, p[1] + y0
        if v >= self.cfg.get("menu_threshold", 0.85):
            h, w = self.menu.shape[:2]
            return x + w // 2, y + h // 2
        return None

    # ---------- 동작 ----------
    def _click(self, x, y):
        def do(_k):
            actions.click(self.hwnd, x, y)
            time.sleep(0.1)
            # 마우스를 화면 아래 빈 곳(채팅창 위)으로 치움 → NPC 이름표나 메뉴를 가리지 않게
            actions.pydirectinput.moveTo(*window.to_screen(self.hwnd, 300, 540))
        window.press_in(self.hwnd, None, do)

    def _key(self, key):
        window.press_in(self.hwnd, key, actions.press)

    def _wait(self, check, sec):
        """sec초 동안 check(화면)이 값을 돌려줄 때까지 기다림."""
        end = time.time() + sec
        while time.time() < end:
            r = check(window.capture(self.hwnd))
            if r:
                return r
            time.sleep(0.15)
        return None

    def _start_hunt(self):
        time.sleep(self.cfg.get("before_hunt_sec", 1.0))
        keys = self.cfg.get("hunt_hotkey", ["alt", "g"])
        self.log(f"{NAMES[self.target]} 도착 → {'+'.join(k.upper() for k in keys)} 자동 사냥 시작")
        window.press_in(self.hwnd, None, lambda _k: actions.hotkey(keys))
        return True

    def run(self, pos, save):
        """pos: 리스타트 버튼 위치 (None이면 리스타트 없이 NPC부터). 성공하면 True."""
        c = self.cfg
        if pos:
            self.log("사망 감지 → 리스타트")
            save("dead")
            self._click(*pos)
            if self._wait(lambda s: None if self.dead(s) else True, 8) is None:
                self.log("리스타트 버튼이 안 없어집니다. 다시 시도합니다.")
                return False
            time.sleep(c.get("after_restart_sec", 2.0))
        else:
            s = window.capture(self.hwnd)
            if self.place(s) == self.target:
                return self._start_hunt()  # 이미 도착해 있음

        i = 0
        while c.get("max_tries", 0) <= 0 or i < c["max_tries"]:  # 0이면 성공할 때까지 계속
            i += 1
            s = window.capture(self.hwnd)
            if self.dead(s):
                return False
            if self.place(s) == self.target:
                return self._start_hunt()
            npc = self.find_npc(s)
            if not npc:
                self.log(f"NPC 안 보임 → {c.get('return_key', 'f8').upper()} 귀환 ({i}번째)")
                self._key(c.get("return_key", "f8"))
                time.sleep(c.get("after_return_sec", 1.5))
                continue
            menu = None
            for k in range(c.get("clicks_per_spot", 2)):
                if k:  # 한 번 더: 캐릭터가 NPC 쪽으로 걸어갔을 수 있으니 이름표를 다시 찾아 클릭
                    npc = self.find_npc(window.capture(self.hwnd)) or npc
                self.log(f"NPC 찾음 → 클릭 ({npc[0]},{npc[1]})")
                self._click(*npc)
                menu = self._wait(self.find_menu, c.get("menu_wait_sec", 3))
                if menu:
                    break
            if not menu:
                # NPC가 멀어서 대화가 안 됨 → 귀환으로 자리 바꿔서 다시
                self.log(f"대화창 안 뜸 (멀어서?) → {c.get('return_key', 'f8').upper()} 귀환 ({i}번째)")
                if i % 10 == 1:
                    save("no_menu")
                self._key(c.get("return_key", "f8"))
                time.sleep(c.get("after_return_sec", 1.5))
                continue
            self.log(f"{NAMES[self.target]} 선택")
            self._click(*menu)
            ok = self._wait(lambda s: self.place(s) == self.target, c.get("arrive_wait_sec", 10))
            if not ok:
                self.log(f"{NAMES[self.target]} 도착 확인 못함. 다시 시도합니다.")
                save("no_arrive")
                continue
            return self._start_hunt()
        self.log(f"{c['max_tries']}번 시도했지만 복귀 실패. 잠시 뒤 다시 시도합니다.")
        save("fail")
        return False

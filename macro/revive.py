"""죽으면: 리스타트 → (자동) 초급 던전 NPC 클릭 → 기감 1층/4층 → Alt+G 자동 사냥.

화면에서 그림을 찾아 클릭한다. 그림은 templates/places 폴더에 있다.
"""
import ctypes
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
        # 할파스 팔기
        self.sell_over = 0  # 0이면 안 팖
        self.shop = _load("npc_shop", True)
        self.inv_icon = _load("inv_halpas")[0]
        self.shop_btn = _load("shop_sell_btn")[0]
        self.row_icon = _load("sell_row_icon")[0]
        self.ok_btn = _load("sell_ok_btn")[0]
        self.potion_header = _load("potion_header")[0]
        # 물약·주문서 자동 구매 (잡화상인)
        self.buy_items = []  # [(이름, 인벤 아이콘, 목록 아이콘)]
        self.buy_block_until = 0.0  # 구매 실패 후 한동안 다시 안 감
        for key, name in (("haste", "강화 속도향상 물약"), ("brave", "농축 용기의 물약"), ("poly", "변신 주문서")):
            inv, lst = _load("inv_" + key)[0], _load("list_" + key)[0]
            if inv is not None and lst is not None:
                self.buy_items.append((name, inv, lst))
        self.general = _load("npc_general", True)
        self.buy_dialog_btn = _load("buy_dialog_btn")[0]
        self.buy_ok_btn = _load("buy_ok_btn")[0]
        self.digits = {n: cv2.imread(os.path.join("templates/digits", n + ".png"), 0) > 0 for n in "0123456789"}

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

    @staticmethod
    def _pink(img):
        """F12 창의 분홍 제목 글자(자동물약)만 흰색으로."""
        a = img.astype(np.int16)
        return ((a[..., 2] > 200) & (a[..., 1] < 140) & (a[..., 0] > 90) & (a[..., 0] < 190)).astype(np.uint8) * 255

    def potion_panel(self, screen):
        """F12 창이 열려 있으면 ('on'|'off', 제목 x, 제목 y), 아니면 None."""
        x0, y0, x1, y1 = self.cfg.get("potion_panel_box", [0, 0, 400, 300])
        area = self._pink(screen[y0:y1, x0:x1])
        r = cv2.matchTemplate(area, self._pink(self.potion_header), cv2.TM_CCOEFF_NORMED)
        r[~np.isfinite(r)] = 0
        _, v, _, p = cv2.minMaxLoc(r)
        if v < 0.8:
            return None
        hx, hy = p[0] + x0, p[1] + y0
        box = screen[hy + 2:hy + 16, hx + 48:hx + 72].astype(np.int16)
        red = ((box[..., 2] > 200) & (box[..., 1] < 70) & (box[..., 0] < 70)).sum()
        cyan = ((box[..., 0] > 200) & (box[..., 1] > 180) & (box[..., 2] < 100)).sum()
        return ("on" if cyan > red else "off"), hx, hy

    def _read_digits(self, d):
        """노란 숫자 그림 d 를 읽어 int 로 (숫자 없으면 0)."""
        d = d.astype(np.int16)
        m = ((d[..., 2] > 180) & (d[..., 1] > 180) & (d[..., 0] < 110)).astype(np.uint8)
        n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
        out = []
        for i in sorted(range(1, n), key=lambda i: st[i][0]):
            x, y, w, h, _a = st[i]
            if not (6 <= h <= 12 and 1 <= w <= 9):
                continue
            g = lab[y:y + h, x:x + w] == i
            out.append(min(self.digits, key=lambda k: self._diff(g, self.digits[k])))
        return int("".join(out)) if out else 0

    def item_count(self, screen, icon):
        """인벤토리에서 icon 을 찾아 그 칸의 숫자를 읽음. 아이콘이 없으면 0 (다 씀)."""
        v, (ix, iy) = self._find(screen, icon, box=(490, 480, 650, 600))
        if v < self.cfg.get("buy_icon_threshold", 0.92):
            return 0
        sx, sy = ix - 5, iy - 2  # 칸 왼쪽 위
        return self._read_digits(screen[sy + 14:sy + 32, sx + 1:sx + 32]) or 1  # 숫자가 없으면 1개

    def inventory_visible(self, screen):
        v, _ = self._find(screen, self.inv_icon, box=(490, 480, 650, 600))
        if v >= 0.8:
            return True
        return any(self._find(screen, inv, box=(490, 480, 650, 600))[0] >= 0.92 for _n, inv, _l in self.buy_items)

    def buy_counts(self, screen):
        return {name: self.item_count(screen, inv) for name, inv, _l in self.buy_items}

    def need_buy(self, screen):
        """물약·주문서 중 하나라도 buy_under(2)개 이하면 True."""
        if not self.buy_items or not self.cfg.get("auto_buy", True) or time.time() < self.buy_block_until:
            return False
        if not self.inventory_visible(screen):
            return False
        under = self.cfg.get("buy_under", 2)
        return any(n <= under for n in self.buy_counts(screen).values())

    def halpas_count(self, screen):
        """인벤토리의 할파스(빨간 불꽃) 아이콘 아래 노란 숫자를 읽는다. 아이콘을 못 찾으면 None, 숫자가 없으면 0."""
        v, (ix, iy) = self._find(screen, self.inv_icon, box=(490, 480, 650, 600))
        if v < 0.8:
            return None
        d = screen[iy + 12:iy + 32, max(ix - 2, 0):ix + 36].astype(np.int16)
        m = ((d[..., 2] > 180) & (d[..., 1] > 180) & (d[..., 0] < 110)).astype(np.uint8)
        n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
        out = []
        for i in sorted(range(1, n), key=lambda i: st[i][0]):
            x, y, w, h, _a = st[i]
            if not (6 <= h <= 12 and 1 <= w <= 9):
                continue
            g = lab[y:y + h, x:x + w] == i
            out.append(min(self.digits, key=lambda k: self._diff(g, self.digits[k])))
        return int("".join(out)) if out else 0

    @staticmethod
    def _diff(g, t):
        H, W = max(g.shape[0], t.shape[0]), max(g.shape[1], t.shape[1])
        a = np.zeros((H, W), bool)
        b = np.zeros((H, W), bool)
        a[:g.shape[0], :g.shape[1]] = g
        b[:t.shape[0], :t.shape[1]] = t
        return int(np.logical_xor(a, b).sum())

    def need_sell(self, screen):
        if not self.sell_over:
            return False
        n = self.halpas_count(screen)
        return n is not None and n >= self.sell_over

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

    def potion_on(self, save):
        """F12 창을 열고 자동물약이 OFF면 [시작]을 눌러 ON으로 → 창 닫기."""
        c = self.cfg
        key = c.get("potion_panel_key", "f12")
        for attempt in range(1, 4):
            panel = self.potion_panel(window.capture(self.hwnd))
            if not panel:
                self.log(f"{key.upper()} → 자동물약 창 열기" + (f" ({attempt}번째)" if attempt > 1 else ""))
                self._key(key)
                panel = self._wait(self.potion_panel, 3)
            if not panel:
                continue
            state, hx, hy = panel
            if state == "off":
                self.log("자동물약 OFF → [시작] 클릭")
                self._click(hx - 12, hy + 38)
                time.sleep(1)
                panel = self.potion_panel(window.capture(self.hwnd)) or panel
            if panel[0] == "on":
                self.log("자동물약 ON 확인 → 창 닫기")
                self._click(panel[1] + 141, panel[2] - 32)
                time.sleep(0.5)
                return True
        self.log("[주의] 자동물약을 켜지 못했습니다. 그래도 계속 진행합니다.")
        save("no_potion")
        return False

    def _wait_after_restart(self):
        n = int(self.cfg.get("after_potion_wait_sec", 60))
        if n <= 0:
            return True
        self.log(f"마을에서 {n}초 기다린 뒤 사냥터로 갑니다")
        end = time.time() + n
        last = None
        while time.time() < end:
            left = int(end - time.time())
            if left % 15 == 0 and left != last and left < n:
                self.log(f"남은 대기 {left}초")
                last = left
            if self.dead(window.capture(self.hwnd)):
                return False
            time.sleep(0.5)
        return True

    def _wheel(self, x, y, notches):
        """목록 위에서 마우스 휠 (음수 = 아래로)."""
        def do(_k):
            actions.pydirectinput.moveTo(*window.to_screen(self.hwnd, x, y))
            time.sleep(0.05)
            for _ in range(abs(notches)):
                ctypes.windll.user32.mouse_event(0x0800, 0, 0, -120 if notches < 0 else 120, 0)
                time.sleep(0.08)
        window.press_in(self.hwnd, None, do)
        time.sleep(0.3)

    def _type_qty(self, x, y, n):
        self._click(x, y)

        def typing(_k):
            for _ in range(6):
                actions.press("backspace")
            for ch in str(n):
                actions.press(ch)
        window.press_in(self.hwnd, None, typing)
        time.sleep(0.2)

    def buy(self, save):
        """잡화상인에게서 물약·주문서를 사서 각각 buy_to(20)개로 맞춤. 마을에 있는 채로 끝남."""
        c = self.cfg
        key = c.get("return_key", "f8")
        goal = c.get("buy_to", 20)
        need = {k: max(0, goal - v) for k, v in self.buy_counts(window.capture(self.hwnd)).items()}
        self.log("물약·주문서 부족 → 마을 가서 사기: " + ", ".join(f"{k} {goal - v}개 있음" for k, v in need.items()))
        save("buy_start")
        self._goto_town()
        i = 0
        while i < c.get("buy_max_tries", 15):
            i += 1
            s = window.capture(self.hwnd)
            if self.dead(s):
                return False
            need = {k: max(0, goal - v) for k, v in self.buy_counts(s).items()}
            if not any(need.values()):
                self.log("구매 완료: 모두 %d개" % goal)
                return True
            if self.place(s) != "town":
                self._goto_town()
                continue
            t, m = self.general
            v, (x, y) = self._find(s, t, m, (0, 40, 800, 450))
            if v < c.get("npc_threshold", 0.85):
                self.log(f"잡화상인 안 보임 → {key.upper()} 귀환 ({i}번째)")
                self._key(key)
                time.sleep(c.get("after_return_sec", 1.5))
                continue
            ox, oy = c.get("general_click_offset", [23, 36])
            btn = None
            for k in range(c.get("clicks_per_spot", 2)):
                if k:
                    v2, (x2, y2) = self._find(window.capture(self.hwnd), t, m, (0, 40, 800, 450))
                    if v2 >= c.get("npc_threshold", 0.85):
                        x, y = x2, y2
                self.log(f"잡화상인 찾음 → 클릭 ({x + ox},{y + oy})")
                self._click(x + ox, y + oy)
                btn = self._wait(lambda s: self._hit(s, self.buy_dialog_btn, (0, 30, 400, 400)), c.get("menu_wait_sec", 3))
                if btn:
                    break
            if not btn:
                self.log(f"대화창 안 뜸 (멀어서?) → {key.upper()} 귀환 ({i}번째)")
                self._key(key)
                time.sleep(c.get("after_return_sec", 1.5))
                continue
            self.log("Buy 클릭")
            self._click(btn[0] + 17, btn[1] + 8)
            ok = self._wait(lambda s: self._hit(s, self.buy_ok_btn, (100, 300, 320, 420)), 3)
            if not ok:
                self.log("구매 목록이 안 뜸. 다시 시도합니다.")
                save("buy_no_list")
                continue
            qx, qy = c.get("buy_qty_offset", [167, 19])
            box = (15, 60, 75, 360)
            typed = 0
            for name, _inv, lst in self.buy_items:
                n = need.get(name, 0)
                if n <= 0:
                    continue
                row = None
                for scroll in range(c.get("buy_scroll_max", 12)):
                    row = self._hit(window.capture(self.hwnd), lst, box, c.get("buy_row_threshold", 0.93))
                    if row:
                        break
                    self._wheel(130, 230, -2)  # 목록 아래로
                if not row:
                    self.log(f"[주의] 목록에서 {name} 을(를) 못 찾음")
                    save("buy_no_row")
                    continue
                self.log(f"{name} {n}개 입력")
                self._type_qty(row[0] + qx, row[1] + qy, n)
                typed += 1
            if not typed:
                continue
            self.log("아래 Buy 클릭 → 사기")
            self._click(ok[0] + 14, ok[1] + 7)
            done = self._wait(lambda s: None if any(v < goal for v in self.buy_counts(s).values()) else True, 5)
            if done:
                self.log("구매 완료: 모두 %d개" % goal)
                return True
            self.log("다 샀는지 확인 못함. 다시 시도합니다.")
            save("buy_not_done")
        wait_min = self.cfg.get("buy_retry_min", 30)
        self.buy_block_until = time.time() + wait_min * 60
        self.log(f"[주의] 구매를 끝내지 못했습니다. 사냥터로 가고, {wait_min}분 뒤에 다시 시도합니다.")
        save("buy_fail")
        return False

    def _goto_town(self):
        """F8 귀환을 눌러 기란 마을에 올 때까지."""
        key = self.cfg.get("return_key", "f8")
        for _ in range(10):
            if self.place(window.capture(self.hwnd)) == "town":
                return True
            self._key(key)
            time.sleep(self.cfg.get("after_return_sec", 1.5))
        return self.place(window.capture(self.hwnd)) == "town"

    def sell(self, save):
        """할파스 팔기: 마을 귀환 → 매입상단 NPC → Sell → 숫자 입력 → Sell. 팔리면 True (마을에 있는 채로 끝남)."""
        c = self.cfg
        key = c.get("return_key", "f8")
        n0 = self.halpas_count(window.capture(self.hwnd))
        self.log(f"할파스 {n0}개 (기준 {self.sell_over}개 이상) → 마을 가서 팔기")
        save("sell_start")
        self._goto_town()
        i = 0
        while c.get("max_tries", 0) <= 0 or i < c["max_tries"]:
            i += 1
            s = window.capture(self.hwnd)
            if self.dead(s):
                return False
            n = self.halpas_count(s)
            if n is not None and n < self.sell_over:
                self.log(f"할파스 {n}개 → 판매 완료")
                return True
            if self.place(s) != "town":
                self._goto_town()
                continue
            t, m = self.shop
            v, (x, y) = self._find(s, t, m, (0, 40, 800, 450))
            if v < c.get("npc_threshold", 0.85):
                self.log(f"매입상단 안 보임 → {key.upper()} 귀환 ({i}번째)")
                if i % 10 == 0:
                    self.log("※ 계속 못 찾으면 게임에서 이름 표시가 꺼져 있지 않은지 확인하세요 (이름 글자로 NPC를 찾습니다)")
                self._key(key)
                time.sleep(c.get("after_return_sec", 1.5))
                continue
            ox, oy = c.get("shop_click_offset", [28, 44])
            btn = None
            for k in range(c.get("clicks_per_spot", 2)):
                if k:
                    v2, (x2, y2) = self._find(window.capture(self.hwnd), t, m, (0, 40, 800, 450))
                    if v2 >= c.get("npc_threshold", 0.85):
                        x, y = x2, y2
                self.log(f"매입상단 찾음 → 클릭 ({x + ox},{y + oy})")
                self._click(x + ox, y + oy)
                btn = self._wait(lambda s: self._hit(s, self.shop_btn, (0, 30, 400, 400)), c.get("menu_wait_sec", 3))
                if btn:
                    break
            if not btn:
                self.log(f"대화창 안 뜸 (멀어서?) → {key.upper()} 귀환 ({i}번째)")
                self._key(key)
                time.sleep(c.get("after_return_sec", 1.5))
                continue
            self.log("Sell 클릭")
            self._click(btn[0] + 35, btn[1] + 38)
            row = self._wait(lambda s: self._hit(s, self.row_icon, (0, 40, 300, 400)), 3)
            if not row:
                self.log("판매 목록이 안 뜸. 다시 시도합니다.")
                save("sell_no_list")
                continue
            s = window.capture(self.hwnd)
            n = self.halpas_count(s) or n0 or 0
            qx, qy = c.get("sell_qty_offset", [169, 24])
            self.log(f"수량 칸 클릭 → {n} 입력")
            self._click(row[0] + qx, row[1] + qy)

            def typing(_k):
                for _ in range(6):
                    actions.press("backspace")
                for ch in str(n):
                    actions.press(ch)
            window.press_in(self.hwnd, None, typing)
            time.sleep(0.3)
            ok = self._hit(window.capture(self.hwnd), self.ok_btn, (150, 300, 300, 420))
            if not ok:
                self.log("아래 Sell 버튼을 못 찾음. 다시 시도합니다.")
                save("sell_no_ok")
                continue
            self.log("아래 Sell 클릭 → 팔기")
            self._click(ok[0] + 15, ok[1] + 8)
            done = self._wait(lambda s: (self.halpas_count(s) or 0) < self.sell_over or None, 5)
            if done:
                self.log("판매 완료")
                return True
            self.log("팔렸는지 확인 못함. 다시 시도합니다.")
            save("sell_not_sold")
        return False

    def _hit(self, screen, tpl, box, th=0.85):
        v, (x, y) = self._find(screen, tpl, box=box)
        return (x, y) if v >= th else None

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
            self._wait(lambda s: self.place(s) == "town", 20)  # 다시 들어올 때까지
            self.potion_on(save)
            if not self._wait_after_restart():
                return False
        else:
            s = window.capture(self.hwnd)
            if self.place(s) == self.target:
                return self._start_hunt()  # 이미 도착해 있음

        if self.need_sell(window.capture(self.hwnd)):
            if not self.sell(save):
                return False
        if self.need_buy(window.capture(self.hwnd)):
            self.buy(save)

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
                if i % 10 == 0:
                    self.log("※ 계속 못 찾으면 게임에서 이름 표시가 꺼져 있지 않은지 확인하세요 (이름 글자로 NPC를 찾습니다)")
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

"""다른 유저가 오거나 HP가 떨어지면 F7(텔레포트)을 누른다.

멈추기: 이 창에서 Ctrl+C, 또는 마우스를 모니터 왼쪽 위 끝으로 옮기기.
"""
import json
import os
import sys
import time

import numpy as np

os.chdir(os.path.dirname(os.path.abspath(__file__)))

import win32gui

import actions
import detect
import window


LOG = "logs"  # 창 2개를 따로 감시할 때는 logs/창이름 으로 나눔


def log(msg):
    print(time.strftime("[%H:%M:%S]"), msg, flush=True)


def main():
    with open("escape_config.json", encoding="utf-8") as f:
        cfg = json.load(f)

    hwnd = None
    if "--hwnd" in sys.argv:  # 버튼 창에서 고른 창
        hwnd = int(sys.argv[sys.argv.index("--hwnd") + 1])
        if not win32gui.IsWindow(hwnd):
            hwnd = None
    else:
        hwnd = window.find_window(cfg["window_title_contains"])
    if not hwnd:
        log("게임 창을 못 찾았습니다. 지금 열린 창 목록:")
        for t in window.list_windows():
            print("   ", t)
        sys.exit(1)

    global LOG
    if "--tag" in sys.argv:
        LOG = os.path.join(LOG, sys.argv[sys.argv.index("--tag") + 1])
    window.move_console_away(hwnd)

    if "--test" in sys.argv:
        log("시험: 3초 뒤 텔레포트 키를 한 번 누릅니다")
        window.bring_to_front(hwnd)
        time.sleep(3)
        actions.press(cfg["teleport_key"])
        return

    cm = cfg["clan_mark"]
    marks = detect.load_clan_marks(cm["folder"]) if cm["enabled"] else []
    log(f"등록된 혈맹 마크 {len(marks)}개")
    am = cfg["any_mark"]
    ignores = detect.load_clan_marks(am["ignore_folder"]) if am["enabled"] else []
    # 우리 혈맹 마크 (내 다른 캐릭터 등): 이 마크에는 반응하지 않음
    friends = detect.load_clan_marks(cm.get("friend_folder", "templates/friends"))
    if friends:
        marks = detect.drop_friends(marks, friends)
        ignores = ignores + friends
        log(f"우리 혈맹 마크 {len(friends)}개는 반응 안 함")
    if am["enabled"]:
        log(f"모든 마크 감지 켬 (무시할 그림 {len(ignores)}개)")
    os.makedirs(LOG, exist_ok=True)
    streak = 0
    cstreak, last_cand = 0, 0.0
    pstreak = 0
    rs = cfg.get("recent_screens", {})
    os.makedirs(os.path.join(LOG, "recent"), exist_ok=True)
    last_save, save_idx = 0.0, 0
    bf = cfg.get("buff", {"enabled": False})
    # 확인할 버프 목록: 코마 + extra_buffs (각각 따로 시간을 잼)
    buffs = []
    if bf.get("enabled"):
        import imgio
        for b in [dict(bf, name=bf.get("name", "코마"))] + [dict(bf, **e) for e in cfg.get("extra_buffs", []) if e.get("enabled", True)]:
            b["img"] = imgio.imread(b["icon"])
            if b["img"] is None:
                log(f"[주의] {b['name']} 버프 그림이 없습니다: {b['icon']} → 이 버프는 확인 안 함")
                continue
            b["last_check"], b["last_press"], b["miss"] = 0.0, 0.0, 0
            buffs.append(b)
            log(f"버프 확인 켬: {b['name']} 아이콘이 없으면 {b['key'].upper()} ({b['check_every_sec'] // 60}분마다 확인)")

    # 죽으면 자동 복귀 (--auto-return 1f / 4f)
    import revive
    rv, rv_pending, rv_last = None, False, 0.0
    # 죽은 화면(Restart 창)이나 마을(안전지대)에서는 자동 텔레포트를 멈춤 (자동 복귀를 안 켜도)
    town_chk = revive.Revive(cfg.get("auto_return", {}), None, hwnd, log)
    paused, last_pchk = False, 0.0
    if "--auto-return" in sys.argv:
        tgt = sys.argv[sys.argv.index("--auto-return") + 1]
        rv = revive.Revive(cfg.get("auto_return", {}), tgt, hwnd, log)
        log(f"죽으면 자동 복귀 켬: 리스타트 → NPC → {revive.NAMES[tgt]} → Alt+G")
        if "--sell-over" in sys.argv:
            rv.sell_over = int(sys.argv[sys.argv.index("--sell-over") + 1])
            log(f"할파스 {rv.sell_over}개 이상이면 마을 가서 팔고 다시 사냥")
    last_sell_chk = last_buy_chk = 0.0

    def rv_save(tag):
        import imgio
        os.makedirs(os.path.join(LOG, "revive"), exist_ok=True)
        imgio.imwrite(os.path.join(LOG, "revive", time.strftime(f"%m%d_%H%M%S_{tag}.jpg")), window.capture(hwnd))

    window.bring_to_front(hwnd)  # 시작할 때 게임 창을 맨 앞으로
    log("감시 시작. 멈추려면 Ctrl+C")
    last_tp = 0.0
    prev_small, landed = None, True
    tb = cfg.get("teleport_burst", {})
    burst = BurstSaver(tb) if tb.get("enabled") else None
    loops, t_start = 0, time.time()
    t_cap = t_det = 0.0
    while True:
        loops += 1
        if loops % 300 == 0:
            n = 300
            log(f"한 번 확인에 평균 {(time.time() - t_start) / n * 1000:.0f}ms "
                f"(화면 찍기 {t_cap / n * 1000:.0f}ms, 마크 찾기 {t_det / n * 1000:.0f}ms, 쉬기 {cfg['check_interval_sec'] * 1000:.0f}ms)")
            t_start, t_cap, t_det = time.time(), 0.0, 0.0
        if not win32gui.IsWindow(hwnd):
            log("게임 창이 닫혔습니다. 종료합니다.")
            break
        _t0 = time.time()
        screen = window.capture(hwnd)
        t_cap += time.time() - _t0
        reason = None

        # 죽었으면 (리스타트 버튼) 또는 복귀가 덜 끝났으면 → 복귀부터
        if rv:
            # 할파스가 기준 넘으면 (1분마다 확인) → 마을 가서 팔고 다시 사냥터로
            if rv.sell_over and not rv_pending and time.time() - last_sell_chk > cfg.get("auto_return", {}).get("sell_check_sec", 60):
                last_sell_chk = time.time()
                if rv.need_sell(screen):
                    rv.sell(rv_save)
                    rv_pending, rv_last = True, 0.0
                    continue
            # 물약·주문서가 2개 이하면 (1분마다 확인) → 마을 가서 20개로 맞추고 다시 사냥터로
            if not rv_pending and time.time() - last_buy_chk > cfg.get("auto_return", {}).get("buy_check_sec", 60):
                last_buy_chk = time.time()
                if rv.need_buy(screen):
                    rv.buy(rv_save)
                    rv_pending, rv_last = True, 0.0
                    continue
            if loops == 1 and rv.place(screen) == "town":
                log("시작할 때 마을에 있음 → 바로 NPC 찾아서 사냥터로 갑니다")
                rv_pending, rv_last = True, 0.0
            dpos = rv.dead(screen)
            if dpos or (rv_pending and time.time() - rv_last > 5):
                rv_last = time.time()
                rv_pending = True
                if rv.run(dpos, rv_save):
                    rv_pending = False
                    log("복귀 완료 → 다시 감시")
                last_tp, landed, prev_small = 0.0, True, None
                streak = pstreak = 0
                continue
            if rv_pending:  # 마을에서 다시 시도 기다리는 중: 텔레포트는 안 함
                time.sleep(0.2)
                continue

        # 죽었거나 마을이면 텔레포트 멈춤 (0.3초마다 확인)
        if time.time() - last_pchk > 0.3:
            last_pchk = time.time()
            dead_now = town_chk.dead(screen) is not None
            now_p = dead_now or town_chk.place(screen) == "town"
            if now_p != paused:
                paused = now_p
                log(("죽음 화면" if dead_now else "마을(안전지대)") + ": 자동 텔레포트 잠시 멈춤" if paused
                    else "마을 밖: 자동 텔레포트 다시 켬")
                last_tp, landed, prev_small = 0.0, True, None
                streak = pstreak = 0
        if paused:
            time.sleep(0.1)
            continue

        # 최근 화면을 계속 저장 (죽었을 때 무슨 일이 있었는지 확인용). 오래된 것은 덮어씀
        if rs.get("enabled") and time.time() - last_save >= rs["every_sec"]:
            import imgio
            save_idx = save_idx % rs["keep"] + 1
            imgio.imwrite(os.path.join(LOG, "recent", f"recent_{save_idx:02d}.jpg"), screen)
            last_save = time.time()

        if cfg["hp"]["enabled"]:
            hp = detect.hp_percent(screen, cfg["hp"])
            if 0 < hp < cfg["hp"]["teleport_below_percent"]:
                reason = f"HP {hp:.0f}%"

        # 마우스가 위쪽 버프 아이콘 위에 있으면 설명 상자(툴팁)가 뜨므로 그 줄은 이번엔 무시
        cm_now = cm
        try:
            import win32api
            mx_, my_ = win32api.GetCursorPos()
            l_, t_, w_, h_ = window.client_rect(hwnd)
            if 0 <= mx_ - l_ < w_ and 0 <= my_ - t_ < 45:
                cm_now = dict(cm, ignore_boxes=cm.get("ignore_boxes", []) + [[0, 0, w_, 120]])
        except Exception:
            pass

        _t1 = time.time()
        if not reason and marks:
            hit = detect.find_clan_mark(screen, marks, cm_now)
            if hit:
                reason = f"가까이 다른 유저 ({hit[0]}, 거리 {hit[1]:.0f}px)"

        if not reason and am["enabled"]:
            log_only = am.get("color_blob_detect") and am.get("color_blob_log_only")
            hit = detect.find_any_mark(screen, dict(am, color_blob_detect=False) if log_only else am, cm_now, ignores)
            if log_only:
                # 새 방법은 시험 중: F7은 누르지 않고 "이걸 마크로 봤다"는 사진만 저장
                chit = detect.find_any_mark(screen, dict(am, rect_detect=False), cm_now, ignores)
                cstreak = cstreak + 1 if chit else 0
                if chit and cstreak >= am["need_frames_in_a_row"] and time.time() - last_cand > 2:
                    import imgio
                    last_cand = time.time()
                    cx_, cy_ = int(chit[0]), int(chit[1])
                    log(f"[시험] 마크 후보 (위치 {cx_},{cy_}, 거리 {chit[2]:.0f}px) - F7 안 누름, 사진 저장")
                    os.makedirs(os.path.join(LOG, "candidates"), exist_ok=True)
                    crop = screen[max(cy_ - 40, 0):cy_ + 40, max(cx_ - 50, 0):cx_ + 50]
                    imgio.imwrite(os.path.join(LOG, "candidates", time.strftime(f"c_%m%d_%H%M%S_{cx_}_{cy_}.png")), crop)
                    imgio.imwrite(os.path.join(LOG, "candidates", time.strftime(f"c_%m%d_%H%M%S_full.jpg")), screen)
            streak = streak + 1 if hit else 0
            if hit and streak >= am["need_frames_in_a_row"]:
                reason = f"가까이 마크 크기 그림 (위치 {hit[0]},{hit[1]}, 거리 {hit[2]:.0f}px)"

        pd = cfg.get("purple_doll", {})
        if "--my-purple-doll" in sys.argv:
            pd = dict(pd, my_doll_purple=True)
        if not reason and pd.get("enabled"):
            phit = detect.find_purple_doll(screen, pd, cm_now)
            pstreak = pstreak + 1 if phit else 0
            if phit and pstreak >= pd.get("need_frames_in_a_row", 2):
                reason = f"가까이 보라색 인형 (위치 {phit[0]},{phit[1]}, 거리 {phit[2]:.0f}px)"

        t_det += time.time() - _t1
        op = cfg["other_player"]
        if not reason and op["enabled"] and op["name_colors_bgr"]:
            n = detect.other_player_pixels(screen, op)
            if n >= op["min_pixels"]:
                reason = f"다른 유저 감지 (점 {n}개)"

        # 텔레포트 뒤 새 장소가 화면에 나타났는지 확인 → 나타나면 기다리지 않고 바로 다시 감시
        # 바로 앞 화면과 비교해서 한순간에 크게 바뀌면(장소 이동·검은 화면) 도착으로 본다.
        # 걸어갈 때는 조금씩만 바뀌어서 도착으로 착각하지 않는다.
        now_small = _small(screen).astype(np.int16)
        if (prev_small is not None and not landed and last_tp
                and time.time() - last_tp > cfg.get("min_cooldown_sec", 0.15)
                and float(np.abs(now_small - prev_small).mean()) > cfg.get("landed_diff", 16)):
            landed = True
            log(f"새 장소 도착 ({(time.time() - last_tp) * 1000:.0f}ms) → 바로 감시")
            if burst:
                burst.add(screen, "_LAND")
        elif burst:
            burst.add(screen)
        prev_small = now_small
        ready = landed or time.time() - last_tp > cfg["cooldown_sec"]

        if reason and ready:
            log(f"{reason} → {cfg['teleport_key'].upper()} 텔레포트")
            window.press_in(hwnd, cfg["teleport_key"], actions.press)
            last_tp = time.time()
            streak = 0
            landed = False
            if burst:
                burst.start()
                burst.add(screen, "_F7")
            if am.get("save_screenshot_on_teleport"):
                import imgio
                imgio.imwrite(os.path.join(LOG, time.strftime("tp_%m%d_%H%M%S.jpg")), screen)

        # 버프 확인 (위험할 때는 건너뜀 → 텔레포트가 항상 먼저)
        for b in buffs:
            if (not reason
                    # 평소엔 정해진 시간마다, 한 번 안 보이면 확실히 하려고 2초마다 다시 확인
                    and time.time() - b["last_check"] >= (b.get("recheck_every_sec", 2) if b["miss"] else b["check_every_sec"])
                    and time.time() - last_tp > b.get("skip_after_teleport_sec", 10)  # 텔레포트 직후 로딩 화면은 건너뜀
                    and detect.buff_bar_visible(screen, b)):
                b["last_check"] = time.time()
                sc = detect.buff_score(screen, b["img"], b)
                b["miss"] = b["miss"] + 1 if sc < b["threshold"] else 0
                if b["miss"] >= b["missing_times_in_a_row"] and time.time() - b["last_press"] > b["cooldown_sec"]:
                    log(f"{b['name']} 버프 아이콘 없음 (일치도 {sc:.2f}) → {b['key'].upper()}")
                    window.press_in(hwnd, b["key"], actions.press)
                    b["last_press"], b["miss"] = time.time(), 0

        time.sleep(cfg["check_interval_sec"])


class BurstSaver:
    """F7을 누른 뒤 몇 초 동안 모든 화면을 시간과 함께 저장 (텔레포트에 걸리는 시간 확인용).
    저장은 따로 일꾼(스레드)이 해서 감시 속도는 거의 그대로다."""

    def __init__(self, cfg):
        import queue
        import threading
        self.cfg = cfg
        self.q = queue.Queue(maxsize=200)
        self.until, self.t0, self.folder = 0.0, 0.0, None
        threading.Thread(target=self._work, daemon=True).start()

    def start(self):
        import glob
        import shutil
        base = os.path.join(LOG, "tp_burst")
        self.folder = os.path.join(base, time.strftime("%m%d_%H%M%S"))
        os.makedirs(self.folder, exist_ok=True)
        self.t0 = time.time()
        self.until = self.t0 + self.cfg.get("seconds", 5)
        old = sorted(glob.glob(os.path.join(base, "*")))
        for d in old[:-self.cfg.get("keep", 5)]:
            shutil.rmtree(d, ignore_errors=True)

    def add(self, screen, note=""):
        now = time.time()
        if now < self.until and not self.q.full():
            name = f"{(now - self.t0) * 1000:+06.0f}ms{note}.jpg"
            self.q.put((os.path.join(self.folder, name), screen))

    def _work(self):
        import imgio
        while True:
            path, img = self.q.get()
            try:
                imgio.imwrite(path, img)
            except Exception:
                pass


def _small(screen):
    """화면을 작게 줄인 흑백 그림 (텔레포트 전후 비교용)."""
    import cv2
    g = cv2.cvtColor(screen[45:470], cv2.COLOR_BGR2GRAY)
    return cv2.resize(g, (g.shape[1] // 8, g.shape[0] // 8), interpolation=cv2.INTER_AREA)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("멈췄습니다.")

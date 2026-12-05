"""리니지 프리서버 매크로: 죽으면 리스타트 → 버프 → 텔레포트 → Alt+G.

멈추기: 이 창에서 Ctrl+C, 또는 마우스를 모니터 왼쪽 위 끝으로 옮기기.
"""
import json
import os
import sys
import time

os.chdir(os.path.dirname(os.path.abspath(__file__)))

import actions
import vision
import window


def log(msg):
    print(time.strftime("[%H:%M:%S]"), msg, flush=True)


def recover(hwnd, cfg, restart_pos):
    """죽은 뒤 순서대로 처리."""
    window.bring_to_front(hwnd)

    log("리스타트 클릭")
    actions.click(hwnd, *restart_pos)
    time.sleep(cfg["restart"]["wait_after_click_sec"])

    buffs = cfg["buffs"]
    for x, y in buffs["double_click_points"]:
        log(f"버프 더블클릭 ({x}, {y})")
        actions.double_click(hwnd, x, y)
        time.sleep(buffs["wait_between_sec"])
    if buffs["double_click_points"]:
        time.sleep(buffs["wait_after_sec"])

    tp = cfg["teleport"]
    if tp.get("key"):
        log(f"텔레포트 주문서 키 {tp['key']}")
        actions.press(tp["key"])
    elif tp.get("click_point"):
        log("텔레포트 주문서 더블클릭")
        actions.double_click(hwnd, *tp["click_point"])
    time.sleep(tp["wait_after_sec"])

    log("자동사냥 시작 " + "+".join(cfg["auto_hunt"]["hotkey"]))
    actions.hotkey(cfg["auto_hunt"]["hotkey"])


def main():
    with open("config.json", encoding="utf-8") as f:
        cfg = json.load(f)

    hwnd = window.find_window(cfg["window_title_contains"])
    if not hwnd:
        log(f"'{cfg['window_title_contains']}' 이 들어간 창을 못 찾았습니다. 지금 열린 창 목록:")
        for t in window.list_windows():
            print("   ", t)
        sys.exit(1)

    restart_tpl = vision.load_template(cfg["restart"]["template"])
    log("시작합니다. 멈추려면 Ctrl+C")

    test_mode = "--test" in sys.argv  # 처리 순서만 한 번 실행해 보기
    if test_mode:
        log("시험 모드: 3초 뒤 Alt+G만 눌러 봅니다")
        window.bring_to_front(hwnd)
        time.sleep(3)
        actions.hotkey(cfg["auto_hunt"]["hotkey"])
        return

    while True:
        if not win32_alive(hwnd):
            log("게임 창이 닫혔습니다. 종료합니다.")
            break
        screen = window.capture(hwnd)
        pos, score = vision.find(screen, restart_tpl, cfg["match_threshold"])
        if pos:
            log(f"사망 감지 (일치도 {score:.2f})")
            recover(hwnd, cfg, pos)
        time.sleep(cfg["check_interval_sec"])


def win32_alive(hwnd):
    import win32gui
    return win32gui.IsWindow(hwnd)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("멈췄습니다.")

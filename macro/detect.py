"""HP 비율 읽기, 다른 유저(이름 글자 색) 찾기."""
import numpy as np


def hp_percent(screen, cfg):
    """HP 바의 빨간 부분이 어디까지 차 있는지 0~100으로 돌려준다."""
    y, x0, x1 = cfg["bar_y"], cfg["bar_x_start"], cfg["bar_x_end"]
    line = screen[y, x0:x1].astype(int)  # BGR
    b, g, r = line[:, 0], line[:, 1], line[:, 2]
    red = (r > 100) & (r > g * 1.6) & (r > b * 1.6)
    if not red.any():
        return 0.0
    last = np.nonzero(red)[0].max()
    return (last + 1) / (x1 - x0) * 100


def other_player_pixels(screen, cfg):
    """설정한 이름 색과 비슷한 점이 화면에 몇 개 있는지 센다 (내 캐릭터 주변은 뺌)."""
    x0, y0, x1, y1 = cfg["region"]
    area = screen[y0:y1, x0:x1].astype(int)
    mask = np.zeros(area.shape[:2], dtype=bool)
    tol = cfg["color_tolerance"]
    for color in cfg["name_colors_bgr"]:
        mask |= (np.abs(area - np.array(color)) <= tol).all(axis=2)
    ix0, iy0, ix1, iy1 = cfg["ignore_box_around_center"]
    mask[max(iy0 - y0, 0):max(iy1 - y0, 0), max(ix0 - x0, 0):max(ix1 - x0, 0)] = False
    return int(mask.sum())


def load_clan_marks(folder):
    """folder 안의 혈맹 마크 사진(png)을 모두 읽는다."""
    import glob
    import os

    import imgio

    marks = []
    for path in sorted(glob.glob(os.path.join(folder, "*.png"))):
        img = imgio.imread(path, keep_alpha=True)  # 투명 부분(배경)이 있는 마크는 4채널
        if img is not None:
            marks.append((os.path.basename(path), img))
    return marks


def drop_friends(marks, friends, th=0.9):
    """등록된 적 마크 중 우리 혈맹 마크와 같은 것은 뺀다 (이름이 달라도 그림이 같으면)."""
    out = []
    for name, tpl in marks:
        same = False
        for _, f in friends:
            fh, fw = f.shape[:2]
            th_, tw_ = tpl.shape[:2]
            if abs(fh - th_) <= 3 and abs(fw - tw_) <= 3:
                a = np.ascontiguousarray(tpl[:, :, :3])
                b = np.ascontiguousarray(f[:, :, :3])
                big, small = (a, b) if a.shape[0] >= b.shape[0] and a.shape[1] >= b.shape[1] else (b, a)
                if big.shape[0] >= small.shape[0] and big.shape[1] >= small.shape[1]:
                    import cv2
                    if float(cv2.matchTemplate(big, small, cv2.TM_CCOEFF_NORMED).max()) >= th:
                        same = True
                        break
        if not same:
            out.append((name, tpl))
    return out


def search_box(cfg_pos, pad=20):
    """원(위험 거리) 주변만 찾도록 영역을 줄인다 → 빨라짐."""
    x0, y0, x1, y1 = cfg_pos["region"]
    mx, my = cfg_pos["my_position"]
    r = cfg_pos["danger_radius"] + pad
    return max(x0, mx - r), max(y0, my - r), min(x1, mx + r), min(y1, my + r)


def match(area, tpl):
    """템플릿 매칭. tpl이 4채널(투명 정보 있음)이면 마크 부분만 비교한다."""
    import cv2

    if tpl.ndim == 3 and tpl.shape[2] == 4:
        mask = np.repeat((tpl[:, :, 3] > 0).astype(np.uint8)[:, :, None], 3, axis=2)
        res = cv2.matchTemplate(area, np.ascontiguousarray(tpl[:, :, :3]), cv2.TM_CCOEFF_NORMED, mask=mask)
        return np.nan_to_num(res, nan=0.0, posinf=0.0, neginf=0.0)
    return cv2.matchTemplate(area, tpl, cv2.TM_CCOEFF_NORMED)


def _gray(tpl):
    import cv2

    g = cv2.cvtColor(np.ascontiguousarray(tpl[:, :, :3]), cv2.COLOR_BGR2GRAY)
    if tpl.shape[2] == 4:
        return g, (tpl[:, :, 3] > 0).astype(np.uint8)
    return g, None


_gray_cache = {}
_executor = None


def _pool():
    """마크 여러 개를 CPU 여러 개로 동시에 비교하기 위한 작업자 묶음."""
    global _executor
    if _executor is None:
        import os
        from concurrent.futures import ThreadPoolExecutor
        _executor = ThreadPoolExecutor(max_workers=max(2, min(8, (os.cpu_count() or 4))))
    return _executor


def find_clan_mark(screen, marks, cfg):
    """내 캐릭터에서 danger_radius 안쪽에 등록된 혈맹 마크가 있으면 (파일이름, 거리, 일치도), 없으면 None.
    내 캐릭터 바로 위(ignore_radius 안쪽)는 내 마크라서 뺀다.
    빠르게 하려고 흑백으로 먼저 후보를 고르고, 후보 자리만 색까지 비교한다."""
    import cv2

    x0, y0, x1, y1 = search_box(cfg)
    mx, my = cfg["my_position"]
    area = screen[y0:y1, x0:x1]
    gray = cv2.cvtColor(area, cv2.COLOR_BGR2GRAY)
    pre = cfg.get("gray_prefilter", 0.55)
    best = None

    def gray_match(item):
        name, tpl = item
        key = (name, tpl.shape)
        if key not in _gray_cache:
            _gray_cache[key] = _gray(tpl)
        gt, gm = _gray_cache[key]
        if gm is not None:
            r = cv2.matchTemplate(gray, gt, cv2.TM_CCOEFF_NORMED, mask=gm)
            return np.nan_to_num(r, nan=0.0, posinf=0.0, neginf=0.0)
        return cv2.matchTemplate(gray, gt, cv2.TM_CCOEFF_NORMED)

    results = list(_pool().map(gray_match, marks))
    for (name, tpl), res in zip(marks, results):
        th, tw = tpl.shape[:2]
        # 주변(7x5)에서 가장 높은 자리만 후보로
        peak = res >= cv2.dilate(res, np.ones((5, 7), np.uint8))
        ys, xs = np.nonzero((res >= pre) & peak)
        if len(xs) == 0:
            continue
        cx = x0 + xs + tw // 2
        cy = y0 + ys + th // 2
        dist = np.sqrt((cx - mx) ** 2 + (cy - my) ** 2)
        keep = (dist > cfg["ignore_radius"]) & (dist <= cfg["danger_radius"])
        for bx0, by0, bx1, by1 in cfg.get("ignore_boxes", []):
            keep &= ~((cx >= bx0) & (cx <= bx1) & (cy >= by0) & (cy <= by1))
        if best is not None:
            keep &= dist < best[1]
        if not keep.any():
            continue
        xs, ys, dist = xs[keep], ys[keep], dist[keep]
        scores = color_scores(area, tpl, xs, ys)  # 후보 자리 전부를 한 번에 색까지 비교
        ok = scores >= cfg["threshold"]
        if ok.any():
            i = int(np.argmin(np.where(ok, dist, np.inf)))
            best = (name, float(dist[i]), float(scores[i]))
    return best


_tpl_cache = {}


def color_scores(area, tpl, xs, ys):
    """여러 후보 자리의 색 일치도를 한꺼번에 계산 (cv2 TM_CCOEFF_NORMED + 마스크와 같은 값)."""
    th, tw = tpl.shape[:2]
    key = id(tpl)
    if key not in _tpl_cache:
        m = (tpl[:, :, 3] > 0) if tpl.shape[2] == 4 else np.ones((th, tw), bool)
        m = m.astype(np.float32)[:, :, None]
        t = tpl[:, :, :3].astype(np.float32)
        n = m.sum()
        tc = (t - (t * m).sum(axis=(0, 1)) / n) * m
        _tpl_cache[key] = (m, n, tc, float(np.sqrt((tc ** 2).sum())))
    m, n, tc, tnorm = _tpl_cache[key]
    oy = np.arange(th)[None, :, None]
    ox = np.arange(tw)[None, None, :]
    p = area[ys[:, None, None] + oy, xs[:, None, None] + ox].astype(np.float32)  # (N, th, tw, 3)
    pm = (p * m).sum(axis=(1, 2)) / n
    pc = (p - pm[:, None, None, :]) * m
    num = (pc * tc).sum(axis=(1, 2, 3))
    den = np.sqrt((pc ** 2).sum(axis=(1, 2, 3))) * tnorm
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(den > 1e-6, num / den, 0.0)
    return r


def find_any_mark(screen, cfg_any, cfg_pos, ignores):
    """모양과 상관없이 '마크 크기의 작고 색이 진한 그림'을 찾는다.
    내 캐릭터에서 ignore_radius~danger_radius 사이에 있는 것 중 가장 가까운 것의 (x, y, 거리)를, 없으면 None.
    ignores: 무시할 그림(자주 나오는 몬스터 등) 목록."""
    import cv2

    x0, y0, x1, y1 = search_box(cfg_pos)
    mx, my = cfg_pos["my_position"]
    area = screen[y0:y1, x0:x1]
    n = 0
    if cfg_any.get("color_blob_detect", True):  # 색 덩어리 방식 (기본 꺼짐: 주황 몬스터를 마크로 착각함)
        hsv = cv2.cvtColor(area, cv2.COLOR_BGR2HSV)
        mask = ((hsv[:, :, 1] > cfg_any["min_saturation"]) & (hsv[:, :, 2] > cfg_any["min_brightness"])).astype(np.uint8)
        mask = cv2.dilate(mask, np.ones((3, 3), np.uint8))  # 마크 안의 조각들을 한 덩어리로
        n, _, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    best = None
    if n:
        stable = _stable_candidates(screen, area, stats, n, x0, y0, cfg_any)
        for x, y, w, h in stable:
            cx, cy = x + w // 2, y + h // 2
            dist = ((cx - mx) ** 2 + (cy - my) ** 2) ** 0.5
            if not (cfg_pos["ignore_radius"] < dist <= cfg_pos["danger_radius"]) or in_ignore_box(cx, cy, cfg_pos):
                continue
            if _is_ignored(screen, x, y, w, h, ignores, cfg_any["ignore_threshold"]):
                continue
            if best is None or dist < best[2]:
                best = (cx, cy, dist)
    if cfg_any.get("color_blob_detect", True):
        _prev["screen"] = screen
    if cfg_any.get("rect_detect"):
        for x, y in _rect_candidates(area, cfg_any["rect_min_edge"]):
            cx, cy = x0 + x + 8, y0 + y + 6
            dist = ((cx - mx) ** 2 + (cy - my) ** 2) ** 0.5
            if not (cfg_pos["ignore_radius"] < dist <= cfg_pos["danger_radius"]) or in_ignore_box(cx, cy, cfg_pos):
                continue
            if _is_ignored(screen, x0 + x, y0 + y, 16, 12, ignores, cfg_any["ignore_threshold"]):
                continue
            if best is None or dist < best[2]:
                best = (cx, cy, dist)
    return best


_prev = {"screen": None}


def find_purple_doll(screen, cfg_pd, cfg_pos):
    """보라색 인형(할파스)을 색으로 찾는다. 강한 유저가 데리고 다님. 보라색 변신 유저(몸이 큼)는 반응 안 함.
    기감 바닥은 회색·갈색이라 진한 보라색이 거의 없다. 내 파란 공격 이펙트는 색이 더 푸르고 옅어서 빠진다.
    가장 가까운 것의 (x, y, 거리) 또는 None."""
    import cv2

    x0, y0, x1, y1 = search_box(cfg_pos)
    mx, my = cfg_pos["my_position"]
    hsv = cv2.cvtColor(screen[y0:y1, x0:x1], cv2.COLOR_BGR2HSV)
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    m = ((h >= cfg_pd["hue_min"]) & (h <= cfg_pd["hue_max"])
         & (s > cfg_pd["min_saturation"]) & (v > cfg_pd["min_brightness"])).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, _, st, _ = cv2.connectedComponentsWithStats(m, 8)
    big = [(x0 + st[i][0] + st[i][2] // 2, y0 + st[i][1] + st[i][3] // 2)
           for i in range(1, n) if st[i][4] >= cfg_pd.get("body_area", 100)]
    found = []
    for i in range(1, n):
        x, y, w, hh, a = st[i]
        # 인형 크기만 (보라색 변신 몸·무기처럼 큰 것은 뺌)
        if not (cfg_pd["min_area"] <= a <= cfg_pd.get("max_area", 90)
                and cfg_pd["min_size"] <= max(w, hh) <= cfg_pd.get("max_size", 16)):
            continue
        cx, cy = x0 + x + w // 2, y0 + y + hh // 2
        # 큰 보라색 덩어리(보라색 변신 유저 몸) 바로 옆 조각이면 그 유저의 일부로 보고 뺌
        if any((cx - bx) ** 2 + (cy - by) ** 2 <= cfg_pd.get("body_near", 45) ** 2 for bx, by in big):
            continue
        dist = ((cx - mx) ** 2 + (cy - my) ** 2) ** 0.5
        if not (cfg_pos["ignore_radius"] < dist <= cfg_pos["danger_radius"]) or in_ignore_box(cx, cy, cfg_pos):
            continue
        sb = cfg_pd.get("self_box")  # 내 캐릭터 몸
        if sb and sb[0] <= x0 + x and x0 + x + w <= sb[2] and sb[1] <= y0 + y and y0 + y + hh <= sb[3]:
            continue
        found.append((cx, cy, dist))
    found.sort(key=lambda f: f[2])
    # 내 인형도 보라색이면: 내 캐릭터 가까이(my_doll_radius 안) 있는 보라색은 전부 내 인형으로 보고 뺀다
    # (인형 한 마리가 머리·날개 등 여러 조각으로 잡히기도 해서 1조각만 빼면 계속 텔레포트됨)
    if cfg_pd.get("my_doll_purple"):
        found = [f for f in found if f[2] > cfg_pd.get("my_doll_radius", 150)]
    return found[0] if found else None


def _stable_candidates(screen, area, stats, n, x0, y0, cfg_any):
    """색 덩어리 중 마크 크기이고, 바로 앞 화면에서도 모양이 그대로인 것만 (x, y, w, h)로 돌려준다.
    혈맹 마크는 화면에 덧그린 그림이라 모양이 안 바뀌고, 불꽃·몬스터는 매 순간 바뀐다."""
    import cv2

    prev = _prev["screen"]
    if prev is None or prev.shape != screen.shape:
        return []
    out = []
    hsv = None
    for i in range(1, n):
        x, y, w, h, a = stats[i]
        if not (cfg_any["min_w"] <= w <= cfg_any["max_w"] and cfg_any["min_h"] <= h <= cfg_any["max_h"]):
            continue
        if a < cfg_any["min_fill"] * w * h:
            continue
        gx, gy = x0 + x, y0 + y
        patch = screen[gy:gy + h, gx:gx + w]
        if hsv is None:
            hsv = cv2.cvtColor(area, cv2.COLOR_BGR2HSV)
        hp = hsv[y:y + h, x:x + w]
        m = ((hp[:, :, 1] > cfg_any["min_saturation"]) & (hp[:, :, 2] > cfg_any["min_brightness"])).astype(np.uint8)
        if m.sum() < 10:
            continue
        r = cfg_any.get("stable_search", 10)
        sx0, sy0 = max(gx - r, 0), max(gy - r, 0)
        win = prev[sy0:gy + h + r, sx0:gx + w + r]
        if win.shape[0] < h or win.shape[1] < w:
            continue
        mm = np.repeat(m[:, :, None], 3, axis=2)
        res = cv2.matchTemplate(win, np.ascontiguousarray(patch), cv2.TM_SQDIFF, mask=mm)
        diff = (float(res.min()) / (m.sum() * 3)) ** 0.5  # 마크 부분 점 하나당 색 차이
        if diff <= cfg_any.get("stable_diff", 12):
            out.append((gx, gy, w, h))
    return out


def _rect_candidates(area, min_edge, W=16, H=12):
    """혈맹 마크 크기(16x12) 네모의 테두리 4면이 모두 주변과 뚜렷하게 다른 자리를 찾는다 (네모난 마크용)."""
    import cv2

    f = area.astype(np.float32)
    hh, ww = f.shape[:2]
    dy = np.zeros((hh, ww), np.float32)
    dy[1:] = np.abs(f[1:] - f[:-1]).sum(axis=2)
    dx = np.zeros((hh, ww), np.float32)
    dx[:, 1:] = np.abs(f[:, 1:] - f[:, :-1]).sum(axis=2)
    top = cv2.filter2D(dy, -1, np.ones((1, W), np.float32) / W, anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)
    left = cv2.filter2D(dx, -1, np.ones((H, 1), np.float32) / H, anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)
    ys, xs = hh - H - 1, ww - W - 1
    if ys <= 0 or xs <= 0:
        return []
    score = np.minimum.reduce([top[:ys, :xs], top[H:H + ys, :xs], left[:ys, :xs], left[:ys, W:W + xs]])
    yy, xx = np.nonzero(score >= min_edge)
    # 더 큰 그림(창 테두리, 아이콘 칸, 글자 상자 등)은 테두리 선이 16x12 밖으로 이어진다.
    # 마크는 딱 16x12에서 끝나므로, 모서리 바깥 4칸으로 선이 이어지면 버린다.
    e = 4
    eh = cv2.filter2D(dy, -1, np.ones((1, e), np.float32) / e, anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)
    ev = cv2.filter2D(dx, -1, np.ones((e, 1), np.float32) / e, anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)
    out = []
    for x, y in zip(xx.tolist(), yy.tolist()):
        if x < e or y < e or x + W + e >= ww or y + H + e >= hh:
            continue
        ext = max(eh[y, x - e], eh[y, x + W], eh[y + H, x - e], eh[y + H, x + W],
                  ev[y - e, x], ev[y + H, x], ev[y - e, x + W], ev[y + H, x + W])
        if ext < score[y, x] * 0.6:
            out.append((x, y))
    return out


def _is_ignored(screen, x, y, w, h, ignores, threshold):
    import cv2

    for _, tpl in ignores:
        th, tw = tpl.shape[:2]
        pad = 8
        ax0, ay0 = max(x - pad - tw, 0), max(y - pad - th, 0)
        win = screen[ay0:y + h + pad + th, ax0:x + w + pad + tw]
        if win.shape[0] < th or win.shape[1] < tw:
            continue
        if match(win, tpl).max() >= threshold:
            return True
    return False


def in_ignore_box(x, y, cfg_pos):
    """(x, y)가 무시 구역(내 캐릭터 옆 경험치·아데나 글자 등) 안이면 True."""
    for bx0, by0, bx1, by1 in cfg_pos.get("ignore_boxes", []):
        if bx0 <= x <= bx1 and by0 <= y <= by1:
            return True
    return False


def buff_score(screen, icon, cfg_buff):
    """위쪽 버프 줄에서 버프 아이콘과 가장 닮은 정도(0~1). 높으면 버프가 걸려 있는 것."""
    import cv2

    x0, y0, x1, y1 = cfg_buff["bar_region"]
    return float(cv2.matchTemplate(screen[y0:y1, x0:x1], icon, cv2.TM_CCOEFF_NORMED).max())


def buff_bar_visible(screen, cfg_buff):
    """버프 줄이 제대로 보이는지 (텔레포트·로딩 중 검은 화면이면 False). 이때는 버프 판단을 하지 않는다."""
    x0, y0, x1, y1 = cfg_buff["bar_region"]
    bar = screen[y0:y1, x0:x1]
    return float(bar.mean()) > 35 and float(bar.std()) > 20

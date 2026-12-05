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

    import cv2

    marks = []
    for path in sorted(glob.glob(os.path.join(folder, "*.png"))):
        img = cv2.imread(path, cv2.IMREAD_COLOR)
        if img is not None:
            marks.append((os.path.basename(path), img))
    return marks


def find_clan_mark(screen, marks, cfg):
    """화면(내 캐릭터 주변 제외)에서 등록된 혈맹 마크가 보이면 (파일이름, 일치도), 없으면 None."""
    import cv2

    x0, y0, x1, y1 = cfg["region"]
    area = screen[y0:y1, x0:x1].copy()
    ix0, iy0, ix1, iy1 = cfg["ignore_box_around_center"]
    area[max(iy0 - y0, 0):max(iy1 - y0, 0), max(ix0 - x0, 0):max(ix1 - x0, 0)] = 0
    for name, tpl in marks:
        res = cv2.matchTemplate(area, tpl, cv2.TM_CCOEFF_NORMED)
        score = float(res.max())
        if score >= cfg["threshold"]:
            return name, score
    return None

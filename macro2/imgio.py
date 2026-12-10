"""한글이 들어간 폴더 경로에서도 사진을 읽고 쓸 수 있게 하는 함수 (cv2.imread/imwrite는 한글 경로에서 실패함)."""
import os

import cv2
import numpy as np


def imread(path, keep_alpha=False):
    try:
        data = np.fromfile(path, dtype=np.uint8)
    except OSError:
        return None
    if not data.size:
        return None
    img = cv2.imdecode(data, cv2.IMREAD_UNCHANGED if keep_alpha else cv2.IMREAD_COLOR)
    if keep_alpha and img is not None and img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    return img


def imwrite(path, img):
    ok, buf = cv2.imencode(os.path.splitext(path)[1] or ".png", img)
    if not ok:
        raise IOError(f"사진 저장 실패: {path}")
    buf.tofile(path)
    return True

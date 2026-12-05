"""버튼 사진 찾기 (OpenCV 템플릿 매칭)."""
import cv2


def load_template(path):
    img = cv2.imread(path, cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"버튼 사진을 찾을 수 없습니다: {path}")
    return img


def find(screen, template, threshold):
    """screen 안에서 template을 찾으면 그 가운데 좌표 (x, y)와 점수를, 없으면 (None, 점수)를 돌려준다."""
    res = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
    _, score, _, (x, y) = cv2.minMaxLoc(res)
    if score < threshold:
        return None, score
    h, w = template.shape[:2]
    return (x + w // 2, y + h // 2), score

"""등록된 혈맹 마크를 크게 확대해서 한 장(marks_list.png)으로 보여 준다."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2
import numpy as np

import detect
import imgio

folder = sys.argv[1] if len(sys.argv) > 1 else "templates/clans"
out = sys.argv[2] if len(sys.argv) > 2 else "marks_list.png"
marks = detect.load_clan_marks(folder)
Z, COLS, CW, CH = 8, 5, 170, 140
rows = max(1, (len(marks) + COLS - 1) // COLS)
sheet = np.full((rows * CH + 40, COLS * CW, 3), 40, np.uint8)
cv2.putText(sheet, f"{folder}  ({len(marks)})", (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
for i, (name, img) in enumerate(marks):
    r, c = divmod(i, COLS)
    if img.ndim == 3 and img.shape[2] == 4:  # 투명 부분은 회색으로
        a = img[:, :, 3:] > 0
        img = np.where(a, img[:, :, :3], np.uint8(90))
    big = cv2.resize(img, None, fx=Z, fy=Z, interpolation=cv2.INTER_NEAREST)
    h, w = big.shape[:2]
    x, y = c * CW + (CW - w) // 2, 40 + r * CH + 8
    sheet[y:y + h, x:x + w] = big
    cv2.putText(sheet, f"{i + 1}. {name[:-4]}", (c * CW + 8, 40 + r * CH + CH - 12),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
imgio.imwrite(out, sheet)
print(f"{out} 저장 (마크 {len(marks)}개)")

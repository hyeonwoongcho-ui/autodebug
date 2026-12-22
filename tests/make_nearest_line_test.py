# 시험용: '가장 가까운 선 하나에서 이어지는 네모' 방식 (python tests/make_nearest_line_test.py tests/data/nearest_line.pdf)
# 1 = 숫자와 왼쪽 변 사이를 세로 전선이 지나감 (전선이 네모 위·아래 변을 가로지름) → 찾음 (네모가 전선에서 잘려 조금 작게 잡힘)
# 2 = 네모 안을 가로 전선이 가로지름 (양옆 변에 닿음) → 찾음
# 3 = 숫자 바로 옆에 네모 변에 닿지 않는 짧은 선 → 그 선이 가장 가까워서 못 찾음
import sys
import pymupdf
doc = pymupdf.open(); page = doc.new_page(width=841.89, height=595.28)
xs = [431.04, 451, 501, 661, 711, 741, 808.21]
hdr = ["No.", "Type", "Specification", "Maker", "Q'ty", "Remark"]
y1, rh = 506.69, 9.25
ys = [y1 - rh * k for k in range(5)]
for x in xs: page.draw_line((x, ys[-1]), (x, y1), width=0.5)
for y in ys: page.draw_line((xs[0], y), (xs[-1], y), width=0.5)
def row_text(r, vals):
    for i, v in enumerate(vals): page.insert_text((xs[i] + 1.5, ys[r] - 2.2), v, fontsize=5.5)
row_text(0, hdr)
for k in range(1, 4): row_text(k, [str(k), "T", f"PART-{k}", "", "1", ""])
page.draw_rect(pymupdf.Rect(460, 50, 480, 66), width=0.6); page.insert_text((468, 61), "1", fontsize=8)
page.draw_line((464, 30), (464, 90), width=0.4)
page.draw_rect(pymupdf.Rect(520, 50, 540, 66), width=0.6); page.insert_text((528, 61), "2", fontsize=8)
page.draw_line((500, 62), (560, 62), width=0.4)
page.draw_rect(pymupdf.Rect(580, 50, 600, 66), width=0.6); page.insert_text((588, 61), "3", fontsize=8)
page.draw_line((585, 54), (585, 62), width=0.4)
doc.save(sys.argv[1])

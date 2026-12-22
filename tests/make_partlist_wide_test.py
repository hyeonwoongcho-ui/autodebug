# 시험용: part list 표가 찍은 좌표(x 431.04~808.21)보다 왼쪽으로 40pt 더 넓은 도면
# (python tests/make_partlist_wide_test.py tests/data/partlist_wide.pdf) → 표 왼쪽 끝 391.04 를 잡아야 함
import sys
import pymupdf
doc = pymupdf.open(); page = doc.new_page(width=841.89, height=595.28)
xs = [391.04, 431.04, 451, 501, 661, 711, 741, 808.21]
hdr = ["Item", "No.", "Type", "Specification", "Maker", "Q'ty", "Remark"]
y1, rh = 506.69, 9.25
ys = [y1 - rh * k for k in range(6)]
for x in xs: page.draw_line((x, ys[-1]), (x, y1), width=0.5)
for y in ys: page.draw_line((xs[0], y), (xs[-1], y), width=0.5)
def row_text(r, vals):
    for i, v in enumerate(vals): page.insert_text((xs[i] + 1.5, ys[r] - 2.2), v, fontsize=5.5)
row_text(0, hdr)
for k in range(1, 5): row_text(k, [f"IT-{k}", str(k), "T", f"PART-{k}", "", "1", ""])
for k in range(1, 5):
    r = pymupdf.Rect(440 + 30 * k, 60, 452 + 30 * k, 72); page.draw_rect(r, width=0.6)
    page.insert_text((r.x0 + 3.8, r.y0 + 9.5), str(k), fontsize=8)
doc.save(sys.argv[1])

# 시험용: 묶인 번호(서로 맞닿은 번호 네모) 도면 (python tests/make_arrow_bundle_test.py tests/data/arrow_bundle.pdf)
# [1][2][3] 묶음 + 3 쪽에서 나가는 화살표 하나 → 1, 2, 3 모두 통과
# [4][5] 묶음 + 화살표 없음 → 4, 5 없음 / 6 = 혼자 있는 네모 + 화살표 → 통과
import sys
import pymupdf
doc = pymupdf.open(); page = doc.new_page(width=841.89, height=595.28)
xs = [431.04, 451, 501, 661, 711, 741, 808.21]
hdr = ["No.", "Type", "Specification", "Maker", "Q'ty", "Remark"]
items = [("HOOD", "PART-A"), ("INSERT", "PART-B"), ("CONTACT", "PART-C"), ("GLAND", "PART-D"), ("SEAL", "PART-E"), ("WIRE", "PART-F")]
y1, rh = 506.69, 9.25
ys = [y1 - rh * k for k in range(len(items) + 2)]
for x in xs: page.draw_line((x, ys[-1]), (x, y1), width=0.5)
for y in ys: page.draw_line((xs[0], y), (xs[-1], y), width=0.5)
def row_text(r, vals):
    for i, v in enumerate(vals): page.insert_text((xs[i] + 1.5, ys[r] - 2.2), v, fontsize=5.5)
row_text(0, hdr)
for k, (t, s) in enumerate(items, 1): row_text(k, [str(k), t, s, "", "1", ""])
P = pymupdf.Point
def nbox(x, y, n):
    page.draw_rect(pymupdf.Rect(x, y, x + 12, y + 12), width=0.6); page.insert_text((x + 3.8, y + 9.5), n, fontsize=8)
def filled(tail, tip, L=5.0, W=2.2):
    d = (P(tip) - P(tail)); d = d / abs(d); n = P(-d.y, d.x); base = P(tip) - d * L
    page.draw_line(tail, base, width=0.4)
    page.draw_polyline([P(tip), base + n * W, base - n * W, P(tip)], color=None, fill=(0, 0, 0), closePath=True, width=0)
for i, n in enumerate("123"): nbox(460 + 12 * i, 60, n)          # 맞닿은 묶음 1-2-3
filled((496, 66), (560, 100)); page.draw_rect(pymupdf.Rect(560, 98, 600, 112), width=0.8)
for i, n in enumerate("45"): nbox(460 + 12 * i, 160, n)          # 맞닿은 묶음 4-5, 화살표 없음
nbox(460, 250, "6"); filled((472, 256), (540, 280)); page.draw_rect(pymupdf.Rect(540, 278, 580, 292), width=0.8)
doc.save(sys.argv[1])

# 시험용: 벡터(그리기 명령)로는 못 읽고 픽셀로는 보이는 번호 네모 (python tests/make_pixel_box_test.py tests/data/pixel_boxes.pdf)
# 1 = 보통 네모 / 2 = 네 변을 곡선 명령으로 저장한 직선 / 3 = 네 변을 두께 2.5pt 채운 사각형으로 그림
# 4 = 위·아래 변이 살짝(1.8pt) 기운 네모 / 5 = 둥근 모서리(반지름 2pt) / 6 = 한 변에 2pt 틈 (진짜 끊김 → 못 찾아야 함)
# 7 = 빨간 선 네모 / 8 = 아주 얇은 선(0.1pt) 네모
import sys
import pymupdf
doc = pymupdf.open(); page = doc.new_page(width=841.89, height=595.28)
xs = [431.04, 451, 501, 661, 711, 741, 808.21]
hdr = ["No.", "Type", "Specification", "Maker", "Q'ty", "Remark"]
items = [(c, f"PART-{c}") for c in "ABCDEFGH"]
y1, rh = 506.69, 9.25
ys = [y1 - rh * k for k in range(len(items) + 2)]
for x in xs: page.draw_line((x, ys[-1]), (x, y1), width=0.5)
for y in ys: page.draw_line((xs[0], y), (xs[-1], y), width=0.5)
def row_text(r, vals):
    for i, v in enumerate(vals): page.insert_text((xs[i] + 1.5, ys[r] - 2.2), v, fontsize=5.5)
row_text(0, hdr)
for k, (t, s) in enumerate(items, 1): row_text(k, [str(k), t, s, "", "1", ""])
P = pymupdf.Point
def num(r, n): page.insert_text((r.x0 + (r.width - 4.4) / 2, r.y0 + r.height / 2 + 2.9), n, fontsize=8)
# 1 보통
r = pymupdf.Rect(460, 50, 474, 64); page.draw_rect(r, width=0.6); num(r, "1")
# 2 곡선 명령으로 저장한 직선
r = pymupdf.Rect(500, 50, 514, 64); sh = page.new_shape()
for a, b in ((r.tl, r.tr), (r.tr, r.br), (r.br, r.bl), (r.bl, r.tl)):
    sh.draw_bezier(a, a + (b - a) / 3, a + (b - a) * 2 / 3, b)
sh.finish(width=0.6, closePath=False); sh.commit(); num(r, "2")
# 3 두께 2.5pt 채운 사각형 네 개
r = pymupdf.Rect(540, 50, 556, 66); t = 2.5
for q in (pymupdf.Rect(r.x0, r.y0, r.x1, r.y0 + t), pymupdf.Rect(r.x0, r.y1 - t, r.x1, r.y1),
          pymupdf.Rect(r.x0, r.y0, r.x0 + t, r.y1), pymupdf.Rect(r.x1 - t, r.y0, r.x1, r.y1)):
    page.draw_rect(q, color=None, fill=(0, 0, 0), width=0)
num(r, "3")
# 4 살짝 기운 위·아래 변 (1.8pt)
x0, x1, ya, yb = 580, 620, 50, 64
page.draw_polyline([P(x0, ya + 1.8), P(x1, ya), P(x1, yb), P(x0, yb + 1.8), P(x0, ya + 1.8)], width=0.6)
page.insert_text((597.8, 62), "4", fontsize=8)
# 5 둥근 모서리
r = pymupdf.Rect(640, 50, 654, 64); page.draw_rect(r, width=0.6, radius=0.15); num(r, "5")
# 6 한 변에 2pt 틈
r = pymupdf.Rect(680, 50, 694, 64)
page.draw_line(r.tl, r.tr, width=0.6); page.draw_line(r.tr, r.br, width=0.6); page.draw_line(r.bl, r.br, width=0.6)
page.draw_line(r.tl, (r.x0, 56), width=0.6); page.draw_line((r.x0, 58), r.bl, width=0.6); num(r, "6")
# 7 빨간 선
r = pymupdf.Rect(460, 100, 474, 114); page.draw_rect(r, color=(0.9, 0.1, 0.1), width=0.6); num(r, "7")
# 8 아주 얇은 선
r = pymupdf.Rect(500, 100, 514, 114); page.draw_rect(r, width=0.1); num(r, "8")
doc.save(sys.argv[1])

# 시험용: 화살표에 연결된 번호가 든 도면 (python tests/make_arrow_test.py tests/data/arrows.pdf)
# 1 = 글자 + 직선 지시선 + 채운 삼각형 화살촉        2 = 네모 안 숫자 + 비스듬한 지시선 + V자 화살촉
# 3 = 동그라미 안 숫자 + 꺾인 지시선 + 채운 화살촉    4 = 지시선·꺾임·V자 날개가 한 그림(path)으로 그려진 화살표
# 5 = 숫자에 선은 닿지만 화살촉 없음 → 연결 안 됨     6 = 화살표 끝이 22pt 떨어져 있음 → 연결 안 됨
# 7, 8 = 나란히 있는 숫자, 화살표 끝은 8 에 더 가까움 → 8 만 연결, 7 은 "다른 숫자에 연결됨"
# 9 = 화살표에 연결됐지만 part list 에 없는 번호      120 = 양쪽 화살표 치수선 가운데 치수 → 번호로 보면 안 됨
import math, sys
import pymupdf

doc = pymupdf.open(); page = doc.new_page(width=841.89, height=595.28)
xs = [431.04, 451, 501, 661, 711, 741, 808.21]
hdr = ["No.", "Type", "Specification", "Maker", "Q'ty", "Remark"]
items = [("A", "PART-A"), ("B", "PART-B"), ("C", "PART-C"), ("D", "PART-D"), ("E", "PART-E"), ("F", "PART-F"), ("G", "PART-G"), ("H", "PART-H")]
y1, rh = 506.69, 9.25
ys = [y1 - rh * k for k in range(len(items) + 2)]
for x in xs: page.draw_line((x, ys[-1]), (x, y1), width=0.5)
for y in ys: page.draw_line((xs[0], y), (xs[-1], y), width=0.5)
def row_text(r, vals):
    for i, v in enumerate(vals): page.insert_text((xs[i] + 1.5, ys[r] - 2.2), v, fontsize=5.5)
row_text(0, hdr)
for k, (t, s) in enumerate(items, 1): row_text(k, [str(k), t, s, "", "1", ""])

P = pymupdf.Point
def txt(x, y, t, fs=8): page.insert_text((x, y), t, fontsize=fs)
def head_pts(tail, tip, L=5.0, W=2.2):
    d = (P(tip) - P(tail)); d = d / abs(d); n = P(-d.y, d.x)
    base = P(tip) - d * L
    return base + n * W, base - n * W, base
def filled(tail, tip):
    a, b, base = head_pts(tail, tip)
    page.draw_line(tail, base, width=0.4)
    page.draw_polyline([P(tip), a, b, P(tip)], color=None, fill=(0, 0, 0), closePath=True, width=0)
def vhead(tail, tip):
    a, b, _ = head_pts(tail, tip)
    page.draw_line(tail, tip, width=0.4); page.draw_line(tip, a, width=0.4); page.draw_line(tip, b, width=0.4)
def part(r): page.draw_rect(pymupdf.Rect(r), width=0.8)

# 1 글자 + 채운 삼각형
txt(450, 63, "1"); filled((456, 60), (520, 90)); part((520, 88, 560, 104))
# 2 네모 안 + V자
page.draw_rect(pymupdf.Rect(450, 110, 462, 122), width=0.6); txt(453.8, 119.5, "2"); vhead((462, 116), (530, 140)); part((530, 138, 570, 150))
# 3 동그라미 안 + 꺾인 지시선 + 채운
page.draw_circle((456, 170), 7, width=0.6); txt(453.8, 173, "3")
page.draw_line((463, 170), (490, 170), width=0.4); filled((490, 170), (520, 195)); part((520, 193, 560, 205))
# 4 한 path 로 그린 화살표 (지시선 + 꺾임 + V자 날개)
txt(450, 231, "4")
sh = page.new_shape(); a, b, _ = head_pts((490, 228), (530, 250))
sh.draw_line((456, 228), (490, 228)); sh.draw_line((490, 228), (530, 250)); sh.draw_line((530, 250), a); sh.draw_line((530, 250), b)
sh.finish(width=0.4); sh.commit(); part((530, 248, 570, 260))
# 5 선은 닿지만 화살촉 없음
txt(450, 271, "5"); page.draw_line((456, 268), (530, 285), width=0.4); part((530, 283, 570, 295))
# 6 화살표 끝이 멀리 (22pt)
txt(450, 313, "6"); filled((477, 310), (530, 330)); part((530, 328, 570, 340))
# 7, 8 나란히, 화살표 끝은 8 쪽
txt(600, 63, "7"); txt(612, 63, "8"); filled((614, 66), (650, 100)); part((650, 98, 690, 110))
# 9 part list 에 없는 번호
txt(700, 63, "9"); filled((706, 60), (760, 90)); part((760, 88, 790, 104))
# 치수선 120 (양쪽 화살촉)
page.draw_line((650, 200), (750, 200), width=0.4)
for tail, tip in (((660, 200), (650, 200)), ((740, 200), (750, 200))):
    a, b, _ = head_pts(tail, tip); page.draw_polyline([P(tip), a, b, P(tip)], color=None, fill=(0, 0, 0), closePath=True, width=0)
page.draw_line((650, 195), (650, 215), width=0.3); page.draw_line((750, 195), (750, 215), width=0.3)
txt(693, 197, "120")
doc.save(sys.argv[1])

"""시험용: designation 표 + circuit diagram 네모가 있는 도면 (python tests/make_regions_test.py tests/data/sample.pdf tests/data/regions.pdf)"""
import pymupdf, sys, runpy
src = sys.argv[1]; out = sys.argv[2]
doc = pymupdf.open(src); p = doc[0]
p.draw_rect(pymupdf.Rect(20, 15, 822, 585), width=1.0)                    # 도면 테두리
cd = pymupdf.Rect(38.9, 25.7, 419.7, 460.0); p.draw_rect(cd, width=0.8)  # circuit diagram 네모
p.insert_text((45, 40), "CIRCUIT DIAGRAM", fontsize=8)
for y in (120, 180, 240): p.draw_line((60, y), (300, y), width=0.5)        # 안쪽 전선(가로)
p.draw_line((150, 380), (150, 460), width=0.5)                             # 밑변에 닿는 전선(세로)
p.draw_line((60, 300), (290, 300), width=0.5)
# designation 표: 제목 줄 y 497.44~506.69, 위로 2행
xs = [34.26, 80, 200, 300, 405.59]; ys = [506.69, 497.44, 488.19, 478.94]
for x in xs: p.draw_line((x, ys[-1]), (x, ys[0]), width=0.5)
for y in ys: p.draw_line((xs[0], y), (xs[-1], y), width=0.5)
for i, t in enumerate(["NO.", "DESIGNATION", "FROM", "TO"]): p.insert_text((xs[i] + 2, ys[0] - 2.2), t, fontsize=5.5)
for r, vals in enumerate([["1", "SIG-A", "PUMP", "CTRL"], ["2", "SIG-B", "PUMP", "CTRL"]], 1):
    for i, t in enumerate(vals): p.insert_text((xs[i] + 2, ys[r] - 2.2), t, fontsize=5.5)
doc.save(out)

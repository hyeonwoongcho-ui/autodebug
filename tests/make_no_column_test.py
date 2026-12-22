# 시험용: 번호 열 고르기 (python tests/make_no_column_test.py tests/data/no_col_seq.pdf tests/data/no_col_none.pdf)
# no_col_seq : 제목이 'Qty' 'Part' 처럼 NO 가 없는 표, 두 번째 열에 1, 2, 3, 4 → 그 열을 번호 열로
# no_col_none: No 열이 잘린 것처럼 Type 부터 시작하는 표 → '번호 열을 못 찾음'
import sys
import pymupdf


def make(path, xs, hdr, rows, boxes):
    doc = pymupdf.open(); page = doc.new_page(width=841.89, height=595.28)
    y1, rh = 506.69, 9.25
    ys = [y1 - rh * k for k in range(len(rows) + 2)]
    for x in xs: page.draw_line((x, ys[-1]), (x, y1), width=0.5)
    for y in ys: page.draw_line((xs[0], y), (xs[-1], y), width=0.5)
    def row_text(r, vals):
        for i, v in enumerate(vals): page.insert_text((xs[i] + 1.5, ys[r] - 2.2), v, fontsize=5.5)
    row_text(0, hdr)
    for k, vals in enumerate(rows, 1): row_text(k, vals)
    for k, n in enumerate(boxes):
        r = pymupdf.Rect(470 + 30 * k, 60, 482 + 30 * k, 72); page.draw_rect(r, width=0.6)
        page.insert_text((r.x0 + 3.8, r.y0 + 9.5), n, fontsize=8)
    doc.save(path)


xs = [431.04, 471, 501, 661, 711, 808.21]
make(sys.argv[1], xs, ["Type", "Code", "Specification", "Maker", "Q'ty"],
     [["HOOD", str(k), f"PART-{k}", "", "2"] for k in range(1, 5)], ["1", "2", "3", "4"])
make(sys.argv[2], xs, ["Type", "Spec", "Maker", "Q'ty", "Remark"],
     [["HOOD", f"PART-{k}", "", "2", ""] for k in range(1, 5)], ["1", "2", "3", "4"])

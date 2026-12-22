"""
확인용 그림: 프로그램이 PDF 에서 '읽은 선'을 종류별 색으로 보여준다
-------------------------------------------------------------------
눈에는 끊김 없는 네모인데 프로그램이 못 찾을 때, 어느 변을 선으로 읽었고 어느 변을 못 읽었는지 바로 보이게 한다.

  하늘색: 픽셀로 읽은 가로·세로선 — 번호 네모 찾기에 쓰는 선 (페이지를 그림으로 그려 눈에 보이는 줄)
  파랑  : 그리기 명령의 가로·세로선 — 표(part list, designation)·도면 영역 찾기에 쓰는 선 (가까운 선끼리 합친 뒤)
  초록  : 비스듬한 선 — 네모·표 찾기에는 안 씀 (아주 살짝 기운 선도 여기 나옴)
  주황  : 곡선 — 네모·표 찾기에는 안 씀 (CAD 가 직선을 곡선 명령으로 저장한 경우도 여기 나옴)
  보라  : 테두리 없이 채운 도형 (두께 2pt 넘는 것) — 선으로 안 읽음
  회색  : 그림(이미지) — 안에 그려진 선은 안 읽음
  선이 아예 안 그려진 곳 = PDF 에 그리기 명령이 없거나(글자를 선으로 바꾼 것 포함) 위 어느 것도 아닌 곳

python harness_check.py lines 도면.pdf [결과.png] [쪽번호]  → 확인용 그림 PNG 저장
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field

import pymupdf

from partlist import LINE_THICKNESS, LINE_TOL, _merge, vector_segments

COLORS = {
    "px": "#15aabf",        # 하늘색: 픽셀로 읽은 선 (번호 네모 찾기에 씀)
    "hv": "#1c7ed6",        # 파랑
    "diag": "#2f9e44",      # 초록
    "curve": "#f08c00",     # 주황
    "fill": "#ae3ec9",      # 보라
    "image": "#868e96",     # 회색
}
LEGEND = ("하늘색(굵게): 픽셀로 읽은 선 — 번호 네모 찾기에 씀 / 파랑(가늘게): 그리기 명령 가로·세로선 — part list·designation 표와 도면 영역 찾기에 씀 / "
          "초록: 비스듬한 선 / 주황: 곡선 / 보라: 테두리 없는 채운 도형 / 회색: 그림 / "
          "하늘색이 안 덮인 변: 번호 네모 찾기에서 선이 없다고 보는 곳")
MAX_LINES = 60000           # 화면에 그릴 최대 선 수 (너무 많으면 화면이 느려짐)


@dataclass
class ReadLines:
    lines: list = field(default_factory=list)     # [(kind, [Point, ...])]  kind: hv/diag/curve
    rects: list = field(default_factory=list)     # [(kind, Rect)]          kind: fill/image
    counts: dict = field(default_factory=dict)
    truncated: bool = False


def _bezier(p0, p1, p2, p3, n=8):
    pts = []
    for i in range(n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3
        pts.append(pymupdf.Point(a * p0.x + b * p1.x + c * p2.x + d * p3.x, a * p0.y + b * p1.y + c * p2.y + d * p3.y))
    return pts


def read_lines(page: pymupdf.Page) -> ReadLines:
    out = ReadLines()
    # 1) 네모·표에 쓰는 가로·세로선: 실제 검토에 쓰는 것과 똑같이 읽고 합친다
    H, V = vector_segments(page)
    for y, ivs in _merge(H):
        for a, b in ivs:
            out.lines.append(("hv", [pymupdf.Point(a, y), pymupdf.Point(b, y)]))
    for x, ivs in _merge(V):
        for a, b in ivs:
            out.lines.append(("hv", [pymupdf.Point(x, a), pymupdf.Point(x, b)]))
    # 1-1) 픽셀로 읽은 선 (번호 네모 찾기에 씀)
    try:
        from pixellines import pixel_segments
        PH, PV = pixel_segments(page)
        px = []
        for y, ivs in _merge(PH):
            for a, b in ivs:
                px.append(("px", [pymupdf.Point(a, y), pymupdf.Point(b, y)]))
        for x, ivs in _merge(PV):
            for a, b in ivs:
                px.append(("px", [pymupdf.Point(x, a), pymupdf.Point(x, b)]))
        out.lines = px + out.lines                     # 굵은 하늘색을 먼저(아래에) 그림
    except Exception:
        pass
    # 2) 그 밖의 선: 비스듬한 선, 곡선, 테두리 없는 채운 도형
    for d in page.get_drawings():
        typ = d.get("type") or ""
        stroked = "s" in typ
        for it in d["items"]:
            op = it[0]
            if op == "l":
                p, q = it[1], it[2]
                if abs(p.y - q.y) > LINE_TOL and abs(p.x - q.x) > LINE_TOL:
                    out.lines.append(("diag", [p, q]))
            elif op == "c":
                out.lines.append(("curve", _bezier(it[1], it[2], it[3], it[4])))
            elif op == "qu" and stroked:
                q = it[1]
                for a, b in ((q.ul, q.ur), (q.ur, q.lr), (q.lr, q.ll), (q.ll, q.ul)):
                    if abs(a.y - b.y) > LINE_TOL and abs(a.x - b.x) > LINE_TOL:
                        out.lines.append(("diag", [a, b]))
        r = pymupdf.Rect(d["rect"])
        if "f" in typ and not stroked and r.width > LINE_THICKNESS and r.height > LINE_THICKNESS:
            out.rects.append(("fill", r))
    # 3) 그림
    try:
        for info in page.get_image_info():
            out.rects.append(("image", pymupdf.Rect(info["bbox"])))
    except Exception:
        pass
    for kind, _ in out.lines + out.rects:
        out.counts[kind] = out.counts.get(kind, 0) + 1
    if len(out.lines) > MAX_LINES:
        out.lines = out.lines[:MAX_LINES]
        out.truncated = True
    return out


def summary(rl: ReadLines) -> str:
    c = rl.counts
    s = (f"읽은 선: 픽셀 {c.get('px', 0)}개, 그리기 명령 가로·세로 {c.get('hv', 0)}개, 비스듬한 선 {c.get('diag', 0)}개, 곡선 {c.get('curve', 0)}개, "
         f"채운 도형 {c.get('fill', 0)}개, 그림 {c.get('image', 0)}개")
    if rl.truncated:
        s += f" (선이 많아 {MAX_LINES}개까지만 표시)"
    return s


def _rgb(hexcolor):
    h = hexcolor.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def save_png(page: pymupdf.Page, path: str, zoom: float = 3.0, clip=None) -> ReadLines:
    """원래 도면을 흐리게 깔고, 읽은 선을 색으로 그린 PNG 를 저장."""
    rl = read_lines(page)
    doc = pymupdf.open()
    newp = doc.new_page(width=page.rect.width, height=page.rect.height)
    newp.show_pdf_page(newp.rect, page.parent, page.number)
    sh = newp.new_shape()
    sh.draw_rect(newp.rect)
    sh.finish(color=None, fill=(1, 1, 1), fill_opacity=0.65)
    m = page.rotation_matrix
    for kind, rect in rl.rects:
        sh.draw_rect(pymupdf.Rect(rect) * m)
        sh.finish(color=_rgb(COLORS[kind]), width=0.6, dashes="[2] 0" if kind == "image" else None)
    for kind, pts in rl.lines:
        sh.draw_polyline([p * m for p in pts])
        sh.finish(color=_rgb(COLORS[kind]), width=1.4 if kind == "px" else 0.5, closePath=False)
    sh.commit()
    pix = newp.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip)
    pix.save(path)
    return rl


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    src = argv[0]
    out = argv[1] if len(argv) > 1 else src.rsplit(".", 1)[0] + "_읽은선.png"
    pno = int(argv[2]) - 1 if len(argv) > 2 else 0
    doc = pymupdf.open(src)
    rl = save_png(doc[pno], out)
    print(summary(rl))
    print(LEGEND)
    print(f"저장: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

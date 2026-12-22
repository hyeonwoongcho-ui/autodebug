"""
픽셀로 선 읽기 (번호 네모 찾기용)
---------------------------------
PDF 그리기 명령을 해석하지 않고, 페이지를 그림으로 그린 뒤 '눈에 보이는 검은 줄'을 선으로 읽는다.
그래서 직선을 곡선 명령으로 저장했거나, 변을 채운 도형으로 그렸거나, 선이 아주 살짝 기울었어도
눈에 끊김 없이 보이면 선으로 잡힌다.

동작 원리
  1. 페이지를 복사해서 글자만 지운다 (숫자 획이 선으로 잡히지 않게). 선·도형·그림은 그대로 둔다.
  2. 찾을 영역을 PIXEL_ZOOM 배율(4 = 288 dpi)로, 계단 현상 없이(안티에일리어싱 끔) 회색조 그림으로 그린다.
     아주 얇은 선도 최소 1픽셀로 그려지게 한다.
  3. 픽셀 줄마다 PIXEL_DARK 보다 어두운 픽셀이 PIXEL_MIN_LEN 이상 이어진 곳 중, 그 픽셀 절반 이상이
     세로로 PIXEL_MAX_THICK 이하로만 이어진(= 가로로 누운 가는 선) 것을 가로선으로 뽑는다.
     세로 막대의 가로 단면, 칠한 면은 빠진다. 세로선도 같은 방식(가로·세로를 바꿔서).
     두꺼운 선은 여러 줄로 잡힌 뒤 위치가 가까운 것끼리 합쳐지고, 살짝 기운 선은 계단처럼 잡혀 한 줄로 합쳐진다.
  4. 이렇게 뽑은 가로·세로선을 기존 번호 네모 찾기(numberbox)에 그대로 넘긴다.
  - 숫자는 지금처럼 PDF 글자 층에서 읽는다 (픽셀에서 숫자를 읽지 않음, OCR 없음).
"""
from __future__ import annotations

import numpy as np
import pymupdf

PIXEL_ZOOM = 4.0          # 렌더링 배율 (4 = 288 dpi). 1픽셀 = 0.25pt
PIXEL_MIN_LEN = 2.0       # 이보다 짧은 검은 줄은 선으로 보지 않음 (pt). 숫자 칸 한 변보다 짧아야 함
PIXEL_DARK = 0xA0         # 이보다 어두운(0=검정, 255=흰색) 픽셀을 선으로 봄 — 색 있는 선도 잡히게 조금 밝게
PIXEL_MARGIN = 20.0       # 찾을 영역보다 이만큼 넓게 그림 (영역 가장자리에 걸친 네모용, pt)
PIXEL_MAX_THICK = 4.0     # 선 두께 최대 (pt). 이보다 두꺼운 검은 덩어리(세로 굵은 막대, 칠한 면)는
                          # 가로선으로 보지 않는다 — 세로 막대의 가로 단면이 가로선으로 잘못 잡히지 않게


def _page_without_text(page: pymupdf.Page):
    """글자만 지운 페이지 복사본 (doc, page). 선·도형·그림은 그대로."""
    tmp = pymupdf.open()
    tmp.insert_pdf(page.parent, from_page=page.number, to_page=page.number)
    tp = tmp[0]
    words = tp.get_text("words")
    if words:
        for w in words:
            tp.add_redact_annot(pymupdf.Rect(w[:4]))
        tp.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                            graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                            text=pymupdf.PDF_REDACT_TEXT_REMOVE)
    return tmp, tp


def pixel_segments(page: pymupdf.Page, area=None, zoom: float = PIXEL_ZOOM):
    """
    area(원본 페이지 좌표, 없으면 페이지 전체) 안에서 눈에 보이는 가로선 (y, x0, x1) / 세로선 (x, y0, y1) 목록.
    좌표는 PyMuPDF 원본 페이지 좌표(회전 전).
    """
    tmp, tp = _page_without_text(page)
    try:
        rot, derot = tp.rotation_matrix, tp.derotation_matrix
        if area is None:
            clip = tp.rect
        else:
            a = pymupdf.Rect(area) + (-PIXEL_MARGIN, -PIXEL_MARGIN, PIXEL_MARGIN, PIXEL_MARGIN)
            clip = (a * rot).normalize() & tp.rect
        old = pymupdf.TOOLS.show_aa_level()
        pymupdf.TOOLS.set_aa_level(0)                       # 계단 현상 없이: 선이 회색으로 흐려지지 않게
        try:
            if hasattr(pymupdf.TOOLS, "set_graphics_min_line_width"):
                pymupdf.TOOLS.set_graphics_min_line_width(1.0)   # 아주 얇은 선도 1픽셀은 그려지게
            pix = tp.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip,
                                colorspace=pymupdf.csGRAY, alpha=False)
        finally:
            pymupdf.TOOLS.set_aa_level(old.get("graphics", 8))
            if hasattr(pymupdf.TOOLS, "set_graphics_min_line_width"):
                pymupdf.TOOLS.set_graphics_min_line_width(old.get("graphics_min_line_width", 0.0))
    finally:
        tmp.close()

    w, h, stride = pix.width, pix.height, pix.stride
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(h, stride)[:, :w]
    dark = img < PIXEL_DARK
    thick = max(1, int(round(PIXEL_MAX_THICK * zoom)))
    min_len = max(2, int(PIXEL_MIN_LEN * zoom))

    def to_page(px, py):
        return pymupdf.Point(clip.x0 + px / zoom, clip.y0 + py / zoom) * derot

    H, V = [], []
    # 가로선: 줄마다 길게 이어진 검은 구간 중, 그 픽셀 대부분이 세로로 얇은(thick 이하) 것
    #         (세로 막대의 가로 단면이나 칠한 면은 빠지고, 선끼리 만나는 모서리는 그대로 이어짐)
    #         두께 때문에 여러 줄로 잡힌 같은 선은 하나로 묶어 가운데 위치 한 줄로 만든다
    for y, x0, x1 in _strokes(_runs(dark, _thin(dark, axis=0, thick=thick), min_len)):
        _put(to_page(x0, y + 0.5), to_page(x1, y + 0.5), H, V)
    # 세로선: 가로·세로를 바꿔서 같은 방식
    for x, y0, y1 in _strokes(_runs(dark.T, _thin(dark, axis=1, thick=thick).T, min_len)):
        _put(to_page(x + 0.5, y0), to_page(x + 0.5, y1), H, V)
    return H, V


def _strokes(runs):
    """
    이웃한 줄에서 겹치는 구간끼리 묶어 '선 하나'로 만든다 → [(가운데 줄 위치, 시작, 끝)].
    두꺼운 선(여러 픽셀 줄)은 한 줄로, 살짝 기운 선(계단)은 평균 위치 한 줄로.
    """
    runs = sorted(runs)
    parent = list(range(len(runs)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    prev, prev_row, cur, cur_row = [], None, [], None
    for i, (r, a, b) in enumerate(runs):
        if r != cur_row:
            prev, prev_row = (cur, cur_row) if cur_row == r - 1 else ([], None)
            cur, cur_row = [], r
        for j in prev:
            _r, pa, pb = runs[j]
            if pa < b and a < pb:                       # x 범위가 겹침
                parent[find(i)] = find(j)
        cur.append(i)
    groups = {}
    for i, (r, a, b) in enumerate(runs):
        g = groups.setdefault(find(i), [0.0, 0, a, b])
        g[0] += r * (b - a); g[1] += b - a
        g[2], g[3] = min(g[2], a), max(g[3], b)
    return [(sw / n, a, b) for sw, n, a, b in groups.values()]


def _put(a, b, H, V):
    """회전 반영 후 가로/세로 판단해서 넣기."""
    if abs(a.y - b.y) <= abs(a.x - b.x):
        H.append(((a.y + b.y) / 2, min(a.x, b.x), max(a.x, b.x)))
    else:
        V.append(((a.x + b.x) / 2, min(a.y, b.y), max(a.y, b.y)))


def _thin(dark, axis, thick):
    """axis 방향으로 이어진 검은 픽셀 덩어리 중 길이가 thick 이하인 것만 남긴 마스크."""
    d = dark if axis == 0 else dark.T
    h, w = d.shape
    pad = np.zeros((h + 2, w), dtype=np.int8)
    pad[1:-1] = d
    diff = np.diff(pad, axis=0)                  # +1: 시작, -1: 끝 (끝 다음 칸)
    sr, sc = np.nonzero(diff == 1)
    er, ec = np.nonzero(diff == -1)
    # 같은 열 안에서 시작/끝이 순서대로 짝지어지도록 열 우선 정렬
    so, eo = np.lexsort((sr, sc)), np.lexsort((er, ec))
    sr, sc, er = sr[so], sc[so], er[eo]
    keep = (er - sr) <= thick
    mark = np.zeros((h + 1, w), dtype=np.int32)
    np.add.at(mark, (sr[keep], sc[keep]), 1)
    np.add.at(mark, (er[keep], sc[keep]), -1)
    out = np.cumsum(mark, axis=0)[:h] > 0
    return out if axis == 0 else out.T


def _runs(mask, thin, min_len, thin_frac=0.5):
    """줄마다 min_len 이상 이어진 True 구간 중 thin 픽셀이 thin_frac 이상인 것 → [(줄, 시작, 끝)]."""
    h, w = mask.shape
    pad = np.zeros((h, w + 2), dtype=np.int8)
    pad[:, 1:-1] = mask
    diff = np.diff(pad, axis=1)
    sr, sc = np.nonzero(diff == 1)
    er, ec = np.nonzero(diff == -1)
    ln = ec - sc
    ok = ln >= min_len
    sr, sc, ec, ln = sr[ok], sc[ok], ec[ok], ln[ok]
    cs = np.zeros((h, w + 1), dtype=np.int32)
    cs[:, 1:] = np.cumsum(thin, axis=1)
    frac = (cs[sr, ec] - cs[sr, sc]) / ln
    ok = frac >= thin_frac
    return zip(sr[ok].tolist(), sc[ok].tolist(), ec[ok].tolist())

"""
도면 안의 '숫자가 들어 있는 네모 칸' 찾기
-------------------------------------------
도면에 part list 번호를 표시하는 네모 칸(□ 안에 1, 2, 3 ...)을 찾는다.

동작 원리 (숫자 글자를 기준으로 찾음)
  1. 검색 영역 안에서 숫자로 읽히는 글자를 모두 찾는다.
  2. 각 숫자 글자에서 위/아래/왼쪽/오른쪽으로 가장 가까운 선을 찾는다.
  3. 그 네 선이 서로 끊김 없이 이어져 닫힌 네모를 이루고,
     네모 크기가 정해진 범위 안이고, 네모 안에 그 숫자 말고 다른 글자가 없으면 '번호 네모'로 인정한다.
  - 네모가 사각형 하나로 그려졌든, 선 4개로 따로 그려졌든 모두 찾는다.
  - 'NOTE 1. ...' 처럼 다른 글자와 같이 들어 있는 칸, 너무 큰 칸(표 칸, 테두리)은 제외된다.
"""

from __future__ import annotations

from dataclasses import dataclass

import pymupdf

from partlist import LINE_TOL, _coverage, _merge, vector_segments

# ---- 조정 가능한 값 -------------------------------------------------------
BOX_MIN = 4.0        # 네모 한 변 최소 길이 (pt)
BOX_MAX_W = 40.0     # 네모 최대 가로 (pt)
BOX_MAX_H = 30.0     # 네모 최대 세로 (pt)
BOX_MAX_RATIO = 3.0  # 가로/세로 비율 한도 (정사각형=1)
EDGE_COVER = 0.9     # 네모의 각 변이 이 비율 이상 그려져 있어야 닫힌 네모로 인정

_CIRCLED = {chr(0x2460 + i): str(i + 1) for i in range(20)}          # ①~⑳ → 1~20
_STRIP = "()[]{}<>.,:;'\"#*-_ "


def norm_no(text: str) -> str:
    """번호 표기를 비교하기 쉽게: '(3)', '3.', '03', '③' → '3' / 숫자가 아니면 대문자 그대로"""
    t = "".join(_CIRCLED.get(ch, ch) for ch in text.strip()).strip(_STRIP)
    return str(int(t)) if t.isdigit() else t.upper()


@dataclass
class NumberBox:
    number: str            # 정규화된 번호 ('3')
    text: str              # 도면에 적힌 그대로 ('03')
    rect: pymupdf.Rect     # 네모 칸
    text_rect: pymupdf.Rect


def _nearest(groups, pos, cross, direction, limit):
    """
    pos 에서 direction(-1: 작은 쪽, +1: 큰 쪽)으로 limit 이내에 있는 선 중,
    cross 지점을 지나는 가장 가까운 선의 (위치, 구간 목록).
    """
    best = None
    for p, ivs in groups:
        d = (p - pos) * direction
        if -LINE_TOL <= d <= limit and any(a - LINE_TOL <= cross <= b + LINE_TOL for a, b in ivs):
            if best is None or d < best[0]:
                best = (d, p, ivs)
    return None if best is None else (best[1], best[2])


def find_number_boxes(page: pymupdf.Page, region: pymupdf.Rect, segments=None) -> tuple[list[NumberBox], list[dict]]:
    """
    region 안에서 숫자가 든 네모 칸을 찾는다.
    반환: (네모 칸 목록, 네모 없이 글자로만 있는 숫자 목록 [{'number','text','rect'}])
    """
    H, V = segments if segments else vector_segments(page)
    Hg, Vg = _merge(H), _merge(V)
    words = [w for w in page.get_text("words")
             if pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2) in region]

    boxes, loose = [], []
    for w in words:
        n = norm_no(w[4])
        if not n.isdigit():
            continue
        tr = pymupdf.Rect(w[:4])
        cx, cy = (tr.x0 + tr.x1) / 2, (tr.y0 + tr.y1) / 2

        top = _nearest(Hg, tr.y0, cx, -1, BOX_MAX_H)
        bot = _nearest(Hg, tr.y1, cx, +1, BOX_MAX_H)
        left = _nearest(Vg, tr.x0, cy, -1, BOX_MAX_W)
        right = _nearest(Vg, tr.x1, cy, +1, BOX_MAX_W)
        box = None
        if top and bot and left and right:
            r = pymupdf.Rect(left[0], top[0], right[0], bot[0])
            w_, h_ = r.width, r.height
            closed = (_coverage(top[1], r.x0, r.x1) >= EDGE_COVER and _coverage(bot[1], r.x0, r.x1) >= EDGE_COVER
                      and _coverage(left[1], r.y0, r.y1) >= EDGE_COVER and _coverage(right[1], r.y0, r.y1) >= EDGE_COVER)
            size_ok = (BOX_MIN <= w_ <= BOX_MAX_W and BOX_MIN <= h_ <= BOX_MAX_H
                       and max(w_, h_) / max(min(w_, h_), 0.1) <= BOX_MAX_RATIO)
            # 네모 안에 이 숫자 말고 다른 글자가 있으면 번호 네모가 아님 (예: 'NOTE 1.')
            alone = all(
                o is w or not (r.x0 <= (o[0] + o[2]) / 2 <= r.x1 and r.y0 <= (o[1] + o[3]) / 2 <= r.y1)
                for o in words)
            if closed and size_ok and alone:
                box = r
        if box is not None:
            boxes.append(NumberBox(n, w[4], box, tr))
        else:
            loose.append({"number": n, "text": w[4], "rect": tr})
    return boxes, loose

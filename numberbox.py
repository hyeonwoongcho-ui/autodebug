"""
도면 안의 '숫자가 들어 있는 네모 칸' 찾기
-------------------------------------------
도면에 part list 번호를 표시하는 네모 칸(□ 안에 1, 2, 3 ...)을 찾는다.

동작 원리 (숫자 글자를 기준으로 찾음)
  1. 검색 영역 안에서 숫자로 읽히는 글자를 모두 찾는다.
  2. 각 숫자 글자에서 위/아래/왼쪽/오른쪽으로 그 숫자를 가로지르는 선들을 가까운 순서로 찾는다.
  3. 그 선들로 만들 수 있는 네모 중 끊김 없이 닫히고, 안에 그 숫자 하나만 들어 있는
     가장 작은 네모를 '번호 네모'로 인정한다.
  - 네모 크기·모양(가로세로 비율)은 따지지 않는다. 작은 칸이든 큰 칸이든, 길쭉한 칸이든 숫자 하나만 들어 있으면 인정.
  - 숫자에 딱 붙어 글자 칸보다 작은 네모도 찾는다 (선을 글자 칸 바깥이 아니라 숫자 가운데에서부터 찾음).
  - 네모가 사각형 하나로 그려졌든, 선 4개로 따로 그려졌든 모두 찾는다.
  - 'NOTE 1. ...' 처럼 다른 글자와 같이 들어 있는 칸, 숫자가 둘 이상 든 칸은 제외된다.
"""

from __future__ import annotations

from dataclasses import dataclass

import pymupdf

from partlist import LINE_TOL, _coverage, _merge, vector_segments

# ---- 조정 가능한 값 -------------------------------------------------------
BOX_MIN = 2.0        # 네모 한 변 최소 길이 (pt) — 선 겹침을 네모로 잘못 보지 않게
EDGE_COVER = 0.9     # 네모의 각 변이 이 비율 이상 그려져 있어야 닫힌 네모로 인정
CANDIDATES = 6       # 방향마다 살펴볼 선 수 (가까운 순). 숫자와 네모 사이에 다른 선이 지나가도 찾도록
GLYPH_KEEP = 0.25    # 글자 가운데에서 글자 칸 크기의 이 비율 안쪽의 선은 숫자를 지나는 선으로 보고 무시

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


def _lines_toward(groups, pos, cross, direction, min_gap):
    """
    pos(숫자 글자 가운데)에서 direction(-1: 작은 쪽, +1: 큰 쪽)으로 min_gap 이상 떨어진,
    cross 지점을 지나는 선들을 가까운 순서로 최대 CANDIDATES 개 [(위치, 구간 목록), ...].
    글자 칸(글꼴 높이만큼 잡힌 상자)보다 안쪽에 있는 선도 찾으므로, 숫자에 딱 붙은 작은 네모도 찾는다.
    """
    found = []
    for p, ivs in groups:
        d = (p - pos) * direction
        if d >= min_gap and any(a - LINE_TOL <= cross <= b + LINE_TOL for a, b in ivs):
            found.append((d, p, ivs))
    found.sort(key=lambda t: t[0])
    return [(p, ivs) for _d, p, ivs in found[:CANDIDATES]]


def _closed(top, bot, left, right, r) -> bool:
    return (_coverage(top[1], r.x0, r.x1) >= EDGE_COVER and _coverage(bot[1], r.x0, r.x1) >= EDGE_COVER
            and _coverage(left[1], r.y0, r.y1) >= EDGE_COVER and _coverage(right[1], r.y0, r.y1) >= EDGE_COVER)


def find_number_boxes(page: pymupdf.Page, region: pymupdf.Rect, segments=None) -> tuple[list[NumberBox], list[dict]]:
    """
    region 안에서 숫자 하나만 든 네모 칸을 크기와 상관없이 모두 찾는다.
    반환: (네모 칸 목록, 네모 없이 글자로만 있는 숫자 목록 [{'number','text','rect'}])
    """
    H, V = segments if segments else vector_segments(page)
    Hg, Vg = _merge(H), _merge(V)
    all_words = page.get_text("words")
    centers = [((o[0] + o[2]) / 2, (o[1] + o[3]) / 2, o) for o in all_words]
    words = [w for w in all_words if pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2) in region]

    boxes, loose = [], []
    for w in words:
        n = norm_no(w[4])
        if not n.isdigit():
            continue
        tr = pymupdf.Rect(w[:4])
        cx, cy = (tr.x0 + tr.x1) / 2, (tr.y0 + tr.y1) / 2
        # 글자 칸(tr)은 글꼴 기준이라 실제 숫자 모양보다 위아래로 크다. 숫자에 딱 붙은 작은 네모는
        # 선이 글자 칸 안쪽에 있으므로, 글자 가운데에서 출발해 숫자 모양 안쪽(가운데 부근)만 피한다.
        gy, gx = tr.height * GLYPH_KEEP, tr.width * GLYPH_KEEP
        tops = _lines_toward(Hg, cy, cx, -1, gy)
        bots = _lines_toward(Hg, cy, cx, +1, gy)
        lefts = _lines_toward(Vg, cx, cy, -1, gx)
        rights = _lines_toward(Vg, cx, cy, +1, gx)
        combos = []
        for t in tops:
            for b in bots:
                for l in lefts:
                    for rt in rights:
                        r = pymupdf.Rect(l[0], t[0], rt[0], b[0])
                        if r.width >= BOX_MIN and r.height >= BOX_MIN:
                            combos.append((r.width * r.height, r, t, b, l, rt))
        combos.sort(key=lambda c: c[0])
        box = None
        for _area, r, t, b, l, rt in combos:            # 작은 네모부터
            if not _closed(t, b, l, rt, r):
                continue
            # 네모 안에 이 숫자 말고 다른 글자가 있으면 번호 네모가 아님 (예: 'NOTE 1.', '9 10')
            # → 더 큰 네모는 이 네모를 감싸므로 역시 아님. 여기서 멈춘다.
            if any(o is not w and r.x0 <= x <= r.x1 and r.y0 <= y <= r.y1 for x, y, o in centers):
                break
            box = r
            break
        if box is not None:
            boxes.append(NumberBox(n, w[4], box, tr))
        else:
            loose.append({"number": n, "text": w[4], "rect": tr})
    return boxes, loose

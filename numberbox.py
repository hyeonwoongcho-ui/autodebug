"""
도면 안의 '숫자가 들어 있는 네모 칸' 찾기
-------------------------------------------
도면에 part list 번호를 표시하는 네모 칸(□ 안에 1, 2, 3 ...)을 찾는다.

동작 원리 (숫자 글자를 기준으로 찾음)
  1. 검색 영역 안에서 숫자로 읽히는 글자를 모두 찾는다.
  2. 각 숫자 가운데에서 위/아래/왼쪽/오른쪽 중 가장 가까운, 숫자를 가로지르는 선 하나를 고른다.
  3. 그 선과 이어진 네모를 따라간다: 그 선에 닿아 숫자 쪽으로 뻗은 수직선 중 숫자 양옆에서 가장 가까운 두 개,
     그리고 숫자 맞은편에서 두 수직선 사이를 덮고 두 수직선이 끝까지 닿는 가장 가까운 선.
     네 변이 각각 EDGE_COVER 이상 그려져 있고 안에 그 숫자 하나만 들어 있으면 '번호 네모'로 인정한다.
  - 가장 가까운 선이 네모의 변이 아니면(숫자와 네모 사이를 지나는 전선 등) 그 숫자는 번호 네모로 보지 않는다.
  - 네모 크기·모양(가로세로 비율)은 따지지 않는다. 작은 칸이든 큰 칸이든, 길쭉한 칸이든 숫자 하나만 들어 있으면 인정.
  - 숫자에 딱 붙어 글자 칸보다 작은 네모도 찾는다 (선을 글자 칸 바깥이 아니라 숫자 가운데에서부터 찾음).
  - 네모가 사각형 하나로 그려졌든, 선 4개로 따로 그려졌든 모두 찾는다.
  - 'NOTE 1. ...' 처럼 다른 글자와 같이 들어 있는 칸, 숫자가 둘 이상 든 칸은 제외된다.
"""

from __future__ import annotations

from dataclasses import dataclass

import pymupdf

from partlist import LINE_THICKNESS, LINE_TOL, _coverage, _merge, vector_segments

# ---- 조정 가능한 값 -------------------------------------------------------
BOX_MIN = 2.0        # 네모 한 변 최소 길이 (pt) — 선 겹침을 네모로 잘못 보지 않게
EDGE_COVER = 0.9     # 네모의 각 변이 이 비율 이상 그려져 있어야 닫힌 네모로 인정
CANDIDATES = 6       # 방향마다 살펴볼 선 수 (가까운 순). 지금은 그중 가장 가까운 하나만 씀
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


SIDE_NAMES = ("위", "아래", "왼쪽", "오른쪽")          # 네모 변 이름
SIDE_DIRS = ("위쪽", "아래쪽", "왼쪽", "오른쪽")        # 숫자에서 본 방향


def _r(r) -> str:
    return "(" + ", ".join(f"{v:.1f}" for v in r) + ")"


def _side_cover(t, b, l, rt, r):
    return (_coverage(t[1], r.x0, r.x1), _coverage(b[1], r.x0, r.x1),
            _coverage(l[1], r.y0, r.y1), _coverage(rt[1], r.y0, r.y1))


def _gaps(ivs, a, b):
    """구간 [a, b] 중 선이 없는 부분 목록."""
    out, cur = [], a
    for x, y in sorted(ivs):
        if y <= cur or x >= b:
            continue
        if x > cur + LINE_TOL:
            out.append((cur, min(x, b)))
        cur = max(cur, y)
    if cur < b - LINE_TOL:
        out.append((cur, b))
    return out


def _shapes_near(page):
    """숫자 주변에 있을 수 있는 '네모로 읽지 못하는 모양': 곡선 도형, 테두리 없는 채운 도형, 그림."""
    curves, fills = [], []
    for d in page.get_drawings():
        r = pymupdf.Rect(d["rect"])
        typ = d.get("type") or ""
        ops = {it[0] for it in d["items"]}
        if "c" in ops:
            curves.append(r)
        if "s" not in typ and "f" in typ and r.width > LINE_THICKNESS and r.height > LINE_THICKNESS:
            fills.append(r)
    images = []
    try:
        images = [pymupdf.Rect(i["bbox"]) for i in page.get_image_info()]
    except Exception:
        pass
    return curves, fills, images


def _neighbors(w, tr, all_words):
    """같은 줄에서 숫자 바로 옆에 붙은 글자 (치수·핀 번호·노트 번호인지 짐작용)."""
    out = []
    for o in all_words:
        if o is w:
            continue
        orc = pymupdf.Rect(o[:4])
        overlap = min(orc.y1, tr.y1) - max(orc.y0, tr.y0)
        gap = max(orc.x0 - tr.x1, tr.x0 - orc.x1, 0)
        if overlap > 0.5 * min(orc.height, tr.height) and gap <= 2 * tr.height:
            out.append((orc.x0, o[4]))
    return [t for _x, t in sorted(out)]


def _diagnose(w, tr, cx, cy, trace, other_box, shapes, all_words):
    """네모로 인정되지 않은 숫자 하나의 자세한 사유 → (종류, 사유 문장 목록)"""
    reasons = []
    if other_box is not None:
        r, others = other_box
        shown = ", ".join(f"'{t}'" for t in others[:6]) + (f" 외 {len(others) - 6}개" if len(others) > 6 else "")
        reasons.append(f"가장 가까운 선에서 이어지는 닫힌 네모 {_r(r)} 안에 다른 글자 {len(others)}개({shown})가 같이 있어서, "
                       "숫자 하나만 든 번호 네모가 아님")
        kind = "다른 글자와 같은 네모"
    else:
        kind = "닫힌 네모 없음"
        reasons += trace
    curves, fills, images = shapes
    big = 20 * max(tr.height, 1.0)

    def around(rs):
        return [r for r in rs if r.contains(pymupdf.Point(cx, cy)) and r.width <= big and r.height <= big]

    if around(curves):
        reasons.append(f"숫자를 곡선 도형 {_r(around(curves)[0])}이 둘러싸고 있음 — 동그라미처럼 둥근 도형은 네모로 보지 않음 (모서리만 살짝 둥근 네모는 픽셀로 읽으면 잡힘)")
    if around(fills):
        reasons.append(f"숫자가 테두리 없이 채운 도형 {_r(around(fills)[0])} 위에 있음 — 채운 면은 네모 선으로 읽지 않음")
    if [r for r in images if r.contains(pymupdf.Point(cx, cy))]:
        reasons.append("숫자가 그림(이미지) 위에 있음 — 그림 속에 그려진 네모 선은 읽지 못함")
    nb = _neighbors(w, tr, all_words)
    if nb:
        shown = ", ".join(f"'{t}'" for t in nb[:6]) + (f" 외 {len(nb) - 6}개" if len(nb) > 6 else "")
        reasons.append(f"같은 줄 바로 옆 글자: {shown} — 치수·핀 번호·노트 번호 등 번호 네모가 아닌 숫자일 수 있음")
    else:
        reasons.append("같은 줄 바로 옆에 다른 글자 없음")
    return kind, reasons


def _nearest_line(Hg, Vg, cx, cy, gx, gy):
    """숫자 가운데에서 네 방향 중 가장 가까운 선 하나 → (방향 번호, 위치, 구간 목록, 거리) 또는 None.
    방향 번호: 0 위, 1 아래, 2 왼쪽, 3 오른쪽."""
    best = None
    for k, (groups, pos, cross, direction, gap) in enumerate(
            ((Hg, cy, cx, -1, gy), (Hg, cy, cx, +1, gy), (Vg, cx, cy, -1, gx), (Vg, cx, cy, +1, gx))):
        found = _lines_toward(groups, pos, cross, direction, gap)
        if found:
            p, ivs = found[0]
            d = abs(p - pos)
            if best is None or d < best[3]:
                best = (k, p, ivs, d)
    return best


def _trace_box(k, pos, ivs, Hg, Vg, cx, cy, gx, gy):
    """
    가장 가까운 선(k 방향, 위치 pos)에서 시작해 그 선과 이어진 네모를 따라간다.
      1. 그 선이 숫자를 지나는 구간 안에서, 선에 닿아 숫자 쪽으로 뻗은 수직선 중 숫자 양옆에서 가장 가까운 것 두 개
      2. 처음 선이 두 수직선 사이를 EDGE_COVER 이상 덮는지
      3. 숫자 맞은편에서 두 수직선 사이를 덮고, 두 수직선이 끝까지 이어지는 가장 가까운 선
    반환: (Rect, []) 또는 (None, [못 찾은 사유 문장])
    """
    horiz = k in (0, 1)
    c_along, c_across = (cx, cy) if horiz else (cy, cx)
    g_along, g_across = (gx, gy) if horiz else (gy, gx)
    perp, same = (Vg, Hg) if horiz else (Hg, Vg)
    first = SIDE_DIRS[k]
    lo_name, hi_name = ("왼쪽", "오른쪽") if horiz else ("위쪽", "아래쪽")
    opp_name = SIDE_DIRS[{0: 1, 1: 0, 2: 3, 3: 2}[k]]
    ax_along, ax_across = ("x", "y") if horiz else ("y", "x")
    side = 1 if c_across > pos else -1                   # 숫자가 처음 선의 어느 쪽에 있는지
    head = f"가장 가까운 선은 숫자 {first}의 {'가로' if horiz else '세로'}선({ax_across}={pos:.1f}, 숫자 가운데에서 {abs(c_across - pos):.1f}pt)"

    iv = next(((a, b) for a, b in ivs if a - LINE_TOL <= c_along <= b + LINE_TOL), None)
    if iv is None:
        return None, [f"{head}인데, 숫자를 지나는 구간이 없음"]
    a, b = iv
    span_lo, span_hi = min(pos, c_across), max(pos, c_across)

    def reaches(pivs):                                    # 처음 선에서 숫자 가운데까지 끊김 없이 이어짐
        return any(x0 <= span_lo + LINE_TOL and x1 >= span_hi - LINE_TOL for x0, x1 in pivs)

    cands = [(p, pivs) for p, pivs in perp if a - LINE_TOL <= p <= b + LINE_TOL and reaches(pivs)]
    lows = [c for c in cands if c[0] < c_along - g_along]
    highs = [c for c in cands if c[0] > c_along + g_along]
    miss = [n for n, c in ((lo_name, lows), (hi_name, highs)) if not c]
    if miss:
        return None, [f"{head}인데, 이 선({ax_along} {a:.1f}~{b:.1f})에 닿아 숫자 쪽으로 이어지는 "
                      f"{'·'.join(miss)} {'세로' if horiz else '가로'}선이 없음 → 이 선은 네모의 변이 아님 "
                      "(숫자와 네모 사이를 지나는 전선·치수선이거나, 네모 모서리가 끊겨 있을 수 있음)"]
    lo, lo_ivs = max(lows, key=lambda c: c[0])
    hi, hi_ivs = min(highs, key=lambda c: c[0])
    cov = _coverage(ivs, lo, hi)
    if cov < EDGE_COVER:
        g = ", ".join(f"{ax_along} {p:.1f}~{q:.1f}" for p, q in _gaps(ivs, lo, hi)[:4])
        return None, [f"{head}이 양옆 선({ax_along}={lo:.1f}, {hi:.1f}) 사이를 {cov * 100:.0f}%만 덮음"
                      + (f"({g} 비어 있음)" if g else "") + f" — {EDGE_COVER * 100:.0f}% 이상이어야 네모의 변"]
    opp = sorted(((q, qivs) for q, qivs in same if side * (q - c_across) > g_across),
                 key=lambda t: abs(t[0] - c_across))
    tried = []
    for q, qivs in opp:
        q0, q1 = min(pos, q), max(pos, q)
        if _coverage(qivs, lo, hi) < EDGE_COVER:
            continue
        cl, ch = _coverage(lo_ivs, q0, q1), _coverage(hi_ivs, q0, q1)
        if cl >= EDGE_COVER and ch >= EDGE_COVER:
            r = pymupdf.Rect(lo, q0, hi, q1) if horiz else pymupdf.Rect(q0, lo, q1, hi)
            return r, []
        tried.append((q, cl, ch))
        if len(tried) >= 3:
            break
    def end_of(pivs):                                     # 처음 선에서 숫자 쪽으로 뻗은 수직선이 끝나는 곳
        iv2 = next(((x0, x1) for x0, x1 in pivs if x0 <= span_lo + LINE_TOL and x1 >= span_hi - LINE_TOL), None)
        return (iv2[1] if side > 0 else iv2[0]) if iv2 else pos

    lo_end, hi_end = end_of(lo_ivs), end_of(hi_ivs)
    msg = (f"{head}에서 이어지는 {lo_name}·{hi_name} 선({ax_along}={lo:.1f}, {hi:.1f})은 찾았지만, "
           f"숫자 {opp_name}에서 두 선 사이를 {EDGE_COVER * 100:.0f}% 이상 덮으면서 두 선이 끝까지 닿는 맞은편 변이 없음")
    if tried:
        q, cl, ch = tried[0]
        msg += (f" — 가장 가까운 맞은편 선({ax_across}={q:.1f})까지 {lo_name} 선은 {cl * 100:.0f}%, "
                f"{hi_name} 선은 {ch * 100:.0f}% 이어짐")
    else:
        msg += f" — {lo_name} 선은 {ax_across}={lo_end:.1f}, {hi_name} 선은 {ax_across}={hi_end:.1f}에서 끝남"
    return None, [msg]


def find_number_boxes(page: pymupdf.Page, region: pymupdf.Rect, segments=None) -> tuple[list[NumberBox], list[dict]]:
    """
    region 안에서 숫자 하나만 든 네모 칸을 크기와 상관없이 모두 찾는다.
    숫자에서 가장 가까운 선 하나를 골라, 그 선과 이어진 네모를 따라가서 찾는다.
    반환: (네모 칸 목록, 번호 네모로 인정되지 않은 숫자 목록
           [{'number','text','rect','kind','reasons'}])  — reasons 는 왜 인정되지 않았는지 자세한 사유
    """
    H, V = segments if segments else vector_segments(page)
    Hg, Vg = _merge(H), _merge(V)
    all_words = page.get_text("words")
    centers = [((o[0] + o[2]) / 2, (o[1] + o[3]) / 2, o) for o in all_words]
    words = [w for w in all_words if pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2) in region]
    shapes = None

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
        box, other_box, trace = None, None, []
        near = _nearest_line(Hg, Vg, cx, cy, gx, gy)
        if near is None:
            trace = ["숫자에서 어느 방향으로도 숫자를 지나는 선이 없음"]
        else:
            k, pos, ivs, _d = near
            r, trace = _trace_box(k, pos, ivs, Hg, Vg, cx, cy, gx, gy)
            if r is not None and r.width >= BOX_MIN and r.height >= BOX_MIN:
                # 네모 안에 이 숫자 말고 다른 글자가 있으면 번호 네모가 아님 (예: 'NOTE 1.', '9 10')
                others = [o[4] for x, y, o in centers if o is not w and r.x0 <= x <= r.x1 and r.y0 <= y <= r.y1]
                if others:
                    other_box = (r, others)
                else:
                    box = r
        if box is not None:
            boxes.append(NumberBox(n, w[4], box, tr))
        else:
            if shapes is None:
                shapes = _shapes_near(page)
            kind, reasons = _diagnose(w, tr, cx, cy, trace, other_box, shapes, all_words)
            loose.append({"number": n, "text": w[4], "rect": tr, "kind": kind, "reasons": reasons})
    return boxes, loose

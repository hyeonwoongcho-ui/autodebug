"""
도면 안의 '화살표에 연결된 숫자' 찾기
-------------------------------------
도면 영역 안에서 화살표(지시선 + 화살촉)의 끝에 붙어 있는 숫자를 part list 번호로 본다.

동작 원리
  1. PDF 벡터 그림에서 모든 선을 모은다. 가로·세로뿐 아니라 비스듬한 선, 꺾인 선(여러 마디), 곡선도
     (곡선은 시작점~끝점을 잇는 선으로) 모은다.
  2. 화살촉을 찾는다.
     - 채운 삼각형 : 작은(HEAD_MAX 이하) 채운 도형의 꼭짓점이 3개(또는 4개)면 화살촉.
                     뾰족한 끝 = 가장 짧은 변의 맞은편 꼭짓점.
     - V자 선     : 짧은 선 두 개가 한 점(뾰족한 끝)에서 만나 HEAD_ANGLE 범위의 각을 이루고,
                     그 점에서 V 의 가운데 방향으로 긴 선(지시선)이 나가면 화살촉.
  3. 화살촉에서 지시선을 따라간다. 선 끝에 다음 선이 하나만 이어지면 계속 따라가고(꺾인 지시선),
     이어지는 선이 없거나 둘 이상(갈림길, 네모 모서리 등)이면 거기가 지시선의 끝.
  4. 지시선 끝(화살촉 반대쪽)에서 CONNECT_GAP 안에 있는 숫자 중 가장 가까운 것을 그 화살표의 번호로 본다.
     숫자가 네모·동그라미 안에 있으면 그 네모·동그라미 테두리까지의 거리로 잰다.
     지시선 끝 근처에 숫자가 없고 화살촉 쪽 끝에 숫자가 있으면(화살표가 숫자를 가리키는 경우) 그 숫자로 본다.
  5. 화살표에 연결되지 않은 숫자는 왜 연결되지 않았는지 자세한 사유를 붙인다.

좌표는 PyMuPDF 기준(pt, 회전 전 원본 페이지, 왼쪽 위 원점, 아래로 +y).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import pymupdf

from numberbox import find_number_boxes, norm_no, _neighbors

# ---- 조정 가능한 값 -------------------------------------------------------
JOIN_TOL = 1.0        # 선 끝과 선 끝이 이어졌다고 볼 거리 (pt)
TIP_TOL = 0.5         # V자 화살촉 두 날개가 뾰족한 끝에서 만나는 거리 (pt)
HEAD_MAX = 12.0       # 화살촉 크기(가장 긴 변) 최대 (pt)
HEAD_MIN = 0.8        # 화살촉 크기 최소 (pt)
HEAD_ANGLE = (8.0, 75.0)   # V자 화살촉 두 날개 사이 각도 범위 (도)
SHAFT_ANGLE = 35.0    # V 가운데 방향과 지시선 방향의 허용 차이 (도)
CONNECT_GAP = 1.0     # 지시선 끝 ~ 숫자(또는 숫자를 둘러싼 네모) 거리 한도 = 글자 칸 높이 × 이 값
CONNECT_MIN = 4.0     # 위 한도의 최소값 (pt)
MAX_HOPS = 12         # 꺾인 지시선을 따라갈 최대 마디 수


@dataclass
class Arrow:
    tip: pymupdf.Point                  # 화살촉 뾰족한 끝
    head: pymupdf.Rect                  # 화살촉 영역
    style: str                          # '채운 삼각형' / 'V자 선'
    path: list[pymupdf.Point]           # 화살촉 쪽 → 지시선 끝 쪽 점들
    tail_reason: str = ""               # 지시선이 어디서 끝났는지

    @property
    def tail(self) -> pymupdf.Point:
        return self.path[-1]

    @property
    def length(self) -> float:
        return sum(abs(self.path[i + 1] - self.path[i]) for i in range(len(self.path) - 1))


@dataclass
class ArrowNumber:
    number: str                 # 정규화된 번호 ('3')
    text: str                   # 도면에 적힌 그대로
    rect: pymupdf.Rect          # 숫자 글자 칸
    attach: pymupdf.Rect        # 숫자를 둘러싼 네모·동그라미 (없으면 글자 칸)
    arrow: Arrow
    end: str                    # '지시선 끝' / '화살촉 쪽'
    gap: float                  # 연결 거리 (pt)
    # 조립 검토용: 옛 '번호 네모'와 같은 이름
    @property
    def text_rect(self):
        return self.rect


# =====================================================================
# 1. 선 모으기 (모든 각도)
# =====================================================================
@dataclass
class _Seg:
    a: pymupdf.Point
    b: pymupdf.Point
    did: int                    # 어느 그림(path)에서 나왔는지
    filled: bool = False        # 채운 도형의 테두리 (V자 화살촉 후보에서 뺌)

    @property
    def length(self):
        return abs(self.b - self.a)


def _collect(page):
    segs, fills, curves = [], [], []
    for did, d in enumerate(page.get_drawings()):
        typ = d.get("type") or ""
        stroked = "s" in typ
        start = len(segs)
        pts = []
        for it in d["items"]:
            op = it[0]
            if op == "l":
                segs.append(_Seg(it[1], it[2], did)); pts += [it[1], it[2]]
            elif op == "c":
                segs.append(_Seg(it[1], it[4], did)); pts += [it[1], it[4]]
            elif op == "re":
                r = pymupdf.Rect(it[1])
                if stroked:
                    for a, b in ((r.tl, r.tr), (r.tr, r.br), (r.br, r.bl), (r.bl, r.tl)):
                        segs.append(_Seg(a, b, did))
            elif op == "qu":
                q = it[1]
                if stroked:
                    for a, b in ((q.ul, q.ur), (q.ur, q.lr), (q.lr, q.ll), (q.ll, q.ul)):
                        segs.append(_Seg(a, b, did))
                pts += [q.ul, q.ur, q.lr, q.ll]
        if "f" in typ:
            for sg in segs[start:]:
                sg.filled = True
        if "f" in typ and pts:
            fills.append((did, pymupdf.Rect(d["rect"]), _unique(pts)))
        if any(it[0] == "c" for it in d["items"]):
            curves.append(pymupdf.Rect(d["rect"]))
    return segs, fills, curves


def _unique(pts, tol=0.3):
    out = []
    for p in pts:
        if all(abs(p - q) > tol for q in out):
            out.append(pymupdf.Point(p))
    return out


def _angle(u, v):
    lu, lv = abs(u), abs(v)
    if lu == 0 or lv == 0:
        return 180.0
    c = max(-1.0, min(1.0, (u.x * v.x + u.y * v.y) / (lu * lv)))
    return math.degrees(math.acos(c))


# =====================================================================
# 2. 화살촉
# =====================================================================
def _heads(segs, fills):
    """[(tip, 뒤쪽 방향 벡터, head rect, style, 화살촉을 이루는 선들(id) )]"""
    heads = []
    # (a) 채운 삼각형
    for did, rect, pts in fills:
        size = max(rect.width, rect.height)
        if not (HEAD_MIN <= size <= HEAD_MAX) or len(pts) not in (3, 4):
            continue
        if len(pts) == 3:
            sides = [(abs(pts[(i + 1) % 3] - pts[(i + 2) % 3]), i) for i in range(3)]
            tip = pts[min(sides)[1]]
        else:   # 꼬리가 파인 화살촉: 나머지 점들의 가운데에서 가장 먼 점
            def far(i):
                others = [p for j, p in enumerate(pts) if j != i]
                cx = sum(p.x for p in others) / 3; cy = sum(p.y for p in others) / 3
                return abs(pts[i] - pymupdf.Point(cx, cy))
            tip = pts[max(range(4), key=far)]
        others = [p for p in pts if p is not tip]
        base = pymupdf.Point(sum(p.x for p in others) / len(others), sum(p.y for p in others) / len(others))
        back = base - tip
        if abs(back) < 0.3:
            continue
        heads.append((tip, back, rect, "채운 삼각형", {id(s) for s in segs if s.did == did}))
    # (b) V자: 짧은 선 둘이 한 점에서 만남
    short = [s for s in segs if HEAD_MIN * 0.5 <= s.length <= HEAD_MAX and not s.filled]
    ends = []
    for s in short:
        ends.append((s.a, s.b, s)); ends.append((s.b, s.a, s))
    ends.sort(key=lambda e: (e[0].x, e[0].y))
    for i, (p, q, s) in enumerate(ends):
        for p2, q2, s2 in ends[i + 1:]:
            if p2.x - p.x > JOIN_TOL:
                break
            if s2 is s or abs(p2 - p) > TIP_TOL:
                continue
            u, v = q - p, q2 - p2              # 날개마다 자기 방향 (거의 평행한 두 선을 V 로 보지 않게)
            ang = _angle(u, v)
            if not (HEAD_ANGLE[0] <= ang <= HEAD_ANGLE[1]):
                continue
            if abs(abs(u) - abs(v)) > 0.5 * max(abs(u), abs(v)):     # 두 날개 길이가 비슷해야 함
                continue
            bis = u / abs(u) + v / abs(v)
            if abs(bis) < 1e-6:
                continue
            rect = pymupdf.Rect(p, p) | q | q2
            heads.append((pymupdf.Point(p), bis, rect, "V자 선", {id(s), id(s2)}))
    return heads


# =====================================================================
# 3. 지시선 따라가기
# =====================================================================
def _index(segs):
    grid = {}
    for s in segs:
        for p in (s.a, s.b):
            grid.setdefault((round(p.x / 4), round(p.y / 4)), []).append(s)
    return grid


def _touching(grid, p, exclude):
    out = []
    kx, ky = round(p.x / 4), round(p.y / 4)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for s in grid.get((kx + dx, ky + dy), []):
                if id(s) in exclude or s in out:
                    continue
                if abs(s.a - p) <= JOIN_TOL:
                    out.append(s)
                elif abs(s.b - p) <= JOIN_TOL:
                    out.append(s)
    return out


def _other(s, p):
    return s.b if abs(s.a - p) <= abs(s.b - p) else s.a


def _follow(grid, start_seg, start_pt, used):
    path, cur, seg = [start_pt], _other(start_seg, start_pt), start_seg
    used = set(used) | {id(seg)}
    path.append(cur)
    reason = "선이 더 이어지지 않는 곳"
    for _ in range(MAX_HOPS):
        nxt = [s for s in _touching(grid, cur, used) if s.length > JOIN_TOL]
        if not nxt:
            reason = "선이 더 이어지지 않는 곳"
            break
        if len(nxt) > 1:
            reason = f"선 {len(nxt) + 1}개가 만나는 점(갈림길·네모 모서리)"
            break
        seg = nxt[0]
        used.add(id(seg))
        cur = _other(seg, cur)
        path.append(cur)
    else:
        reason = f"{MAX_HOPS}마디 넘게 이어져서 멈춤"
    return path, reason


def find_arrows(page, segments=None) -> list[Arrow]:
    segs, fills, _curves = segments if segments else _collect(page)
    grid = _index(segs)
    arrows = []
    for tip, back, rect, style, head_ids in _heads(segs, fills):
        # 지시선: 화살촉 근처에서 시작해 뒤쪽(back) 방향으로 나가는 선 (화살촉 선 제외)
        best = None
        reach = max(rect.width, rect.height) + JOIN_TOL
        k = math.ceil(reach / 4) + 1
        near, seen = [], set()
        for kx in range(round(tip.x / 4) - k, round(tip.x / 4) + k + 1):
            for ky in range(round(tip.y / 4) - k, round(tip.y / 4) + k + 1):
                for s in grid.get((kx, ky), []):
                    if id(s) not in seen:
                        seen.add(id(s)); near.append(s)
        for s in near:
            if id(s) in head_ids or s.length <= JOIN_TOL or s.filled:
                continue
            for p, q in ((s.a, s.b), (s.b, s.a)):
                if abs(p - tip) > reach:
                    continue
                if _angle(q - p, back) > SHAFT_ANGLE:
                    continue
                if abs(q - tip) <= reach:            # 화살촉 안에서 끝나는 짧은 선
                    continue
                # 화살촉 방향과 가장 잘 맞는 선 (같으면 화살촉에 가까운 선)
                key = (round(_angle(q - p, back) / 5), abs(p - tip))
                if best is None or key < best[0]:
                    best = (key, s, p)
        if best is None:
            continue
        _d, s, p = best
        path, why = _follow(grid, s, p, head_ids)
        path[0] = tip
        arrows.append(Arrow(pymupdf.Point(tip), rect, style, path, why))
    # 같은 화살표가 두 번 잡힌 것(채운 삼각형 테두리 + V자 등) 정리
    uniq = []
    for a in arrows:
        if any(abs(a.tip - b.tip) <= JOIN_TOL and abs(a.tail - b.tail) <= JOIN_TOL for b in uniq):
            continue
        uniq.append(a)
    return uniq


# =====================================================================
# 4. 숫자 연결
# =====================================================================
def _dist(p, r):
    dx = max(r.x0 - p.x, 0, p.x - r.x1)
    dy = max(r.y0 - p.y, 0, p.y - r.y1)
    return math.hypot(dx, dy)


def _r(r) -> str:
    return "(" + ", ".join(f"{v:.1f}" for v in r) + ")"


def _p(p) -> str:
    return f"({p.x:.1f}, {p.y:.1f})"


def find_arrow_numbers(page: pymupdf.Page, region: pymupdf.Rect, want=None):
    """
    region 안에서 화살표에 연결된 숫자를 찾는다.
    want: 사유를 자세히 적을 번호 집합 (None 이면 연결되지 않은 숫자 모두). 화살표에 하나도 연결되지 않은
          번호 중 want 에 든 것만 사유를 계산한다 (큰 도면에서 시간 절약).
    반환: (연결된 숫자 목록 [ArrowNumber], 연결되지 않은 숫자 목록 [{'number','text','rect','kind','reasons'}],
           찾은 화살표 목록 [Arrow])
    """
    collected = _collect(page)
    segs, _fills, curves = collected
    arrows = find_arrows(page, collected)
    all_words = page.get_text("words")
    digits = []
    for w in all_words:
        n = norm_no(w[4])
        if n.isdigit():
            digits.append((w, n, pymupdf.Rect(w[:4])))
    # 숫자를 둘러싼 네모(옛 번호 네모)·작은 동그라미 → 지시선이 그 테두리에 붙어 있어도 연결로 본다
    boxes, _ = find_number_boxes(page, page.rect)
    box_rects = [pymupdf.Rect(b.rect) for b in boxes]
    box_of = {(round(b.text_rect.x0, 2), round(b.text_rect.y0, 2)): b.rect for b in boxes}

    def attach_rect(w, tr):
        r = box_of.get((round(tr.x0, 2), round(tr.y0, 2)))
        if r is not None:
            return pymupdf.Rect(r)
        c = pymupdf.Point((tr.x0 + tr.x1) / 2, (tr.y0 + tr.y1) / 2)
        around = [cr for cr in curves if cr.contains(c) and cr.width <= 6 * tr.height and cr.height <= 6 * tr.height]
        if around:
            return pymupdf.Rect(min(around, key=lambda r: r.width * r.height))
        return pymupdf.Rect(tr)

    info = [(w, n, tr, attach_rect(w, tr), max(CONNECT_MIN, CONNECT_GAP * tr.height)) for w, n, tr in digits]

    # 화살표마다 연결 숫자 정하기 (지시선 끝 우선, 없으면 화살촉 쪽)
    owner = {}          # id(arrow) -> (index in info, end, gap)
    for a in arrows:
        for end, pt in (("지시선 끝", a.tail), ("화살촉 쪽", a.tip)):
            cands = [(_dist(pt, att), i) for i, (_w, _n, _tr, att, lim) in enumerate(info) if _dist(pt, att) <= lim]
            if cands:
                g, i = min(cands)
                owner[id(a)] = (i, end, g)
                break

    hits = []
    for a in arrows:
        if id(a) in owner:
            i, end, g = owner[id(a)]
            w, n, tr, att, _lim = info[i]
            c = pymupdf.Point((tr.x0 + tr.x1) / 2, (tr.y0 + tr.y1) / 2)
            if c in region:
                hits.append(ArrowNumber(n, w[4], tr, att, a, end, g))
    linked = {id(info[v[0]][0]) for v in owner.values()}

    loose = []
    grid = _index(segs)
    hit_numbers = {h.number for h in hits}
    for w, n, tr, att, lim in info:
        c = pymupdf.Point((tr.x0 + tr.x1) / 2, (tr.y0 + tr.y1) / 2)
        if c not in region or id(w) in linked:
            continue
        if (want is not None and n not in want) or n in hit_numbers:
            loose.append({"number": n, "text": w[4], "rect": tr, "kind": "", "reasons": []})
            continue
        kind, reasons = _diagnose(w, n, tr, att, lim, arrows, owner, info, grid, all_words, box_rects)
        loose.append({"number": n, "text": w[4], "rect": tr, "kind": kind, "reasons": reasons})
    return hits, loose, arrows


def _on_edge(p, r):
    return _dist(p, r) <= JOIN_TOL and _dist(p, r + (JOIN_TOL, JOIN_TOL, -JOIN_TOL, -JOIN_TOL)) > 0


def _diagnose(w, n, tr, att, lim, arrows, owner, info, grid, all_words, box_rects=()):
    reasons = []
    where = "숫자를 둘러싼 네모·동그라미" if att != tr else "숫자 글자"
    if not arrows:
        kind = "화살표 없음"
        reasons.append("페이지에서 화살표를 하나도 찾지 못함 — 화살촉이 채운 삼각형이나 V자 선이 아니면(그림·글자·곡선 화살촉 등) 찾지 못함")
    else:
        ends = []
        for a in arrows:
            for end, pt in (("지시선 끝", a.tail), ("화살촉", a.tip)):
                ends.append((_dist(pt, att), end, pt, a))
        ends.sort(key=lambda e: e[0])
        d, end, pt, a = ends[0]
        if d <= lim and id(a) in owner:
            j, oend, og = owner[id(a)]
            ow, on, otr = info[j][0], info[j][1], info[j][2]
            kind = "화살표가 다른 숫자에 연결됨"
            reasons.append(f"가장 가까운 화살표({a.style}, 화살촉 {_p(a.tip)})의 {end} {_p(pt)}에서 {where}까지 {d:.1f}pt로 "
                           f"한도({lim:.1f}pt) 안이지만, 더 가까운 숫자 '{ow[4]}' {_r(otr)}({og:.1f}pt)에 연결됨")
        else:
            kind = "화살표 끝이 멀리 있음"
            reasons.append(f"가장 가까운 화살표({a.style}, 화살촉 {_p(a.tip)}, 지시선 길이 {a.length:.1f}pt)의 {end} {_p(pt)}까지 "
                           f"{d:.1f}pt — {where}에서 {lim:.1f}pt 안에 화살표 끝이 있어야 연결로 봄")
            if end == "지시선 끝":
                reasons.append(f"그 지시선은 {a.tail_reason}에서 끝남")
    # 숫자에 닿아 있지만 화살촉이 없는 선
    touching, seen = [], set()
    edges_of = [r for r in list(box_rects) + [att] if r.intersects(att + (-lim, -lim, lim, lim))]
    box_edge_ids = set()
    for kx in range(math.floor((att.x0 - lim) / 4) - 1, math.ceil((att.x1 + lim) / 4) + 2):
        for ky in range(math.floor((att.y0 - lim) / 4) - 1, math.ceil((att.y1 + lim) / 4) + 2):
            for s in grid.get((kx, ky), []):
                if id(s) in seen:
                    continue
                if any(_on_edge(s.a, r) and _on_edge(s.b, r) for r in edges_of):
                    continue                                  # 번호 네모 자기 테두리
                for p in (s.a, s.b):
                    if _dist(p, att) <= lim and s.length > lim:
                        touching.append((s, p)); seen.add(id(s))
                        break
    tips = [a.tip for a in arrows]
    plain = []
    m = lim + HEAD_MAX
    for kx in range(math.floor((att.x0 - m) / 4) - 1, math.ceil((att.x1 + m) / 4) + 2):
        for ky in range(math.floor((att.y0 - m) / 4) - 1, math.ceil((att.y1 + m) / 4) + 2):
            for s in grid.get((kx, ky), []):
                if any(_on_edge(s.a, r) and _on_edge(s.b, r) for r in edges_of):
                    box_edge_ids.add(id(s))
    for s, p in touching:
        path, _why = _follow(grid, s, p, box_edge_ids)
        far = path[-1]
        if any(abs(far - t) <= HEAD_MAX for t in tips):
            continue
        if any(abs(s.a - a.tip) <= HEAD_MAX or abs(s.b - a.tip) <= HEAD_MAX for a in arrows):
            continue
        plain.append((p, far, sum(abs(path[i + 1] - path[i]) for i in range(len(path) - 1))))
    if plain:
        p, far, ln = plain[0]
        if kind in ("화살표 끝이 멀리 있음", "화살표 없음"):
            kind = "화살촉 없는 선만 닿음"
        reasons.insert(0 if kind == "화살촉 없는 선만 닿음" else len(reasons),
                       f"{where}에 닿았지만 반대쪽 끝에 화살촉이 없는 선이 {len(plain)}개 있음 "
                       f"(예: {_p(p)}→{_p(far)}, 길이 {ln:.1f}pt) — 화살촉 없는 지시선이거나 전선·치수선·네모 테두리일 수 있음")
    if att != tr:
        reasons.append(f"숫자를 둘러싼 네모·동그라미 {_r(att)}에서 거리를 잼")
    nb = _neighbors(w, tr, all_words)
    if nb:
        shown = ", ".join(f"'{t}'" for t in nb[:6]) + (f" 외 {len(nb) - 6}개" if len(nb) > 6 else "")
        reasons.append(f"같은 줄 바로 옆 글자: {shown} — 치수·핀 번호·노트 번호 등 품번이 아닌 숫자일 수 있음")
    else:
        reasons.append("같은 줄 바로 옆에 다른 글자 없음")
    return kind, reasons

"""
도면 검토 엔진 (화면 없이도 동작)

    python review.py 도면.pdf            # 검토 결과를 글자로 출력
    python review.py 도면.pdf --debug    # + part list 확인용 PNG 저장
    python review.py 도면폴더            # 폴더 안 PDF 전부

화면 프로그램(review_app.py)도 이 파일의 검토 항목을 그대로 불러다 씁니다.

────────────────────────────────────────────────────────────────
새 검토 항목 추가하는 법
────────────────────────────────────────────────────────────────
    @check("항목 이름")
    def check_xxx(ctx: ReviewContext) -> CheckResult:
        page, rect = ctx.region("coordinates.py 에 저장한 이름")
        ...
        return CheckResult("ok", "한 줄 요약", details=[...], overlays=[...], table=...)

  - 위에서부터 등록된 순서대로 실행됩니다.
  - 앞 항목의 결과는 ctx.results["항목 이름"] 으로 꺼내 쓸 수 있습니다.
    (예: part list 품목 목록 → ctx.results[PART_LIST].data)
  - status: "ok"(통과) / "warn"(확인 필요) / "fail"(실패)
  - overlays: 화면에서 도면 위에 표시할 사각형
  - table   : 화면 아래쪽 표에 보여줄 내용 (행을 누르면 도면에서 그 위치 강조)
  - 함수 안에서 예외가 나도 프로그램은 멈추지 않고 그 항목만 "fail" 로 표시됩니다.
"""

from __future__ import annotations

import argparse
import glob
import os
import sys
import traceback
from dataclasses import dataclass, field
from typing import Any, Callable

import pymupdf

from coordinates import COORDINATES
from partlist import PartListNotFound, find_part_list, save_debug_image


# =====================================================================
# 결과 형식
# =====================================================================
@dataclass
class Overlay:
    """도면 위에 표시할 사각형. 좌표는 PyMuPDF 원본 페이지 좌표(pt)."""
    page: int                      # 0부터 시작하는 페이지 번호
    rect: pymupdf.Rect
    color: str = "#e03131"
    width: int = 2
    label: str = ""


@dataclass
class TableData:
    columns: list[str]
    rows: list[list[str]]
    row_overlays: list[Overlay | None] = field(default_factory=list)   # rows 와 같은 순서


@dataclass
class CheckResult:
    status: str                    # "ok" | "warn" | "fail"
    summary: str
    details: list[str] = field(default_factory=list)
    overlays: list[Overlay] = field(default_factory=list)
    table: TableData | None = None
    data: Any = None               # 다음 검토 항목에서 쓸 원본 데이터
    name: str = ""                 # check() 가 채움


STATUS_TEXT = {"ok": "통과", "warn": "확인 필요", "fail": "실패"}


# =====================================================================
# 검토 상황(열린 도면 + 앞선 결과)
# =====================================================================
@dataclass
class ReviewContext:
    doc: pymupdf.Document
    pdf_path: str
    results: dict[str, CheckResult] = field(default_factory=dict)

    def page(self, key: str) -> pymupdf.Page:
        n = COORDINATES[key]["page"]
        return self.doc[min(n, self.doc.page_count) - 1]

    def region(self, key: str) -> tuple[pymupdf.Page, pymupdf.Rect]:
        """
        coordinates.py 의 영역을 지금 도면에 맞춰 (페이지, Rect)로 돌려준다.
        좌표를 찍은 도면과 용지 크기가 같으면 pt 좌표 그대로, 다르면 비율(norm)로 환산.
        """
        c = COORDINATES[key]
        page = self.page(key)
        r = page.rect * page.derotation_matrix          # 회전 전 원본 페이지 크기
        w, h = abs(r.width), abs(r.height)
        sw, sh = c["page_size"]
        if c["type"] == "point":
            x, y = c["point"] if (abs(w - sw) < 1 and abs(h - sh) < 1) else (c["norm"][0] * w, c["norm"][1] * h)
            return page, pymupdf.Rect(x, y, x, y)
        if abs(w - sw) < 1 and abs(h - sh) < 1:
            return page, pymupdf.Rect(c["rect"])
        nx0, ny0, nx1, ny1 = c["norm"]
        return page, pymupdf.Rect(nx0 * w, ny0 * h, nx1 * w, ny1 * h)


# =====================================================================
# 검토 항목 등록
# =====================================================================
CHECKS: list[tuple[str, Callable[[ReviewContext], CheckResult]]] = []


def check(name: str):
    def deco(fn):
        CHECKS.append((name, fn))
        return fn
    return deco


# ---------------------------------------------------------------------
# 1. Part list 읽기
# ---------------------------------------------------------------------
PART_LIST = "Part list 읽기"
PART_LIST_KEY = "part list"        # coordinates.py 에 저장한 이름


@check(PART_LIST)
def check_part_list(ctx: ReviewContext) -> CheckResult:
    page, header = ctx.region(PART_LIST_KEY)
    try:
        table = find_part_list(page, header)
    except PartListNotFound as e:
        return CheckResult("fail", "part list 표를 찾지 못했습니다.", details=str(e).splitlines(),
                           overlays=[Overlay(page.number, header, "#e03131", 2, "part list 기준 위치")])

    pn = page.number
    overlays = [Overlay(pn, table.rect, "#e03131", 2, f"part list ({table.row_count}행)"),
                Overlay(pn, table.header_rect, "#2f9e44", 2, "")]
    rows = [list(r.values()) for r in table.rows]
    row_overlays = [Overlay(pn, rr, "#f08c00", 3, f"{i}행") for i, rr in enumerate(table.row_rects, 1)]

    details = [
        f"페이지 {pn + 1}, 표 영역 {tuple(round(v, 1) for v in table.rect)} pt",
        f"찾은 방식: {'PDF 선(벡터)' if table.method == 'vector' else '이미지 픽셀(raster)'}",
        f"열: {table.header}",
        f"품목 행 수: {table.row_count} (제목 줄 바로 위 행부터 1, 2, 3 ...)",
    ]
    status, summary = "ok", f"품목 {table.row_count}행을 읽었습니다."
    if table.row_count == 0:
        status, summary = "warn", "제목 줄은 찾았지만 품목 행이 없습니다."
    elif table.method == "raster":
        status = "warn"
        summary += " (선이 이미지라 글자는 읽지 못함 — OCR 필요)"
    elif any(not any(r) for r in rows):
        status = "warn"
        empty = [i for i, r in enumerate(rows, 1) if not any(r)]
        details.append(f"글자가 하나도 없는 행: {empty}")
        summary += f" 빈 행 {len(empty)}개 확인 필요."

    return CheckResult(status, summary, details=details, overlays=overlays,
                       table=TableData(table.header, rows, row_overlays), data=table)


# ---------------------------------------------------------------------
# 2. Part list 번호가 도면에 모두 있는지
# ---------------------------------------------------------------------
PART_NUMBERS = "Part list 번호 도면 표기"
DRAWING_KEY = "도면"               # coordinates.py 에 저장한 도면 영역 이름

_CIRCLED = {chr(0x2460 + i): str(i + 1) for i in range(20)}          # ①~⑳ → 1~20
_STRIP = "()[]{}<>.,:;'\"#*-_ "


def _norm_no(text: str) -> str:
    """번호 표기를 비교하기 쉽게: '(3)', '3.', '03', '③' → '3'"""
    t = "".join(_CIRCLED.get(ch, ch) for ch in text.strip()).strip(_STRIP)
    return str(int(t)) if t.isdigit() else t.upper()


def _no_column(header: list[str]) -> int:
    for i, h in enumerate(header):
        if _norm_no(h).replace(" ", "") in ("NO", "NO.", "번호", "품번", "ITEM"):
            return i
    return 0


def _words_by_no(page, exclude=()):
    """페이지 글자 중 번호로 볼 수 있는 단어 -> {번호: [Rect, ...]} (exclude 영역 안의 글자는 제외)"""
    out = {}
    for w in page.get_text("words"):
        r = pymupdf.Rect(w[:4])
        center = pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
        if any(center in ex for ex in exclude):
            continue
        for part in w[4].replace(",", " ").split():       # '1,2' 처럼 붙어 있는 경우
            n = _norm_no(part)
            if n:
                out.setdefault(n, []).append(r)
    return out


@check(PART_NUMBERS)
def check_part_numbers(ctx: ReviewContext) -> CheckResult:
    pl = ctx.results.get(PART_LIST)
    if not pl or not pl.data:
        return CheckResult("fail", "part list를 읽지 못해서 검토할 수 없습니다.")
    table = pl.data
    page, drawing = ctx.region(DRAWING_KEY)
    pn = page.number

    col = _no_column(table.header)
    in_drawing = _words_by_no(page, exclude=[table.rect])
    in_drawing = {n: [r for r in rs if r.intersects(drawing)] for n, rs in in_drawing.items()}
    elsewhere = _words_by_no(page, exclude=[table.rect, drawing])

    rows, row_ovs, found_ovs = [], [], []
    missing, outside, blank = [], [], []
    for i, row in enumerate(table.rows):
        cells = list(row.values())
        raw = cells[col] if col < len(cells) else ""
        no = _norm_no(raw)
        desc = " / ".join(c for j, c in enumerate(cells) if j != col and c)[:60]
        if not no:
            blank.append(i + 1)
            rows.append([raw, desc, "-", "번호 없음"])
            row_ovs.append(Overlay(pn, table.row_rects[i], "#e67700", 3, "번호 없음"))
            continue
        hits = in_drawing.get(no, [])
        if hits:
            rows.append([raw, desc, str(len(hits)), "있음"])
            found_ovs += [Overlay(pn, r + (-2, -2, 2, 2), "#2f9e44", 2, "") for r in hits]
            row_ovs.append(Overlay(pn, hits[0] + (-3, -3, 3, 3), "#2f9e44", 3, f"No.{raw}"))
        elif elsewhere.get(no):
            outside.append(raw)
            r = elsewhere[no][0]
            rows.append([raw, desc, "0", "도면 영역 밖에만 있음"])
            row_ovs.append(Overlay(pn, r + (-3, -3, 3, 3), "#e67700", 3, f"No.{raw} (영역 밖)"))
        else:
            missing.append(raw)
            rows.append([raw, desc, "0", "없음"])
            row_ovs.append(Overlay(pn, table.row_rects[i], "#e03131", 3, f"No.{raw} 도면에 없음"))

    total = len(table.rows)
    details = [
        f"도면 영역('{DRAWING_KEY}'): {tuple(round(v, 1) for v in drawing)} pt, 번호 열: '{table.header[col] if table.header else col + 1}'",
        f"품목 {total}개 중 도면에 있음 {total - len(missing) - len(outside) - len(blank)}개",
    ]
    if missing:
        details.append(f"도면에 없는 번호: {', '.join(missing)}")
    if outside:
        details.append(f"도면 영역 밖에서만 발견된 번호: {', '.join(outside)} (도면 영역 좌표가 좁은지 확인)")
    if blank:
        details.append(f"번호 칸이 비어 있는 행: {blank}")
    if not page.get_text("words", clip=drawing):
        details.append("도면 영역에서 글자를 하나도 읽지 못했습니다. 글자가 선으로 그려진(외곽선화된) 도면일 수 있습니다.")

    if missing:
        status, summary = "fail", f"도면에 없는 번호 {len(missing)}개: {', '.join(missing)}"
    elif outside or blank:
        status, summary = "warn", "모든 번호를 찾았지만 확인할 것이 있습니다."
    else:
        status, summary = "ok", f"part list 번호 {total}개가 도면에 모두 있습니다."

    overlays = [Overlay(pn, drawing, "#1971c2", 2, "도면 영역")] + found_ovs
    overlays += [o for o, r in zip(row_ovs, rows) if r[3] != "있음"]
    return CheckResult(status, summary, details=details, overlays=overlays,
                       table=TableData(["No.", "품목", "도면 표기 수", "결과"], rows, row_ovs))


# ---------------------------------------------------------------------
# 다음 검토 항목은 여기 아래에 @check(...) 로 추가
# ---------------------------------------------------------------------


# =====================================================================
# 실행
# =====================================================================
def run_review(doc: pymupdf.Document, pdf_path: str = "") -> list[CheckResult]:
    ctx = ReviewContext(doc, pdf_path)
    out = []
    for name, fn in CHECKS:
        try:
            res = fn(ctx)
        except Exception as e:   # 한 항목이 실패해도 나머지는 계속
            res = CheckResult("fail", f"오류: {e}", details=traceback.format_exc().splitlines())
        res.name = name
        ctx.results[name] = res
        out.append(res)
    return out


def reference_overlays(doc: pymupdf.Document) -> list[Overlay]:
    """coordinates.py 에 저장된 기준 영역 전부 (화면에서 회색 점선으로 표시)."""
    ctx = ReviewContext(doc, "")
    out = []
    for key in COORDINATES:
        try:
            page, rect = ctx.region(key)
        except Exception:
            continue
        out.append(Overlay(page.number, rect, "#868e96", 1, key))
    return out


def _print(results, pdf_path, debug):
    print(f"\n=== {os.path.basename(pdf_path)} ===")
    for r in results:
        print(f"\n[{STATUS_TEXT[r.status]}] {r.name}: {r.summary}")
        for d in r.details:
            print(f"    {d}")
        if r.table:
            for i, row in enumerate(r.table.rows, 1):
                print(f"    {i:>3}. " + " | ".join(f"{c}={v}" for c, v in zip(r.table.columns, row)))
    pl = next((r for r in results if r.name == PART_LIST and r.data), None)
    if debug and pl:
        with pymupdf.open(pdf_path) as doc:
            out = os.path.splitext(pdf_path)[0] + "_partlist.png"
            page = ReviewContext(doc, pdf_path).page(PART_LIST_KEY)
            save_debug_image(page, pl.data, out)
            print(f"\n  확인용 그림 저장: {out}")


def main():
    ap = argparse.ArgumentParser(description="도면 PDF 검토 (글자 출력)")
    ap.add_argument("path", help="PDF 파일 또는 PDF가 들어 있는 폴더")
    ap.add_argument("--debug", action="store_true", help="part list 확인용 PNG 저장")
    args = ap.parse_args()

    files = sorted(glob.glob(os.path.join(args.path, "*.pdf"))) if os.path.isdir(args.path) else [args.path]
    if not files:
        sys.exit("PDF 파일이 없습니다.")
    for f in files:
        with pymupdf.open(f) as doc:
            results = run_review(doc, f)
        _print(results, f, args.debug)


if __name__ == "__main__":
    main()

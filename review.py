"""
도면 검토 프로그램 (실행 파일)

사용법
    python review.py 도면.pdf             # 검토 결과 출력
    python review.py 도면.pdf --debug     # + 찾은 영역을 색칠한 PNG 저장 (<pdf이름>_partlist.png)
    python review.py 폴더경로 --debug     # 폴더 안 PDF 전부

구성
    coordinates.py      : pdf_coord_picker.py 로 찍은 좌표 (기준 위치)
    partlist.py         : part list 표 찾기 / 읽기
    review.py (이 파일) : 도면을 열어 좌표를 맞추고 검토 항목들을 차례로 실행
"""

import argparse
import glob
import os
import sys

import pymupdf

from coordinates import COORDINATES
from partlist import PartListNotFound, find_part_list, save_debug_image

PART_LIST_KEY = "part list"   # coordinates.py 에 저장한 이름


# ---------------------------------------------------------------------
# 좌표 맞추기
# ---------------------------------------------------------------------
def region(page: pymupdf.Page, key: str) -> pymupdf.Rect:
    """
    coordinates.py 의 영역을 지금 열린 도면 페이지에 맞춰 돌려준다.
    좌표를 찍은 도면과 용지 크기가 같으면 저장한 pt 좌표를 그대로 쓰고,
    다르면 비율(norm)로 환산한다.
    """
    c = COORDINATES[key]
    r = page.rect * page.derotation_matrix          # 회전 전 원본 페이지 크기
    w, h = abs(r.width), abs(r.height)
    sw, sh = c["page_size"]
    if abs(w - sw) < 1 and abs(h - sh) < 1:
        return pymupdf.Rect(c["rect"])
    nx0, ny0, nx1, ny1 = c["norm"]
    return pymupdf.Rect(nx0 * w, ny0 * h, nx1 * w, ny1 * h)


def page_of(doc: pymupdf.Document, key: str) -> pymupdf.Page:
    n = COORDINATES[key]["page"]
    return doc[min(n, doc.page_count) - 1]


# ---------------------------------------------------------------------
# 검토 항목
# ---------------------------------------------------------------------
def check_part_list(doc, pdf_path, debug=False):
    """Part list 표를 찾아 품목 행을 읽는다."""
    page = page_of(doc, PART_LIST_KEY)
    try:
        table = find_part_list(page, region(page, PART_LIST_KEY))
    except PartListNotFound as e:
        print(f"  [실패] {e}")
        return None

    print(f"  표 위치 : {tuple(round(v, 1) for v in table.rect)}  ({table.method} 방식)")
    print(f"  열      : {table.header}")
    print(f"  품목 수 : {table.row_count}")
    for i, row in enumerate(table.rows, 1):
        print(f"    {i:>2}. " + " | ".join(f"{k}={v}" for k, v in row.items()))

    if debug:
        out = os.path.splitext(pdf_path)[0] + "_partlist.png"
        save_debug_image(page, table, out)
        print(f"  확인용 그림 저장: {out}")
    return table


# 앞으로 검토 항목은 여기에 함수로 추가 (이름, 함수)
CHECKS = [
    ("Part list 읽기", check_part_list),
]


# ---------------------------------------------------------------------
def review(pdf_path, debug=False):
    print(f"\n=== {os.path.basename(pdf_path)} ===")
    with pymupdf.open(pdf_path) as doc:
        results = {}
        for name, fn in CHECKS:
            print(f"\n[{name}]")
            results[name] = fn(doc, pdf_path, debug=debug)
    return results


def main():
    ap = argparse.ArgumentParser(description="도면 PDF 검토")
    ap.add_argument("path", help="PDF 파일 또는 PDF가 들어 있는 폴더")
    ap.add_argument("--debug", action="store_true", help="찾은 영역을 표시한 PNG 저장")
    args = ap.parse_args()

    if os.path.isdir(args.path):
        files = sorted(glob.glob(os.path.join(args.path, "*.pdf")))
    else:
        files = [args.path]
    if not files:
        sys.exit("PDF 파일이 없습니다.")
    for f in files:
        review(f, debug=args.debug)


if __name__ == "__main__":
    main()

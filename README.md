# autodebug

도면 PDF 검토 프로그램.

## pdf_coord_picker.py — 도면 좌표 수집기

PDF 도면을 열고 마우스로 점/영역을 찍으면, 이름과 함께 `coordinates.py`에 파이썬 코드로 저장합니다.

```
pip install -r requirements.txt
python pdf_coord_picker.py [도면.pdf]
```

- 클릭: 점 좌표 추가 / 드래그: 사각 영역 좌표 추가
- Ctrl+휠: 확대/축소, PageUp/PageDown: 페이지 이동
- 오른쪽 목록 더블클릭: 해당 위치로 이동 / Delete: 삭제

좌표는 PDF 포인트(pt) 단위, 페이지 왼쪽 위 원점(PyMuPDF 기준)으로 저장되며,
회전된 페이지도 회전 전 원본 좌표로 저장됩니다.

```python
from coordinates import COORDINATES
import pymupdf

c = COORDINATES["표제란"]
page = pymupdf.open("도면.pdf")[c["page"] - 1]
print(page.get_text("text", clip=pymupdf.Rect(c["rect"])))
```

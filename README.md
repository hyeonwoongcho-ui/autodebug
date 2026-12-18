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

## review.py — 도면 검토

```
python review.py 도면.pdf            # 검토 결과 출력
python review.py 도면.pdf --debug    # + 찾은 영역을 색칠한 PNG 저장 (<pdf이름>_partlist.png)
python review.py 도면폴더 --debug    # 폴더 안 PDF 전부
```

| 파일 | 역할 |
|---|---|
| `coordinates.py` | 기준 좌표 (pdf_coord_picker.py로 생성) |
| `partlist.py` | part list 표 찾기: 제목 줄부터 위로 표 테두리가 끝나는 곳까지 스캔, 칸별 텍스트 읽기 |
| `review.py` | 실행 파일. 검토 항목은 `CHECKS` 목록에 함수로 추가 |

Part list는 PDF의 벡터 선으로 찾고, 선이 이미지뿐인 스캔 도면이면 렌더링한 그림의 검은 픽셀 줄로 찾습니다
(스캔 도면은 글자 레이어가 없어 칸 내용은 비어 나옵니다). 감지 기준값은 `partlist.py` 맨 위 상수로 조정합니다.

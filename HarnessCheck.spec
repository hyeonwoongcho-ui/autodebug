# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 설정: 하네스 도면 검도 프로그램을 실행 파일 하나(HarnessCheck)로 묶는다.
#   pyinstaller --noconfirm HarnessCheck.spec      → dist/HarnessCheck.exe (윈도우)
# 부품 DB 엑셀과 좌표 파일을 안에 넣고, 처음 실행할 때 exe 옆으로 복사한다(apppaths.py).
# 환경 변수 HC_CONSOLE=1 이면 글자 출력 창이 있는 버전으로 만든다 (명령줄 review/db 용).
import os

block_cipher = None

a = Analysis(
    ["harness_check.py"],
    pathex=[],
    binaries=[],
    datas=[(os.path.join("data", "harness_parts_db.xlsx"), "data"), ("coordinates.py", ".")],
    hiddenimports=["review_app", "pdf_coord_picker", "review", "partsdb", "assembly", "digikey", "coordio", "openpyxl"],
    hookspath=[],
    runtime_hooks=[],
    excludes=["matplotlib", "numpy.tests", "pandas", "PIL.ImageQt", "PyQt5", "PySide6"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="HarnessCheck",
    debug=False,
    strip=False,
    upx=False,
    console=os.environ.get("HC_CONSOLE") == "1",
)

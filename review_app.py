"""
도면 검토 프로그램 (화면)

    python review_app.py              # 실행 후 [PDF 열기]
    python review_app.py 도면.pdf      # 바로 열고 검토

  - PDF를 열면 review.py 에 등록된 검토 항목을 전부 실행하고 결과를 보여줍니다.
  - 오른쪽 위 목록에서 항목을 고르면 도면에서 해당 위치를 강조합니다.
  - 오른쪽 아래 표(예: part list 품목)에서 행을 고르면 도면에서 그 행을 강조합니다.
  - 새 검토 항목은 review.py 에 @check 로 추가하면 이 화면에 자동으로 나타납니다.
  - (선택) pip install tkinterdnd2 를 하면 PDF 파일을 창에 끌어다 놓아 열 수 있습니다.
"""

import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import pymupdf

import review
from pdf_viewer import PdfViewer

try:                                   # 끌어다 놓기 (설치돼 있을 때만)
    from tkinterdnd2 import DND_FILES, TkinterDnD
    _Base = TkinterDnD.Tk
except Exception:
    DND_FILES, _Base = None, tk.Tk

STATUS_STYLE = {"ok": ("✔ 통과", "#2b8a3e"), "warn": ("⚠ 확인 필요", "#e67700"), "fail": ("✖ 실패", "#c92a2a")}


class ReviewApp(_Base):
    def __init__(self, pdf_path=None):
        super().__init__()
        self.title("도면 검토")
        self.geometry("1500x920")
        self.doc = None
        self.pdf_path = None
        self.results = []

        self._build_ui()
        if DND_FILES:
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self._on_drop)
        if pdf_path:
            self.after(100, lambda: self.open_pdf(pdf_path))

    # =================================================================
    # 화면 구성
    # =================================================================
    def _build_ui(self):
        bar = ttk.Frame(self, padding=4)
        bar.pack(side=tk.TOP, fill=tk.X)
        ttk.Button(bar, text="PDF 열기", command=self.ask_open).pack(side=tk.LEFT)
        ttk.Button(bar, text="다시 검토", command=self.run_review).pack(side=tk.LEFT, padx=4)
        ttk.Separator(bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=6)
        ttk.Button(bar, text="◀", width=3, command=lambda: self.viewer.goto_page(self.viewer.page_index - 1)).pack(side=tk.LEFT)
        self.page_var = tk.StringVar(value="- / -")
        ttk.Label(bar, textvariable=self.page_var, width=9, anchor="center").pack(side=tk.LEFT)
        ttk.Button(bar, text="▶", width=3, command=lambda: self.viewer.goto_page(self.viewer.page_index + 1)).pack(side=tk.LEFT)
        ttk.Separator(bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=6)
        ttk.Button(bar, text="－", width=3, command=lambda: self.viewer.set_zoom(self.viewer.zoom / 1.25)).pack(side=tk.LEFT)
        self.zoom_var = tk.StringVar(value="")
        ttk.Label(bar, textvariable=self.zoom_var, width=6, anchor="center").pack(side=tk.LEFT)
        ttk.Button(bar, text="＋", width=3, command=lambda: self.viewer.set_zoom(self.viewer.zoom * 1.25)).pack(side=tk.LEFT)
        ttk.Button(bar, text="화면 맞춤", command=lambda: self.viewer.fit_page()).pack(side=tk.LEFT, padx=4)
        self.ref_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="기준 영역 표시", variable=self.ref_var,
                        command=self._toggle_refs).pack(side=tk.LEFT, padx=8)
        self.file_var = tk.StringVar(value="PDF를 열어주세요" + (" (창에 끌어다 놓아도 됩니다)" if DND_FILES else ""))
        ttk.Label(bar, textvariable=self.file_var, foreground="#555").pack(side=tk.LEFT, padx=8)

        self.status_var = tk.StringVar()
        ttk.Label(self, textvariable=self.status_var, relief=tk.SUNKEN, anchor="w",
                  padding=(6, 2)).pack(side=tk.BOTTOM, fill=tk.X)

        main = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        main.pack(fill=tk.BOTH, expand=True)

        # 왼쪽: 도면
        self.viewer = PdfViewer(main, on_page_change=self._on_page_change, on_mouse=self._on_mouse)
        main.add(self.viewer, weight=3)

        # 오른쪽: 결과
        right = ttk.PanedWindow(main, orient=tk.VERTICAL)
        main.add(right, weight=2)

        top = ttk.Frame(right, padding=4)
        ttk.Label(top, text="검토 항목", font=("", 10, "bold")).pack(anchor="w")
        self.check_tree = ttk.Treeview(top, columns=("status", "summary"), show="tree headings", height=8)
        self.check_tree.heading("#0", text="항목")
        self.check_tree.heading("status", text="결과")
        self.check_tree.heading("summary", text="요약")
        self.check_tree.column("#0", width=150)
        self.check_tree.column("status", width=90, anchor="center")
        self.check_tree.column("summary", width=360)
        for key, (_, color) in STATUS_STYLE.items():
            self.check_tree.tag_configure(key, foreground=color)
        self.check_tree.pack(fill=tk.BOTH, expand=True)
        self.check_tree.bind("<<TreeviewSelect>>", self._on_check_select)
        right.add(top, weight=1)

        bottom = ttk.Frame(right, padding=4)
        self.detail_title = tk.StringVar(value="상세")
        ttk.Label(bottom, textvariable=self.detail_title, font=("", 10, "bold")).pack(anchor="w")
        tframe = ttk.Frame(bottom)
        tframe.pack(fill=tk.BOTH, expand=True)
        self.table = ttk.Treeview(tframe, show="headings")
        tv = ttk.Scrollbar(tframe, orient=tk.VERTICAL, command=self.table.yview)
        th = ttk.Scrollbar(tframe, orient=tk.HORIZONTAL, command=self.table.xview)
        self.table.configure(yscrollcommand=tv.set, xscrollcommand=th.set)
        self.table.grid(row=0, column=0, sticky="nsew")
        tv.grid(row=0, column=1, sticky="ns")
        th.grid(row=1, column=0, sticky="ew")
        tframe.rowconfigure(0, weight=1)
        tframe.columnconfigure(0, weight=1)
        self.table.bind("<<TreeviewSelect>>", self._on_row_select)

        self.details = tk.Text(bottom, height=8, wrap="word", font=("Consolas", 9), relief=tk.FLAT,
                               background="#f8f9fa")
        self.details.pack(fill=tk.X, pady=(4, 0))
        self.details.configure(state="disabled")
        right.add(bottom, weight=2)

        self.bind("<Control-o>", lambda e: self.ask_open())
        self.bind("<F5>", lambda e: self.run_review())
        self.bind("<Prior>", lambda e: self.viewer.goto_page(self.viewer.page_index - 1))
        self.bind("<Next>", lambda e: self.viewer.goto_page(self.viewer.page_index + 1))

    # =================================================================
    # PDF 열기 / 검토 실행
    # =================================================================
    def ask_open(self):
        path = filedialog.askopenfilename(title="검토할 도면 PDF",
                                          filetypes=[("PDF 파일", "*.pdf"), ("모든 파일", "*.*")])
        if path:
            self.open_pdf(path)

    def _on_drop(self, event):
        files = self.tk.splitlist(event.data)
        pdfs = [f for f in files if f.lower().endswith(".pdf")]
        if pdfs:
            self.open_pdf(pdfs[0])

    def open_pdf(self, path):
        try:
            doc = pymupdf.open(path)
            if doc.page_count == 0:
                raise ValueError("페이지가 없는 PDF입니다.")
        except Exception as e:
            messagebox.showerror("열기 실패", f"PDF를 열 수 없습니다.\n{e}")
            return
        if self.doc:
            self.doc.close()
        self.doc, self.pdf_path = doc, path
        self.file_var.set(os.path.basename(path))
        self.title(f"도면 검토 - {os.path.basename(path)}")
        self.viewer.set_document(doc)
        self.after(80, self.run_review)

    def run_review(self):
        if not self.doc:
            return
        self.status_var.set("검토 중...")
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            self.results = review.run_review(self.doc, self.pdf_path)
        finally:
            self.config(cursor="")

        self.check_tree.delete(*self.check_tree.get_children())
        for i, r in enumerate(self.results):
            text, _ = STATUS_STYLE[r.status]
            self.check_tree.insert("", tk.END, iid=str(i), text=r.name, values=(text, r.summary), tags=(r.status,))

        all_overlays = [o for r in self.results for o in r.overlays]
        self.viewer.set_overlays(all_overlays, review.reference_overlays(self.doc))
        counts = {k: sum(r.status == k for r in self.results) for k in STATUS_STYLE}
        self.status_var.set(f"검토 완료: 통과 {counts['ok']} / 확인 필요 {counts['warn']} / 실패 {counts['fail']}")
        if self.results:
            self.check_tree.selection_set("0")

    # =================================================================
    # 선택 처리
    # =================================================================
    def _current_result(self):
        sel = self.check_tree.selection()
        return self.results[int(sel[0])] if sel else None

    def _on_check_select(self, _e=None):
        r = self._current_result()
        if not r:
            return
        self.detail_title.set(f"상세 — {r.name}")
        self._fill_table(r.table)
        self.details.configure(state="normal")
        self.details.delete("1.0", tk.END)
        self.details.insert(tk.END, "\n".join([r.summary, ""] + r.details))
        self.details.configure(state="disabled")
        self.viewer.set_highlights(r.overlays[:1])

    def _fill_table(self, data):
        t = self.table
        t.delete(*t.get_children())
        if not data:
            t["columns"] = ("info",)
            t.heading("info", text="")
            t.column("info", width=300)
            return
        cols = ["#"] + [c or f"열{i + 1}" for i, c in enumerate(data.columns)]
        ids = [f"c{i}" for i in range(len(cols))]
        t["columns"] = ids
        for cid, name in zip(ids, cols):
            t.heading(cid, text=name)
            t.column(cid, width=40 if cid == "c0" else max(60, min(220, len(name) * 12)),
                     anchor="center" if cid == "c0" else "w", stretch=cid != "c0")
        for i, row in enumerate(data.rows):
            t.insert("", tk.END, iid=str(i), values=[i + 1] + list(row))

    def _on_row_select(self, _e=None):
        r = self._current_result()
        sel = self.table.selection()
        if not r or not r.table or not sel:
            return
        idx = [int(s) for s in sel]
        ovs = [r.table.row_overlays[i] for i in idx if i < len(r.table.row_overlays)]
        self.viewer.set_highlights(ovs)

    # =================================================================
    def _toggle_refs(self):
        self.viewer.show_references = self.ref_var.get()
        self.viewer.draw_overlays()

    def _on_page_change(self, idx, count, zoom):
        self.page_var.set(f"{idx + 1} / {count}")
        self.zoom_var.set(f"{zoom * 100:.0f}%")

    def _on_mouse(self, x, y):
        self.status_var.set(f"x = {x:.1f} pt   y = {y:.1f} pt")


if __name__ == "__main__":
    ReviewApp(sys.argv[1] if len(sys.argv) > 1 else None).mainloop()

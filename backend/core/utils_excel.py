# === FILE: backend/core/utils_excel.py ===
from __future__ import annotations
import re
from typing import List, Optional, Any, Dict, Tuple
from openpyxl import load_workbook


def clean_str(s: Any) -> str:
    if s is None:
        return ""
    text = str(s)
    text = re.sub(r"\s+", " ", text, flags=re.MULTILINE).strip()
    return text


def col_letter(idx0: int) -> str:
    n = idx0 + 1
    s = ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def cell_ref(letter: str, row_1: int) -> str:
    return f"{letter}{row_1}"


def load_active_ws(path: str):
    wb = load_workbook(path, data_only=True)
    ws = wb.active
    return ws


def get_preview(path: str, nrows: int = 30) -> Dict[str, List[List[str]]]:
    ws = load_active_ws(path)
    rows = []
    max_r = min(ws.max_row, nrows)
    max_c = ws.max_column
    for r in range(1, max_r + 1):
        row = []
        for c in range(1, max_c + 1):
            row.append(clean_str(ws.cell(r, c).value))
        rows.append(row)
    return {"rows": rows}


def around_rows(path: str, row_center: int, radius: int = 3) -> List[List[str]]:
    ws = load_active_ws(path)
    r1 = max(1, row_center - radius)
    r2 = min(ws.max_row, row_center + radius)
    out = []
    for r in range(r1, r2 + 1):
        out.append([clean_str(ws.cell(r, c).value) for c in range(1, ws.max_column + 1)])
    return out


# ---- Дополнительно для segmenter ----

def iter_text(ws, r1: int, r2: int, c1: int, c2: int):
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            yield r, c, clean_str(ws.cell(r, c).value)


def find_regex(ws, r1: int, r2: int, c1: int, c2: int, pattern: re.Pattern):
    hits = []
    for r, c, text in iter_text(ws, r1, r2, c1, c2):
        if text and pattern.search(text):
            hits.append((r, c, text))
    return hits

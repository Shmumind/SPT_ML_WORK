# === FILE: backend/ml/segmenter.py ===
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from openpyxl import load_workbook

from ..core.utils_excel import clean_str, col_letter


@dataclass
class Rect:
    r1: int
    r2: int
    c1: int
    c2: int
    header_row: int


@dataclass
class Segments:
    above: Tuple[int, int]
    table: Tuple[int, int, int, int, int]  # headerRow, dataStart, dataEnd, cLeft, cRight
    below: Tuple[int, int]


HEADER_TOKENS = [
    r"наимен", r"работ", r"ед\.?\s*изм", r"кол-?во", r"колич", r"цена", r"стоим",
    r"смр", r"материал", r"ндс", r"сумма", r"итого", r"всего"
]
HEADER_RE = re.compile("|".join(HEADER_TOKENS), re.I)

RE_VAT_WITHOUT = re.compile(r"\bбез\s*ндс\b", re.I)
RE_VAT_RATE = re.compile(r"\bндс\b[^0-9%]*(\d{1,2})\s*%?", re.I)
RE_VAT_WITH = re.compile(r"\bс\s*ндс\b|\bв\s*т\.?\s*ч\.?\s*ндс\b", re.I)


class TableMerger:
    """
    Находит все табличные прямоугольники на активном листе, группирует вертикально близкие,
    объединяет их в одну логическую таблицу (SCHEMA строится по меткам шапки) и определяет НДС.
    """

    def __init__(self, preview_rows: int = 300, header_scan_rows: int = 120, max_scan_rows: int = 2000, max_cols_scan: int = 200) -> None:
        self.preview_rows = preview_rows
        self.header_scan_rows = header_scan_rows
        self.max_scan_rows = max_scan_rows      # <<< ЖЁСТКИЙ КЭП ПО СТРОКАМ ДЛЯ ГЛУБОКОЙ ПРОХОДКИ
        self.max_cols_scan = max_cols_scan      # <<< ЖЁСТКИЙ КЭП ПО КОЛОНКАМ ДЛЯ ПОЛОС ПРОСМОТРА

    # ---------- базовые утилиты по листу ----------
    def _sheet_rows(self, path: str, max_rows: Optional[int] = None) -> List[List[str]]:
        wb = load_workbook(path, data_only=True)
        ws = wb.active
        max_r = min(ws.max_row, max_rows or ws.max_row, self.preview_rows)
        max_c = min(ws.max_column, self.max_cols_scan)
        out: List[List[str]] = []
        for r in range(1, max_r + 1):
            row = [clean_str(ws.cell(r, c).value) for c in range(1, max_c + 1)]
            out.append(row)
        return out

    def _nonempty_count(self, row: List[str]) -> int:
        return sum(1 for x in row if x)

    def _alpha_ratio(self, row: List[str]) -> float:
        if not row:
            return 0.0
        import string
        has_alpha = [any(ch.isalpha() for ch in cell) for cell in row]
        return sum(has_alpha) / len(row)

    def _header_signal(self, row: List[str]) -> int:
        return sum(1 for x in row if x and HEADER_RE.search(x))

    def _score_header_row(self, row: List[str]) -> float:
        import math
        return 2.0 * self._header_signal(row) + 1.0 * math.log1p(self._nonempty_count(row)) + 0.5 * self._alpha_ratio(row)

    # ---------- поиск таблиц ----------
    def find_tables(self, path: str) -> List[Rect]:
        rows = self._sheet_rows(path, max_rows=self.preview_rows)
        if not rows:
            return []

        best_headers: List[int] = []
        # ищем строки-шапки в первых header_scan_rows
        limit = min(len(rows), self.header_scan_rows)
        scores = [(r, self._score_header_row(rows[r - 1])) for r in range(1, limit + 1)]
        # отберём кандидатов со score > порога
        threshold = max(s for _, s in scores) * 0.6 if scores else 0.0
        cand_rows = [r for r, s in scores if s >= threshold and self._header_signal(rows[r - 1]) >= 1 and self._nonempty_count(rows[r - 1]) >= 2]
        if not cand_rows:
            # fallback: самая плотная строка
            cand_rows = [max(range(1, limit + 1), key=lambda r: self._nonempty_count(rows[r - 1]))]

        # вокруг каждого кандидата определим прямоугольник таблицы
        rects: List[Rect] = []
        for hr in cand_rows:
            # оценим c1..c2
            row = rows[hr - 1]
            max_c = len(row)
            # колонки, где есть данные вокруг шапки
            cols_active: List[int] = []
            for c in range(1, max_c + 1):
                band_vals = []
                for rb in range(max(1, hr - 2), min(len(rows), hr + 12) + 1):
                    if c - 1 < len(rows[rb - 1]):
                        band_vals.append(rows[rb - 1][c - 1])
                if sum(1 for v in band_vals if v) >= 2:
                    cols_active.append(c)
            if not cols_active:
                continue
            c1, c2 = min(cols_active), max(cols_active)

            # вниз до пустых
            r2 = hr
            empty_streak = 0
            r = hr + 1
            while r <= len(rows):
                rowr = rows[r - 1]
                # непустые в табличной зоне
                nonempty = 0
                for c in range(c1, min(c2, len(rowr)) + 1):
                    if rowr[c - 1]:
                        nonempty += 1
                if nonempty == 0:
                    empty_streak += 1
                else:
                    empty_streak = 0
                    r2 = r
                if empty_streak >= 3:
                    break
                r += 1

            rects.append(Rect(r1=hr, r2=r2, c1=c1, c2=c2, header_row=hr))

        # Удалим перекрывающиеся/дубликаты (оставим самые широкие)
        rects.sort(key=lambda R: (R.r1, - (R.c2 - R.c1 + 1), - (R.r2 - R.r1 + 1)))
        unique: List[Rect] = []
        for R in rects:
            if not unique:
                unique.append(R)
                continue
            last = unique[-1]
            # если очень близко по шапке и схоже — пропустим дубль
            if abs(R.header_row - last.header_row) <= 1 and abs((R.c2 - R.c1) - (last.c2 - last.c1)) <= 1:
                continue
            unique.append(R)
        return unique

    def group_tables(self, rects: List[Rect], gap_rows: int = 20) -> List[List[Rect]]:
        if not rects:
            return []
        rects = sorted(rects, key=lambda R: R.header_row)
        groups: List[List[Rect]] = []
        cur: List[Rect] = [rects[0]]
        for R in rects[1:]:
            prev = cur[-1]
            vertical_touch = (R.r1 <= prev.r2 + gap_rows)
            if vertical_touch:
                cur.append(R)
            else:
                groups.append(cur)
                cur = [R]
        groups.append(cur)
        return groups

    # ---------- НДС ----------
    def _detect_vat_blocks(self, text_blocks: List[str]) -> Tuple[bool, Optional[int], float]:
        """
        Возвращает (hasVAT, rate, confidence)
        """
        text = " ".join([t for t in text_blocks if t])
        if RE_VAT_WITHOUT.search(text):
            return False, 0, 0.99
        m = RE_VAT_RATE.search(text)
        if m:
            rate = int(m.group(1))
            return True, rate, 0.95
        if RE_VAT_WITH.search(text):
            return True, 20, 0.85
        return False, None, 0.0

    # ---------- merge группы ----------
    def merge_group(self, path: str, group: List[Rect]) -> Dict[str, object]:
        wb = load_workbook(path, data_only=True)
        ws = wb.active

        # границы группы
        r1 = min(g.r1 for g in group)
        r2 = max(g.r2 for g in group)
        c1 = min(g.c1 for g in group)
        c2 = max(g.c2 for g in group)
        header_row = min(g.header_row for g in group)
        data_start = header_row + 1

        # Безопасные лимиты: ограничим реальный проход по строкам/колонкам
        safe_max_row = min(ws.max_row, header_row + self.max_scan_rows)
        safe_max_col = min(ws.max_column, max(c2 + 3, c2), self.max_cols_scan)

        # Полоса вокруг шапки для поиска НДС
        head_band = []
        hr1 = max(1, header_row - 6)
        hr2 = min(safe_max_row, header_row + 6)
        for r in range(hr1, hr2 + 1):
            cells = [clean_str(ws.cell(r, c).value) for c in range(c1, min(safe_max_col, c2 + 3) + 1)]
            head_band.extend(cells)

        # Поиск конца данных вниз от data_start, но не глубже safe_max_row
        data_end = data_start
        empty_streak = 0
        rr = data_start
        while rr <= safe_max_row:
            row_vals = [clean_str(ws.cell(rr, c).value) for c in range(c1, c2 + 1)]
            if any(row_vals):
                data_end = rr
                empty_streak = 0
            else:
                empty_streak += 1
            if empty_streak >= 3:
                break
            rr += 1

        # Полоса хвоста таблицы (ограниченная)
        tail_band = []
        tr1 = max(1, data_end - 10)
        tr2 = min(safe_max_row, data_end + 20)
        for r in range(tr1, tr2 + 1):
            cells = [clean_str(ws.cell(r, c).value) for c in range(1, safe_max_col + 1)]
            tail_band.extend(cells)

        has_vat, rate, conf = self._detect_vat_blocks(head_band + tail_band)

        # segments (используем безопасные границы)
        seg = Segments(
            above=(1, max(1, header_row - 1)),
            table=(header_row, data_start, data_end, c1, c2),
            below=(min(safe_max_row, data_end + 1), safe_max_row),
        )

        merge_info = {
            "tables_found": len(group),
            "groups": 1,
            "notes": [f"Merged {len(group)} adjacent tables"] if len(group) > 1 else [],
        }

        vat = {
            "hasVAT": bool(has_vat),
            "rate": int(rate) if isinstance(rate, int) else (20 if has_vat else 0),
            "sourceCell": None,
            "confidence": float(conf),
        }

        return {
            "segments": seg,
            "merge_info": merge_info,
            "vat": vat,
        }

# === FILE: backend/ml/column_detector.py ===
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import torch
from openpyxl import load_workbook
from sentence_transformers import SentenceTransformer
from torch import nn

from ..core.utils_excel import clean_str, col_letter
from .labels import TARGET_LABELS, heuristic_score
from .segmenter import TableMerger, Segments


@dataclass
class ColumnFeature:
    column_index: int  # 1-based
    header_text: str
    sample_text: str
    header_row: int


class ExcelFeatureExtractor:
    def __init__(self, sample_rows: int = 3, max_cols: int = 200) -> None:
        self.sample_rows = sample_rows
        self.max_cols = max_cols

    def _detect_header_row(self, ws) -> int:
        for r in range(1, min(50, ws.max_row) + 1):
            vals = [clean_str(ws.cell(r, c).value) for c in range(1, ws.max_column + 1)]
            nonempty = [v for v in vals if v]
            header_signal = sum(1 for v in vals if re.search(r"(наимен|ед\.?\s*изм|кол-?во|цена|стоим|ндс)", v, re.I))
            if len(nonempty) >= 2 and header_signal >= 1:
                return r
        return 1

    def extract_rect(self, file_path: str, header_row: int, c1: int, c2: int) -> List[ColumnFeature]:
        wb = load_workbook(file_path, data_only=True)
        ws = wb.active
        feats: List[ColumnFeature] = []
        c2 = min(c2, self.max_cols)

        for c in range(c1, c2 + 1):
            h = clean_str(ws.cell(header_row, c).value)
            if not h:
                continue
            samples = []
            for r in range(header_row + 1, min(ws.max_row, header_row + self.sample_rows) + 1):
                samples.append(clean_str(ws.cell(r, c).value))
            sample_text = " | ".join([s for s in samples if s])
            feats.append(ColumnFeature(column_index=c, header_text=h, sample_text=sample_text, header_row=header_row))
        return feats


class ColumnDetectorModel:
    def __init__(self, model_dir: str, device: Optional[str] = None) -> None:
        self.model_dir = model_dir
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.available = False

        cfg_path = os.path.join(model_dir, "config.json")
        cls_path = os.path.join(model_dir, "classifier.pt")
        if os.path.exists(cfg_path) and os.path.exists(cls_path):
            with open(cfg_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            self.backbone_name = cfg.get("backbone_name", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
            self.embedding_dim = int(cfg.get("embedding_dim", 384))
            self.encoder = SentenceTransformer(self.backbone_name, device=self.device)
            self.classifier = nn.Linear(self.embedding_dim, int(cfg.get("num_labels", len(TARGET_LABELS))))
            state = torch.load(cls_path, map_location=self.device)
            self.classifier.load_state_dict(state)
            self.classifier.to(self.device).eval()
            self.available = True
        else:
            self.encoder = None
            self.classifier = None

    def predict_proba(self, pairs: List[Tuple[str, str]]) -> np.ndarray:
        if not self.available or self.encoder is None or self.classifier is None:
            return np.ones((len(pairs), len(TARGET_LABELS)), dtype=np.float32) / float(len(TARGET_LABELS))
        texts = [f"{h} [SEP] {s}" if s else h for h, s in pairs]
        with torch.no_grad():
            emb = self.encoder.encode(texts, batch_size=64, convert_to_tensor=True, show_progress_bar=False)
            logits = self.classifier(emb)
            probs = torch.softmax(logits, dim=-1).cpu().numpy()
        return probs


class ColumnDetectionService:
    """
    1) Через TableMerger получаем сегменты, объединение таблиц и НДС
    2) По объединённой шапке определяем лучшие колонки для нужных меток (модель + эвристика)
    3) Извлекаем номер/дату договора из надтабличной части и Заказчик/Подрядчик из подтабличной
    """

    RE_CONTRACT_NUM = re.compile(r"(договор|контракт)\s*№\s*([A-Za-z0-9\-\/]+)", re.I)
    RE_DATE_NUM = re.compile(r"(\d{1,2})[.\-/](\d{1,2})[.\-/](\d{2,4})")
    RE_DATE_TEXT = re.compile(r"[«\"]?\s*(\d{1,2})\s*[»\"]?\s+[а-яА-Я]+?\s+(\d{4})\s*г\.?", re.I)
    RE_CUSTOMER = re.compile(r"^\s*заказчик\s*:?\s*(.+)$", re.I)
    RE_CONTRACTOR = re.compile(r"^\s*(?:подрядчик|исполнитель|поставщик)\s*:?\s*(.+)$", re.I)



    def __init__(self, model_dir: str = "models/column_classifier", threshold: float = 0.70) -> None:
        self.model = ColumnDetectorModel(model_dir)
        self.extractor = ExcelFeatureExtractor()
        self.merger = TableMerger()
        self.threshold = threshold

    def _extract_contract(self, path: str, seg: Segments) -> Dict[str, object]:
        wb = load_workbook(path, data_only=True)
        ws = wb.active
        r1, r2 = seg.above
        num = None
        num_cell = None
        date_val = None
        date_cell = None
        # идём сверху вниз
        for r in range(r1, r2 + 1):
            texts = [clean_str(ws.cell(r, c).value) for c in range(1, ws.max_column + 1)]
            line = " ".join([t for t in texts if t])
            if not line:
                continue
            if num is None:
                m = self.RE_CONTRACT_NUM.search(line)
                if m:
                    num = m.group(2)
                    num_cell = f"A{r}"
            if date_val is None:
                m1 = self.RE_DATE_NUM.search(line)
                m2 = self.RE_DATE_TEXT.search(line)
                if m1:
                    date_val = f"{m1.group(1)}.{m1.group(2)}.{m1.group(3)}"
                    date_cell = f"A{r}"
                elif m2:
                    date_val = f"{m2.group(1)} {m2.group(2)}"
                    date_cell = f"A{r}"
            if num and date_val:
                break
        return {
            "number": {"value": num, "cell": num_cell, "confidence": 0.95 if num else 0.0},
            "date": {"value": date_val, "cell": date_cell, "confidence": 0.95 if date_val else 0.0},
        }

    def _extract_parties(self, path: str, seg: Segments) -> Dict[str, object]:
        wb = load_workbook(path, data_only=True)
        ws = wb.active
        r1, r2 = seg.below
        customer = None
        contractor = None
        cust_cell = None
        contr_cell = None
        for r in range(r1, r2 + 1):
            text = " ".join([clean_str(ws.cell(r, c).value) for c in range(1, ws.max_column + 1)])
            if not text:
                continue
            if customer is None:
                m = self.RE_CUSTOMER.search(text)
                if m:
                    customer = m.group(1).strip()
                    cust_cell = f"A{r}"
            if contractor is None:
                m2 = self.RE_CONTRACTOR.search(text)
                if m2:
                    # если совпал альтернативный ярлык — берём всю строку
                    contractor = m2.group(0).split(":")[-1].strip() if ":" in m2.group(0) else m2.group(0).strip()
                    contr_cell = f"A{r}"
            if customer and contractor:
                break
        return {
            "customer": {"name": customer, "cell": cust_cell, "details": {}, "confidence": 0.85 if customer else 0.0},
            "contractor": {"name": contractor, "cell": contr_cell, "details": {}, "confidence": 0.85 if contractor else 0.0},
        }

    def detect(self, file_path: str) -> Dict[str, object]:
        # 1) найдём таблицы и соберём merge-инфо + НДС + сегменты
        rects = self.merger.find_tables(file_path)
        groups = self.merger.group_tables(rects)
        if not groups:
            return {"result": {}, "segments": None, "vat": None, "contract": None, "parties": None, "merge_info": None}

        # берём первую (верхнюю) группу как основную
        merged = self.merger.merge_group(file_path, groups[0])
        seg: Segments = merged["segments"]  # type: ignore
        header_row, data_start, data_end, c1, c2 = seg.table

        # 2) по объединённой шапке формируем признаки колонок и предсказываем метки
        feats = self.extractor.extract_rect(file_path, header_row=header_row, c1=c1, c2=c2)
        pairs = [(f.header_text, f.sample_text) for f in feats]
        with torch.no_grad():
            probs = self.model.predict_proba(pairs)

        # комбинируем с эвристикой
        results_per_col: List[Dict[str, float]] = []
        for i, f in enumerate(feats):
            row = {}
            for li, label in enumerate(TARGET_LABELS):
                p = float(probs[i, li]) if i < probs.shape[0] else 1.0 / len(TARGET_LABELS)
                hs = heuristic_score(label, f.header_text, f.sample_text)
                row[label] = max(p, hs)
            results_per_col.append(row)

        # выбираем лучшую колонку для каждой метки
        def has_token(text: str, pattern: str) -> bool:
            return bool(re.search(pattern, text or "", flags=re.I))

        def num_ratio(text: str) -> float:
            if not text:
                return 0.0
            digits = sum(ch.isdigit() for ch in text)
            return digits / max(1, len(text))

        price_pat = r"(цена|стоим|руб|₽)"
        vat_pat = r"\bндс\b"
        percent_pat = r"\d{1,2}\s*%"

        # Приоритет меток (упорядочим от самых структурно важных)
        label_order = ["Наименование", "Ед.изм.", "Кол-во", "Цена СМР", "Цена материалов", "НДС"]

        # Предрасчёт локальных фич по каждой колонке
        col_feats = []
        for i, f in enumerate(feats):
            cf = {
                "idx": i,
                "header": f.header_text,
                "sample": f.sample_text,
                "is_price_col": has_token(f.header_text, price_pat),
                "is_vat_col": has_token(f.header_text, vat_pat),
                "has_percent_in_sample": bool(re.search(percent_pat, f.sample_text or "")),
                "qty_num_ratio": num_ratio(f.sample_text),
            }
            col_feats.append(cf)

        # Матрица скорингов с доп. правками (на основе results_per_col)
        label_scores: Dict[str, List[Tuple[int, float]]] = {lb: [] for lb in TARGET_LABELS}
        for i, f in enumerate(feats):
            for lb in TARGET_LABELS:
                base_sc = results_per_col[i][lb]

                sc = base_sc
                if lb == "Кол-во":
                    sc += 0.05 * col_feats[i]["qty_num_ratio"]  # числовые семплы усиливают "Кол-во"

                if lb in ("Цена СМР", "Цена материалов"):
                    if col_feats[i]["is_price_col"]:
                        sc += 0.05
                    if col_feats[i]["qty_num_ratio"] < 0.1:
                        sc -= 0.05  # ценовой столбец без чисел — сомнительно

                if lb == "НДС":
                    # Разрешаем НДС, если в заголовке есть "ндс" или в семплах есть проценты
                    if not (col_feats[i]["is_vat_col"] or col_feats[i]["has_percent_in_sample"]):
                        sc -= 0.30  # сильный штраф
                    # Не давать НДС "садиться" на явные ценовые колонки
                    if col_feats[i]["is_price_col"]:
                        sc -= 0.20

                label_scores[lb].append((i, sc))

        # Жадное глобальное сопоставление: берем пары (label, col) по наибольшему score,
        # следим, чтобы одна колонка не назначалась двум меткам.
        used_cols: set[int] = set()
        assigned: Dict[str, int] = {}

        # Общий пул кандидатов (упорядочим по score desc; лейблы тоже учитываем по приоритету)
        cand: List[Tuple[str, int, float]] = []
        order_map = {lb: k for k, lb in enumerate(label_order)}
        for lb in label_order:
            for (i, sc) in label_scores[lb]:
                cand.append((lb, i, sc))

        # Сортировка: сначала по score, при равенстве — по приоритету метки
        cand.sort(key=lambda t: (t[2], - (100 - order_map.get(t[0], 99))), reverse=True)

        thr = self.threshold
        final_map: Dict[str, Dict[str, object]] = {}

        for lb, i, sc in cand:
            if lb in assigned:
                continue
            if i in used_cols:
                continue
            # Спец-порог для НДС — делаем чуть строже
            need_sc = max(thr, 0.80) if lb == "НДС" else thr
            if sc < need_sc:
                continue

            assigned[lb] = i
            used_cols.add(i)

        # Сборка финального ответа
        for lb, i in assigned.items():
            if lb == "Прочее":
                continue
            f = feats[i]
            letter = col_letter(f.column_index - 1)
            # Найдём сохранённый скоринг
            sc = next((score for (ci, score) in label_scores[lb] if ci == i), results_per_col[i][lb])
            final_map[lb] = {
                "column": letter,
                "cell": f"{letter}{header_row + 1}",
                "confidence": round(float(sc), 4),
            }

        # 3) договор и стороны
        contract = self._extract_contract(file_path, seg)
        parties = self._extract_parties(file_path, seg)

        # упакуем segments для ответа
        seg_out = {
            "above": {"rowStart": seg.above[0], "rowEnd": seg.above[1]},
            "table": {
                "headerRow": header_row,
                "dataRowStart": data_start,
                "dataRowEnd": data_end,
                "colLeft": col_letter(c1 - 1),
                "colRight": col_letter(c2 - 1),
            },
            "below": {"rowStart": seg.below[0], "rowEnd": seg.below[1]},
        }
        # Список всех заголовков шапки для UI (буква, текст, пример)
        headers_payload = []
        for f in feats:
            headers_payload.append({
                "column": col_letter(f.column_index - 1),
                "headerText": f.header_text,
                "sampleText": f.sample_text,
            })


        return {
            "result": final_map,
            "segments": seg_out,
            "vat": merged["vat"],
            "contract": contract,
            "parties": parties,
            "merge_info": merged["merge_info"],
            "headers": headers_payload,  # <--- НОВОЕ
            "all_labels": TARGET_LABELS,
        }

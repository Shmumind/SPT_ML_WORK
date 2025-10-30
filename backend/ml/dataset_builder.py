# === FILE: backend/ml/dataset_builder.py ===
from __future__ import annotations
import glob, json, os
from typing import Dict
import pandas as pd
from .column_detector import ExcelFeatureExtractor

class DatasetBuilder:
    def __init__(self, raw_dir: str = "app_datasets/raw_excel", output_csv: str = "app_datasets/column_dataset.csv") -> None:
        self.raw_dir = raw_dir
        self.output_csv = output_csv
        self.extractor = ExcelFeatureExtractor(sample_rows=3)

    def _normalize(self, s: str) -> str:
        return " ".join((s or "").strip().lower().split())

    def _load_labels(self, json_path: str) -> Dict[str, Dict[str, str]]:
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {
            "by_index": {str(k): str(v) for k, v in (data.get("by_index") or {}).items()},
            "by_header": {self._normalize(k): str(v) for k, v in (data.get("by_header") or {}).items()},
        }

    def iter_rows(self):
        pattern = os.path.join(self.raw_dir, "*.xlsx")
        for xlsx in glob.glob(pattern):
            base, _ = os.path.splitext(xlsx)
            jpath = base + ".labels.json"
            if not os.path.exists(jpath):
                continue
            labels = self._load_labels(jpath)
            feats = self.extractor.extract_rect(xlsx, header_row=1, c1=1, c2=10)  # fallback; обычно используем сервис
            for f in feats:
                lbl = labels["by_index"].get(str(f.column_index))
                if not lbl:
                    lbl = labels["by_header"].get(self._normalize(f.header_text))
                if not lbl:
                    continue
                yield {"header_text": f.header_text, "sample_text": f.sample_text, "label": lbl}

    def save_csv(self) -> str:
        os.makedirs(os.path.dirname(self.output_csv), exist_ok=True)
        df = pd.DataFrame(list(self.iter_rows()), columns=["header_text", "sample_text", "label"])
        if df.empty:
            df = pd.DataFrame(columns=["header_text", "sample_text", "label"])
        df.to_csv(self.output_csv, index=False, encoding="utf-8")
        return self.output_csv

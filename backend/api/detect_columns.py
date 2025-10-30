# === FILE: backend/api/detect_columns.py ===
from __future__ import annotations
import os, json
from typing import Dict
from fastapi import APIRouter, HTTPException
from ..core.models import DetectResult, ActiveLabelIn, DetectItem
from ..core.utils_excel import around_rows
from ..ml.column_detector import ColumnDetectionService

router = APIRouter()
STORAGE_DIR = "storage"
INDEX_PATH = os.path.join(STORAGE_DIR, "uploads_index.json")
DATASET_CSV = "app_datasets/column_dataset.csv"  # << поменяли путь

os.makedirs("app_datasets", exist_ok=True)       # << поменяли путь
if not os.path.exists(DATASET_CSV):
    with open(DATASET_CSV, "w", encoding="utf-8") as f:
        f.write("header_text,sample_text,label\n")

svc = ColumnDetectionService(model_dir="models/column_classifier")

def _load_index() -> Dict[str, str]:
    if not os.path.exists(INDEX_PATH):
        return {}
    with open(INDEX_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

@router.get("/ml/detect_columns/{uploadId}", response_model=DetectResult)
def detect_columns(uploadId: int) -> DetectResult:
    idx = _load_index()
    key = str(uploadId)
    if key not in idx:
        raise HTTPException(status_code=404, detail="uploadId not found")
    path = idx[key]

    detected = svc.detect(path)  # уже включает result, segments, vat, contract, parties, merge_info

    # добавим preview для каждой найденной метки, как раньше
    result_with_preview: Dict[str, DetectItem] = {}
    for label, item in detected.get("result", {}).items():
        letter = item["column"]
        row1 = int(item["cell"][1:]) if len(item["cell"]) >= 2 else 2
        preview = around_rows(path, row_center=row1, radius=3)
        result_with_preview[label] = DetectItem(column=letter, cell=item["cell"], confidence=float(item["confidence"]), preview=preview)

    return DetectResult(
        result=result_with_preview,
        segments=detected.get("segments"),
        vat=detected.get("vat"),
        contract=detected.get("contract"),
        parties=detected.get("parties"),
        merge_info=detected.get("merge_info"),
    )

@router.post("/ml/active_label")
def active_label(data: ActiveLabelIn) -> Dict[str, str]:
    idx = _load_index()
    key = str(data.uploadId)
    if key not in idx:
        raise HTTPException(status_code=404, detail="uploadId not found")
    # append to CSV
    line = f"\"{data.headerText.replace('\"','\"\"')}\",\"{data.sampleText.replace('\"','\"\"')}\",\"{data.label}\"\n"
    with open(DATASET_CSV, "a", encoding="utf-8") as f:
        f.write(line)
    return {"status": "ok"}

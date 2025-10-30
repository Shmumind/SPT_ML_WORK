from __future__ import annotations
import os, time, json
from typing import Dict
from fastapi import APIRouter, UploadFile, File, HTTPException
from ..core.models import UploadResult

router = APIRouter()

STORAGE_DIR = "storage"
INDEX_PATH = os.path.join(STORAGE_DIR, "uploads_index.json")
os.makedirs(STORAGE_DIR, exist_ok=True)
if not os.path.exists(INDEX_PATH):
    with open(INDEX_PATH, "w", encoding="utf-8") as f:
        json.dump({}, f)

def _load_index() -> Dict[str, str]:
    with open(INDEX_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

def _save_index(idx: Dict[str, str]) -> None:
    with open(INDEX_PATH, "w", encoding="utf-8") as f:
        json.dump(idx, f, ensure_ascii=False, indent=2)

@router.post("/upload", response_model=UploadResult)
async def upload(file: UploadFile = File(...)) -> UploadResult:
    if not file.filename.lower().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Only .xlsx files are supported")
    idx = _load_index()
    new_id = str(int(time.time() * 1000))
    out_path = os.path.join(STORAGE_DIR, f"{new_id}_{file.filename}")
    with open(out_path, "wb") as f:
        f.write(await file.read())
    idx[new_id] = out_path
    _save_index(idx)
    return UploadResult(uploadId=int(new_id), path=out_path)

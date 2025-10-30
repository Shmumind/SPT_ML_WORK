# Excel Column Detector — FastAPI + React (MVP)

**Windows, no Docker.**

## Quick Start

### Backend
```bash
pip install -r requirements.txt
uvicorn backend.main:app --reload
```
Backend: http://127.0.0.1:8000 (Swagger at /docs)

### Frontend
```bash
cd frontend
npm i
npm run dev
```
Frontend: http://localhost:5173

### Smoke test
```bash
python tools/make_sample_excel.py
```
Then open the UI, upload `storage/sample.xlsx`, click **Распознать**.

## Endpoints
- `GET /health` → `"ok"`
- `POST /upload` (multipart, field `file`) → saves to `storage/`, returns `{uploadId, path}`
- `GET /ml/detect_columns/{uploadId}` → parses active sheet, runs detector (heuristics + SBERT head if available), returns JSON with confident columns (A1 refs)
- `POST /ml/active_label` → append confirmed/corrected row into `datasets/column_dataset.csv`

## Notes
- If ML model (Sentence-BERT + head) exists in `models/column_classifier/` it will be used. Otherwise heuristics-only.
- CORS is enabled for `http://localhost:5173`.
- Minimal preview of around detected cells is returned to UI for quick check.

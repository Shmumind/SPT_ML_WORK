# backend/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .api.upload import router as upload_router
from .api.detect_columns import router as detect_router

app = FastAPI(title="Excel Column Detector MVP")

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1):517\d$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def root():
    return {"status": "ok", "hint": "open /docs for Swagger or /health"}

@app.get("/health")
def health():
    return "ok"

app.include_router(upload_router)
app.include_router(detect_router)

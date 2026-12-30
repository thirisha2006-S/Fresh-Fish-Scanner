from __future__ import annotations

import io
import secrets
import sqlite3
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
import qrcode
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "fishfresh.db"
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_IMAGE_BYTES = 10 * 1024 * 1024

app = FastAPI(
    title="FishFresh API",
    version="0.1.0",
    description="Image quality checks and fish-batch traceability prototype.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Restrict to your app domains before production.
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def connect_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with connect_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS batches (
                token TEXT PRIMARY KEY,
                species TEXT NOT NULL,
                supplier TEXT NOT NULL,
                landing_date TEXT,
                source_location TEXT,
                notes TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)


@app.on_event("startup")
def startup() -> None:
    init_db()


class BatchCreate(BaseModel):
    species: str = Field(min_length=2, max_length=80)
    supplier: str = Field(min_length=2, max_length=120)
    landing_date: str | None = None
    source_location: str | None = None
    notes: str | None = None


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "FishFresh API"}


@app.post("/api/scan/image")
async def scan_image(image: UploadFile = File(...)) -> dict[str, Any]:
    """Check whether an image is usable; this endpoint does NOT classify freshness."""
    if image.content_type not in ALLOWED_TYPES:
        raise HTTPException(415, "Upload a JPEG, PNG, or WebP image.")

    raw = await image.read(MAX_IMAGE_BYTES + 1)
    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Image must be 10 MB or smaller.")
    if not raw:
        raise HTTPException(400, "The uploaded image is empty.")

    decoded = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if decoded is None:
        raise HTTPException(400, "The image could not be decoded.")

    height, width = decoded.shape[:2]
    gray = cv2.cvtColor(decoded, cv2.COLOR_BGR2GRAY)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(gray.mean())

    issues: list[str] = []
    if min(width, height) < 256:
        issues.append("Use a higher-resolution image (at least 256 px on each side).")
    if sharpness < 35:
        issues.append("Image may be blurry; hold the camera steady and retake it.")
    if brightness < 35 or brightness > 225:
        issues.append("Lighting may be too dark or too bright; retake in even lighting.")

    usable = not issues
    return {
        "image_quality": "usable" if usable else "retake_recommended",
        "width": width,
        "height": height,
        "sharpness_score": round(sharpness, 2),
        "mean_brightness": round(brightness, 2),
        "issues": issues,
        "model_status": "not_configured",
        "visual_assessment": None,
        "message": (
            "Image quality checks passed. No freshness prediction was made."
            if usable
            else "Please retake the image. No freshness prediction was made."
        ),
        "disclaimer": (
            "Image quality checks are not a food-safety test. This prototype does not "
            "detect bacteria, toxins, or prove that fish is safe to eat."
        ),
    }


@app.post("/api/batches", status_code=201)
def create_batch(batch: BatchCreate) -> dict[str, Any]:
    token = secrets.token_urlsafe(24)
    with connect_db() as conn:
        conn.execute(
            """INSERT INTO batches
               (token, species, supplier, landing_date, source_location, notes)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                token, batch.species, batch.supplier, batch.landing_date,
                batch.source_location, batch.notes,
            ),
        )
    return {"token": token, "lookup_path": f"/api/batches/{token}", "status": "registered"}


@app.get("/api/batches/{token}/qr")
def get_batch_qr(token: str) -> StreamingResponse:
    with connect_db() as conn:
        row = conn.execute("SELECT token FROM batches WHERE token = ?", (token,)).fetchone()
    if row is None:
        raise HTTPException(404, "Batch not found.")
    image = qrcode.make(token)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)
    return StreamingResponse(buffer, media_type="image/png")


@app.get("/api/batches/{token}")
def get_batch(token: str) -> dict[str, Any]:
    with connect_db() as conn:
        row = conn.execute("SELECT * FROM batches WHERE token = ?", (token,)).fetchone()
    if row is None:
        raise HTTPException(404, "Batch not found.")
    return dict(row)

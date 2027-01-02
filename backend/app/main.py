from __future__ import annotations

import io
import logging
import os
import secrets
import sqlite3
from datetime import date
from contextlib import closing
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import qrcode
from PIL import Image
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator
import torch
from torchvision import models, transforms

from .freshness import (
    SOURCE_CLASS_NAMES,
    canonical_probabilities,
    model_available,
    predict_visual_indicators,
    resolve_prediction,
)

DEFAULT_DB = Path(__file__).resolve().parent / "fishfresh.db"
DB_PATH = Path(os.getenv("FISHFRESH_DB_PATH", str(DEFAULT_DB)))
MAX_IMAGE_BYTES = int(os.getenv("FISHFRESH_MAX_IMAGE_BYTES", str(10 * 1024 * 1024)))
MIN_SHARPNESS = float(os.getenv("FISHFRESH_MIN_SHARPNESS", "10"))
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / "fish_freshness_mobilenet_v3.pt"
CLASS_NAMES = list(SOURCE_CLASS_NAMES)
cors_origins = [
    origin.strip()
    for origin in os.getenv("FISHFRESH_CORS_ORIGINS", "*").split(",")
    if origin.strip()
]

app = FastAPI(
    title="FishFresh API",
    version="1.0.0",
    description="Fish image-quality checks and batch traceability prototype.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins or ["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


def connect_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with closing(connect_db()) as conn:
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
        conn.commit()


class FreshnessPredictor:
    def __init__(self, model_path: Path) -> None:
        if not model_path.exists():
            raise FileNotFoundError(f"Freshness model not found: {model_path}")
        checkpoint = torch.load(model_path, map_location="cpu", weights_only=True)
        if checkpoint.get("class_names") != CLASS_NAMES:
            raise ValueError(f"Unexpected model classes: {checkpoint.get('class_names')}")
        model = models.mobilenet_v3_small(weights=None)
        model.classifier[-1] = torch.nn.Linear(model.classifier[-1].in_features, len(CLASS_NAMES))
        model.load_state_dict(checkpoint["model_state_dict"])
        model.eval()
        self.model = model
        self.transform = transforms.Compose([
            transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize(
                mean=[0.485, 0.456, 0.406],
                std=[0.229, 0.224, 0.225],
            ),
        ])

    def predict(self, raw: bytes) -> dict[str, Any]:
        image = Image.open(io.BytesIO(raw)).convert("RGB")
        tensor = self.transform(image).unsqueeze(0)
        with torch.inference_mode():
            probabilities = torch.softmax(self.model(tensor), dim=1)[0]
        values = probabilities.tolist()
        best_index = int(probabilities.argmax().item())
        confidence = float(values[best_index])
        label, top_class = resolve_prediction(best_index, confidence)
        return {
            "label": label,
            "top_class": top_class,
            "confidence": round(confidence, 4),
            "probabilities": canonical_probabilities(values),
        }


freshness_predictor: FreshnessPredictor | None = None

logger = logging.getLogger(__name__)


@app.on_event("startup")
def startup() -> None:
    global freshness_predictor
    init_db()
    try:
        freshness_predictor = FreshnessPredictor(MODEL_PATH)
    except FileNotFoundError:
        logger.warning("Freshness model not found at %s; running without model predictions.", MODEL_PATH)
        freshness_predictor = None


class BatchCreate(BaseModel):
    species: str = Field(min_length=2, max_length=80)
    supplier: str = Field(min_length=2, max_length=120)
    landing_date: str | None = Field(default=None, max_length=30)
    source_location: str | None = Field(default=None, max_length=160)
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("species", "supplier")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Must contain at least two non-space characters.")
        return cleaned

    @field_validator("landing_date")
    @classmethod
    def validate_landing_date(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip()
        try:
            date.fromisoformat(cleaned)
        except ValueError as exc:
            raise ValueError("Landing date must use YYYY-MM-DD format.") from exc
        return cleaned

    @field_validator("source_location", "notes")
    @classmethod
    def trim_optional_text(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


@app.get("/")
def root() -> dict[str, str]:
    return {"service": "FishFresh API", "docs": "/docs", "health": "/health"}


@app.get("/health")
def health() -> dict[str, str]:
    try:
        with closing(connect_db()) as conn:
            conn.execute("SELECT 1").fetchone()
    except sqlite3.Error as exc:
        raise HTTPException(503, "Database is unavailable.") from exc
    return {"status": "ok", "service": "FishFresh API", "database": "ok"}


@app.post("/api/scan/image")
async def scan_image(image: UploadFile = File(...)) -> dict[str, Any]:
    """Check image quality and return a freshness estimate when the model is loaded."""
    if image.content_type not in ALLOWED_TYPES:
        raise HTTPException(415, "Upload a JPEG, PNG, or WebP image.")

    raw = await image.read(MAX_IMAGE_BYTES + 1)
    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(413, f"Image must be {MAX_IMAGE_BYTES // (1024 * 1024)} MB or smaller.")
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
    if sharpness < MIN_SHARPNESS:
        issues.append("Image may be blurry; hold the camera steady and retake it.")
    if brightness < 35 or brightness > 225:
        issues.append("Lighting may be too dark or too bright; retake in even lighting.")

    usable = not issues
    assessment = None
    freshness_prediction = None
    if usable and freshness_predictor is not None:
        freshness_prediction = freshness_predictor.predict(raw)
        assessment = {
            "label": freshness_prediction["label"],
            "top_class": freshness_prediction["label"],
            "confidence": freshness_prediction["confidence"],
            "class_probabilities": freshness_prediction["probabilities"],
            "interpretation": "Experimental visual indicator estimate.",
        }
    elif usable and model_available():
        try:
            assessment = predict_visual_indicators(decoded)
        except Exception as exc:
            raise HTTPException(
                503, "The visual model is installed but could not run; no estimate was produced."
            ) from exc

    return {
        "image_quality": "usable" if usable else "retake_recommended",
        "width": width,
        "height": height,
        "sharpness_score": round(sharpness, 2),
        "mean_brightness": round(brightness, 2),
        "issues": issues,
        "model_status": (
            "configured" if freshness_predictor is not None
            else "ready" if model_available() else "not_configured"
        ),
        "visual_assessment": assessment,
        "freshness_prediction": freshness_prediction,
        "message": (
            (
                (
                    "Image quality checks passed. A visual freshness estimate was generated."
                    if freshness_prediction is not None
                    else "Image quality checks passed. An experimental visual estimate is available."
                )
                if assessment is not None
                else "Image quality checks passed. No visual model estimate was made."
            )
            if usable else "Please retake the image. No visual model estimate was made."
        ),
        "disclaimer": (
            "Image quality checks are not a food-safety test. This prototype does not "
            "detect bacteria, toxins, or prove that fish is safe to eat."
        ),
    }


@app.post("/api/batches", status_code=201)
def create_batch(batch: BatchCreate) -> dict[str, Any]:
    token = secrets.token_urlsafe(24)
    with closing(connect_db()) as conn:
        try:
            conn.execute(
                """INSERT INTO batches
                   (token, species, supplier, landing_date, source_location, notes)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    token, batch.species, batch.supplier, batch.landing_date,
                    batch.source_location, batch.notes,
                ),
            )
            conn.commit()
        except sqlite3.Error as exc:
            raise HTTPException(500, "Could not save the batch record.") from exc
    return {
        "token": token,
        "status": "registered",
        "lookup_path": f"/api/batches/{token}",
        "qr_path": f"/api/batches/{token}/qr",
    }


@app.get("/api/batches/{token}/qr")
def get_batch_qr(token: str) -> StreamingResponse:
    with closing(connect_db()) as conn:
        row = conn.execute("SELECT token FROM batches WHERE token = ?", (token,)).fetchone()
    if row is None:
        raise HTTPException(404, "Batch not found.")
    qr = qrcode.QRCode(box_size=8, border=4)
    qr.add_data(token)
    qr.make(fit=True)
    image = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)
    return StreamingResponse(buffer, media_type="image/png")


@app.get("/api/batches/{token}")
def get_batch(token: str) -> dict[str, Any]:
    with closing(connect_db()) as conn:
        row = conn.execute("SELECT * FROM batches WHERE token = ?", (token,)).fetchone()
    if row is None:
        raise HTTPException(404, "Batch not found.")
    return dict(row)

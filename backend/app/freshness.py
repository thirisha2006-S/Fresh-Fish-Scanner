from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import cv2
import numpy as np

MODEL_PATH = Path(
    os.getenv("FISHFRESH_MODEL_PATH", str(Path(__file__).resolve().parent / "models" / "fishfresh.onnx"))
)
SOURCE_CLASS_NAMES = ("Fresh", "Highly Fresh", "Not Fresh")
CANONICAL_CLASSES_BY_INDEX = ("medium_fresh", "fresh", "spoiled")
CLASSES = CANONICAL_CLASSES_BY_INDEX
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
CONFIDENCE_THRESHOLD = float(os.getenv("FISHFRESH_CONFIDENCE_THRESHOLD", "0.60"))
_session = None


def canonical_probabilities(values) -> dict[str, float]:
    return {
        name: round(float(value), 4)
        for name, value in zip(CANONICAL_CLASSES_BY_INDEX, values)
    }


def resolve_prediction(index: int, confidence: float) -> tuple[str, str]:
    top_class = CANONICAL_CLASSES_BY_INDEX[index]
    label = "uncertain" if confidence < CONFIDENCE_THRESHOLD else top_class
    return label, top_class


def model_available() -> bool:
    return MODEL_PATH.is_file()


def predict_visual_indicators(image_bgr: np.ndarray) -> dict[str, Any] | None:
    """Return an image-only estimate, or None when no model is installed."""
    global _session
    if not model_available():
        return None

    try:
        import onnxruntime as ort
    except ImportError as exc:
        raise RuntimeError("ONNX Runtime is required when a FishFresh model is installed.") from exc

    if _session is None:
        _session = ort.InferenceSession(str(MODEL_PATH), providers=["CPUExecutionProvider"])

    rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    resized = cv2.resize(rgb, (224, 224), interpolation=cv2.INTER_AREA)
    normalized = (resized.astype(np.float32) / 255.0 - MEAN) / STD
    tensor = np.transpose(normalized, (2, 0, 1))[None, ...].astype(np.float32)
    input_name = _session.get_inputs()[0].name
    logits = _session.run(None, {input_name: tensor})[0][0].astype(np.float64)
    shifted = logits - np.max(logits)
    probabilities = np.exp(shifted) / np.exp(shifted).sum()
    index = int(np.argmax(probabilities))
    confidence = float(probabilities[index])

    label, top_class = resolve_prediction(index, confidence)

    return {
        "label": label,
        "top_class": top_class,
        "confidence": round(confidence, 4),
        "class_probabilities": canonical_probabilities(probabilities),
        "interpretation": "Experimental image-only visual estimate; not a food-safety result.",
    }

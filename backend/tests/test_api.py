import io
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest
import torch
from fastapi.testclient import TestClient

# Make the backend directory importable whether pytest is launched from the
# repository root or from backend/.
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import freshness, main


REAL_MODEL_PATH = BACKEND_DIR / "models" / "fish_freshness_mobilenet_v3.pt"


def _usable_image() -> np.ndarray:
    image = np.zeros((300, 300, 3), dtype=np.uint8)
    cv2.circle(image, (150, 150), 120, (200, 200, 200), -1)
    cv2.putText(image, "FISH", (30, 180), cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 255, 255), 3)
    return image


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(main, "MODEL_PATH", REAL_MODEL_PATH)
    with TestClient(main.app) as test_client:
        yield test_client


@pytest.fixture()
def client_no_model(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(main, "MODEL_PATH", tmp_path / "missing_model.pt")
    monkeypatch.setattr(freshness, "MODEL_PATH", tmp_path / "missing_model.onnx")
    monkeypatch.setattr(freshness, "_session", None)
    with TestClient(main.app) as test_client:
        yield test_client


def test_health_reports_database(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["database"] == "ok"


def test_register_lookup_and_qr(client):
    created = client.post(
        "/api/batches",
        json={
            "species": "Indian mackerel",
            "supplier": "Harbour Supplier",
            "landing_date": "2026-12-30",
            "source_location": "Chennai",
        },
    )
    assert created.status_code == 201
    token = created.json()["token"]

    found = client.get(f"/api/batches/{token}")
    assert found.status_code == 200
    assert found.json()["species"] == "Indian mackerel"

    qr = client.get(f"/api/batches/{token}/qr")
    assert qr.status_code == 200
    assert qr.headers["content-type"] == "image/png"
    assert qr.content.startswith(b"\x89PNG")


def test_unknown_batch_returns_404(client):
    response = client.get("/api/batches/not-a-real-token")
    assert response.status_code == 404


def test_rejects_unsupported_image_type(client):
    response = client.post(
        "/api/scan/image",
        files={"image": ("fish.txt", b"not an image", "text/plain")},
    )
    assert response.status_code == 415


def test_scan_image_without_model_returns_no_freshness_prediction(client_no_model):
    ok, encoded = cv2.imencode(".jpg", _usable_image())
    assert ok

    response = client_no_model.post(
        "/api/scan/image",
        files={"image": ("fish.jpg", io.BytesIO(encoded.tobytes()), "image/jpeg")},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["model_status"] == "not_configured"
    assert payload["freshness_prediction"] is None
    assert payload["visual_assessment"] is None
    assert "No visual model estimate" in payload["message"]
    assert "food-safety" in payload["disclaimer"]


def test_scan_image_with_configured_model_returns_prediction(client):
    ok, encoded = cv2.imencode(".jpg", _usable_image())
    assert ok

    response = client.post(
        "/api/scan/image",
        files={"image": ("fish.jpg", io.BytesIO(encoded.tobytes()), "image/jpeg")},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["model_status"] == "configured"
    assert payload["image_quality"] == "usable"

    prediction = payload["freshness_prediction"]
    assert prediction is not None
    assert prediction["label"] in set(freshness.CANONICAL_CLASSES_BY_INDEX)
    assert 0 < prediction["confidence"] <= 1
    assert set(prediction["probabilities"]) == set(freshness.CANONICAL_CLASSES_BY_INDEX)
    assert sum(prediction["probabilities"].values()) == pytest.approx(1.0, abs=0.01)

    assessment = payload["visual_assessment"]
    assert assessment["label"] == prediction["label"]
    assert assessment["confidence"] == prediction["confidence"]
    assert set(assessment["class_probabilities"]) == set(freshness.CANONICAL_CLASSES_BY_INDEX)


def test_canonical_probabilities_map_model_indices():
    assert freshness.CANONICAL_CLASSES_BY_INDEX == ("medium_fresh", "fresh", "spoiled")
    assert freshness.canonical_probabilities([0.7, 0.2, 0.1]) == {
        "medium_fresh": 0.7,
        "fresh": 0.2,
        "spoiled": 0.1,
    }


def test_predictor_maps_indices_to_canonical_labels():
    predictor = main.FreshnessPredictor(REAL_MODEL_PATH)

    class FixedModel(torch.nn.Module):
        def forward(self, tensor):
            logits = tensor.new_zeros((tensor.shape[0], 3))
            logits[:, 1] = 10.0
            return logits

    predictor.model = FixedModel()
    ok, encoded = cv2.imencode(".png", _usable_image())
    assert ok
    result = predictor.predict(encoded.tobytes())
    assert result["label"] == "fresh"
    assert result["top_class"] == "fresh"
    assert set(result["probabilities"]) == set(freshness.CANONICAL_CLASSES_BY_INDEX)
    assert sum(result["probabilities"].values()) == pytest.approx(1.0, abs=0.01)


def test_resolve_prediction_applies_threshold():
    assert freshness.resolve_prediction(1, 0.95) == ("fresh", "fresh")
    assert freshness.resolve_prediction(1, 0.50) == ("uncertain", "fresh")


def test_predictor_marks_low_confidence_uncertain(monkeypatch):
    monkeypatch.setattr(freshness, "CONFIDENCE_THRESHOLD", 0.60)
    predictor = main.FreshnessPredictor(REAL_MODEL_PATH)

    class FixedModel(torch.nn.Module):
        def forward(self, tensor):
            logits = tensor.new_zeros((tensor.shape[0], 3))
            logits[:, 1] = 0.1
            return logits

    predictor.model = FixedModel()
    ok, encoded = cv2.imencode(".png", _usable_image())
    assert ok
    result = predictor.predict(encoded.tobytes())
    assert result["label"] == "uncertain"
    assert result["top_class"] == "fresh"
    assert result["confidence"] == pytest.approx(0.356, abs=0.001)
    assert set(result["probabilities"]) == set(freshness.CANONICAL_CLASSES_BY_INDEX)


def test_rejects_invalid_landing_date(client):
    response = client.post(
        "/api/batches",
        json={
            "species": "Indian mackerel",
            "supplier": "Harbour Supplier",
            "landing_date": "30-12-2026",
        },
    )
    assert response.status_code == 422


def test_normalizes_optional_batch_fields(client):
    response = client.post(
        "/api/batches",
        json={
            "species": "Indian mackerel",
            "supplier": "Harbour Supplier",
            "landing_date": "2026-12-30",
            "source_location": "  Chennai harbour  ",
            "notes": "  Morning landing  ",
        },
    )
    assert response.status_code == 201
    record = client.get(f"/api/batches/{response.json()['token']}").json()
    assert record["source_location"] == "Chennai harbour"
    assert record["notes"] == "Morning landing"

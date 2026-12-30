import io
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

# Make the backend directory importable whether pytest is launched from the
# repository root or from backend/.
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import main


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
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


def test_image_quality_endpoint_returns_no_freshness_prediction(client):
    image = np.zeros((300, 300, 3), dtype=np.uint8)
    cv2.line(image, (0, 0), (299, 299), (255, 255, 255), 5)
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok

    response = client.post(
        "/api/scan/image",
        files={"image": ("fish.jpg", io.BytesIO(encoded.tobytes()), "image/jpeg")},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["model_status"] == "not_configured"
    assert payload["visual_assessment"] is None
    assert "food-safety" in payload["disclaimer"]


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

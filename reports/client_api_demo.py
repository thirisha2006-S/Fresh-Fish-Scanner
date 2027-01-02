from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
import requests

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "reports/client_demo/samples"
OUT = ROOT / "reports/client_demo/api_demo_results.json"
BASE = os.environ.get("API_BASE", "http://127.0.0.1:8001").rstrip("/")
CANONICAL = {"fresh", "medium_fresh", "spoiled"}

LIMITATIONS = [
    "Experimental visual estimate only; not a food-safety test.",
    "No true specimen IDs; near-duplicate grouping is an exploratory proxy.",
    "Dataset sign-off is open: 139 near-duplicate pairs await human review and remote SHA-256 identity is unverified.",
    "361 residual cross-split near-duplicate pairs at dHash 7-10 remain; threshold-6 grouping was retained.",
    "The model is not calibrated and is specific to this dataset.",
    "43/473 clean test images are rejected by the API sharpness rule.",
    "Real-world/domain-shift validation and Android APK delivery remain open.",
]


def scan(path: Path, filename: str) -> requests.Response:
    with path.open("rb") as handle:
        return requests.post(
            f"{BASE}/api/scan/image",
            files={"image": (filename, handle, "image/png")},
            timeout=30,
        )


def main() -> int:
    checks: list[dict] = []
    samples: list[dict] = []

    def record(name: str, passed: bool, detail: object) -> None:
        checks.append({"check": name, "passed": passed, "detail": detail})

    health = requests.get(f"{BASE}/health", timeout=10)
    record("health", health.status_code == 200 and health.json().get("status") == "ok", health.text[:200])

    for expected_label, filename in (
        ("fresh", "fresh.png"),
        ("medium_fresh", "medium_fresh.png"),
        ("spoiled", "spoiled.png"),
    ):
        path = SAMPLES / filename
        if not path.exists():
            record(f"sample_{expected_label}", False, f"missing sample: {path}")
            continue
        response = scan(path, filename)
        payload = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
        prediction = payload.get("freshness_prediction") or {}
        passed = (
            response.status_code == 200
            and payload.get("image_quality") == "usable"
            and prediction.get("label") == expected_label
            and 0 < float(prediction.get("confidence", 0)) <= 1
            and set(prediction.get("probabilities", {})) == CANONICAL
            and payload.get("model_status") == "configured"
            and "food-safety" in payload.get("disclaimer", "")
        )
        record(f"sample_{expected_label}", passed, {
            "status_code": response.status_code,
            "expected_label": expected_label,
            "predicted_label": prediction.get("label"),
            "confidence": prediction.get("confidence"),
            "quality": payload.get("image_quality"),
            "model_status": payload.get("model_status"),
        })
        samples.append({
            "file": filename,
            "expected_label": expected_label,
            "status_code": response.status_code,
            "payload": payload,
            "passed": passed,
        })

    blurry_path = SAMPLES / "blurry.png"
    blurry_response = scan(blurry_path, "blurry.png")
    blurry_payload = blurry_response.json() if blurry_response.headers.get("content-type", "").startswith("application/json") else {}
    blurry_prediction = blurry_payload.get("freshness_prediction")
    issue_text = " ".join(blurry_payload.get("issues", [])).lower()
    blurry_passed = (
        blurry_response.status_code == 200
        and blurry_payload.get("image_quality") == "retake_recommended"
        and blurry_prediction is None
        and ("sharp" in issue_text or "blur" in issue_text)
    )
    record("blurry_rejection", blurry_passed, {
        "status_code": blurry_response.status_code,
        "quality": blurry_payload.get("image_quality"),
        "issues": blurry_payload.get("issues"),
        "prediction_present": blurry_prediction is not None,
    })

    batch = {
        "species": "Client Demo Fish",
        "supplier": "Client POC Supplier",
        "landing_date": "2027-01-02",
        "source_location": "Client dock",
        "notes": "Client API demonstration",
    }
    created = requests.post(f"{BASE}/api/batches", json=batch, timeout=10)
    token = created.json().get("token", "") if created.status_code == 201 else ""
    record("batch_create", created.status_code == 201 and bool(token), {
        "status_code": created.status_code,
        "token_received": bool(token),
    })

    lookup = requests.get(f"{BASE}/api/batches/{token}", timeout=10) if token else None
    lookup_ok = (
        lookup is not None
        and lookup.status_code == 200
        and lookup.json().get("species") == batch["species"]
    )
    record("batch_lookup", lookup_ok, {
        "status_code": lookup.status_code if lookup is not None else None,
        "species_match": lookup_ok,
    })

    qr = requests.get(f"{BASE}/api/batches/{token}/qr", timeout=10) if token else None
    decoded = ""
    if (
        qr is not None
        and qr.status_code == 200
        and qr.headers.get("content-type") == "image/png"
    ):
        image = cv2.imdecode(np.frombuffer(qr.content, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is not None:
            decoded, _, _ = cv2.QRCodeDetector().detectAndDecode(image)
    qr_ok = (
        qr is not None
        and qr.status_code == 200
        and qr.headers.get("content-type") == "image/png"
        and qr.content.startswith(b"\x89PNG")
        and bool(token)
        and token in decoded
    )
    record("batch_qr", qr_ok, {
        "status_code": qr.status_code if qr is not None else None,
        "content_type": qr.headers.get("content-type") if qr is not None else None,
        "decoded_contains_token": token in decoded,
    })

    passed = sum(1 for item in checks if item["passed"])
    result = {
        "base_url": BASE,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "samples": samples,
        "blurry": {
            "file": "blurry.png",
            "status_code": blurry_response.status_code,
            "payload": blurry_payload,
            "passed": blurry_passed,
        },
        "batch": {
            "request": batch,
            "create_status": created.status_code,
            "token": token,
            "lookup_status": lookup.status_code if lookup is not None else None,
            "qr_status": qr.status_code if qr is not None else None,
            "qr_decoded": decoded,
            "passed": all(item["passed"] for item in checks if item["check"] in {
                "batch_create", "batch_lookup", "batch_qr"
            }),
        },
        "checks": checks,
        "summary": {"passed": passed, "total": len(checks)},
        "limitations": LIMITATIONS,
        "note": "Visual-estimate demonstration, not a food-safety test or production validation.",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result["summary"], indent=2))
    for item in checks:
        print(f"{'PASS' if item['passed'] else 'FAIL'}  {item['check']}")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())

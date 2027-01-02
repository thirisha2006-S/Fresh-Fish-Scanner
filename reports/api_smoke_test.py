from __future__ import annotations

import csv
import json
import os
import sys
from pathlib import Path

import cv2
import numpy as np
import requests
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "backend" / "train_data" / "Multistage Fish Eye Dataset"
SPLIT = ROOT / "reports" / "dataset" / "split_manifest.csv"
OUT = ROOT / "reports" / "poc"
BASE = os.environ.get("API_BASE", "http://192.168.1.83:8000").rstrip("/")
OUT.mkdir(parents=True, exist_ok=True)


def main() -> int:
    results: list[dict[str, object]] = []

    def record(name: str, ok: bool, detail: object) -> None:
        results.append({"check": name, "passed": ok, "detail": detail})

    health = requests.get(f"{BASE}/health", timeout=10)
    record("health", health.status_code == 200 and health.json().get("status") == "ok", health.text[:200])

    split_rows = list(csv.DictReader(open(SPLIT, newline="", encoding="utf-8")))
    samples: dict[str, list[dict[str, str]]] = {}
    for row in split_rows:
        if row["split"] == "test":
            samples.setdefault(row["class"], []).append(row)
    for class_name, candidates in sorted(samples.items()):
        sample = candidates[:: max(1, len(candidates) // 12)][:12]
        scans = []
        for row in sample:
            path = DATA / row["relative_path"]
            with path.open("rb") as handle:
                response = requests.post(
                    f"{BASE}/api/scan/image",
                    files={"image": (path.name, handle, "image/png")},
                    timeout=30,
                )
            payload = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
            prediction = payload.get("freshness_prediction") or {}
            scans.append({
                "relative_path": row["relative_path"],
                "source_class": row["source_class"],
                "expected_label": class_name,
                "predicted_label": prediction.get("label"),
                "confidence": prediction.get("confidence"),
                "quality": payload.get("image_quality"),
                "status_code": response.status_code,
            })
        correct = [item for item in scans if item["predicted_label"] == class_name]
        usable = [item for item in scans if item["quality"] == "usable" and item["predicted_label"]]
        if correct:
            best = correct[0]
        elif usable:
            best = max(usable, key=lambda item: item["confidence"] or 0.0)
        else:
            best = max(scans, key=lambda item: item["confidence"] or 0.0) if scans else None
        record(
            f"scan_{class_name}",
            bool(usable) and bool(correct),
            {
                "tested": len(scans),
                "usable": len(usable),
                "correct": len(correct),
                "accuracy": round(len(correct) / len(scans), 4) if scans else 0.0,
                "expected_label": class_name,
                "example": best,
            },
        )

    blurry_path = OUT / "blurry_sample.png"
    blurry_source = DATA / next(row["relative_path"] for row in split_rows if row["split"] == "test")
    with blurry_source.open("rb") as handle:
        Image.open(handle).convert("RGB").filter(ImageFilter.GaussianBlur(12)).save(blurry_path)
    with blurry_path.open("rb") as handle:
        response = requests.post(
            f"{BASE}/api/scan/image",
            files={"image": ("blurry_sample.png", handle, "image/png")},
            timeout=30,
        )
    payload = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
    record(
        "scan_blurry_retake",
        response.status_code == 200 and payload.get("image_quality") == "retake_recommended",
        {"status_code": response.status_code, "quality": payload.get("image_quality"), "issues": payload.get("issues")},
    )

    invalid_path = OUT / "not_an_image.txt"
    invalid_path.write_text("this is not an image", encoding="utf-8")
    with invalid_path.open("rb") as handle:
        response = requests.post(
            f"{BASE}/api/scan/image",
            files={"image": ("not_an_image.txt", handle, "text/plain")},
            timeout=30,
        )
    record("scan_invalid_type_415", response.status_code == 415, {"status_code": response.status_code, "detail": response.text[:200]})

    empty_path = OUT / "empty.png"
    empty_path.write_bytes(b"")
    with empty_path.open("rb") as handle:
        response = requests.post(
            f"{BASE}/api/scan/image",
            files={"image": ("empty.png", handle, "image/png")},
            timeout=30,
        )
    record("scan_empty_400", response.status_code == 400, {"status_code": response.status_code, "detail": response.text[:200]})

    batch = {"species": "Gilthead sea bream", "supplier": "POC Test Supplier", "landing_date": "2027-01-01", "source_location": "POC dock", "notes": "API smoke test"}
    created = requests.post(f"{BASE}/api/batches", json=batch, timeout=10)
    token = ""
    if created.status_code == 201:
        token = created.json().get("token", "")
    record("batch_create_201", created.status_code == 201 and bool(token), {"status_code": created.status_code, "body": created.text[:300]})

    if token:
        looked_up = requests.get(f"{BASE}/api/batches/{token}", timeout=10)
        record("batch_lookup_200", looked_up.status_code == 200 and looked_up.json().get("token") == token, {"status_code": looked_up.status_code, "species": looked_up.json().get("species") if looked_up.headers.get("content-type", "").startswith("application/json") else None})

        qr_response = requests.get(f"{BASE}/api/batches/{token}/qr", timeout=10)
        decoded = ""
        if qr_response.status_code == 200 and qr_response.headers.get("content-type") == "image/png":
            image = cv2.imdecode(np.frombuffer(qr_response.content, dtype=np.uint8), cv2.IMREAD_COLOR)
            if image is not None:
                decoded, _, _ = cv2.QRCodeDetector().detectAndDecode(image)
        record("batch_qr_decode", qr_response.status_code == 200 and token in decoded, {"status_code": qr_response.status_code, "content_type": qr_response.headers.get("content-type"), "decoded_contains_token": token in decoded})

    invalid_token = requests.get(f"{BASE}/api/batches/does-not-exist", timeout=10)
    record("batch_invalid_404", invalid_token.status_code == 404, {"status_code": invalid_token.status_code, "detail": invalid_token.text[:200]})

    passed = sum(1 for item in results if item["passed"])
    summary = {"base_url": BASE, "passed": passed, "total": len(results), "results": results}
    (OUT / "api_smoke_test.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
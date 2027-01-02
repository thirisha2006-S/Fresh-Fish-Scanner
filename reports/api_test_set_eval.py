from __future__ import annotations

import csv
import json
import os
import sys
from collections import Counter
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "backend/train_data/Multistage Fish Eye Dataset"
SPLIT = ROOT / "reports/dataset/split_manifest.csv"
OUT = ROOT / "reports/poc/api_test_set_eval.json"
BASE = os.environ.get("API_BASE", "http://127.0.0.1:8001").rstrip("/")


def main() -> int:
    rows = [
        row
        for row in csv.DictReader(SPLIT.open(newline="", encoding="utf-8"))
        if row["split"] == "test"
    ]
    results: list[dict] = []
    for row in rows:
        path = DATA / row["relative_path"]
        with path.open("rb") as handle:
            response = requests.post(
                f"{BASE}/api/scan/image",
                files={"image": (path.name, handle, "image/png")},
                timeout=30,
            )
        payload = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
        prediction = payload.get("freshness_prediction") or {}
        results.append({
            "relative_path": row["relative_path"],
            "source_class": row["source_class"],
            "expected_label": row["class"],
            "predicted_label": prediction.get("label"),
            "confidence": prediction.get("confidence"),
            "quality": payload.get("image_quality"),
            "status_code": response.status_code,
            "correct": prediction.get("label") == row["class"],
        })

    usable = [item for item in results if item["quality"] == "usable" and item["predicted_label"]]
    correct = [item for item in usable if item["correct"]]
    per_class: dict[str, dict[str, int]] = {}
    for row in rows:
        bucket = per_class.setdefault(row["class"], {"total": 0, "usable": 0, "correct": 0})
        bucket["total"] += 1
    for item in usable:
        per_class[item["expected_label"]]["usable"] += 1
        if item["correct"]:
            per_class[item["expected_label"]]["correct"] += 1

    summary = {
        "base_url": BASE,
        "split": "test",
        "total_images": len(results),
        "usable_images": len(usable),
        "unusable_images": len(results) - len(usable),
        "correct_predictions": len(correct),
        "accuracy_all": round(len(correct) / len(results), 6) if results else 0.0,
        "accuracy_usable": round(len(correct) / len(usable), 6) if usable else 0.0,
        "per_class": per_class,
        "note": "API-level inference on the clean grouped test split. accuracy_usable compares only images the API accepted for prediction.",
        "results": results,
    }
    OUT.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in summary.items() if key != "results"}, indent=2))
    return 0 if summary["accuracy_usable"] >= 0.80 else 1


if __name__ == "__main__":
    sys.exit(main())

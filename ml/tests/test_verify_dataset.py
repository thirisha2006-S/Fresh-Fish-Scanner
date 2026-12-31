from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

ML_DIR = Path(__file__).resolve().parents[1]
if str(ML_DIR) not in sys.path:
    sys.path.insert(0, str(ML_DIR))

import verify_dataset


def test_source_class_mapping():
    assert verify_dataset.normalize_class("Highly Fresh") == "fresh"
    assert verify_dataset.normalize_class("Fresh") == "medium_fresh"
    assert verify_dataset.normalize_class("Not Fresh") == "spoiled"


def test_hamming_distance():
    assert verify_dataset.hamming_distance(0b1010, 0b1001) == 2


def test_verifier_writes_manifest_and_flags_corrupt_file(tmp_path, monkeypatch):
    data = tmp_path / "fish"
    for folder in ("Fresh", "Highly Fresh", "Not Fresh"):
        (data / folder).mkdir(parents=True)
    Image.new("RGB", (64, 64), (255, 0, 0)).save(data / "Fresh" / "fresh.jpg")
    Image.new("RGB", (64, 64), (0, 255, 0)).save(data / "Highly Fresh" / "high.jpg")
    (data / "Not Fresh" / "broken.jpg").write_bytes(b"not an image")

    output = tmp_path / "report"
    monkeypatch.setattr(
        sys, "argv",
        ["verify_dataset.py", "--data", str(data), "--output", str(output)],
    )
    assert verify_dataset.main() == 2

    report = __import__("json").loads((output / "verification.json").read_text())
    manifest = __import__("json").loads((output / "manifest.json").read_text())
    assert report["corrupt_image_count"] == 1
    assert report["training_started"] is False
    assert manifest["class_counts"]["fresh"] == 1
    assert manifest["class_counts"]["medium_fresh"] == 1
    assert (output / "manifest.csv").is_file()


def test_remote_manifest_uses_class_and_filename_identity(tmp_path):
    import json

    path = tmp_path / "remote.json"
    path.write_text(json.dumps({
        "images": [
            {"class": "fresh", "filename": "1.png", "sha256": "a" * 64},
            {"class": "spoiled", "filename": "1.png", "sha256": "b" * 64},
        ]
    }), encoding="utf-8")
    remote = verify_dataset.load_remote_manifest(path)
    assert remote == {"fresh/1.png": "a" * 64, "spoiled/1.png": "b" * 64}

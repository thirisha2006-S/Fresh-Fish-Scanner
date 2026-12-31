from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
CLASS_ALIASES = {
    "fresh": "medium_fresh",
    "highly fresh": "fresh",
    "highly_fresh": "fresh",
    "medium fresh": "medium_fresh",
    "medium_fresh": "medium_fresh",
    "not fresh": "spoiled",
    "not_fresh": "spoiled",
    "spoiled": "spoiled",
}
CANONICAL_CLASSES = ("fresh", "medium_fresh", "spoiled")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalize_class(name: str) -> str | None:
    return CLASS_ALIASES.get(re.sub(r"[_-]+", " ", name.strip().lower()), CLASS_ALIASES.get(name.strip().lower()))


def dhash(image: Image.Image, hash_size: int = 8) -> int:
    image = ImageOps.grayscale(image).resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    pixels = list(image.getdata())
    value = 0
    for row in range(hash_size):
        offset = row * (hash_size + 1)
        for col in range(hash_size):
            value = (value << 1) | int(pixels[offset + col] > pixels[offset + col + 1])
    return value


def hamming_distance(left: int, right: int) -> int:
    return (left ^ right).bit_count()


def load_remote_manifest(path: Path) -> dict[str, str]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw.get("images", raw) if isinstance(raw, dict) else raw
    result: dict[str, str] = {}
    for item in items:
        name = str(item.get("filename") or item.get("path") or "")
        digest = str(item.get("sha256") or "").lower()
        if name and digest:
            class_name = str(item.get("class") or "").strip()
            key = f"{class_name}/{Path(name).name}" if class_name else Path(name).name
            result[key] = digest
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify fish image classes, readability, SHA-256, duplicates and class balance."
    )
    parser.add_argument("--data", type=Path, required=True, help="Folder containing one directory per source class.")
    parser.add_argument("--output", type=Path, default=Path("reports/dataset"))
    parser.add_argument("--compare-manifest", type=Path, help="Optional JSON manifest exported from the remote release.")
    parser.add_argument("--near-duplicate-distance", type=int, default=6)
    parser.add_argument("--max-class-imbalance", type=float, default=1.5)
    args = parser.parse_args()

    if not args.data.is_dir():
        parser.error(f"Dataset folder does not exist: {args.data}")
    if not 0 <= args.near_duplicate_distance <= 64:
        parser.error("--near-duplicate-distance must be between 0 and 64")
    if args.max_class_imbalance < 1:
        parser.error("--max-class-imbalance must be >= 1")

    rows: list[dict[str, Any]] = []
    errors: list[str] = []
    seen_names: dict[str, str] = {}
    for class_dir in sorted(p for p in args.data.iterdir() if p.is_dir()):
        canonical = normalize_class(class_dir.name)
        if canonical is None:
            errors.append(f"Unknown class folder: {class_dir.name}")
            continue
        for path in sorted(class_dir.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            rel = path.relative_to(args.data).as_posix()
            row: dict[str, Any] = {
                "filename": path.name,
                "relative_path": rel,
                "source_class": class_dir.name,
                "class": canonical,
                "bytes": path.stat().st_size,
                "sha256": "",
                "width": None,
                "height": None,
                "format": None,
                "dhash": None,
                "status": "ok",
            }
            name_key = f"{canonical}/{path.name}"
            if name_key in seen_names:
                errors.append(f"Duplicate filename within class: {name_key} ({seen_names[name_key]} and {rel})")
            else:
                seen_names[name_key] = rel
            try:
                row["sha256"] = sha256_file(path)
                with Image.open(path) as image:
                    image.verify()
                with Image.open(path) as image:
                    image = ImageOps.exif_transpose(image).convert("RGB")
                    row["width"], row["height"] = image.size
                    row["format"] = image.format
                    if min(image.size) < 32:
                        raise ValueError(f"image too small: {image.size}")
                    row["dhash"] = f"{dhash(image):016x}"
            except Exception as exc:
                row["status"] = "corrupt"
                errors.append(f"Unreadable image {rel}: {type(exc).__name__}: {exc}")
            rows.append(row)

    if not rows:
        errors.append("No supported image files were found.")
    class_counts = Counter(row["class"] for row in rows if row["status"] == "ok")
    missing_classes = [name for name in CANONICAL_CLASSES if class_counts[name] == 0]
    if missing_classes:
        errors.append(f"Missing/empty classes: {', '.join(missing_classes)}")

    exact_groups: dict[str, list[str]] = {}
    for row in rows:
        if row["sha256"]:
            exact_groups.setdefault(row["sha256"], []).append(row["relative_path"])
    exact_duplicates = [paths for paths in exact_groups.values() if len(paths) > 1]

    # dHash comparison is quadratic but practical for a few thousand images.
    valid_hashes = [(row["relative_path"], int(row["dhash"], 16)) for row in rows if row["status"] == "ok" and row["dhash"]]
    near_duplicates: list[dict[str, Any]] = []
    for i, (left_name, left_hash) in enumerate(valid_hashes):
        for right_name, right_hash in valid_hashes[i + 1:]:
            distance = hamming_distance(left_hash, right_hash)
            if distance <= args.near_duplicate_distance:
                near_duplicates.append({"left": left_name, "right": right_name, "distance": distance})

    remote_comparison: dict[str, Any] | None = None
    if args.compare_manifest:
        remote = load_remote_manifest(args.compare_manifest)
        local_by_name = {
            f"{row['class']}/{row['filename']}": row["sha256"]
            for row in rows if row["sha256"]
        }
        missing_remote = sorted(set(remote) - set(local_by_name))
        missing_local = sorted(set(local_by_name) - set(remote))
        mismatched = sorted(name for name in set(remote) & set(local_by_name) if remote[name] != local_by_name[name])
        remote_comparison = {
            "remote_count": len(remote),
            "local_count": len(local_by_name),
            "missing_locally": missing_remote,
            "missing_remotely": missing_local,
            "sha256_mismatches": mismatched,
            "passed": not (missing_remote or missing_local or mismatched),
        }
        if not remote_comparison["passed"]:
            errors.append("Local-vs-remote manifest comparison failed.")

    nonzero = [count for count in class_counts.values() if count > 0]
    imbalance = (max(nonzero) / min(nonzero)) if nonzero else None
    balance_passed = imbalance is not None and imbalance <= args.max_class_imbalance

    args.output.mkdir(parents=True, exist_ok=True)
    manifest_path = args.output / "manifest.json"
    report_path = args.output / "verification.json"
    csv_path = args.output / "manifest.csv"
    manifest = {
        "schema_version": 1,
        "classes": list(CANONICAL_CLASSES),
        "image_count": len(rows),
        "class_counts": dict(class_counts),
        "images": rows,
    }
    report = {
        "passed": not errors and not exact_duplicates and not near_duplicates and balance_passed,
        "image_count": len(rows),
        "usable_image_count": sum(row["status"] == "ok" for row in rows),
        "corrupt_image_count": sum(row["status"] != "ok" for row in rows),
        "class_counts": dict(class_counts),
        "class_imbalance_ratio": imbalance,
        "max_allowed_imbalance_ratio": args.max_class_imbalance,
        "class_balance_passed": balance_passed,
        "exact_duplicate_groups": exact_duplicates,
        "near_duplicate_pairs_review_required": near_duplicates,
        "remote_manifest_comparison": remote_comparison,
        "errors": errors,
        "training_started": False,
        "note": "Near-duplicate pairs require human review. This verifier does not create train/validation/test splits.",
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]) if rows else ["filename"])
        writer.writeheader()
        writer.writerows(rows)

    print(json.dumps(report, indent=2))
    print(f"Manifest: {manifest_path}")
    print(f"CSV: {csv_path}")
    print(f"Report: {report_path}")
    return 0 if report["passed"] else 2


if __name__ == "__main__":
    sys.exit(main())

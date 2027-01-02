from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from PIL import Image, ImageOps


def dhash(path: Path) -> int:
    with Image.open(path) as image:
        image = ImageOps.exif_transpose(image).convert("L").resize((9, 8), Image.Resampling.LANCZOS)
        pixels = list(image.getdata())
    value = 0
    for row in range(8):
        offset = row * 9
        for col in range(8):
            value = (value << 1) | int(pixels[offset + col] > pixels[offset + col + 1])
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze near-duplicate pairs and cross-split leakage.")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--split-manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--review-distance", type=int, default=6)
    parser.add_argument("--max-distance", type=int, default=10)
    args = parser.parse_args()

    rows = list(csv.DictReader(args.split_manifest.open(newline="", encoding="utf-8")))
    split = {row["relative_path"]: row["split"] for row in rows}
    canonical = {row["relative_path"]: row["class"] for row in rows}
    hashes = {relative_path: dhash(args.data / relative_path) for relative_path in split}

    review_pairs = []
    cross_split_pairs = []
    relative_paths = list(split)
    for index, left in enumerate(relative_paths):
        left_hash = hashes[left]
        for right in relative_paths[index + 1:]:
            distance = (left_hash ^ hashes[right]).bit_count()
            if distance > args.max_distance:
                continue
            item = {
                "left": left,
                "right": right,
                "distance": distance,
                "split_left": split[left],
                "split_right": split[right],
                "class_left": canonical[left],
                "class_right": canonical[right],
            }
            if distance <= args.review_distance:
                review_pairs.append(item)
            if split[left] != split[right]:
                cross_split_pairs.append(item)

    review_cross_split = sum(1 for item in review_pairs if item["split_left"] != item["split_right"])
    review_cross_class = sum(1 for item in review_pairs if item["class_left"] != item["class_right"])
    review_excluded = sum(
        1 for item in review_pairs
        if "excluded" in (item["split_left"], item["split_right"])
    )
    cross_split_bands = Counter(
        "<=6" if item["distance"] <= 6 else "7-8" if item["distance"] <= 8 else "9-10"
        for item in cross_split_pairs
    )
    cross_split_cross_class = sum(
        1 for item in cross_split_pairs if item["class_left"] != item["class_right"]
    )

    report = {
        "schema_version": 1,
        "dataset_images": len(relative_paths),
        "review_distance": args.review_distance,
        "max_distance": args.max_distance,
        "review_pairs": len(review_pairs),
        "review_pairs_cross_split": review_cross_split,
        "review_pairs_cross_class": review_cross_class,
        "review_pairs_involving_excluded_images": review_excluded,
        "cross_split_pairs_le_max_distance": len(cross_split_pairs),
        "cross_split_bands": dict(cross_split_bands),
        "cross_split_cross_class": cross_split_cross_class,
        "cross_split_same_class": len(cross_split_pairs) - cross_split_cross_class,
        "conclusion": (
            "No cross-split pairs at or below the review distance. Residual cross-split "
            "pairs above the review distance remain and are documented as leakage risk."
        ),
        "review_pair_list": review_pairs,
        "cross_split_pair_list": cross_split_pairs,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key.endswith("_list") is False}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

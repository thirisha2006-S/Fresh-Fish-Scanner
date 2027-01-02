from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "reports" / "dataset" / "manifest.json"
SPLIT = ROOT / "reports" / "dataset" / "split_manifest.csv"


def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))["images"]
    info = {row["relative_path"]: row for row in manifest}
    split_rows = list(csv.DictReader(open(SPLIT, newline="", encoding="utf-8")))
    split = {row["relative_path"]: row["split"] for row in split_rows}

    by_split = defaultdict(list)
    for path, row in info.items():
        if row.get("dhash") and split.get(path) in {"train", "val", "test"}:
            by_split[split[path]].append((path, int(row["dhash"], 16), row.get("sha256", "")))

    train = by_split["train"]
    print(f"train images: {len(train)}")
    for target_split in ("val", "test"):
        targets = by_split[target_split]
        print(f"\n{target_split} images: {len(targets)}")
        for threshold in (4, 6, 8, 10):
            closest = []
            for path, target_hash, target_sha in targets:
                best_distance = 65
                best_path = None
                best_sha = None
                for other_path, other_hash, other_sha in train:
                    distance = (target_hash ^ other_hash).bit_count()
                    if distance < best_distance:
                        best_distance = distance
                        best_path = other_path
                        best_sha = other_sha
                if best_distance <= threshold:
                    closest.append((path, best_path, best_distance, target_sha == best_sha))
            print(f"  min distance <= {threshold}: {len(closest)}")
            for item in closest[:5]:
                print("   ", item)

        exact = [path for path, _, sha in targets if any(sha and sha == other_sha for _, _, other_sha in train)]
        print(f"  exact sha matches with train: {len(exact)}")


if __name__ == "__main__":
    main()
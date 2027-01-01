from __future__ import annotations

import argparse
import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def union_find_find(parent: dict[str, str], item: str) -> str:
    parent.setdefault(item, item)
    root = item
    while parent[root] != root:
        root = parent[root]
    while parent[item] != root:
        parent[item], item = root, parent[item]
    return root


def union_find_union(parent: dict[str, str], left: str, right: str) -> None:
    left_root = union_find_find(parent, left)
    right_root = union_find_find(parent, right)
    if left_root != right_root:
        parent[right_root] = left_root


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build a near-duplicate-grouped train/val/test split from a verified flat dataset."
    )
    parser.add_argument("--manifest", type=Path, required=True, help="reports/dataset/manifest.json")
    parser.add_argument("--verification", type=Path, required=True, help="reports/dataset/verification.json")
    parser.add_argument("--output", type=Path, default=Path("reports/dataset/split_manifest.csv"))
    parser.add_argument("--summary", type=Path, default=Path("reports/dataset/split_summary.json"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--val-fraction", type=float, default=0.1)
    parser.add_argument("--test-fraction", type=float, default=0.1)
    parser.add_argument(
        "--mixed",
        choices=("exclude", "train"),
        default="exclude",
        help="Handling for near-duplicate clusters containing more than one canonical class.",
    )
    args = parser.parse_args()

    if not 0 < args.val_fraction < 1 or not 0 < args.test_fraction < 1:
        parser.error("fractions must be between 0 and 1")
    if args.val_fraction + args.test_fraction >= 1:
        parser.error("val-fraction + test-fraction must be < 1")

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    verification = json.loads(args.verification.read_text(encoding="utf-8"))
    rows = manifest.get("images", [])
    if not rows:
        raise SystemExit("Manifest contains no images.")

    by_path = {row["relative_path"]: row for row in rows}
    if len(by_path) != len(rows):
        raise SystemExit("Manifest contains duplicate relative_path entries.")

    pairs = verification.get("near_duplicate_pairs_review_required", [])
    parent: dict[str, str] = {}
    for pair in pairs:
        union_find_union(parent, pair["left"], pair["right"])

    clusters: dict[str, list[str]] = defaultdict(list)
    for path in by_path:
        clusters[union_find_find(parent, path)].append(path)

    cluster_records: list[dict[str, Any]] = []
    for index, (root, members) in enumerate(sorted(clusters.items(), key=lambda item: sorted(item[1])[0]), 1):
        classes = sorted({by_path[path]["class"] for path in members})
        cluster_records.append({
            "cluster_id": f"g{index:04d}",
            "root": root,
            "members": sorted(members),
            "classes": classes,
            "mixed": len(classes) > 1,
            "size": len(members),
        })

    by_class: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in cluster_records:
        by_class[record["classes"][0]].append(record)

    rng = random.Random(args.seed)
    total_by_class = Counter(row["class"] for row in rows)
    assignments: dict[str, str] = {}
    mixed_clusters: list[dict[str, Any]] = []

    for class_name, class_total in sorted(total_by_class.items()):
        target_train = round(class_total * (1 - args.val_fraction - args.test_fraction))
        target_val = round(class_total * args.val_fraction)
        target_test = class_total - target_train - target_val
        counts = {"train": 0, "val": 0, "test": 0}
        candidates = sorted(by_class.get(class_name, []), key=lambda record: (-record["size"], record["cluster_id"]))
        rng.shuffle(candidates)
        candidates.sort(key=lambda record: (-record["size"], record["cluster_id"]))
        for record in candidates:
            if record["mixed"] and args.mixed == "exclude":
                for path in record["members"]:
                    assignments[path] = "excluded"
                mixed_clusters.append({
                    "cluster_id": record["cluster_id"],
                    "classes": record["classes"],
                    "members": record["members"],
                })
                continue
            deficits = {
                "train": target_train - counts["train"],
                "val": target_val - counts["val"],
                "test": target_test - counts["test"],
            }
            split = max(deficits.items(), key=lambda item: (item[1], item[0] == "train"))[0]
            assignments.update({path: split for path in record["members"]})
            counts[split] += record["size"]

    unassigned = [path for path in by_path if path not in assignments]
    if unassigned:
        raise SystemExit(f"Internal error: {len(unassigned)} images were not assigned.")

    split_order = {"train": 0, "val": 1, "test": 2, "excluded": 3}
    path_to_cluster: dict[str, dict[str, Any]] = {}
    for record in cluster_records:
        for path in record["members"]:
            path_to_cluster[path] = record

    output_rows = []
    for path in sorted(by_path):
        row = by_path[path]
        record = path_to_cluster[path]
        output_rows.append({
            "relative_path": path,
            "specimen_id": record["cluster_id"],
            "split": assignments[path],
            "class": row["class"],
            "source_class": row["source_class"],
            "cluster_size": record["size"],
            "cluster_classes": "|".join(record["classes"]),
        })
    output_rows.sort(key=lambda row: (split_order.get(row["split"], 9), row["class"], row["relative_path"]))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(output_rows[0]))
        writer.writeheader()
        writer.writerows(output_rows)

    counts = Counter((row["split"], row["class"]) for row in output_rows)
    summary = {
        "seed": args.seed,
        "val_fraction": args.val_fraction,
        "test_fraction": args.test_fraction,
        "mixed_cluster_handling": args.mixed,
        "image_count": len(output_rows),
        "split_counts": dict(Counter(row["split"] for row in output_rows)),
        "class_counts": dict(Counter(row["class"] for row in output_rows)),
        "split_class_counts": {f"{split}/{class_name}": count for (split, class_name), count in sorted(counts.items())},
        "cluster_count": len(cluster_records),
        "mixed_cluster_count": len(mixed_clusters),
        "mixed_clusters": mixed_clusters,
        "leakage_control": "Near-duplicate pairs (dHash distance <= 6) are unioned into groups; all images in a group share one split. True specimen IDs are absent from the source, so groups are the specimen proxy.",
        "note": "This manifest is a split artifact, not a claim that every specimen has a unique ID.",
    }
    args.summary.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print(json.dumps({
        "output": str(args.output),
        "summary": str(args.summary),
        "image_count": summary["image_count"],
        "split_counts": summary["split_counts"],
        "split_class_counts": summary["split_class_counts"],
        "cluster_count": summary["cluster_count"],
        "mixed_cluster_count": summary["mixed_cluster_count"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
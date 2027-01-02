from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a human review queue from the near-duplicate report.")
    parser.add_argument("--review", type=Path, default=Path("reports/dataset/near_duplicate_review.json"))
    parser.add_argument("--output", type=Path, default=Path("reports/dataset/near_duplicate_review_queue.csv"))
    args = parser.parse_args()

    report = json.loads(args.review.read_text(encoding="utf-8"))
    rows: list[dict[str, str]] = []

    for pair in report.get("review_pair_list", []):
        rows.append({
            "tier": "review_required",
            "left": pair["left"],
            "right": pair["right"],
            "distance": str(pair["distance"]),
            "split_left": pair["split_left"],
            "split_right": pair["split_right"],
            "class_left": pair["class_left"],
            "class_right": pair["class_right"],
            "review_status": "pending",
            "reviewer": "",
            "notes": "",
        })

    for pair in report.get("cross_split_pair_list", []):
        rows.append({
            "tier": "residual_risk",
            "left": pair["left"],
            "right": pair["right"],
            "distance": str(pair["distance"]),
            "split_left": pair["split_left"],
            "split_right": pair["split_right"],
            "class_left": pair["class_left"],
            "class_right": pair["class_right"],
            "review_status": "documented_residual",
            "reviewer": "",
            "notes": "Above the review distance; documented leakage risk.",
        })

    rows.sort(key=lambda row: (row["tier"] != "review_required", int(row["distance"]), row["left"], row["right"]))
    fields = [
        "tier", "left", "right", "distance", "split_left", "split_right",
        "class_left", "class_right", "review_status", "reviewer", "notes",
    ]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    review_required = sum(row["tier"] == "review_required" for row in rows)
    residual = sum(row["tier"] == "residual_risk" for row in rows)
    cross_class = sum(row["class_left"] != row["class_right"] for row in rows)
    print(f"Wrote {len(rows)} pairs to {args.output}")
    print(f"review_required={review_required} residual_risk={residual} cross_class={cross_class}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REVIEW_CSV = ROOT / "reports" / "near_duplicate_review.csv"
EXPECTED_PAIRS = 139


def main() -> int:
    if not REVIEW_CSV.is_file():
        raise FileNotFoundError(f"Review CSV not found: {REVIEW_CSV}")

    with REVIEW_CSV.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))

    errors: list[str] = []
    required = {
        "pair_id",
        "left_path",
        "right_path",
        "distance",
        "same_specimen",
        "specimen_id",
        "reviewer",
        "notes",
    }
    columns = set(rows[0]) if rows else set()
    if not required.issubset(columns):
        errors.append(f"Missing required columns: {sorted(required - columns)}")
    if len(rows) != EXPECTED_PAIRS:
        errors.append(f"Expected {EXPECTED_PAIRS} rows, found {len(rows)}")

    specimen_ids: dict[str, str] = {}
    for row in rows:
        pair_id = row.get("pair_id", "").strip()
        decision = row.get("same_specimen", "").strip().lower()
        specimen_id = row.get("specimen_id", "").strip()
        reviewer = row.get("reviewer", "").strip()
        if decision not in {"yes", "no"}:
            errors.append(f"Pair {pair_id}: same_specimen must be yes or no")
        if decision == "yes":
            if not specimen_id:
                errors.append(f"Pair {pair_id}: specimen_id required when same_specimen=yes")
            else:
                previous = specimen_ids.setdefault(specimen_id, pair_id)
                if previous != pair_id:
                    pass
        if not reviewer:
            errors.append(f"Pair {pair_id}: reviewer required")

    if errors:
        print("Review incomplete:")
        for error in errors[:30]:
            print(f"- {error}")
        if len(errors) > 30:
            print(f"... and {len(errors) - 30} more")
        return 2

    print(f"Review complete: {len(rows)} pairs")
    print("All decisions, specimen IDs for same-specimen pairs, and reviewers are present.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

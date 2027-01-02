# Near-Duplicate Human Review Protocol

Status: **139/139 review pairs are pending human review.** Automation prepared the queue and computed the distances, but it did not make review decisions. Do not treat the queue as reviewed or dataset sign-off as complete.

## Scope

- `reports/dataset/near_duplicate_review_queue.csv`, rows with `tier=review_required` and `review_status=pending`: **139 pairs** at dHash distance `<= 6`.
- `tier=residual_risk` rows: **361 pairs** at distance `7-10`, all cross-split. These are documented leakage risk, not part of the 139-pair review gate.
- 10 of the 139 review pairs are cross-class and involve the 20 excluded mixed-class images (10 pairs x 2 images). The other 129 are same-class, same-split pairs.
- Source data: `backend/train_data/Multistage Fish Eye Dataset/<source>/<file>.png`.
- Canonical mapping: `Fresh` -> `medium_fresh`, `Highly Fresh` -> `fresh`, `Not Fresh` -> `spoiled`.

## What to decide per pair

1. Decide whether the two images are the same specimen/duplicate (including near-identical reshoots or crops) or distinct images. If same, record `same_specimen` and decide whether to merge/exclude one side. If distinct, record `distinct` and the reason.
2. For cross-class or excluded-image pairs, confirm the class/exclusion handling. Do not silently relabel or exclude an image without a note.
3. Record `reviewer`, date, decision, and `notes` in the CSV. Keep `review_status` as `pending` only while no human decision exists.
4. If a decision changes grouping/split membership, regenerate the grouped split and rerun training/evaluation. If it only records a review decision, update the review evidence and rerun the verifier.

## Acceptance

- 139/139 pairs have a human decision, reviewer, and date.
- Any split-affecting change is validated by a new grouped split and evaluation.
- Dataset sign-off remains `false` until the review is complete and any split change is validated.
- Automation and this protocol are not a substitute for human judgment.

## Files

- `reports/dataset/near_duplicate_review_queue.csv` — source of truth for review status.
- `reports/dataset/near_duplicate_review.json` — computed pairs and counts.
- `ml/build_review_queue.py` — regenerates the CSV from the JSON.

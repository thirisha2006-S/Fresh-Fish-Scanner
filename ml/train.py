from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import torch
from sklearn.metrics import classification_report, confusion_matrix
from torch import nn
from torch.utils.data import DataLoader, Subset
from torchvision import datasets, models, transforms

CLASSES = ["fresh", "medium_fresh", "spoiled"]
CLASS_FOLDER_NAMES = ["Fresh", "Highly Fresh", "Not Fresh"]
CANONICAL_BY_SOURCE_INDEX = {
    "Fresh": "medium_fresh",
    "Highly Fresh": "fresh",
    "Not Fresh": "spoiled",
}
IMAGE_SIZE = 224
MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}


def seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_datasets(root: Path):
    train_transform = transforms.Compose([
        transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
        transforms.RandomHorizontalFlip(p=0.5),
        transforms.RandomRotation(degrees=5),
        transforms.ToTensor(),
        transforms.Normalize(MEAN, STD),
    ])
    eval_transform = transforms.Compose([
        transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
        transforms.ToTensor(),
        transforms.Normalize(MEAN, STD),
    ])
    full_dataset = datasets.ImageFolder(root, transform=train_transform)
    if full_dataset.classes != CLASS_FOLDER_NAMES:
        raise ValueError(f"Unexpected class folders: {full_dataset.classes}")
    eval_dataset = datasets.ImageFolder(root, transform=eval_transform)
    if eval_dataset.classes != CLASS_FOLDER_NAMES:
        raise ValueError(f"Unexpected class folders: {eval_dataset.classes}")
    return full_dataset, eval_dataset


def load_split_entries(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"Split manifest not found: {path}")
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        required = {"relative_path", "specimen_id", "split"}
        if not required.issubset(set(reader.fieldnames or [])):
            raise ValueError(f"Split manifest must contain columns: {sorted(required)}")
        entries = list(reader)
    if not entries:
        raise ValueError("Split manifest is empty.")
    return entries


def validate_training_inputs(
    data_root: Path,
    split_manifest_path: Path,
    verification_path: Path | None,
    pairs_path: Path | None,
) -> tuple[list[dict[str, str]], dict[str, str]]:
    entries = load_split_entries(split_manifest_path)
    full_dataset = datasets.ImageFolder(data_root)
    expected_paths = {
        Path(path).relative_to(data_root).as_posix()
        for path, _ in full_dataset.samples
        if Path(path).suffix.lower() in IMAGE_EXTENSIONS
    }
    manifest_paths = {Path(row["relative_path"]).as_posix() for row in entries}
    if manifest_paths != expected_paths:
        missing = sorted(expected_paths - manifest_paths)
        extra = sorted(manifest_paths - expected_paths)
        raise ValueError(
            "Split manifest does not match dataset files. "
            f"Missing={missing[:10]}, extra={extra[:10]}"
        )

    path_to_specimen: dict[str, str] = {}
    specimen_to_splits: dict[str, set[str]] = {}
    for row in entries:
        rel = Path(row["relative_path"]).as_posix()
        specimen = row["specimen_id"].strip()
        split = row["split"].strip()
        if not specimen:
            raise ValueError(f"Empty specimen_id for {rel}")
        if split not in {"train", "val", "test", "excluded"}:
            raise ValueError(f"Invalid split '{split}' for {rel}")
        if rel in path_to_specimen:
            raise ValueError(f"Duplicate path in split manifest: {rel}")
        path_to_specimen[rel] = specimen
        specimen_to_splits.setdefault(specimen, set()).add(split)

    for specimen, splits in specimen_to_splits.items():
        if len(splits) > 1:
            raise ValueError(f"Specimen leakage: {specimen} appears in {sorted(splits)}")

    hashes_by_split: dict[str, dict[str, str]] = {split: {} for split in ("train", "val", "test", "excluded")}
    for row in entries:
        rel = Path(row["relative_path"]).as_posix()
        digest = sha256_file(data_root / rel)
        split = row["split"].strip()
        if digest in hashes_by_split[split]:
            raise ValueError(f"Exact duplicate image within {split}: {rel}")
        hashes_by_split[split][digest] = rel

    split_names = ("train", "val", "test")
    for left_index, left in enumerate(split_names):
        for right in split_names[left_index + 1:]:
            shared = set(hashes_by_split[left]) & set(hashes_by_split[right])
            if shared:
                raise ValueError(f"Exact duplicate crosses {left}/{right}: {sorted(shared)[:5]}")

    if verification_path is not None:
        if not verification_path.is_file():
            raise FileNotFoundError(f"Verification report not found: {verification_path}")
        verification = json.loads(verification_path.read_text(encoding="utf-8"))
        errors = verification.get("errors") or []
        if errors:
            raise ValueError(f"Training blocked: verification errors present: {errors[:5]}")
        if verification.get("corrupt_image_count"):
            raise ValueError("Training blocked: verification reports corrupt images.")
        if verification.get("exact_duplicate_groups"):
            raise ValueError("Training blocked: verification reports exact duplicate groups.")
        if verification.get("class_balance_passed") is not True:
            raise ValueError("Training blocked: class balance did not pass.")

    if pairs_path is not None:
        if not pairs_path.is_file():
            raise FileNotFoundError(f"Near-duplicate pairs not found: {pairs_path}")
        pairs = json.loads(pairs_path.read_text(encoding="utf-8")).get(
            "near_duplicate_pairs_review_required", []
        )
        for pair in pairs:
            left = Path(pair["left"]).as_posix()
            right = Path(pair["right"]).as_posix()
            left_split = path_to_specimen.get(left)
            right_split = path_to_specimen.get(right)
            if left_split is None or right_split is None:
                raise ValueError(f"Near-duplicate pair missing from manifest: {left} / {right}")
            if left_split != right_split:
                raise ValueError(
                    f"Near-duplicate leakage across splits: {left} ({left_split}) / "
                    f"{right} ({right_split})"
                )

    return entries, path_to_specimen


def main() -> None:
    parser = argparse.ArgumentParser(description="Train a FishFresh visual-indicator model.")
    parser.add_argument("--data", type=Path, required=True, help="Flat dataset root with class folders.")
    parser.add_argument("--split-manifest", type=Path, required=True, help="CSV with relative_path,specimen_id,split.")
    parser.add_argument("--output", type=Path, default=Path("backend/models"))
    parser.add_argument("--verification", type=Path, help="Optional passing verification.json.")
    parser.add_argument("--near-duplicates", type=Path, help="Optional verification.json for split leakage checks.")
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--learning-rate", type=float, default=1e-4)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--num-workers", type=int, default=0, help="DataLoader worker processes.")
    parser.add_argument("--dry-run", action="store_true", help="Validate inputs and exit without training.")
    args = parser.parse_args()

    if args.epochs < 1 or args.batch_size < 1:
        raise ValueError("epochs and batch-size must be positive integers.")

    entries, path_to_specimen = validate_training_inputs(
        args.data,
        args.split_manifest,
        args.verification,
        args.near_duplicates or args.verification,
    )
    print(
        f"Validated {len(entries)} images: "
        f"{Counter(row['split'] for row in entries)}"
    )
    if args.dry_run:
        print("Dry run passed; no training performed.")
        return

    seed_everything(args.seed)
    torch.set_num_threads(max(1, os.cpu_count() or 1))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    full_dataset, eval_dataset = build_datasets(args.data)
    index_by_path = {
        Path(path).relative_to(args.data).as_posix(): index
        for index, (path, _) in enumerate(full_dataset.samples)
    }
    eval_index_by_path = {
        Path(path).relative_to(args.data).as_posix(): index
        for index, (path, _) in enumerate(eval_dataset.samples)
    }

    splits = ("train", "val", "test")
    loaders: dict[str, DataLoader] = {}
    split_indices: dict[str, list[int]] = {}
    for split in splits:
        if split == "train":
            dataset = full_dataset
            index_map = index_by_path
        else:
            dataset = eval_dataset
            index_map = eval_index_by_path
        indices = [
            index_map[Path(row["relative_path"]).as_posix()]
            for row in entries
            if row["split"] == split
        ]
        if not indices:
            raise ValueError(f"Split '{split}' has no images.")
        split_indices[split] = indices
        loaders[split] = DataLoader(
            Subset(dataset, indices),
            batch_size=args.batch_size,
            shuffle=split == "train",
            num_workers=args.num_workers,
            pin_memory=torch.cuda.is_available(),
        )

    if index_by_path != eval_index_by_path:
        raise ValueError("Train and eval dataset orderings differ; cannot build safe splits.")
    used_indices = [index for split in splits for index in split_indices[split]]
    if len(set(used_indices)) != len(used_indices):
        raise ValueError("Split indices overlap or contain duplicates.")
    expected_used = len(entries) - sum(1 for row in entries if row["split"] == "excluded")
    if len(used_indices) != expected_used:
        raise ValueError(f"Split covers {len(used_indices)} images, expected {expected_used}.")
    for row in entries:
        if row["split"] == "excluded":
            continue
        path = Path(row["relative_path"]).as_posix()
        if row["class"] != CANONICAL_BY_SOURCE_INDEX[row["source_class"]]:
            raise ValueError(
                f"Canonical class mismatch for {path}: "
                f"manifest={row['class']} expected={CANONICAL_BY_SOURCE_INDEX[row['source_class']]}"
            )
        expected_class = CLASS_FOLDER_NAMES.index(row["source_class"])
        actual_class = full_dataset.targets[index_by_path[path]]
        if actual_class != expected_class:
            raise ValueError(
                f"Class mapping mismatch for {path}: manifest={expected_class} dataset={actual_class}"
            )

    counts = np.bincount(
        [full_dataset.targets[index_by_path[Path(row["relative_path"]).as_posix()]] for row in entries if row["split"] == "train"],
        minlength=len(CLASS_FOLDER_NAMES),
    )
    class_weights = counts.sum() / np.maximum(counts, 1)
    class_weights = torch.tensor(class_weights / class_weights.mean(), dtype=torch.float32, device=device)
    criterion = nn.CrossEntropyLoss(weight=class_weights)
    model = models.mobilenet_v3_small(weights=models.MobileNet_V3_Small_Weights.DEFAULT).to(device)
    model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, len(CLASS_FOLDER_NAMES))
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate, weight_decay=1e-4)

    best_val_loss = float("inf")
    best_val_accuracy = 0.0
    best_state: dict[str, torch.Tensor] | None = None

    for epoch in range(1, args.epochs + 1):
        model.train()
        train_loss = 0.0
        for images, labels in loaders["train"]:
            images, labels = images.to(device), labels.to(device)
            optimizer.zero_grad(set_to_none=True)
            loss = criterion(model(images), labels)
            loss.backward()
            optimizer.step()
            train_loss += loss.item() * images.size(0)

        model.eval()
        val_loss = 0.0
        correct = 0
        total = 0
        with torch.no_grad():
            for images, labels in loaders["val"]:
                images, labels = images.to(device), labels.to(device)
                logits = model(images)
                val_loss += criterion(logits, labels).item() * images.size(0)
                correct += (logits.argmax(1) == labels).sum().item()
                total += labels.size(0)

        train_loss /= len(loaders["train"].dataset)
        val_loss /= len(loaders["val"].dataset)
        val_accuracy = correct / max(total, 1)
        print(
            f"Epoch {epoch:02d}/{args.epochs} "
            f"train_loss={train_loss:.4f} val_loss={val_loss:.4f} "
            f"val_accuracy={val_accuracy:.4f}"
        )
        if val_loss < best_val_loss:
            best_val_loss = val_loss
            best_val_accuracy = val_accuracy
            best_state = {key: value.detach().cpu().clone() for key, value in model.state_dict().items()}

    if best_state is None:
        raise RuntimeError("Training did not produce a model checkpoint.")
    model.load_state_dict(best_state)
    model.to(device).eval()

    y_true: list[int] = []
    y_pred: list[int] = []
    with torch.no_grad():
        for images, labels in loaders["test"]:
            predictions = model(images.to(device)).argmax(1).cpu().tolist()
            y_pred.extend(predictions)
            y_true.extend(labels.tolist())

    report = classification_report(
        y_true,
        y_pred,
        labels=list(range(len(CLASS_FOLDER_NAMES))),
        target_names=CLASS_FOLDER_NAMES,
        output_dict=True,
        zero_division=0,
    )
    matrix = confusion_matrix(
        y_true,
        y_pred,
        labels=list(range(len(CLASS_FOLDER_NAMES))),
    ).tolist()

    args.output.mkdir(parents=True, exist_ok=True)
    model_path = args.output / "fish_freshness_mobilenet_v3.pt"
    class_map_path = args.output / "fish_freshness_classes.json"
    metrics_path = args.output / "metrics.json"
    legacy_metrics_path = args.output / "fish_freshness_metrics.json"

    torch.save(
        {
            "model_state_dict": best_state,
            "class_names": CLASS_FOLDER_NAMES,
            "architecture": "mobilenet_v3_small",
            "input_size": [IMAGE_SIZE, IMAGE_SIZE],
            "normalization": {"mean": list(MEAN), "std": list(STD)},
            "best_validation_accuracy": best_val_accuracy,
            "best_validation_loss": best_val_loss,
            "dataset_root": str(args.data),
            "split_manifest": str(args.split_manifest),
            "seed": args.seed,
            "epochs": args.epochs,
            "note": "Image-only visual estimate, not a food-safety result. Test metrics are for this grouped split and dataset.",
        },
        model_path,
    )
    class_map_path.write_text(
        json.dumps(
            {
                "class_names": CLASS_FOLDER_NAMES,
                "class_to_idx": {name: index for index, name in enumerate(CLASS_FOLDER_NAMES)},
                "canonical_classes": [CANONICAL_BY_SOURCE_INDEX[name] for name in CLASS_FOLDER_NAMES],
                "canonical_to_index": {
                    CANONICAL_BY_SOURCE_INDEX[name]: index
                    for index, name in enumerate(CLASS_FOLDER_NAMES)
                },
                "index_to_canonical": [
                    CANONICAL_BY_SOURCE_INDEX[name] for name in CLASS_FOLDER_NAMES
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    metrics = {
        "class_names": CLASS_FOLDER_NAMES,
        "canonical_classes": CLASSES,
        "image_size": IMAGE_SIZE,
        "seed": args.seed,
        "epochs": args.epochs,
        "best_validation_loss": best_val_loss,
        "best_validation_accuracy": best_val_accuracy,
        "split_counts": dict(Counter(row["split"] for row in entries)),
        "test_image_count": len(y_true),
        "test_classification_report": report,
        "test_confusion_matrix": matrix,
        "warning": "Image-only visual estimates are not food-safety results. Metrics are valid only for this dataset and grouped split.",
    }
    payload = json.dumps(metrics, indent=2)
    metrics_path.write_text(payload, encoding="utf-8")
    legacy_metrics_path.write_text(payload, encoding="utf-8")

    print(f"Saved model: {model_path}")
    print(f"Saved class map: {class_map_path}")
    print(f"Saved metrics: {metrics_path}")
    print(f"Test accuracy: {report['accuracy']:.4f}")
    print(f"Best validation loss: {best_val_loss:.4f} (accuracy {best_val_accuracy:.4f})")


if __name__ == "__main__":
    main()
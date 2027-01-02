from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

import torch
from sklearn.metrics import classification_report, confusion_matrix
from torch.utils.data import DataLoader, Subset
from torchvision import datasets, models, transforms

CLASS_FOLDER_NAMES = ["Fresh", "Highly Fresh", "Not Fresh"]
CANONICAL_CLASSES = ["fresh", "medium_fresh", "spoiled"]
CANONICAL_BY_SOURCE_INDEX = {
    "Fresh": "medium_fresh",
    "Highly Fresh": "fresh",
    "Not Fresh": "spoiled",
}
IMAGE_SIZE = 224
MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}


def evaluate_split(
    model: torch.nn.Module,
    dataset: datasets.ImageFolder,
    indices: list[int],
    batch_size: int,
    device: torch.device,
) -> dict[str, Any]:
    subset = Subset(dataset, indices)
    loader = DataLoader(subset, batch_size=batch_size, shuffle=False, num_workers=0)
    y_true: list[int] = []
    y_pred: list[int] = []
    y_confidence: list[float] = []
    with torch.no_grad():
        for images, labels in loader:
            logits = model(images.to(device))
            probabilities = torch.softmax(logits, dim=1)
            confidence, predictions = probabilities.max(dim=1)
            y_true.extend(labels.tolist())
            y_pred.extend(predictions.cpu().tolist())
            y_confidence.extend(confidence.cpu().tolist())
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
    return {
        "image_count": len(y_true),
        "accuracy": report["accuracy"],
        "per_class": {
            name: {
                "precision": report[name]["precision"],
                "recall": report[name]["recall"],
                "f1": report[name]["f1-score"],
                "support": report[name]["support"],
            }
            for name in CLASS_FOLDER_NAMES
        },
        "confusion_matrix": matrix,
        "mean_confidence": sum(y_confidence) / len(y_confidence) if y_confidence else 0.0,
        "records": list(zip(indices, y_true, y_pred, y_confidence)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate a trained freshness checkpoint on clean splits.")
    parser.add_argument("--data", type=Path, required=True, help="Flat dataset root with class folders.")
    parser.add_argument("--split-manifest", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, default=Path("backend/models/fish_freshness_mobilenet_v3.pt"))
    parser.add_argument("--output", type=Path, default=Path("reports/evaluation/metrics.json"))
    parser.add_argument("--predictions", type=Path, default=Path("reports/evaluation/test_predictions.csv"))
    parser.add_argument("--batch-size", type=int, default=32)
    args = parser.parse_args()

    if not args.checkpoint.is_file():
        raise FileNotFoundError(f"Checkpoint not found: {args.checkpoint}")
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    class_names = checkpoint.get("class_names")
    if class_names != CLASS_FOLDER_NAMES:
        raise ValueError(f"Unexpected checkpoint classes: {class_names}")

    model = models.mobilenet_v3_small(weights=None)
    model.classifier[-1] = torch.nn.Linear(model.classifier[-1].in_features, len(CLASS_FOLDER_NAMES))
    model.load_state_dict(checkpoint["model_state_dict"])
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model.to(device).eval()

    eval_transform = transforms.Compose([
        transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
        transforms.ToTensor(),
        transforms.Normalize(MEAN, STD),
    ])
    dataset = datasets.ImageFolder(args.data, transform=eval_transform)
    if dataset.classes != CLASS_FOLDER_NAMES:
        raise ValueError(f"Unexpected class folders: {dataset.classes}")
    index_by_path = {
        Path(path).relative_to(args.data).as_posix(): index
        for index, (path, _) in enumerate(dataset.samples)
    }

    with args.split_manifest.open(newline="", encoding="utf-8") as stream:
        entries = list(csv.DictReader(stream))
    path_to_split = {Path(row["relative_path"]).as_posix(): row["split"] for row in entries}
    path_to_specimen = {Path(row["relative_path"]).as_posix(): row["specimen_id"] for row in entries}

    splits: dict[str, list[int]] = {name: [] for name in ("val", "test")}
    for path, split in path_to_split.items():
        if split in splits:
            splits[split].append(index_by_path[path])

    results: dict[str, Any] = {}
    prediction_rows: list[dict[str, Any]] = []
    for split in ("val", "test"):
        if not splits[split]:
            raise ValueError(f"Split '{split}' has no images.")
        outcome = evaluate_split(model, dataset, splits[split], args.batch_size, device)
        results[split] = {
            "image_count": outcome["image_count"],
            "accuracy": outcome["accuracy"],
            "per_class": outcome["per_class"],
            "confusion_matrix": outcome["confusion_matrix"],
            "mean_confidence": outcome["mean_confidence"],
        }
        if split == "test":
            for index, true_index, pred_index, confidence in outcome["records"]:
                path = Path(dataset.samples[index][0]).relative_to(args.data).as_posix()
                prediction_rows.append({
                    "relative_path": path,
                    "specimen_id": path_to_specimen[path],
                    "true_class": CLASS_FOLDER_NAMES[true_index],
                    "predicted_class": CLASS_FOLDER_NAMES[pred_index],
                    "confidence": round(confidence, 6),
                    "correct": true_index == pred_index,
                })

    args.output.parent.mkdir(parents=True, exist_ok=True)
    metrics = {
        "checkpoint": args.checkpoint.as_posix(),
        "checkpoint_class_names": class_names,
        "checkpoint_best_validation_accuracy": checkpoint.get("best_validation_accuracy"),
        "split_manifest": args.split_manifest.as_posix(),
        "class_mapping": {
            "index_to_canonical": [
                CANONICAL_BY_SOURCE_INDEX[name] for name in CLASS_FOLDER_NAMES
            ],
            "source_to_canonical": CANONICAL_BY_SOURCE_INDEX,
        },
        "clean_evaluation": True,
        "note": "Val/test use the deterministic eval transform (no augmentation). Metrics apply only to this dataset and grouped split.",
        "val": results["val"],
        "test": results["test"],
        "test_prediction_count": len(prediction_rows),
    }
    args.output.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    with args.predictions.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=["relative_path", "specimen_id", "true_class", "predicted_class", "confidence", "correct"],
        )
        writer.writeheader()
        writer.writerows(prediction_rows)

    print(json.dumps({
        "checkpoint": str(args.checkpoint),
        "val_accuracy": round(results["val"]["accuracy"], 6),
        "test_accuracy": round(results["test"]["accuracy"], 6),
        "test_mean_confidence": round(results["test"]["mean_confidence"], 6),
        "test_image_count": results["test"]["image_count"],
        "output": str(args.output),
        "predictions": str(args.predictions),
    }, indent=2))


if __name__ == "__main__":
    main()
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import classification_report, confusion_matrix
from torch import nn
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms

CLASSES = ["fresh", "medium_fresh", "spoiled"]
IMAGE_SIZE = 224
MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)


def seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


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
    result = {}
    for split, transform in (("train", train_transform), ("val", eval_transform), ("test", eval_transform)):
        folder = root / split
        if not folder.is_dir():
            raise FileNotFoundError(f"Missing dataset split folder: {folder}")
        dataset = datasets.ImageFolder(folder, transform=transform)
        if dataset.classes != CLASSES:
            raise ValueError(
                f"{split} class folders must be exactly {CLASSES}; found {dataset.classes}"
            )
        if not dataset:
            raise ValueError(f"No images found in {folder}")
        result[split] = dataset
    return result


def validate_training_inputs(data_root: Path, verification_path: Path, split_manifest_path: Path) -> None:
    if not verification_path.is_file():
        raise FileNotFoundError(f"Dataset verification report not found: {verification_path}")
    verification = json.loads(verification_path.read_text(encoding="utf-8"))
    remote = verification.get("remote_manifest_comparison") or {}
    if verification.get("passed") is not True or remote.get("passed") is not True:
        raise ValueError(
            "Training blocked: verification must pass, including local-vs-GitHub SHA-256 comparison."
        )

    if not split_manifest_path.is_file():
        raise FileNotFoundError(f"Specimen split manifest not found: {split_manifest_path}")
    with split_manifest_path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        required = {"relative_path", "specimen_id", "split"}
        if not required.issubset(set(reader.fieldnames or [])):
            raise ValueError(f"Split manifest must contain columns: {sorted(required)}")
        entries = list(reader)

    path_to_specimen: dict[str, str] = {}
    specimen_to_split: dict[str, str] = {}
    for row in entries:
        rel = Path(row["relative_path"]).as_posix()
        specimen = row["specimen_id"].strip()
        split = row["split"].strip()
        if not specimen or split not in {"train", "val", "test"}:
            raise ValueError(f"Invalid specimen_id or split in manifest row: {row}")
        if rel in path_to_specimen:
            raise ValueError(f"Duplicate path in specimen split manifest: {rel}")
        path_to_specimen[rel] = specimen
        previous = specimen_to_split.setdefault(specimen, split)
        if previous != split:
            raise ValueError(
                f"Specimen leakage: {specimen} appears in both {previous} and {split}."
            )

    expected_paths = {
        path.relative_to(data_root).as_posix()
        for split in ("train", "val", "test")
        for class_name in CLASSES
        for path in (data_root / split / class_name).rglob("*")
        if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
    }
    if expected_paths != set(path_to_specimen):
        missing = sorted(expected_paths - set(path_to_specimen))
        extra = sorted(set(path_to_specimen) - expected_paths)
        raise ValueError(f"Split manifest does not match dataset files. Missing={missing[:10]}, extra={extra[:10]}")

    hashes_by_split: dict[str, set[str]] = {"train": set(), "val": set(), "test": set()}
    for rel, specimen in path_to_specimen.items():
        path = data_root / rel
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        split = rel.split("/", 1)[0]
        if digest in hashes_by_split[split]:
            continue
        for other_split, hashes in hashes_by_split.items():
            if other_split != split and digest in hashes:
                raise ValueError(f"Exact duplicate image crosses {other_split}/{split}: {rel}")
        hashes_by_split[split].add(digest)


def main():
    parser = argparse.ArgumentParser(description="Train a FishFresh visual-indicator model.")
    parser.add_argument("--data", type=Path, required=True, help="Root containing train/val/test class folders.")
    parser.add_argument("--verification", type=Path, required=True, help="Passing verification.json including remote SHA-256 comparison.")
    parser.add_argument("--split-manifest", type=Path, required=True, help="CSV with relative_path,specimen_id,split.")
    parser.add_argument("--output", type=Path, default=Path("artifacts"))
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--learning-rate", type=float, default=1e-4)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if args.epochs < 1 or args.batch_size < 1:
        raise ValueError("epochs and batch-size must be positive integers.")
    validate_training_inputs(args.data, args.verification, args.split_manifest)
    seed_everything(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    datasets_by_split = build_datasets(args.data)

    loaders = {
        "train": DataLoader(datasets_by_split["train"], batch_size=args.batch_size, shuffle=True, num_workers=0),
        "val": DataLoader(datasets_by_split["val"], batch_size=args.batch_size, shuffle=False, num_workers=0),
        "test": DataLoader(datasets_by_split["test"], batch_size=args.batch_size, shuffle=False, num_workers=0),
    }

    weights = models.MobileNet_V3_Small_Weights.DEFAULT
    model = models.mobilenet_v3_small(weights=weights)
    model.classifier[3] = nn.Linear(model.classifier[3].in_features, len(CLASSES))
    model.to(device)

    counts = np.bincount(datasets_by_split["train"].targets, minlength=len(CLASSES))
    class_weights = counts.sum() / np.maximum(counts, 1)
    class_weights = torch.tensor(class_weights / class_weights.mean(), dtype=torch.float32, device=device)
    criterion = nn.CrossEntropyLoss(weight=class_weights)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate, weight_decay=1e-4)

    best_val = float("inf")
    best_state = None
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

        train_loss /= len(datasets_by_split["train"])
        val_loss /= len(datasets_by_split["val"])
        val_accuracy = correct / max(total, 1)
        print(
            f"Epoch {epoch:02d}/{args.epochs} "
            f"train_loss={train_loss:.4f} val_loss={val_loss:.4f} "
            f"val_accuracy={val_accuracy:.4f}"
        )
        if val_loss < best_val:
            best_val = val_loss
            best_state = {key: value.detach().cpu().clone() for key, value in model.state_dict().items()}

    if best_state is None:
        raise RuntimeError("Training did not produce a model checkpoint.")
    model.load_state_dict(best_state)
    model.to(device).eval()

    y_true, y_pred = [], []
    with torch.no_grad():
        for images, labels in loaders["test"]:
            predictions = model(images.to(device)).argmax(1).cpu().tolist()
            y_pred.extend(predictions)
            y_true.extend(labels.tolist())

    report = classification_report(
        y_true, y_pred, labels=list(range(len(CLASSES))),
        target_names=CLASSES, output_dict=True, zero_division=0
    )
    matrix = confusion_matrix(y_true, y_pred, labels=list(range(len(CLASSES)))).tolist()

    args.output.mkdir(parents=True, exist_ok=True)
    checkpoint = args.output / "fishfresh_mobilenet_v3_small.pth"
    onnx_path = args.output / "fishfresh.onnx"
    torch.save({"state_dict": model.state_dict(), "classes": CLASSES}, checkpoint)

    dummy = torch.zeros(1, 3, IMAGE_SIZE, IMAGE_SIZE, device=device)
    torch.onnx.export(
        model, dummy, str(onnx_path), input_names=["image"], output_names=["logits"],
        opset_version=17, dynamic_axes={"image": {0: "batch"}, "logits": {0: "batch"}},
        dynamo=False,
    )
    metrics = {
        "classes": CLASSES,
        "image_size": IMAGE_SIZE,
        "validation_best_loss": best_val,
        "test_classification_report": report,
        "test_confusion_matrix": matrix,
        "test_image_count": len(datasets_by_split["test"]),
        "warning": "Image-only visual estimates are not food-safety results. Report is valid only for this dataset and split.",
    }
    (args.output / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(f"Saved ONNX model: {onnx_path}")
    print(f"Saved evaluation report: {args.output / 'metrics.json'}")


if __name__ == "__main__":
    main()

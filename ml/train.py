from __future__ import annotations

import argparse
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


def main():
    parser = argparse.ArgumentParser(description="Train a FishFresh visual-indicator model.")
    parser.add_argument("--data", type=Path, required=True, help="Root containing train/val/test class folders.")
    parser.add_argument("--output", type=Path, default=Path("artifacts"))
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--learning-rate", type=float, default=1e-4)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if args.epochs < 1 or args.batch_size < 1:
        raise ValueError("epochs and batch-size must be positive integers.")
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

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import torch
from torch import nn
from torch.utils.data import DataLoader, Subset
from torchvision import datasets, models, transforms


DEFAULT_DATA_ROOT = Path(__file__).resolve().parent / "train_data" / "Multistage Fish Eye Dataset"
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "models"


def set_seed(seed: int) -> None:
    random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def build_model(class_count: int) -> nn.Module:
    model = models.mobilenet_v3_small(weights=models.MobileNet_V3_Small_Weights.DEFAULT)
    model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, class_count)
    return model


def stratified_split_indices(
    targets: list[int],
    validation_fraction: float,
    seed: int,
) -> tuple[list[int], list[int]]:
    generator = random.Random(seed)
    train_indices: list[int] = []
    validation_indices: list[int] = []
    indices_by_class: dict[int, list[int]] = {}
    for index, target in enumerate(targets):
        indices_by_class.setdefault(target, []).append(index)

    for indices in indices_by_class.values():
        generator.shuffle(indices)
        validation_count = max(1, round(len(indices) * validation_fraction))
        validation_indices.extend(indices[:validation_count])
        train_indices.extend(indices[validation_count:])

    generator.shuffle(train_indices)
    generator.shuffle(validation_indices)
    return train_indices, validation_indices


def calculate_metrics(
    labels: list[int],
    predictions: list[int],
    class_count: int,
) -> tuple[float, list[dict[str, float | int]], list[list[int]]]:
    confusion = [[0 for _ in range(class_count)] for _ in range(class_count)]
    for label, prediction in zip(labels, predictions):
        confusion[label][prediction] += 1

    per_class: list[dict[str, float | int]] = []
    for class_index in range(class_count):
        true_positive = confusion[class_index][class_index]
        false_positive = sum(confusion[row][class_index] for row in range(class_count)) - true_positive
        false_negative = sum(confusion[class_index]) - true_positive
        precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
        recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class.append({
            "class_index": class_index,
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": sum(confusion[class_index]),
        })

    accuracy = sum(confusion[index][index] for index in range(class_count)) / len(labels)
    return accuracy, per_class, confusion


def main() -> None:
    parser = argparse.ArgumentParser(description="Train a fish-eye freshness classifier.")
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--learning-rate", type=float, default=0.0003)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if not args.data_root.exists():
        raise FileNotFoundError(f"Dataset root does not exist: {args.data_root}")

    set_seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    train_transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomRotation(10),
        transforms.ColorJitter(brightness=0.15, contrast=0.15, saturation=0.1),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ])
    validation_transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ])

    full_dataset = datasets.ImageFolder(args.data_root, transform=train_transform)
    class_names = full_dataset.classes
    if class_names != ["Fresh", "Highly Fresh", "Not Fresh"]:
        raise ValueError(f"Unexpected classes: {class_names}")

    train_indices, validation_indices = stratified_split_indices(
        full_dataset.targets,
        validation_fraction=0.2,
        seed=args.seed,
    )
    train_subset = Subset(full_dataset, train_indices)
    validation_image_dataset = datasets.ImageFolder(
        args.data_root,
        transform=validation_transform,
    )
    validation_dataset = Subset(validation_image_dataset, validation_indices)

    train_loader = DataLoader(
        train_subset,
        batch_size=args.batch_size,
        shuffle=True,
        num_workers=0,
        pin_memory=torch.cuda.is_available(),
    )
    validation_loader = DataLoader(
        validation_dataset,
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=0,
        pin_memory=torch.cuda.is_available(),
    )

    model = build_model(len(class_names)).to(device)
    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.Adam(model.parameters(), lr=args.learning_rate)
    best_accuracy = -1.0
    best_state: dict[str, torch.Tensor] | None = None
    best_metrics: dict[str, object] | None = None

    for epoch in range(args.epochs):
        model.train()
        running_loss = 0.0
        for images, labels in train_loader:
            images, labels = images.to(device), labels.to(device)
            optimizer.zero_grad()
            outputs = model(images)
            loss = criterion(outputs, labels)
            loss.backward()
            optimizer.step()
            running_loss += loss.item() * images.size(0)

        model.eval()
        correct = 0
        validation_loss = 0.0
        validation_labels: list[int] = []
        validation_predictions: list[int] = []
        with torch.inference_mode():
            for images, labels in validation_loader:
                images, labels = images.to(device), labels.to(device)
                outputs = model(images)
                validation_loss += criterion(outputs, labels).item() * images.size(0)
                predictions = outputs.argmax(dim=1)
                correct += (predictions == labels).sum().item()
                validation_labels.extend(labels.cpu().tolist())
                validation_predictions.extend(predictions.cpu().tolist())

        accuracy = correct / len(validation_dataset)
        average_train_loss = running_loss / len(train_subset)
        average_validation_loss = validation_loss / len(validation_dataset)
        print(
            f"Epoch {epoch + 1}/{args.epochs} "
            f"train_loss={average_train_loss:.4f} "
            f"validation_loss={average_validation_loss:.4f} "
            f"validation_accuracy={accuracy:.4f}"
        )
        if accuracy > best_accuracy:
            best_accuracy = accuracy
            accuracy_value, per_class, confusion = calculate_metrics(
                validation_labels,
                validation_predictions,
                len(class_names),
            )
            best_metrics = {
                "accuracy": accuracy_value,
                "per_class": per_class,
                "confusion_matrix": confusion,
            }
            best_state = {
                name: tensor.detach().cpu()
                for name, tensor in model.state_dict().items()
            }

    if best_state is None or best_metrics is None:
        raise RuntimeError("Training did not produce a model state.")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    model_path = args.output_dir / "fish_freshness_mobilenet_v3.pt"
    class_map_path = args.output_dir / "fish_freshness_classes.json"
    metrics_path = args.output_dir / "fish_freshness_metrics.json"
    torch.save(
        {
            "model_state_dict": best_state,
            "class_names": class_names,
            "architecture": "mobilenet_v3_small",
            "input_size": [224, 224],
            "normalization": {
                "mean": [0.485, 0.456, 0.406],
                "std": [0.229, 0.224, 0.225],
            },
            "best_validation_accuracy": best_accuracy,
            "dataset_root": str(args.data_root),
        },
        model_path,
    )
    class_map_path.write_text(
        json.dumps({"class_names": class_names, "class_to_index": full_dataset.class_to_idx}, indent=2),
        encoding="utf-8",
    )
    metrics_path.write_text(
        json.dumps({
            "class_names": class_names,
            "validation_accuracy": best_accuracy,
            "per_class": best_metrics["per_class"],
            "confusion_matrix": best_metrics["confusion_matrix"],
            "validation_size": len(validation_dataset),
            "train_size": len(train_subset),
            "seed": args.seed,
        }, indent=2),
        encoding="utf-8",
    )
    print(f"Saved model: {model_path}")
    print(f"Saved class map: {class_map_path}")
    print(f"Saved metrics: {metrics_path}")
    print(f"Best validation accuracy: {best_accuracy:.4f}")


if __name__ == "__main__":
    main()

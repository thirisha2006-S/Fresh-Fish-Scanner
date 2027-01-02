from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

import numpy as np
import torch
from torchvision import models, transforms

CLASS_FOLDER_NAMES = ["Fresh", "Highly Fresh", "Not Fresh"]
CANONICAL_BY_SOURCE_INDEX = {
    "Fresh": "medium_fresh",
    "Highly Fresh": "fresh",
    "Not Fresh": "spoiled",
}
CANONICAL_BY_INDEX = [CANONICAL_BY_SOURCE_INDEX[name] for name in CLASS_FOLDER_NAMES]
IMAGE_SIZE = 224
MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)


def build_model(checkpoint: dict[str, Any]) -> torch.nn.Module:
    model = models.mobilenet_v3_small(weights=None)
    model.classifier[-1] = torch.nn.Linear(model.classifier[-1].in_features, len(CLASS_FOLDER_NAMES))
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()
    return model


def main() -> None:
    parser = argparse.ArgumentParser(description="Export a freshness checkpoint to ONNX and compare outputs.")
    parser.add_argument("--checkpoint", type=Path, default=Path("backend/models/fish_freshness_mobilenet_v3.pt"))
    parser.add_argument("--output", type=Path, default=Path("backend/models/fishfresh.onnx"))
    parser.add_argument("--data", type=Path, default=Path("backend/train_data/Multistage Fish Eye Dataset"))
    parser.add_argument("--split-manifest", type=Path, default=Path("reports/dataset/split_manifest.csv"))
    parser.add_argument("--comparison-output", type=Path, default=Path("reports/evaluation/onnx_comparison.json"))
    parser.add_argument("--sample-count", type=int, default=12)
    parser.add_argument("--per-class", type=int, default=4)
    parser.add_argument("--opset", type=int, default=17)
    args = parser.parse_args()

    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    if checkpoint.get("class_names") != CLASS_FOLDER_NAMES:
        raise ValueError(f"Unexpected checkpoint classes: {checkpoint.get('class_names')}")
    model = build_model(checkpoint)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    dummy = torch.zeros(2, 3, IMAGE_SIZE, IMAGE_SIZE)
    torch.onnx.export(
        model,
        dummy,
        str(args.output),
        input_names=["image"],
        output_names=["logits"],
        opset_version=args.opset,
        dynamic_axes={"image": {0: "batch"}, "logits": {0: "batch"}},
        dynamo=False,
    )

    import onnxruntime as ort

    session = ort.InferenceSession(str(args.output), providers=["CPUExecutionProvider"])
    input_name = session.get_inputs()[0].name
    transform = transforms.Compose([
        transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
        transforms.ToTensor(),
        transforms.Normalize(MEAN, STD),
    ])

    entries = list(csv.DictReader(open(args.split_manifest, newline="", encoding="utf-8")))
    test_rows = [row for row in entries if row["split"] == "test"]
    by_class: dict[str, list[dict[str, str]]] = {}
    for row in test_rows:
        by_class.setdefault(Path(row["relative_path"]).parts[0], []).append(row)
    selected: list[dict[str, str]] = []
    for source in CLASS_FOLDER_NAMES:
        selected.extend(by_class.get(source, [])[: args.per_class])
    if len(selected) > args.sample_count:
        selected = selected[: args.sample_count]
    comparisons: list[dict[str, Any]] = []
    max_abs_diff = 0.0
    sum_abs_diff = 0.0
    for row in selected:
        path = args.data / row["relative_path"]
        from PIL import Image

        tensor = transform(Image.open(path).convert("RGB")).unsqueeze(0)
        with torch.no_grad():
            expected = model(tensor).numpy()[0]
        actual = session.run(None, {input_name: tensor.numpy()})[0][0]
        diff = float(np.max(np.abs(expected - actual)))
        max_abs_diff = max(max_abs_diff, diff)
        sum_abs_diff += diff
        pytorch_index = int(expected.argmax())
        onnx_index = int(actual.argmax())
        comparisons.append({
            "relative_path": row["relative_path"],
            "source_class": Path(row["relative_path"]).parts[0],
            "true_canonical": CANONICAL_BY_SOURCE_INDEX[Path(row["relative_path"]).parts[0]],
            "max_abs_logit_diff": diff,
            "pytorch_index": pytorch_index,
            "onnx_index": onnx_index,
            "pytorch_label": CANONICAL_BY_INDEX[pytorch_index],
            "onnx_label": CANONICAL_BY_INDEX[onnx_index],
            "labels_agree": pytorch_index == onnx_index,
        })

    count = len(comparisons)
    labels_agree = all(item["labels_agree"] for item in comparisons)
    result = {
        "checkpoint": str(args.checkpoint.as_posix()),
        "onnx": str(args.output.as_posix()),
        "opset": args.opset,
        "input_name": input_name,
        "dynamic_batch": True,
        "sample_count": count,
        "max_abs_logit_diff": max_abs_diff,
        "mean_abs_logit_diff": sum_abs_diff / count if count else 0.0,
        "agreement_tolerance": 1e-4,
        "labels_agree": labels_agree,
        "pytorch_onnx_agree": max_abs_diff <= 1e-4 and labels_agree,
        "comparisons": comparisons,
        "note": "Class-balanced logit and label comparison on deterministic eval-transform test images.",
    }
    args.comparison_output.parent.mkdir(parents=True, exist_ok=True)
    args.comparison_output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "comparisons"}, indent=2))


if __name__ == "__main__":
    main()
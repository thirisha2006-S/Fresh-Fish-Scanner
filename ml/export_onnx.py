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
    test_rows = [row for row in entries if row["split"] == "test"][: args.sample_count]
    comparisons: list[dict[str, Any]] = []
    max_abs_diff = 0.0
    sum_abs_diff = 0.0
    for row in test_rows:
        path = args.data / row["relative_path"]
        from PIL import Image

        tensor = transform(Image.open(path).convert("RGB")).unsqueeze(0)
        with torch.no_grad():
            expected = model(tensor).numpy()[0]
        actual = session.run(None, {input_name: tensor.numpy()})[0][0]
        diff = float(np.max(np.abs(expected - actual)))
        max_abs_diff = max(max_abs_diff, diff)
        sum_abs_diff += diff
        comparisons.append({
            "relative_path": row["relative_path"],
            "max_abs_logit_diff": diff,
        })

    count = len(comparisons)
    result = {
        "checkpoint": str(args.checkpoint),
        "onnx": str(args.output),
        "opset": args.opset,
        "input_name": input_name,
        "dynamic_batch": True,
        "sample_count": count,
        "max_abs_logit_diff": max_abs_diff,
        "mean_abs_logit_diff": sum_abs_diff / count if count else 0.0,
        "agreement_tolerance": 1e-4,
        "pytorch_onnx_agree": max_abs_diff <= 1e-4,
        "comparisons": comparisons,
        "note": "Logit comparison on deterministic eval-transform test images.",
    }
    args.comparison_output.parent.mkdir(parents=True, exist_ok=True)
    args.comparison_output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "comparisons"}, indent=2))


if __name__ == "__main__":
    main()
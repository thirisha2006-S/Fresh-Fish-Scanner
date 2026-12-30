# FishFresh visual model training

This folder contains an optional MobileNetV3-Small training pipeline. The repository does **not** include a trained model or claim that image classification proves food safety.

## Selected fallback dataset: Multistage Fish Eye Dataset (MFED)

- Source: https://data.mendeley.com/datasets/67nmx3mhwh/2
- DOI: 10.17632/67nmx3mhwh.2
- Licence: CC BY 4.0 (checked from the public Mendeley dataset metadata)
- Size: 4,800 fish-eye images, 3,200? No: exactly 1,600 images per class.
- Classes: Highly Fresh, Fresh, Not Fresh.
- Scope: **close-up fish-eye assessment only**. This dataset does not train a model to judge a full fish-body photograph.

The three stages are defined by the dataset authors using storage time and eye appearance: Highly Fresh (up to 2 days), Fresh (more than 2 and up to 4 days), and Not Fresh (more than 4 days). This is dataset-specific labeling, not a universal food-safety threshold. Read the source description and cite the dataset in any public use.

## Download

Local download:

```bash
python -m pip install requests==2.32.3
python ml/download_mfed.py
```

Or use **Actions → Download FishFresh training dataset → Run workflow**. The workflow checks the dataset's CC BY 4.0 metadata, waits for Mendeley's ZIP archive to be ready, downloads it, verifies SHA-256 when the source supplies a hash, and uploads the archive as a seven-day artifact. The configured download limit is 5 GiB. The expected archive is about 3.46 GiB.

The previous Figshare source is no longer used by the workflow: its API metadata omitted the licence and its archive was about 11.2 GiB, which made the old workflow unsuitable.

## Prepare the images before training

Inspect the downloaded ZIP first. Do not assume that its internal folder names or file naming scheme are stable. Prepare the images into the following folders, using this mapping:

| MFED source class | FishFresh training folder | Meaning |
|---|---|---|
| Highly Fresh | fresh | Highest-freshness stage in MFED |
| Fresh | medium_fresh | Intermediate stage in MFED |
| Not Fresh | spoiled | Lowest-freshness stage in MFED |

Expected training layout:

```text
data/fishfresh/
├── train/{fresh,medium_fresh,spoiled}/
├── val/{fresh,medium_fresh,spoiled}/
└── test/{fresh,medium_fresh,spoiled}/
```

**Critical split rule:** all images from the same physical fish/specimen must stay in exactly one split. MFED contains multiple views and repeated capture conditions, so a random image-level split can leak nearly identical specimen views between train and test and inflate accuracy. Use specimen identifiers from the archive's documentation/filenames to group the split. If specimen identity cannot be recovered, do not claim independent specimen-level validation.

## Train

Use Python 3.11 or 3.12:

```bash
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r ml/requirements.txt
python ml/train.py --data data/fishfresh --output ml/artifacts --epochs 12
```

The first run downloads pretrained MobileNetV3-Small weights. Outputs:
- `ml/artifacts/fishfresh.onnx`
- `ml/artifacts/fishfresh_mobilenet_v3_small.pth`
- `ml/artifacts/metrics.json`

Review per-class precision/recall, confusion matrix, specimen-level split design and failure cases before enabling predictions.

## Enable backend inference

Copy `ml/artifacts/fishfresh.onnx` to `backend/app/models/fishfresh.onnx`, then restart the backend. The backend returns an experimental three-stage visual estimate only when a model file is present.

**Important integration constraint:** this trained model is based on close-up fish-eye images. The current mobile scan flow accepts a generic fish photo and does not yet enforce eye cropping or guide the camera to capture the eye. Do not enable the model for general whole-fish photos until that capture workflow is changed and tested.

## Critical limitation

A visual model cannot test odor, temperature history, microbial load, toxins or handling conditions. It is not a food-safety certificate and must never be the sole basis for consuming or selling fish. Validate with qualified experts and local species/market data before operational use.

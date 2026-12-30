# FishFresh visual model training

This folder contains an optional training pipeline. The repository does **not** include a trained model or claim that image classification proves food safety.

## Dataset source to review

Potential three-class source:
- Fish Freshness Detection Dataset on Figshare: https://doi.org/10.6084/m9.figshare.33087308
- Listed as CC BY 4.0 and described as 6,000+ images with Fresh, Medium Fresh and Spoiled labels.

Another research dataset:
- DaFiF: https://data.mendeley.com/datasets/vx4ptwk3pb/1
- Contains fish images plus sensor and organoleptic examination data for mackerel, tilapia and tuna.

Read the source record, download terms, citation and original annotation documentation before using any dataset. A public licence does not establish that its labels are expert-grade or that a model generalizes to every species, market, camera or storage condition.

## Download the Figshare source files

You can download locally after reviewing the source record:

```bash
python ml/download_figshare.py
```

The script reads public Figshare metadata, checks that the API reports CC BY 4.0, asks before downloading, streams the original files, verifies MD5 checksums and stores metadata. It does not guess the archive's internal structure or automatically relabel/split images.

Alternatively, use the repository's GitHub Actions workflow:
1. Open **Actions → Download FishFresh dataset**.
2. Select **Run workflow** on the default branch.
3. Wait for the workflow to finish.
4. Download the **fishfresh-figshare-dataset** artifact from that run. The artifact expires after seven days.
5. Inspect the archive and its `inventory.json`; then prepare the class folders below.

The workflow downloads public source files only. It does not train a model or claim that the dataset's labels have been independently validated.

## Expected folder layout

Prepare a split at the **fish/specimen level**, not by randomly splitting near-duplicate images of the same fish:

```text
data/fishfresh/
├── train/
│   ├── fresh/
│   ├── medium_fresh/
│   └── spoiled/
├── val/
│   ├── fresh/
│   ├── medium_fresh/
│   └── spoiled/
└── test/
    ├── fresh/
    ├── medium_fresh/
    └── spoiled/
```

All three class folders must exist in every split. Keep images from one physical specimen in only one split. If specimen IDs are unavailable, disclose that limitation in the report and do not describe the test score as independent specimen-level validation.

## Train

Use Python 3.11 or 3.12 and install the training dependencies:

```bash
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r ml/requirements.txt
python ml/train.py --data data/fishfresh --output ml/artifacts --epochs 12
```

The first run downloads pretrained MobileNetV3-Small weights. Training may take a while on CPU. Outputs:
- `ml/artifacts/fishfresh.onnx`
- `ml/artifacts/fishfresh_mobilenet_v3_small.pth`
- `ml/artifacts/metrics.json`

Review the per-class precision/recall, confusion matrix and test-set design before enabling predictions.

## Enable backend inference

Install backend requirements (which include ONNX Runtime), then copy the ONNX file to:

```text
backend/app/models/fishfresh.onnx
```

Set `FISHFRESH_MODEL_PATH` if you store it elsewhere. Restart the backend. The API will report a visual estimate only when a model file is present. If it is absent, the API safely returns `model_status: not_configured`.

## Critical limitation

A model trained on public images estimates visual patterns represented in its training data. It cannot test odor, temperature history, microbial load, toxins or handling conditions and must never be used as a food-safety certificate or sole basis for consuming/selling fish. Obtain expert-labelled local validation data before operational use.

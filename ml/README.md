# FishFresh visual model training

This folder contains an optional MobileNetV3-Small training pipeline. **No trained model is currently included.** The backend reports `model_status: not_configured` until a valid ONNX file is installed.

## Intended fallback dataset: Multistage Fish Eye Dataset (MFED)

- Source: https://data.mendeley.com/datasets/67nmx3mhwh/2
- DOI: 10.17632/67nmx3mhwh.2
- Reported licence: CC BY 4.0
- Dataset description: 4,800 fish-eye images across Highly Fresh, Fresh and Not Fresh stages.
- Scope: **close-up fish-eye assessment only**. This dataset does not establish performance on whole-fish photographs.

### Download status

The automated downloader was attempted in GitHub Actions and failed with HTTP 401 Unauthorized at Mendeley's dataset metadata API. Mendeley's current API documentation describes OAuth/OIDC authentication. The repository's automated download workflow was removed rather than leaving a known-failing workflow in the project.

Use the dataset landing page above and its browser download option if access is available. Keep the original archive unchanged and retain its citation/licence information. Do not upload the multi-gigabyte archive to Git.

## Prepare images before training

Inspect the downloaded archive and dataset documentation before writing an extraction/splitting script. Do not assume folder names or file naming are stable.

Map source classes as follows (this is a project mapping, not a universal food-safety standard):

| MFED source class | FishFresh training folder |
|---|---|
| Highly Fresh | fresh |
| Fresh | medium_fresh |
| Not Fresh | spoiled |

Expected layout:

```text
data/fishfresh/
├── train/{fresh,medium_fresh,spoiled}/
├── val/{fresh,medium_fresh,spoiled}/
└── test/{fresh,medium_fresh,spoiled}/
```

**Critical split rule:** images from the same physical fish/specimen must stay in one split. A random image-level split can leak near-identical specimen views into train and test and inflate metrics. Use specimen identifiers from the archive documentation/filenames. If identity cannot be recovered, explicitly disclose that limitation and do not claim independent specimen-level validation.

## Train

Use Python 3.11 or 3.12 after the dataset has been correctly organized:

```bash
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r ml/requirements.txt
python ml/train.py --data data/fishfresh \
  --verification reports/dataset/verification.json \
  --split-manifest reports/specimen-splits.csv \
  --output ml/artifacts --epochs 12
```

Expected outputs:
- `ml/artifacts/fishfresh.onnx`
- `ml/artifacts/fishfresh_mobilenet_v3_small.pth`
- `ml/artifacts/metrics.json`

Review per-class precision/recall, confusion matrix, split design and failure cases before enabling predictions.

## Enable backend inference

Copy `ml/artifacts/fishfresh.onnx` to `backend/app/models/fishfresh.onnx`, then restart the backend.

**Integration constraint:** this model would be trained on close-up fish-eye images. The current mobile scan flow accepts a generic fish photo and does not enforce eye cropping or guide capture toward the eye. Do not enable it for arbitrary full-fish photos until capture guidance/cropping is implemented and tested.

## Critical limitation

A visual model cannot test odor, temperature history, microbial load, toxins or handling conditions. It is not a food-safety certificate and must never be the sole basis for consuming or selling fish. Validate with qualified experts and local species/market data before operational use.

## Dataset verification (run before any training)

After the three class download/resume jobs have completed, place their images in three source folders:

```text
data/raw/fish/
├── Fresh/
├── Highly Fresh/
└── Not Fresh/
```

The verifier maps **Highly Fresh → fresh**, **Fresh → medium_fresh**, and **Not Fresh → spoiled**. It checks that files can be opened, records dimensions and SHA-256 hashes, flags repeated filenames and exact duplicates, and identifies near-duplicate candidates using a perceptual difference hash.

```bash
pip install Pillow
python ml/verify_dataset.py --data data/raw/fish --output reports/dataset
```

The command writes `manifest.json`, `manifest.csv`, and `verification.json`. Exit code 0 means the automatic checks passed; exit code 2 means a check failed or near-duplicate review is required. Review every near-duplicate candidate before accepting the dataset.

For local-vs-remote identity checking, first export a remote JSON manifest containing image entries with `filename` and `sha256`, then run:

```bash
python ml/verify_dataset.py --data data/raw/fish --compare-manifest reports/remote-release-manifest.json --output reports/dataset
```

The comparison is filename-based and SHA-256 exact. The remote manifest must represent the actual release assets; API asset counts alone are not a dataset manifest. This verifier deliberately does not train a model or create splits.



### Training safety gate

Training now refuses to start unless all of the following are supplied and pass:

- `verification.json` reports `passed: true`.
- The report includes a successful local-vs-remote SHA-256 comparison.
- `specimen-splits.csv` contains `relative_path,specimen_id,split` for every image under the train/val/test folders.
- Every specimen ID belongs to exactly one split; the script also rejects exact image hashes crossing splits.

Example split-manifest rows:

```csv
relative_path,specimen_id,split
train/fresh/image_001.jpg,FISH_001,train
val/medium_fresh/image_042.jpg,FISH_042,val
test/spoiled/image_103.jpg,FISH_103,test
```

Use genuine specimen identifiers from the dataset documentation or reliable source metadata. Do not invent IDs from arbitrary filenames. If specimen identity cannot be established, stop and document that limitation instead of claiming specimen-independent test results.

### Export the authoritative GitHub release manifest

The release API exposes a SHA-256 digest for each uploaded asset. Export the paginated release assets from both v1/v2 releases for all three classes:

```bash
python ml/export_release_manifest.py --output reports/remote-release-manifest.json
python ml/verify_dataset.py --data data/raw/fish \
  --compare-manifest reports/remote-release-manifest.json \
  --output reports/dataset
```

Set `GITHUB_TOKEN` in your shell if you have one to avoid the lower unauthenticated GitHub API rate limit. The exporter combines v1 and v2, rejects same-class/same-filename assets with different digests, and uses class-plus-filename identity because source filenames can repeat between classes. The verifier compares those remote digests with local file SHA-256 hashes.


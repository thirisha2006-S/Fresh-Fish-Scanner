# FishFresh POC – Handover and Test Guide

## 1. Scope
FishFresh is a prototype that combines a 4,800-image fish-eye freshness dataset, a MobileNetV3-Small visual indicator model, a FastAPI backend, and an Expo React Native mobile app with QR batch traceability. This document records the completed POC state, evidence, and client test steps.

This is a **visual indicator prototype only**. It does not detect bacteria, toxins, or prove that fish is safe to eat.

## 2. Repository and Git State
- Local `main` is ahead of `origin/main` (`e0d9e0c`) by the integrated commit `8d41095` plus audit/training commits (`8017e12`).
- Backup branches preserved: `backup-main-before-integration`, `dataset-lfs`, `model-push`, `integrated`.
- The working tree contains uncommitted changes from this session (model training code, evaluation, ONNX export, split artifacts, reports, mobile env). No commit was made without explicit request.

## 3. How to Run
### Backend
- Python: system Python 3.14, dependencies from `backend/requirements.txt`.
- Model file: `backend/models/fish_freshness_mobilenet_v3.pt` (6.2 MB).
- Start: `cd backend && C:\Python314\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8001`
- Health: `GET http://192.168.1.83:8001/health`
- API docs: `http://192.168.1.83:8001/docs`

Note: port 8000 has a stale listener from an earlier backend process; the active POC API is on port 8001.

### Mobile
- `cd mobile && npm install`
- Ensure `mobile/.env` contains `EXPO_PUBLIC_API_URL=http://192.168.1.83:8001` and `FISHFRESH_ALLOW_CLEARTEXT=true`.
- Run: `npx expo start --lan`
- Open in Expo Go on a phone on the same Wi-Fi.

## 4. Dataset Validation
- 4,800 images: 1,600 per class (`Fresh`, `Highly Fresh`, `Not Fresh`).
- 0 corrupt images, 0 exact duplicate SHA-256 groups, class imbalance ratio 1.0.
- 139 near-duplicate pairs at dHash distance <= 6 (see `reports/dataset/verification.json` and `reports/near_duplicate_review.csv`).
- 10 near-duplicate clusters contain more than one class; those 20 images were excluded from train/val/test.
- No true specimen IDs exist in the source data. Near-duplicate groups were used as the specimen proxy for split integrity.
- Threshold sensitivity: at dHash distance 10, verification reports 1,496 near-duplicate pairs and a split with 955 excluded images. The canonical split uses threshold 6 because it preserves 473 test images while grouping all documented near-duplicates.
- Leakage scan: `reports/leakage_scan.py` found 32 test images with a train image at dHash distance 7-8 and 105 at distance <= 10. These are not grouped by the threshold-6 split and are documented as residual risk.

Evidence: `reports/dataset/manifest.json`, `reports/dataset/verification.json`, `reports/dataset/split_manifest.csv`, `reports/dataset/split_summary.json`, `reports/leakage_scan.py`.

## 5. Train/Validation/Test Split
- Train: 3,834 images (1,278 per class)
- Validation: 473 images (158/158/157)
- Test: 473 images (158/158/157)
- Excluded: 20 images (10 mixed-class near-duplicate clusters)
- Grouping: all images in a near-duplicate cluster share one split.
- No specimen appears in more than one split (verified by `ml/train.py`).

## 6. Model
- Architecture: MobileNetV3-Small, ImageNet pretrained, transfer learning.
- Classes: `Fresh`, `Highly Fresh`, `Not Fresh` (mapped to `fresh`, `medium_fresh`, `spoiled`).
- Inference index mapping: index 0 (`Fresh` folder) → `medium_fresh`, index 1 (`Highly Fresh`) → `fresh`, index 2 (`Not Fresh`) → `spoiled`. The API returns canonical labels; `fish_freshness_classes.json` records this mapping.
- Training: 4 epochs, AdamW, learning rate 1e-4, weight decay 1e-4, class-weighted cross entropy, seed 42.
- Best validation accuracy: 0.8626 (validation loss 0.3126).
- Clean test accuracy: 0.8732, mean confidence 0.8781.
- Per-class test results:
  - Fresh: precision 0.82, recall 0.797, F1 0.81, support 158
  - Highly Fresh: precision 0.862, recall 0.867, F1 0.864, support 158
  - Not Fresh: precision 0.932, recall 0.955, F1 0.943, support 157
- Confusion matrix (rows=true, columns=predicted): `[[126, 21, 11], [21, 137, 0], [6, 1, 150]]`
- Checkpoint: `backend/models/fish_freshness_mobilenet_v3.pt` (6.2 MB).
- Class map: `backend/models/fish_freshness_classes.json`.

Evidence: `reports/evaluation/metrics.json`, `reports/evaluation/test_predictions.csv`, `backend/models/metrics.json`.

## 7. ONNX Export
- Exported with opset 17 and dynamic batch dimension.
- PyTorch vs ONNX maximum absolute logit difference: 1.56e-5 (tolerance 1e-4) across 12 class-balanced test images.
- PyTorch and ONNX predicted labels agree on all 12 samples.
- Output: `backend/models/fishfresh.onnx`.
- Evidence: `reports/evaluation/onnx_comparison.json`.

## 8. API
- Endpoints: `/health`, `/`, `/api/scan/image`, `/api/batches`, `/api/batches/{token}`, `/api/batches/{token}/qr`.
- `/api/scan/image` checks image quality (resolution, sharpness, brightness) and returns a freshness estimate when the model is loaded.
- Final smoke test: 11/11 passed on port 8001, using a stratified 12-image sample per class.
  - Each class has correct predictions in the stratified sample (`fresh` 9/12, `medium_fresh` 9/12, `spoiled` 11/12).
  - Blurry image returns `retake_recommended` with a sharpness issue.
  - Invalid content type returns 415; empty file returns 400.
  - Batch creation, lookup, and QR generation/decode succeed; QR decodes to the batch token.
  - Unknown token returns 404.
- Full test-set API evaluation: 430/473 images usable (90.9%), 376 correct, 87.44% accuracy on usable images, matching the offline 87.32% test accuracy. The 43 rejected images are extremely low-sharpness (Laplacian variance < 10) and correctly return `retake_recommended` instead of a prediction.
- Sharpness threshold defaults to 10 (configurable with `FISHFRESH_MIN_SHARPNESS`), down from 35, because the dataset contains valid low-sharpness images that the model classifies accurately.
- Evidence: `reports/poc/api_smoke_test.json`, `reports/poc/api_test_set_eval.json`, `reports/api_smoke_test.py`, `reports/api_test_set_eval.py`.

## 9. Mobile and QR
- Expo SDK 58 app in `mobile/`.
- `mobile/.env` points to `http://192.168.1.83:8001`.
- App scans or picks an image, calls `/api/scan/image`, and displays quality and freshness results.
- Batch tab registers a batch and displays the generated QR code.
- The API smoke test verified that the QR code decodes to the batch token.

### APK Build Status: Blocked
- Android Studio is not installed and `adb` is not available.
- `npx expo run:android` cannot run without the Android SDK.
- EAS device login was not approved, so a cloud build was not completed.
- To complete the APK: install Android Studio/SDK or approve EAS device login, then run `npx expo run:android` or `eas build --platform android`.

## 10. Limitations
- Visual indicator only; not a food-safety test.
- No true specimen IDs; near-duplicate grouping is an exploratory proxy.
- Residual near-duplicate leakage risk for images with dHash distance 7-10 across splits (see section 4).
- 4 training epochs only; accuracy may improve with more epochs.
- The model is not calibrated and is specific to this dataset.
- The API rejects images with Laplacian sharpness below 10 as `retake_recommended`; 43/473 clean test images fall in that range.
- Domain shift (lighting, camera, fish species) is not validated.
- The backend port is 8001 because port 8000 has a stale listener.

## 11. Client Test Guide
1. Start the backend on port 8001 (see section 3).
2. Open the Expo app on a phone on the same Wi-Fi.
3. Scan or upload a fish-eye image; confirm quality and freshness results appear.
4. Register a batch with species and supplier; confirm a QR code is generated.
5. Scan the QR code with the camera tab; confirm the batch record loads.
6. Provide feedback on accuracy, lighting sensitivity, and usability.

## 12. Evidence Files
- `reports/dataset/verification.json`
- `reports/dataset/split_manifest.csv`
- `reports/dataset/split_summary.json`
- `reports/evaluation/metrics.json`
- `reports/evaluation/test_predictions.csv`
- `reports/evaluation/onnx_comparison.json`
- `reports/poc/api_smoke_test.json`
- `reports/near_duplicate_review.csv`
- `reports/leakage_scan.py`
- `reports/training_local.log`
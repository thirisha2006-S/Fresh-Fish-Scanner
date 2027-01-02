# FishFresh POC - Handover and Test Guide

## 1. Scope
FishFresh is a prototype that combines a 4,800-image fish-eye freshness dataset, a MobileNetV3-Small visual indicator model, a FastAPI backend, and an Expo React Native mobile app with QR batch traceability. This document records the completed POC state, evidence, and client test steps.

This is a **visual indicator prototype only**. It does not detect bacteria, toxins, or prove that fish is safe to eat.

## 2. Repository and Git State
- Validated baseline: `82bf5b4` ("Fix canonical class mapping and API sharpness threshold; add full test-set API evaluation"), pushed to `origin/main`; backend tests success #53263548748.
- Refresh commit: `048d423` (handover + near-duplicate review); backend tests success #53265790037. Mobile checks not triggered (path-filtered).
- Backend tests workflow: success on `82bf5b4` (run #53263548748); 14 tests pass locally.
- Mobile frontend checks: success on the last mobile-touching commit `a02e115` (run #53258897220). That workflow is path-filtered to `mobile/**`, so it does not run on backend-only commits. The current GitHub token cannot modify workflow files, so on-demand dispatch was not added; mobile checks can be re-run by pushing a `mobile/**` change or by an admin with workflow scope.
- Backup branches preserved: `backup-main-before-integration`, `dataset-lfs`, `model-push`, `integrated`.
- This document is refreshed with the near-duplicate review, residual leakage analysis, and current CI status. The model is an experimental visual estimate, not a food-safety test.

## 3. How to Run
### Backend
- Python: system Python 3.14, dependencies from `backend/requirements.txt`.
- Model file: `backend/models/fish_freshness_mobilenet_v3.pt` (6.2 MB).
- Start: `cd backend && C:\Python314\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8001`
- Health: `GET http://192.168.1.83:8001/health`
- API docs: `http://192.168.1.83:8001/docs`

The validated POC API runs on port 8001. Port 8000 is not used.

### Mobile
- `cd mobile && npm install`
- Ensure `mobile/.env` contains `EXPO_PUBLIC_API_URL=http://192.168.1.83:8001` and `FISHFRESH_ALLOW_CLEARTEXT=true`.
- Run: `npx expo start --lan`
- Open in Expo Go on a phone on the same Wi-Fi.

## 4. Dataset Validation and Near-Duplicate Review
- 4,800 images: 1,600 per class (`Fresh`, `Highly Fresh`, `Not Fresh`).
- 0 corrupt images, 0 exact duplicate SHA-256 groups, class imbalance ratio 1.0.
- 139 near-duplicate pairs at dHash distance <= 6. All 139 are within the same train/val/test split; 10 are cross-class and involve the 20 excluded mixed-class images (10 pairs x 2). The other 129 are same-class, same-split pairs that need human review to confirm distinct images/specimens.
- 10 mixed-class near-duplicate clusters contained more than one class; those 20 images were excluded from train/val/test.
- No true specimen IDs exist. Near-duplicate groups were used as the specimen proxy for split integrity.
- Residual leakage risk: 361 cross-split pairs at dHash distance 7-10 (77 at 7-8, 284 at 9-10), including 109 cross-class pairs. The canonical split uses threshold 6 grouping, so these 7-10 pairs are not grouped. A threshold-10 split was rejected earlier because it would exclude 955 images. The 87.32% offline test accuracy may therefore be slightly optimistic for unseen specimens.
- `reports/dataset/near_duplicate_review.json` contains the full 139-pair review list and the 361-pair cross-split 7-10 list. `ml/analyze_leakage.py` regenerates it.
- Remote manifest comparison: null. `ml/export_release_manifest.py` requires upstream SHA-256 digests, which the GitHub release assets do not provide; it refuses to emit an incomplete manifest. The local 3.7 GB dataset was not re-downloaded solely to hash it. Remote identity confirmation remains open.
- Dataset sign-off is NOT complete: the automated verifier keeps `passed: false` because the 139 pairs require human review. The split itself has zero cross-split pairs at <= 6; the open items are human review of the 139 pairs and remote identity confirmation.

Evidence: `reports/dataset/manifest.json`, `reports/dataset/verification.json`, `reports/dataset/near_duplicate_review.json`, `reports/dataset/split_manifest.csv`, `reports/dataset/split_summary.json`, `ml/analyze_leakage.py`, `reports/leakage_scan.py`.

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
- Clean test accuracy: 0.8732 over all 473 test images, mean confidence 0.8781. The API's 87.44% figure is only on the 430 images it accepts; across all 473 the API correct-prediction rate is 79.49%.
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
- Full test-set API evaluation: 430/473 images usable (90.9%), 376 correct, 87.44% accuracy on usable images. Across all 473 test images the API correct-prediction rate is 79.49% because the 43 rejected images have no prediction. The 43 are rejected by the API's sharpness rule, not confirmed unusable by a human; offline accuracy over all 473 is 87.32%.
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
- Dataset sign-off is open: 139 near-duplicate pairs await human review and the remote SHA-256 manifest comparison is blocked by missing upstream digests.
- The validated API runs on port 8001; port 8000 is not used.

## 11. Validation Status (read before sharing)
- Backend tests: green on `82bf5b4` (#53263548748), `048d423` (#53265790037), `abd684b` (#53274752934), and `aab90c3` (#53274767489); 16 tests pass locally (12 backend + 4 ml), covering model-configured/no-model paths, canonical mapping, and the confidence threshold.
- Mobile frontend checks: green on `a02e115` (#53258897220); path-filtered to `mobile/**`, so it did not run on `82bf5b4`, the handover-only refresh commits, or the threshold/review-queue commits. On-demand dispatch was not added (the token lacks workflow scope), so no mobile run exists for the latest commit.
- Threshold: `FISHFRESH_CONFIDENCE_THRESHOLD` (default `0.60`) now applies to both the torch and ONNX paths. Below the threshold the label is `uncertain` while `top_class` retains the highest-scoring class; the backend README is updated. The torch path previously returned argmax unconditionally.
- Client demo: 8/8 checks against the updated API on port 8002; `fresh` 1.0000, `medium_fresh` 0.9975, `spoiled` 0.9999, the blurry sample returns `retake_recommended`, and batch create/lookup/QR decode succeeds. Pack: `reports/client_api_demo.py`, `reports/client_demo/` (README, feedback sheet, samples, results).
- Dataset: verification remains `passed: false` (human-review gate). 0 cross-split pairs at <= 6; 139 same-split review pairs (10 cross-class, all excluded images); 361 residual cross-split pairs at 7-10; 119 cross-class pairs total. `reports/dataset/near_duplicate_review_queue.csv` contains 139 pending review rows and 361 documented residual rows. Remote SHA-256 manifest comparison is blocked: release assets lack upstream digests and the export script refuses an incomplete manifest; no remote manifest exists.
- API: 11/11 smoke checks; full test-set 430 usable, 376 correct, 87.44% on usable images, 79.49% across all 473. Client demo 8/8 against the updated API.
- ONNX: 12/12 label agreements, max logit diff 1.56e-5, class-balanced 4 per class with canonical labels.
- No production-readiness claim. This is an experimental visual estimate, not a food-safety test. The client demo pack is evidence for review, not a production launch.

## 12. Client Test Guide
1. Start the backend on port 8001 (see section 3).
2. Open the Expo app on a phone on the same Wi-Fi.
3. Scan or upload a fish-eye image; confirm quality and freshness results appear.
4. Register a batch with species and supplier; confirm a QR code is generated.
5. Scan the QR code with the camera tab; confirm the batch record loads.
6. Provide feedback on accuracy, lighting sensitivity, and usability.

## 13. Evidence Files
- `reports/dataset/verification.json`
- `reports/dataset/near_duplicate_review.json`
- `reports/dataset/near_duplicate_review_queue.csv`
- `ml/build_review_queue.py`
- `reports/dataset/split_manifest.csv`
- `reports/dataset/split_summary.json`
- `reports/evaluation/metrics.json`
- `reports/evaluation/test_predictions.csv`
- `reports/evaluation/onnx_comparison.json`
- `reports/poc/api_smoke_test.json`
- `reports/poc/api_test_set_eval.json`
- `reports/client_api_demo.py`
- `reports/client_demo/README.md`
- `reports/client_demo/api_demo_results.json`
- `reports/client_demo/feedback_sheet.md`
- `reports/client_demo/feedback_sheet.csv`
- `reports/client_demo/samples/`
- `ml/analyze_leakage.py`
- `reports/leakage_scan.py`
# Client API Demo Pack — FishFresh visual-estimate demonstration

Status: demonstration evidence for review; not a production launch or food-safety certification.

This pack demonstrates the FishFresh API with three canonical classes, a blurry rejection case, and a batch/QR lifecycle. All outputs are experimental visual estimates, not food-safety tests.

## Files

- `samples/fresh.png`, `samples/medium_fresh.png`, `samples/spoiled.png` — clean test-set images with known labels and high confidence.
- `samples/blurry.png` — retake case; the API returns `retake_recommended` and no prediction.
- `client_api_demo.py` — end-to-end check script (health, three samples, blurry rejection, batch create/lookup/QR decode).
- `api_demo_results.json` — generated evidence from the last run (8/8 checks passed).
- `feedback_sheet.md` / `feedback_sheet.csv` — capture sheet for hands-on tests.

## Run

1. Start the API: `uvicorn backend.app.main:app --port 8001` (or use the running instance).
2. Run: `python reports/client_api_demo.py`
3. Optional: set `API_BASE` (default `http://127.0.0.1:8001`) to point at another instance.
4. Results are written to `reports/client_demo/api_demo_results.json`; exit code 0 only if all checks pass.

## Expected result

- 8/8 checks: health; `fresh`, `medium_fresh`, and `spoiled` samples classified correctly with canonical probabilities; blurry sample returns `retake_recommended` with no prediction; batch create (201), lookup (200), and QR PNG decode containing the batch token.
- Last-run sample results: `fresh` 1.0000, `medium_fresh` 0.9975, `spoiled` 0.9999. These are high-confidence clean examples, not a general accuracy claim.
- The API applies `FISHFRESH_CONFIDENCE_THRESHOLD` (default `0.60`) to both torch and ONNX paths; below it the label is `uncertain` while `top_class` keeps the highest-scoring class. The demo samples are high-confidence, so the uncertain path is covered by backend tests rather than a demo image.

## Accuracy and dataset context

- 4,800 images, 1,600/class; threshold-6 grouped split: 3,834 train / 473 val / 473 test (20 mixed-class excluded).
- Final 4-epoch run: val accuracy 86.26%, test accuracy 87.32%, mean confidence 87.81%.
- API eval: 430 usable / 376 correct = 87.44% on usable; across all 473, 79.49% correct; 43 rejected `retake_recommended` (not proof humans found them unclear).
- Dataset sign-off is open: verification passed 4,800/4,800 usable, 0 corrupt, no exact duplicate groups, but 139/139 near-duplicate pairs at dHash `<=6` await human review (0 completed); 361 residual cross-split pairs at 7-10 remain. `reports/dataset/manifest.json` has local SHA-256/dHash values for 4,800 images; remote SHA-256 identity is NOT VERIFIED because release assets lack digests and no remote manifest exists.
- The model is not calibrated and is specific to this dataset. The sharpness rule rejects 43/473 clean test images; these are API rejections, not proof that humans found those images unclear.

## Limitations

- Experimental visual estimate only; not a food-safety test.
- No true specimen IDs; near-duplicate grouping is an exploratory proxy.
- No retraining, no new mobile features, no production-readiness claim.
- Android APK delivery blocked (SDK/Studio and `adb` unavailable; EAS device login not approved).
- Mobile checks pass locally on `HEAD` and the mobile tree is unchanged since the green `a02e115` run (`reports/mobile_ci_local.md`); full cross-project CI is still not a single run on `HEAD` because the mobile workflow is path-filtered and dispatch scope is unavailable.

## Feedback

Use `feedback_sheet.md` / `feedback_sheet.csv` for hands-on tests: device/camera, lighting, expected condition, prediction/confidence, correct?, quality/retake, batch/QR, comments, would-use. The demo was run 8/8 on 2027-01-02 against port 8001 (see `api_demo_results.json`); no tester feedback has been received yet. Review pairs and residual leakage before any client-facing launch.

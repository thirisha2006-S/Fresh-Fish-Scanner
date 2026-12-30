# FishFresh submission guide

## What is implemented

- React Native + Expo mobile frontend: Scan, Trace and About screens; camera/gallery image selection; API upload; batch registration; QR display/scanning and record lookup.
- FastAPI prototype: image file validation and quality checks; batch creation; SQLite record lookup; QR image generation; optional ONNX inference integration.
- Streamlit operator console for API health, image checks, batch registration, QR download and lookup.
- Automated backend and mobile checks have passed in GitHub Actions (see the repository Actions history).

## Run a reliable local demo

### 1. Backend

Use Python 3.12:

```bash
cd backend
python -m venv .venv
# Windows PowerShell
.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open http://127.0.0.1:8000/docs and test:
- GET /health
- POST /api/batches
- GET /api/batches/{token}
- GET /api/batches/{token}/qr
- POST /api/scan/image with a clear JPEG/PNG/WebP image

### 2. Mobile app

In another terminal:

```bash
cd mobile
npm install
```

Create `.env` from `.env.example`. Set `EXPO_PUBLIC_API_URL` to the backend LAN IP, for example `http://192.168.x.x:8000` (replace with the computer's actual LAN IP). The phone and computer must be on the same Wi-Fi.

```bash
npx expo install --check
npx tsc --noEmit
npx expo start --clear
```

### 3. Operator console

```bash
cd streamlit
pip install -r requirements.txt
streamlit run app.py
```

## Be accurate in the presentation

**Current AI status: NOT TRAINED / NOT ENABLED.** The backend can perform image-quality checks. Its ONNX integration is optional, but no trained ONNX model is currently included. Do not describe the image-quality checks as AI freshness classification.

The attempted automated MFED download failed because Mendeley's dataset API returned HTTP 401 Unauthorized. Mendeley's current API documentation describes OAuth/OIDC authentication. The old automated download workflow has therefore been removed rather than left as a known-failing action. Dataset source page: https://data.mendeley.com/datasets/67nmx3mhwh/2 (DOI: 10.17632/67nmx3mhwh.2). A manual browser download, archive inspection, specimen-level split, model training and evaluation are still pending.

MFED contains close-up fish-eye imagery, not arbitrary whole-fish photos. A model trained on it would need an eye-focused capture workflow. Do not claim it proves fish is safe to eat: visual images cannot detect pathogens, toxins, odor or cold-chain history.

## Known limitations to disclose

- Prototype SQLite database is local/ephemeral; hosted Render configuration uses ephemeral storage unless persistent storage/database is added.
- No authentication, roles, rate limits, audit trail or supplier verification.
- QR retrieves the registered record but does not prove the physical fish matches it.
- APK has not yet been built; EAS build requires Expo login and a configured reachable API URL.
- Backend deployment and full physical-device end-to-end testing remain pending.

## Suggested 90-second demo sequence

1. Show the mobile Scan screen and choose/capture a clear image.
2. Explain that the backend checks upload validity and image quality; do not call this a trained freshness model.
3. Register a sample batch with species, source and date fields.
4. Display the generated QR and scan it from Trace.
5. Show the retrieved batch record.
6. Open the Streamlit console and repeat one API-backed operation.
7. Close by stating the next research milestone: obtain and inspect the licensed fish-eye dataset, perform specimen-separated training/evaluation, and only then integrate a validated ONNX model.

## Submission checklist

- [ ] Start backend and verify /health.
- [ ] Test batch registration, QR generation and QR lookup.
- [ ] Run mobile checks and verify API URL is reachable from the phone.
- [ ] Test camera/gallery upload on a physical device.
- [ ] Run Streamlit console.
- [ ] Capture screenshots/video of the working flows.
- [ ] Include this guide and disclose the AI/model limitation.
- [ ] Do not submit a fabricated accuracy score or claim a completed APK/model.

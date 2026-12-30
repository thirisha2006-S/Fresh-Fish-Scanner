# FishFresh — Fish Image Checks & QR Traceability

FishFresh is a mobile-first prototype with three connected parts:

1. **Mobile app:** React Native + Expo interface for camera/gallery image capture, QR scanning, batch registration and record lookup.
2. **Backend API:** FastAPI service for image-quality checks, optional ONNX visual estimates, batch records and QR generation.
3. **Web operator console:** Streamlit interface for testing images, registering batches, downloading QR codes and retrieving records.

## Repository structure

```text
Fresh-Fish-Scanner/
├── backend/       FastAPI API, SQLite prototype DB, tests and optional ONNX inference
├── mobile/        React Native + Expo Android/iOS frontend
├── ml/            MobileNetV3 training pipeline and dataset notes
├── streamlit/     Web operator / developer console
├── .github/       Backend and mobile CI workflows
├── SUBMISSION_GUIDE.md
└── render.yaml    Render API prototype blueprint
```

## Quick start

### Backend (Python 3.12)

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API docs: http://127.0.0.1:8000/docs

### Mobile app

```bash
cd mobile
npm install
```

Copy `.env.example` to `.env` and set `EXPO_PUBLIC_API_URL` to a backend URL reachable from the phone. A physical phone cannot use the computer's `localhost`; use the computer's LAN IP on the same Wi-Fi or a deployed HTTPS URL.

```bash
npx expo install --check
npx tsc --noEmit
npx expo start --clear
```

The app includes Scan, Trace and About tabs, camera capture, gallery selection, image upload, batch registration, QR display/scanning and manual lookup.

### Streamlit operator console

Start the backend, then:

```bash
cd streamlit
pip install -r requirements.txt
streamlit run app.py
```

## AI model status — important

**No trained ONNX model is currently included or enabled.** The backend currently performs image upload validation and image-quality checks. Do not describe those checks as AI freshness classification or report fabricated accuracy.

The intended fallback dataset is [Multistage Fish Eye Dataset (MFED)](https://data.mendeley.com/datasets/67nmx3mhwh/2), DOI `10.17632/67nmx3mhwh.2`, described as CC BY 4.0. The automated downloader was tested and failed with HTTP 401 from Mendeley's API. Mendeley's current API documentation specifies OAuth/OIDC authentication. The failing automated workflow has been removed; manual dataset acquisition, archive inspection, specimen-level splitting, training and evaluation remain pending. See [ml/README.md](ml/README.md).

MFED is close-up fish-eye imagery, not whole-fish photos. Any model trained on it requires an eye-focused capture workflow and must not be applied to arbitrary full-fish images. Visual classification cannot detect pathogens, toxins, odor or cold-chain failures and is not a food-safety certificate.

## Deployment and production limitations

The current Render Blueprint is a free prototype configuration using SQLite under `/tmp`. That storage is ephemeral and records may be lost after restart/redeploy. Production requires persistent storage or managed database, backups, authentication, roles, rate limits, audit logs and supplier verification.

QR lookup retrieves a stored record; it does not independently authenticate the physical fish or supplier. Do not use this prototype as a production food-safety or regulatory traceability authority.

## Submission

See **[SUBMISSION_GUIDE.md](SUBMISSION_GUIDE.md)** for setup, demo sequence, validation checklist and accurate limitations to disclose.

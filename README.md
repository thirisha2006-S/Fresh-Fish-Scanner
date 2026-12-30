# FishFresh — Fish Image Assessment & QR Traceability

FishFresh is a focused prototype with two connected workflows:

1. **Fish image workflow:** select a fish photo and run basic image-quality checks (resolution, blur and brightness). A trained freshness model is not configured.
2. **Batch traceability workflow:** register a fish batch, generate its QR code, scan or enter the token, and retrieve the stored record.

## Repository structure

```text
Fresh-Fish-Scanner/
├── backend/
│   ├── app/main.py
│   ├── tests/test_api.py
│   ├── requirements.txt
│   └── Dockerfile
├── mobile/
│   ├── App.tsx
│   ├── app.json
│   ├── eas.json
│   └── package.json
├── streamlit/
│   ├── app.py
│   └── requirements.txt
├── .github/workflows/backend-tests.yml
└── render.yaml
```

## Run the backend

Use Python 3.12:

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API docs: http://127.0.0.1:8000/docs

## Run the developer console

In a second terminal:

```bash
cd streamlit
pip install -r requirements.txt
streamlit run app.py
```

## Run the mobile app

Follow [mobile/README.md](mobile/README.md). The Android standalone APK is built with EAS:

```bash
cd mobile
npm install
npm run build:apk
```

## Test the backend

```bash
cd backend
pip install -r requirements.txt
pytest -q
```

GitHub Actions runs the backend test suite on pushes and pull requests.

## Deploy the API

A Render Blueprint is included in `render.yaml`. It is configured as a free prototype service using a temporary SQLite path. **Data may be lost when the free service restarts or redeploys.** For reliable storage, use a persistent disk or managed database; those may incur charges. Review the plan and storage cost in Render before deploying.

After deployment, set `EXPO_PUBLIC_API_URL` in `mobile/.env` to the backend's HTTPS URL, then rebuild the APK.

## Scope and safety limitations

This project does not currently predict fish freshness or food safety. It checks image usability only; it cannot detect bacteria, toxins or hidden spoilage. A meaningful visual-assessment model requires a representative, species-aware dataset labelled by qualified seafood experts and validated against appropriate reference measurements.

A QR code retrieves a saved record; it does not independently prove that the fish physically matches the record. The prototype also lacks authentication, supplier verification, role-based access and audit logging. Do not treat it as a production food-safety certification system.

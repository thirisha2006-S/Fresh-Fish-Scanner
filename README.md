# FishFresh — Fish Image Checks & QR Traceability

FishFresh is a focused mobile-first prototype with two workflows:

1. **Fish photo checks:** capture or select a fish image and check technical image quality (resolution, blur and brightness). A trained freshness model is not configured.
2. **Batch traceability:** register a batch, generate a QR code, scan it with the phone camera or enter its token, and retrieve the stored batch record.

## Project structure

```text
Fresh-Fish-Scanner/
├── backend/       FastAPI service, SQLite prototype database and API tests
├── mobile/        React Native + Expo Android/iOS frontend
├── streamlit/     Optional developer test console
├── .github/       GitHub Actions backend test workflow
└── render.yaml    Render API service blueprint
```

## 1. Run the backend

Use Python 3.12.

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\\Scripts\\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API documentation: http://127.0.0.1:8000/docs

## 2. Run the mobile frontend

```bash
cd mobile
npm install
```

Copy `.env.example` to `.env` and set `EXPO_PUBLIC_API_URL` to the backend address reachable from the phone. For a physical phone on the same Wi-Fi, use your computer's LAN IP (not `localhost`). Then run:

```bash
npx expo-doctor
npx expo install --check
npx tsc --noEmit
npx expo start --clear
```

The app includes Scan, Trace and About tabs, camera capture, gallery selection, image upload, batch registration, QR display, QR camera scanning and manual lookup.

## 3. Build a standalone Android APK

Expo Go is not required for an installed APK.

```bash
cd mobile
npm install --global eas-cli
eas login
npm run build:apk
```

The EAS preview profile is configured to produce an APK. This step requires your Expo account and a successful EAS cloud build. The APK has not been generated just by pushing source code.

For use outside your local Wi-Fi, deploy the backend first, set `EXPO_PUBLIC_API_URL` to its public HTTPS URL, and rebuild the APK.

## 4. Run the optional developer console

```bash
cd streamlit
pip install -r requirements.txt
streamlit run app.py
```

## 5. Test the backend

```bash
cd backend
pip install -r requirements.txt
pytest -q
```

GitHub Actions runs the backend test suite on relevant backend changes.

## Deployment and data persistence

The current Render Blueprint uses a temporary SQLite path for a free prototype service. Data can be lost after a restart or redeploy. For real use, configure persistent storage or a managed database, then review the associated plan and cost.

## Safety, privacy and production limitations

- No trained fish-freshness model is included. The image endpoint checks photo quality only; it cannot prove freshness or food safety or detect bacteria and toxins.
- A QR lookup retrieves a stored record; it does not prove the physical fish matches that record.
- The prototype does not yet include user authentication, supplier verification, role-based access, rate limiting or audit logging.
- Do not use this prototype as a food-safety certification or production traceability authority until those controls and domain validation are implemented.

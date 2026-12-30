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
├── ml/            MobileNetV3 training pipeline and dataset guide
├── streamlit/     Web operator / developer console
├── .github/       Backend and mobile CI workflows
└── render.yaml    Render API prototype blueprint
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

API docs: http://127.0.0.1:8000/docs

## 2. Run the mobile frontend

```bash
cd mobile
npm install
```

Copy `.env.example` to `.env` and set `EXPO_PUBLIC_API_URL` to the backend URL reachable from the phone. A physical phone cannot use the computer's `localhost`; use its LAN IP on the same Wi-Fi, or a deployed HTTPS URL.

```bash
npx expo-doctor
npx expo install --check
npx tsc --noEmit
npx expo start --clear
```

The mobile app includes Scan, Trace and About tabs, camera capture, gallery selection, image upload, batch registration, QR display, QR camera scanning and manual lookup.

## 3. Build a standalone Android APK

Expo Go is not required for an installed APK.

```bash
cd mobile
npm install --global eas-cli
eas login
npm run build:apk
```

The EAS preview profile is configured to create an APK. This requires your Expo account and a successful EAS cloud build. Source code being pushed does not itself create an APK.

For an APK used outside your local Wi-Fi, deploy the API first, set `EXPO_PUBLIC_API_URL` to its public HTTPS URL, and rebuild.

## 4. Run the web operator console

Start the backend first, then:

```bash
cd streamlit
pip install -r requirements.txt
streamlit run app.py
```

The console checks API health, runs image-quality checks, registers batches, displays and downloads QR codes, and looks up records. Set `FISHFRESH_API_URL` to change the default URL.

## 5. Optional fish visual-model training

The selected fallback is the [Multistage Fish Eye Dataset (MFED)](https://data.mendeley.com/datasets/67nmx3mhwh/2), DOI `10.17632/67nmx3mhwh.2`, licensed CC BY 4.0. It contains 4,800 close-up fish-eye images across Highly Fresh, Fresh and Not Fresh stages. It is **not** a whole-fish image dataset.

Download it with:

```bash
python -m pip install requests==2.32.3
python ml/download_mfed.py
```

Or use **Actions → Download FishFresh training dataset**. The downloader checks the licence from Mendeley's public metadata and verifies the archive SHA-256 when supplied. See [ml/README.md](ml/README.md) for class mapping, specimen-level splitting and training instructions.

```bash
pip install -r ml/requirements.txt
python ml/train.py --data data/fishfresh --output ml/artifacts --epochs 12
```

The script exports an ONNX model and test metrics. Copy `ml/artifacts/fishfresh.onnx` to `backend/app/models/fishfresh.onnx`, then restart the backend. Until that file is installed, the API reports `model_status: not_configured`.

**Do not enable the eye-trained model on arbitrary full-fish photos.** The mobile camera flow still needs a fish-eye capture guide/crop step and real-device testing before that model is used. Image classification cannot detect bacteria, toxins, odor or cold-chain failures and is not a food-safety certificate.

## Deployment and data persistence

The current Render Blueprint is a free prototype configuration using SQLite under `/tmp`. That storage is ephemeral and records can be lost after a restart or redeploy. Production use needs persistent storage or a managed database, reviewed backup/restore procedures, authentication and supplier verification. Managed resources may have costs.

## Production readiness limitations

- No trained ONNX model is committed. The dataset download workflow is prepared, but images still need to be inspected, grouped by specimen, split, trained and evaluated.
- The selected fallback dataset is fish-eye close-ups; whole-fish scan support is not established by this dataset.
- Image classification is not a food-safety test or certification.
- QR lookup retrieves a stored record; it does not independently authenticate the physical fish or supplier.
- Authentication, role-based access, rate limiting, audit logs and supplier verification are not implemented yet.
- Do not use this prototype as a production food-safety or regulatory traceability authority until these controls and domain validation are completed.

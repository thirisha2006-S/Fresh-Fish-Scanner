# FishFresh — Fish Image Assessment & QR Traceability

A learning/prototype project with two focused workflows:

1. **Fish image workflow:** select a fish photo and run basic image-quality checks (resolution, blur and brightness). The AI freshness model is **not configured** yet.
2. **QR traceability workflow:** register a fish batch, generate a secure random lookup token, scan or enter that token, and retrieve the stored batch record.

## Repository structure

- `backend/` — Python FastAPI service, OpenCV image checks and SQLite batch records.
- `mobile/` — React Native app using Expo for photo selection and QR scanning.
- `streamlit/` — developer test console for the backend.

## Quick start

Start the API:

```bash
cd backend
python -m venv .venv
.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open API docs at http://127.0.0.1:8000/docs.

Run the test console in a second terminal:

```bash
cd streamlit
pip install -r requirements.txt
streamlit run app.py
```

For mobile setup, follow [mobile/README.md](mobile/README.md).

## Important limitations

This version does **not** determine whether fish is fresh or safe to eat. It only checks whether an uploaded image is technically usable and provides a traceability record lookup. It does not detect bacteria, toxins or hidden spoilage. A meaningful visual-assessment model requires a representative, species-aware dataset labelled by qualified seafood experts and evaluated against appropriate reference measurements. QR lookup retrieves the saved record; it does not independently verify that the physical fish matches that record.

This is a prototype, not a food-safety certification system.

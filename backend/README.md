# FishFresh API

## Run locally (Python 3.10+)

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

API docs: http://127.0.0.1:8000/docs

## Current endpoints

- `GET /health` — health check.
- `POST /api/scan/image` — validates image format, resolution, blur and brightness.
- `POST /api/batches` — registers a traceability record and creates a random token.
- `GET /api/batches/{token}` — retrieves a registered batch.

The image endpoint intentionally does not predict fish freshness. A validated model and expert-labelled dataset have not been added yet. Do not use this prototype to decide whether fish is safe to eat.

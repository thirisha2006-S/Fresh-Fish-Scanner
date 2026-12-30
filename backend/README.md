# FishFresh API

FastAPI backend for image-quality checks and QR-based fish-batch traceability.

## Run locally

Python 3.12 is recommended.

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open the interactive API documentation at http://127.0.0.1:8000/docs.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | API information |
| GET | `/health` | API and database health |
| POST | `/api/scan/image` | Check image resolution, blur and brightness |
| POST | `/api/batches` | Register a fish batch |
| GET | `/api/batches/{token}` | Retrieve a batch record |
| GET | `/api/batches/{token}/qr` | Generate a QR PNG for a batch |

### Register a batch

Send JSON to `POST /api/batches`:

```json
{
  "species": "Indian mackerel",
  "supplier": "Harbour Supplier",
  "landing_date": "2026-12-30",
  "source_location": "Chennai",
  "notes": "Morning landing"
}
```

The response includes a random lookup token, lookup path and QR path. Keep the QR with the matching physical batch.

## Run automated tests

```bash
pytest -q
```

Tests cover health, registration, lookup, QR generation, unsupported uploads and the no-freshness-prediction contract.

## Configuration

- `FISHFRESH_DB_PATH`: SQLite database file path. Defaults to `backend/app/fishfresh.db`.
- `FISHFRESH_MAX_IMAGE_BYTES`: upload limit; defaults to 10 MiB.
- `FISHFRESH_CORS_ORIGINS`: comma-separated allowed origins; defaults to `*` for local prototype use.

## Important limitations

The image endpoint checks whether an image is technically usable. It does not classify freshness, detect bacteria or toxins, or certify food safety. No trained model is configured. A real visual-assessment model requires a representative, species-aware dataset with expert labels and validation against appropriate reference measurements.

This prototype has no user authentication, supplier identity verification, role-based permissions or audit trail. Do not use it for sensitive commercial records or production food-safety decisions until those controls are implemented. SQLite on an ephemeral host can lose data after restart/redeploy; configure persistent storage or a managed database before production.

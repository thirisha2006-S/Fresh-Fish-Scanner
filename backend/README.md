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
| POST | `/api/scan/image` | Check image resolution, blur and brightness; optionally return an ONNX visual estimate |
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

Tests cover health, registration, lookup, QR generation, invalid batch dates, unsupported uploads and safe behavior when no model is configured.

## Configuration

- `FISHFRESH_DB_PATH`: SQLite database file path. Defaults to `backend/app/fishfresh.db`.
- `FISHFRESH_MAX_IMAGE_BYTES`: upload limit; defaults to 10 MiB.
- `FISHFRESH_CORS_ORIGINS`: comma-separated allowed origins; defaults to `*` for local prototype use.\n- `FISHFRESH_MODEL_PATH`: optional ONNX model path; defaults to `backend/app/models/fishfresh.onnx`.\n- `FISHFRESH_CONFIDENCE_THRESHOLD`: optional threshold for returning a class label; defaults to `0.60`. Below the threshold the label is `uncertain` while `top_class` keeps the highest-scoring class.

## Important limitations

The image endpoint always checks whether an image is technically usable. If a trained ONNX model is installed at the configured path, it may also return an experimental visual estimate (`fresh`, `medium_fresh`, `spoiled`, or `uncertain`). The repository includes a training pipeline in `ml/`, but does not include a trained model artifact. Model scores are not calibrated food-safety probabilities. Image-only estimates cannot detect bacteria, toxins, odor, cold-chain failures or handling history and must never certify food safety. Validate with representative local species, expert labels and independent specimen-level test splits before operational use.

This prototype has no user authentication, supplier identity verification, role-based permissions or audit trail. Do not use it for sensitive commercial records or production food-safety decisions until those controls are implemented. SQLite on an ephemeral host can lose data after restart/redeploy; configure persistent storage or a managed database before production.

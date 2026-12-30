from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import requests

# Public MFED source; version 2 is CC BY 4.0 according to Mendeley metadata.\nDATASET_ID = "67nmx3mhwh"
DATASET_VERSION = 2
API_ROOT = "https://api.data.mendeley.com"
MAX_ARCHIVE_BYTES = 5 * 1024 * 1024 * 1024
HEADERS = {
    "Accept": "application/vnd.mendeley-public-dataset.1+json",
    "User-Agent": "FishFresh-Dataset-Downloader/1.0",
}


def get_json(session: requests.Session, url: str, *, params: dict | None = None) -> dict:
    response = session.get(url, params=params, timeout=(20, 60))
    response.raise_for_status()
    return response.json()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Download the licensed Multistage Fish Eye Dataset (MFED)."
    )
    parser.add_argument("--output", type=Path, default=Path("data/raw/mfed"))
    parser.add_argument("--yes", action="store_true", help="Skip interactive confirmation.")
    parser.add_argument("--max-gib", type=float, default=5.0)
    args = parser.parse_args()

    with requests.Session() as session:
        session.headers.update(HEADERS)
        dataset = get_json(
            session, f"{API_ROOT}/datasets/{DATASET_ID}",
            params={"version": DATASET_VERSION},
        )
        licence = (dataset.get("data_licence") or {}).get("short_name", "")
        title = dataset.get("name") or "Untitled Mendeley dataset"
        version = int(dataset.get("version") or DATASET_VERSION)

        print(f"Dataset: {title}")
        print(f"DOI: {((dataset.get('doi') or {}).get('id')) or 'Not supplied'}")
        print(f"Version: {version}")
        print(f"Licence: {licence}")
        if "CC BY 4.0" not in licence.upper():
            raise RuntimeError(
                "Mendeley metadata did not confirm CC BY 4.0. Refusing to download."
            )

        zip_url = f"{API_ROOT}/datasets/{DATASET_ID}/zip"
        deadline = time.monotonic() + 20 * 60
        archive_info: dict = {}
        while time.monotonic() < deadline:
            archive_info = get_json(
                session, zip_url, params={"version": DATASET_VERSION}
            )
            if archive_info.get("url"):
                break
            status = archive_info.get("status", "unknown")
            print(f"Dataset archive is not ready yet (status: {status}); checking again in 30s.")
            time.sleep(30)
        else:
            raise TimeoutError("Mendeley did not make the dataset ZIP available within 20 minutes.")

        archive_size = int(archive_info.get("size") or 0)
        max_bytes = int(args.max_gib * 1024 * 1024 * 1024)
        if archive_size and archive_size > min(max_bytes, MAX_ARCHIVE_BYTES):
            raise RuntimeError(
                f"Archive is {archive_size / (1024**3):.2f} GiB, above the configured limit. "
                "Use a local download instead of a GitHub Actions artifact."
            )

        print(f"Archive size: {archive_size / (1024**3):.2f} GiB" if archive_size else "Archive size: not supplied")
        if not args.yes and input("Download this dataset? [y/N] ").strip().lower() not in {"y", "yes"}:
            print("Download cancelled.")
            return

        args.output.mkdir(parents=True, exist_ok=True)
        archive_path = args.output / f"mfed-v{DATASET_VERSION}.zip"
        temporary = archive_path.with_suffix(".zip.part")
        digest = hashlib.sha256()
        total = 0
        download_url = archive_info["url"]

        try:
            with session.get(download_url, stream=True, timeout=(30, 180)) as response:
                response.raise_for_status()
                with temporary.open("wb") as output:
                    for chunk in response.iter_content(chunk_size=4 * 1024 * 1024):
                        if not chunk:
                            continue
                        total += len(chunk)
                        if total > min(max_bytes, MAX_ARCHIVE_BYTES):
                            raise RuntimeError("Download exceeded the configured archive-size limit.")
                        output.write(chunk)
                        digest.update(chunk)
                        print(f"Downloaded {total / (1024**3):.2f} GiB", end="\\r", flush=True)
            print()
            expected_hash = archive_info.get("sha256_hash")
            actual_hash = digest.hexdigest()
            if expected_hash and actual_hash.lower() != expected_hash.lower():
                raise RuntimeError("SHA-256 verification failed for the downloaded dataset archive.")
            temporary.replace(archive_path)
        finally:
            temporary.unlink(missing_ok=True)

        metadata = {
            "dataset_id": DATASET_ID,
            "version": DATASET_VERSION,
            "title": title,
            "doi": (dataset.get("doi") or {}).get("id"),
            "license": licence,
            "archive": archive_path.name,
            "size_bytes": total,
            "sha256": actual_hash,
            "source": f"https://data.mendeley.com/datasets/{DATASET_ID}/{DATASET_VERSION}",
        }
        (args.output / "mfed-metadata.json").write_text(
            json.dumps(metadata, indent=2), encoding="utf-8"
        )
        print(f"Saved: {archive_path}")
        print(f"SHA-256: {actual_hash}")
        print("Next: inspect the archive and prepare specimen-level train/val/test splits.")


if __name__ == "__main__":
    main()

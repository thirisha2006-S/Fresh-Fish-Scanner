from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import requests

ARTICLE_ID = "33087308"
API_URL = f"https://api.figshare.com/v2/articles/{ARTICLE_ID}"


def download_file(url: str, destination: Path, expected_md5: str | None) -> None:
    digest = hashlib.md5()
    with requests.get(url, stream=True, timeout=(20, 120)) as response:
        response.raise_for_status()
        with destination.open("wb") as output:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    output.write(chunk)
                    digest.update(chunk)
    if expected_md5 and digest.hexdigest().lower() != expected_md5.lower():
        destination.unlink(missing_ok=True)
        raise RuntimeError(f"MD5 verification failed for {destination.name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Download the public FishFresh Figshare dataset files.")
    parser.add_argument("--output", type=Path, default=Path("data/raw/figshare"))
    parser.add_argument("--yes", action="store_true", help="Skip the interactive download confirmation.")
    args = parser.parse_args()

    response = requests.get(API_URL, timeout=30)
    response.raise_for_status()
    article = response.json()
    license_info = article.get("license") or {}
    license_name = str(license_info.get("value", "Unknown"))
    files = article.get("files") or []
    if not files:
        raise RuntimeError("No downloadable files were listed in the Figshare article metadata.")

    print(f"Dataset: {article.get('title', 'Untitled')}")
    print(f"DOI: {article.get('doi', 'Not supplied')}")
    print(f"License: {license_name}")
    print("Files:")
    total_bytes = 0
    for item in files:
        size = int(item.get("size", 0))
        total_bytes += size
        print(f" - {item['name']} ({size / (1024 * 1024):.1f} MiB)")
    print(f"Total download: {total_bytes / (1024 * 1024):.1f} MiB")

    if "CC BY 4.0" not in license_name.upper() and "CC BY" not in license_name.upper():
        raise RuntimeError(
            "The article metadata does not clearly confirm a Creative Commons Attribution license. "
            "Review the dataset license manually before downloading or using it."
        )
    if not args.yes and input("Download these dataset files? [y/N] ").strip().lower() not in {"y", "yes"}:
        print("Download cancelled.")
        return

    args.output.mkdir(parents=True, exist_ok=True)
    for item in files:
        destination = args.output / Path(item["name"]).name
        if destination.exists():
            print(f"Skipping existing file: {destination}")
            continue
        print(f"Downloading {item['name']} ...")
        download_file(item["download_url"], destination, item.get("md5"))
        print(f"Saved and verified: {destination}")

    metadata_path = args.output / "figshare-metadata.json"
    metadata_path.write_text(json.dumps(article, indent=2), encoding="utf-8")
    print(f"Metadata saved to {metadata_path}")
    print("Next: inspect the downloaded archive and organize images into the train/val/test structure in ml/README.md.")


if __name__ == "__main__":
    main()

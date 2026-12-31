from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import requests

OWNER = "thirisha2006-S"
REPO = "Fresh-Fish-Scanner"
API = f"https://api.github.com/repos/{OWNER}/{REPO}"
RELEASES = {
    "medium_fresh": ("multistage-fish-eyes-fresh-v1", "multistage-fish-eyes-fresh-v2"),
    "fresh": ("multistage-fish-eyes-highly-fresh-v1", "multistage-fish-eyes-highly-fresh-v2"),
    "spoiled": ("multistage-fish-eyes-not-fresh-v1", "multistage-fish-eyes-not-fresh-v2"),
}


def request_json(session: requests.Session, url: str, params: dict | None = None) -> dict | list:
    for attempt in range(5):
        response = session.get(url, params=params, timeout=(15, 60))
        if response.status_code in {403, 429} and attempt < 4:
            retry_after = int(response.headers.get("Retry-After", "10"))
            time.sleep(min(max(retry_after, 2), 60))
            continue
        response.raise_for_status()
        return response.json()
    raise RuntimeError(f"Could not retrieve {url}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Export SHA-256 digests for all FishFresh dataset release assets."
    )
    parser.add_argument("--output", type=Path, default=Path("reports/remote-release-manifest.json"))
    args = parser.parse_args()

    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    records: dict[tuple[str, str], dict] = {}
    with requests.Session() as session:
        session.headers.update(headers)
        for class_name, tags in RELEASES.items():
            for tag in tags:
                release = request_json(session, f"{API}/releases/tags/{tag}")
                release_id = release["id"]
                page = 1
                while True:
                    assets = request_json(
                        session,
                        f"{API}/releases/{release_id}/assets",
                        params={"per_page": 100, "page": page},
                    )
                    if not assets:
                        break
                    for asset in assets:
                        name = asset["name"]
                        digest = str(asset.get("digest") or "")
                        if not digest.startswith("sha256:"):
                            raise RuntimeError(
                                f"GitHub did not provide a SHA-256 digest for {tag}/{name}; "
                                "refusing to create an incomplete identity manifest."
                            )
                        key = (class_name, name)
                        item = {
                            "class": class_name,
                            "filename": name,
                            "sha256": digest.split(":", 1)[1].lower(),
                            "size_bytes": asset.get("size"),
                            "asset_id": asset["id"],
                            "source_releases": [tag],
                        }
                        if key in records:
                            existing = records[key]
                            if existing["sha256"] != item["sha256"]:
                                raise RuntimeError(
                                    f"Same class/filename has different bytes in v1/v2: {class_name}/{name}"
                                )
                            existing["source_releases"].append(tag)
                        else:
                            records[key] = item
                    if len(assets) < 100:
                        break
                    page += 1

    images = sorted(records.values(), key=lambda item: (item["class"], item["filename"]))
    output = {
        "schema_version": 1,
        "repository": f"{OWNER}/{REPO}",
        "source": "GitHub Release asset SHA-256 digests",
        "release_tags": {key: list(value) for key, value in RELEASES.items()},
        "image_count": len(images),
        "images": images,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"Remote unique image assets: {len(images)}")
    print(f"Saved remote SHA-256 manifest: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

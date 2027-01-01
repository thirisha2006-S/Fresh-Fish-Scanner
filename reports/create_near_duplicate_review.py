from __future__ import annotations

import html
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = ROOT / "backend" / "train_data" / "Multistage Fish Eye Dataset"
REPORTS = ROOT / "reports"
VERIFICATION = REPORTS / "dataset" / "verification.json"
OUTPUT = REPORTS / "near_duplicate_review"


def fit_thumbnail(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    result = image.convert("RGB").copy()
    result.thumbnail(size, Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", size, "white")
    canvas.paste(result, ((size[0] - result.width) // 2, (size[1] - result.height) // 2))
    return canvas


def main() -> None:
    verification = json.loads(VERIFICATION.read_text(encoding="utf-8"))
    pairs = verification["near_duplicate_pairs_review_required"]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    font = ImageFont.load_default()
    rows: list[str] = []

    for pair_id, pair in enumerate(pairs, 1):
        left_path = DATA_ROOT / pair["left"]
        right_path = DATA_ROOT / pair["right"]
        left = fit_thumbnail(Image.open(left_path), (280, 240))
        right = fit_thumbnail(Image.open(right_path), (280, 240))
        sheet = Image.new("RGB", (600, 290), "white")
        sheet.paste(left, (10, 40))
        sheet.paste(right, (310, 40))
        draw = ImageDraw.Draw(sheet)
        draw.text((10, 10), f"Pair {pair_id}: {pair['left']}", fill="black", font=font)
        draw.text((310, 10), f"Pair {pair_id}: {pair['right']}", fill="black", font=font)
        draw.text((10, 270), f"dHash distance: {pair['distance']}", fill="black", font=font)
        sheet_path = OUTPUT / f"pair_{pair_id:03d}.png"
        sheet.save(sheet_path)
        rows.append(
            '<tr>'
            f'<td>{pair_id}</td>'
            f'<td><img src="{html.escape(sheet_path.name)}" alt="Pair {pair_id}"></td>'
            f'<td>{html.escape(pair["left"])}</td>'
            f'<td>{html.escape(pair["right"])}</td>'
            f'<td>{pair["distance"]}</td>'
            '</tr>'
        )

    html_path = REPORTS / "near_duplicate_review.html"
    html_path.write_text(
        "<!doctype html><html><head><meta charset='utf-8'><title>Near-duplicate review</title>"
        "<style>body{font-family:Arial;margin:20px}table{border-collapse:collapse}td,th{border:1px solid #ccc;"
        "padding:8px;vertical-align:top}img{width:600px;height:290px;object-fit:contain}</style></head>"
        "<body><h1>Near-duplicate specimen review</h1>"
        "<p>For each pair, decide whether both images are from the same specimen. "
        "Record the decision and specimen ID in near_duplicate_review.csv.</p>"
        "<table><tr><th>Pair</th><th>Comparison</th><th>Left</th><th>Right</th><th>Distance</th></tr>"
        + "".join(rows)
        + "</table></body></html>",
        encoding="utf-8",
    )
    print(f"Created {len(pairs)} pair sheets")
    print(f"Review page: {html_path}")


if __name__ == "__main__":
    main()

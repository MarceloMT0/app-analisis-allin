"""Encode the illustrated home assets without changing their artwork or alpha.

Run with: uv run --with pillow python scripts/optimize_home_illustrations.py
"""

from pathlib import Path

from PIL import Image

root = Path(__file__).resolve().parents[1]
originals = root / "docs/reference/assets/home/illustrated"
public = root / "apps/web/public/assets/home/illustrated"
for name in ("flota", "catalogo", "mantenimiento", "datos", "alertas"):
    with Image.open(originals / f"{name}.png") as source:
        for width in (256, 512):
            image = source.convert("RGBA")
            image.thumbnail((width, round(width * source.height / source.width)))
            image.save(public / f"{name}-{width}.webp", "WEBP", quality=85, method=6)

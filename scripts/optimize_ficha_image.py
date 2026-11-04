"""Encode responsive bus artwork; preserve the original source PNG."""

from pathlib import Path

from PIL import Image

root = Path(__file__).resolve().parents[1] / "apps/web/public/assets/ficha-modular"
with Image.open(root / "bus-urbano.png") as source:
    for width in (384, 768):
        image = source.convert("RGBA" if "A" in source.getbands() else "RGB")
        image.thumbnail((width, round(width * source.height / source.width)))
        image.save(root / f"bus-urbano-{width}.webp", "WEBP", quality=85, method=6)

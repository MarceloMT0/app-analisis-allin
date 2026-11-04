"""Generate reproducible responsive encodings; source PNGs are retained."""

from pathlib import Path

from PIL import Image

root = Path(__file__).resolve().parents[1] / "apps/web/public/assets/home"
for name in ("ficha", "analisis", "preventivos", "componentes", "proyeccion"):
    with Image.open(root / f"{name}.png") as source:
        for width in (384, 768):
            image = source.convert("RGBA" if "A" in source.getbands() else "RGB")
            image.thumbnail((width, round(width * source.height / source.width)))
            image.save(root / f"{name}-{width}.webp", "WEBP", quality=85, method=6)

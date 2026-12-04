#!/usr/bin/env python3
"""Génère l'icône de DNET Tool (app/assets/dnet_tool.ico et .png). Nécessite Pillow."""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "app" / "assets"
SIZES = [16, 24, 32, 48, 64, 128, 256]


def draw(size: int) -> Image.Image:
    S = 8                                            # supersampling
    n = size * S
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    u = n / 100
    d.rounded_rectangle([0, 0, n - 1, n - 1], radius=int(22 * u), fill="#0f5d8c")
    d.line([(14 * u, 66 * u), (86 * u, 66 * u)], fill="#d9ecf7", width=max(1, int(7 * u)))
    d.line([(14 * u, 82 * u), (86 * u, 82 * u)], fill="#d9ecf7", width=max(1, int(7 * u)))
    for cx, col in ((26, "#35d07f"), (50, "#35d07f"), (74, "#ff5a4f")):
        d.line([(cx * u, 66 * u), (cx * u, 38 * u)], fill="#d9ecf7", width=max(1, int(5 * u)))
        r = 11 * u
        d.ellipse([cx * u - r, 30 * u - r, cx * u + r, 30 * u + r], fill=col)
    return im.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    big = draw(256)
    big.save(OUT / "dnet_tool.png")
    big.save(OUT / "dnet_tool.ico", sizes=[(s, s) for s in SIZES])
    print(OUT / "dnet_tool.ico")

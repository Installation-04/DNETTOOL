#!/usr/bin/env python3
"""Génère les bannières du README de DNET Tool (docs/images/dnet-tool-banner-{en,fr}.png). Nécessite Pillow."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H, S = 2172, 724, 2          # taille finale, facteur de supersampling
FONT_DIR = Path("/usr/share/fonts/opentype/inter")
TAGLINES = {"en": "DeviceNet diagnostics. Straight from the PLC.",
            "fr": "Diagnostic DeviceNet. Directement de l’automate."}


def font(name, size):
    for p in (FONT_DIR / name, Path("C:/Windows/Fonts/segoeuib.ttf"), Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")):
        if p.exists():
            return ImageFont.truetype(str(p), size * S)
    return ImageFont.load_default()


def make(lang: str, out: Path):
    im = Image.new("RGB", (W * S, H * S), "#0a1722")
    d = ImageDraw.Draw(im)
    s = lambda v: int(v * S)
    for x in range(0, W, 120):                                   # quadrillage discret
        d.line([(s(x), 0), (s(x), s(H))], fill="#0f2231", width=s(2))
    for y in range(0, H, 120):
        d.line([(0, s(y)), (s(W), y * S)], fill="#0f2231", width=s(2))

    # icône: carré arrondi + bus DeviceNet avec trois noeuds (un en défaut)
    d.rounded_rectangle([s(70), s(215), s(350), s(495)], radius=s(54), fill="#0f5d8c")
    d.line([(s(105), s(390)), (s(315), s(390))], fill="#d9ecf7", width=s(12))
    d.line([(s(105), s(425)), (s(315), s(425))], fill="#d9ecf7", width=s(12))
    for cx, col in ((140, "#35d07f"), (210, "#35d07f"), (280, "#ff5a4f")):
        d.line([(s(cx), s(390)), (s(cx), s(320))], fill="#d9ecf7", width=s(8))
        d.ellipse([s(cx - 24), s(296 - 24), s(cx + 24), s(296 + 24)], fill=col)

    d.text((s(400), s(225)), "DNET Tool", font=font("Inter-Bold.otf", 160), fill="white")
    d.text((s(404), s(430)), TAGLINES[lang], font=font("Inter-Medium.otf", 42), fill="#e8f2f9")

    # panneau « grille des noeuds »
    d.rounded_rectangle([s(1560), s(120), s(2060), s(500)], radius=s(34), fill="#10344d")
    rows = [("#35d07f", None), ("#35d07f", None), ("#35d07f", None), ("#ff5a4f", "78")]
    for i, (col, code) in enumerate(rows):
        y = 175 + i * 80
        if code:
            d.rounded_rectangle([s(1588), s(y - 28), s(2032), s(y + 36)], radius=s(16), fill="#5a2430")
        d.ellipse([s(1610), s(y - 4), s(1638), s(y + 24)], fill=col)
        d.rounded_rectangle([s(1665), s(y), s(1870), s(y + 20)], radius=s(10), fill="#9dbbcf" if not code else "#ffb4ad")
        if code:
            d.text((s(1925), s(y - 20)), code, font=font("Inter-Bold.otf", 48), fill="#ffb4ad")
        else:
            d.line([(s(1955), s(y + 12)), (s(1970), s(y + 26)), (s(2000), s(y - 6))], fill="#35d07f", width=s(8), joint="curve")

    # tracé de diagnostic avec un pic de défaut
    pts = [(1180, 600), (1420, 600), (1470, 600), (1500, 560), (1535, 640), (1570, 600), (1760, 600),
           (1800, 545), (1845, 655), (1895, 600), (2100, 600)]
    d.line([(s(x), s(y)) for x, y in pts[:7]], fill="#35d07f", width=s(9), joint="curve")
    d.line([(s(x), s(y)) for x, y in pts[6:]], fill="#ff5a4f", width=s(9), joint="curve")

    im = im.resize((W, H), Image.LANCZOS)
    im.save(out, optimize=True)
    print(out)


if __name__ == "__main__":
    out_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/images")
    out_dir.mkdir(parents=True, exist_ok=True)
    for lang in ("en", "fr"):
        make(lang, out_dir / f"dnet-tool-banner-{lang}.png")

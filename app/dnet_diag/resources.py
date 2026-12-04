"""Accès aux fichiers embarqués (icône, dictionnaire des codes), en développement comme dans l'exécutable."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional


def resource_dir() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    return Path(meipass) if meipass else Path(__file__).resolve().parent.parent


def asset_path(name: str) -> Optional[Path]:
    for base in (resource_dir() / "assets", Path(__file__).resolve().parent.parent / "assets"):
        p = base / name
        if p.is_file():
            return p
    return None

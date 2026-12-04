#!/usr/bin/env python3
"""Affiche la version de l'application (pour les scripts de build): print_version.py [--numeric]
--numeric: forme à 4 nombres exigée par les ressources de version Windows (0.1.0-beta.4 -> 0.1.0.4)."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def app_version(root: Path = ROOT) -> str:
    src = (root / "app" / "dnet_diag" / "__init__.py").read_text(encoding="utf-8")
    m = re.search(r'^__version__\s*=\s*"([^"]+)"', src, re.M)
    if not m:
        raise SystemExit("__version__ introuvable")
    return m.group(1)


def numeric(version: str) -> str:
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)(?:-[A-Za-z]+\.?(\d+))?", version)
    if not m:
        raise SystemExit(f"Version invalide: {version}")
    return ".".join(str(int(g or 0)) for g in m.groups())


if __name__ == "__main__":
    v = app_version()
    print(numeric(v) if "--numeric" in sys.argv else v)

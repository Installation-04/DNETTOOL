#!/usr/bin/env python3
"""Vérifie qu'un tag de release est cohérent: python scripts/check_release.py 0.1.0-beta.1

- app/dnet_diag/__init__.py: __version__ égal à la version;
- CHANGELOG.md: une section « ## [version] » non vide.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEMVER = re.compile(r"^\d+\.\d+\.\d+(-[0-9A-Za-z.]+)?$")


def check(version: str, root: Path = ROOT) -> list:
    problems = []
    if not SEMVER.match(version):
        return [f"Version invalide: {version!r}"]
    init = (root / "app" / "dnet_diag" / "__init__.py").read_text(encoding="utf-8")
    m = re.search(r'^__version__\s*=\s*"([^"]+)"', init, re.M)
    if not m or m.group(1) != version:
        problems.append(f"__version__ ({m.group(1) if m else 'absent'}) différent du tag ({version})")
    log = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    sec = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", log, re.M | re.S)
    if not sec or not sec.group(1).strip():
        problems.append(f"CHANGELOG.md: section [{version}] absente ou vide")
    return problems


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: check_release.py VERSION")
    errs = check(sys.argv[1])
    for e in errs:
        print("Erreur:", e, file=sys.stderr)
    sys.exit(1 if errs else 0)

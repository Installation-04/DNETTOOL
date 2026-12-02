"""Dictionnaire des codes DeviceNet (codes_fr.json) et recherche."""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

MANUAL = "1769-UM009"


@dataclass(frozen=True)
class CodeInfo:
    code: int
    titre: str
    cause: str
    action: str
    categorie: str   # noeud / reseau / scanner / etat
    severite: str    # ok / info / avert / faute / inconnu
    connu: bool = True


def _search_paths():
    here = Path(__file__).resolve().parent
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        yield Path(meipass) / "codes_fr.json"
    yield here / "codes_fr.json"
    yield here.parent / "codes_fr.json"
    yield Path(sys.argv[0]).resolve().parent / "codes_fr.json"


def find_codes_file() -> Path:
    for p in _search_paths():
        if p.is_file():
            return p
    raise FileNotFoundError("codes_fr.json introuvable")


class CodeBook:
    def __init__(self, data: dict):
        self._plage = data["plage_adresse"]
        self._codes = {int(k): v for k, v in data["codes"].items()}
        self.bits_scanner = data.get("bits_scanner", [])

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "CodeBook":
        path = Path(path) if path else find_codes_file()
        with open(path, encoding="utf-8") as f:
            return cls(json.load(f))

    def lookup(self, code: Optional[int]) -> CodeInfo:
        if code is None:
            return CodeInfo(-1, "Code non disponible", "", "", "etat", "inconnu", False)
        code = int(code)
        if 0 <= code <= 63:
            p = self._plage
            return CodeInfo(code, p["titre"], p["cause"], p["action"],
                            p["categorie"], p["severite"])
        d = self._codes.get(code)
        if d is None:
            return CodeInfo(code, f"Code inconnu ({code}), voir le manuel {MANUAL}",
                            "", f"Consulter le manuel {MANUAL}.", "etat", "inconnu", False)
        return CodeInfo(code, d["titre"], d["cause"], d["action"],
                        d["categorie"], d["severite"])

    def all_codes(self) -> list:
        """Liste pour l'onglet Codes: plage 0-63 (une ligne) puis codes connus."""
        out = [self.lookup(0)]
        out += [self.lookup(c) for c in sorted(self._codes)]
        return out

    def search(self, text: str) -> list:
        t = text.strip().lower()
        items = self.all_codes()
        if not t:
            return items
        res = []
        for ci in items:
            label = "0-63" if ci.code == 0 else str(ci.code)
            hay = " ".join([label, ci.titre, ci.cause, ci.action, ci.categorie]).lower()
            if t in hay:
                res.append(ci)
        return res

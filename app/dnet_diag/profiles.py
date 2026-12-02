"""Profils clients mémorisés automatiquement par l'application (aucun fichier à gérer pour l'utilisateur).

Les réglages de chaque client (adresse, noms des noeuds, etc.) sont gardés dans le dossier de données de
l'utilisateur: %APPDATA%\\DNET Diag sous Windows, ~/.config/dnet-diag ailleurs.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Optional

from .config import Config, config_from_dict, config_to_dict

NO_NAME = "Sans nom"


def app_data_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
        return base / "DNET Diag"
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "dnet-diag"


class ProfileStore:
    """Liste de profils clients + dernier profil utilisé. Écriture atomique; un fichier illisible est ignoré."""

    def __init__(self, directory: Optional[Path] = None):
        self.dir = Path(directory) if directory else app_data_dir()
        self.path = self.dir / "profils.json"
        self._data = {"version": 1, "last": "", "profils": {}}
        self._load()

    # -- lecture / écriture -------------------------------------------------------------
    def _load(self):
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(d, dict) and isinstance(d.get("profils"), dict):
                self._data = {"version": 1, "last": str(d.get("last", "")), "profils": d["profils"]}
        except (OSError, ValueError):
            pass

    def _write(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.dir, prefix="profils-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    # -- API ----------------------------------------------------------------------------
    @staticmethod
    def key_for(cfg: Config) -> str:
        return cfg.client.strip() or NO_NAME

    def names(self) -> list:
        return sorted(self._data["profils"], key=str.lower)

    def get(self, name: str) -> Optional[Config]:
        d = self._data["profils"].get(name)
        if d is None:
            return None
        try:
            return config_from_dict(d)
        except (ValueError, TypeError):
            return None

    def last(self) -> Optional[Config]:
        name = self._data.get("last", "")
        return self.get(name) if name else None

    def save(self, cfg: Config, replace: Optional[str] = None) -> str:
        """Enregistre cfg sous le nom de son client. `replace`: ancien nom à retirer (client renommé)."""
        name = self.key_for(cfg)
        if replace and replace != name:
            self._data["profils"].pop(replace, None)
        self._data["profils"][name] = config_to_dict(cfg)
        self._data["last"] = name
        self._write()
        return name

    def delete(self, name: str):
        self._data["profils"].pop(name, None)
        if self._data.get("last") == name:
            self._data["last"] = ""
        self._write()

    def set_last(self, name: str):
        if name in self._data["profils"] and self._data.get("last") != name:
            self._data["last"] = name
            self._write()

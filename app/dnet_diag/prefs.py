"""Préférences de l'application (communes à tous les sites): thème, alerte sonore, mises à jour…"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from .profiles import app_data_dir

DEFAULTS = {
    "theme": "clair",                 # "clair" | "sombre"
    "sound": False,                   # alerte sonore à chaque nouvelle faute
    "check_updates": True,            # vérifier les mises à jour au démarrage (une fois par jour)
    "include_prereleases": True,      # tant qu'il n'y a que des préversions
    "last_update_check": "",
    "sidebar": True,                  # panneau Clients et sites visible
}


class Preferences:
    def __init__(self, directory: Optional[Path] = None, persist: bool = True):
        """persist=False: préférences en mémoire seulement (mode démo, tests)."""
        self.persist = persist
        self.dir = Path(directory) if directory else (app_data_dir() if persist else Path("."))
        self.path = self.dir / "preferences.json"
        self._data = dict(DEFAULTS)
        if not persist:
            return
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                for k, v in d.items():
                    if k in DEFAULTS and isinstance(v, type(DEFAULTS[k])):
                        self._data[k] = v
        except (OSError, ValueError):
            pass

    def get(self, key: str):
        return self._data[key]

    def set(self, key: str, value):
        if key not in DEFAULTS or not isinstance(value, type(DEFAULTS[key])):
            raise KeyError(key)
        if self._data[key] != value:
            self._data[key] = value
            self.save()

    def save(self):
        if not self.persist:
            return
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.dir, prefix="prefs-", suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def update_check_due(self, now: Optional[datetime] = None) -> bool:
        """Vrai si la vérification au démarrage est activée et n'a pas été faite depuis 24 h."""
        if not self._data["check_updates"]:
            return False
        try:
            last = datetime.strptime(self._data["last_update_check"], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return True
        return (now or datetime.now()) - last >= timedelta(hours=24)

    def mark_update_checked(self, now: Optional[datetime] = None):
        self.set("last_update_check", (now or datetime.now()).strftime("%Y-%m-%d %H:%M:%S"))

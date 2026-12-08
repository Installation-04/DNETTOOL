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
    "flash": True,                    # faire clignoter la barre des tâches à une nouvelle faute (Windows)
    "sound": False,                   # alerte sonore à chaque nouvelle faute
    "check_updates": True,            # vérifier les mises à jour au démarrage (une fois par jour)
    "include_prereleases": True,      # tant qu'il n'y a que des préversions
    "last_update_check": "",
    "language": "fr",                 # "fr" | "en" (appliqué au démarrage)
    "sidebar": True,                  # panneau Clients et sites visible
    "company_name": "",               # « Mon entreprise »: en-tête et pied de page des rapports PDF
    "company_contact": "",            # adresse, téléphone, courriel (texte libre, plusieurs lignes)
    "company_logo": "",               # copie du logo dans le dossier de données (PNG ou JPEG)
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

    # ---- « Mon entreprise » (rapports PDF)
    LOGO_MAX_BYTES = 2 * 1024 * 1024

    def branding(self) -> dict:
        logo = self.get("company_logo")
        return {"name": self.get("company_name"), "contact": self.get("company_contact"),
                "logo": logo if logo and Path(logo).is_file() else ""}

    def set_logo(self, source) -> str:
        """Copie le logo (PNG ou JPEG, 2 Mo max) dans le dossier de données et le mémorise. Retourne le chemin.

        Lève ValueError si le fichier n'est pas utilisable. Sans persistance (démo, tests) le chemin d'origine est gardé."""
        import shutil
        src = Path(source)
        if src.suffix.lower() not in (".png", ".jpg", ".jpeg"):
            raise ValueError("Le logo doit être une image PNG ou JPEG.")
        if not src.is_file():
            raise ValueError("Fichier introuvable.")
        if src.stat().st_size > self.LOGO_MAX_BYTES:
            raise ValueError("Le logo est trop gros (2 Mo maximum).")
        try:
            from reportlab.lib.utils import ImageReader
            ImageReader(str(src)).getSize()
        except Exception:
            raise ValueError("Impossible de lire cette image.")
        dest = src
        if self.persist:
            folder = self.dir / "entreprise"
            folder.mkdir(parents=True, exist_ok=True)
            dest = folder / f"logo{src.suffix.lower()}"
            for old in folder.glob("logo.*"):
                if old != dest:
                    old.unlink(missing_ok=True)
            shutil.copyfile(src, dest)
        self.set("company_logo", str(dest))
        return str(dest)

    def clear_logo(self):
        old = self.get("company_logo")
        if old and self.persist:
            try:
                Path(old).unlink(missing_ok=True)
            except OSError:
                pass
        self.set("company_logo", "")


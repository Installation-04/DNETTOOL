"""Clients, dossiers et sites mémorisés automatiquement par l'application (aucun fichier à gérer).

Organisation en arborescence: des **dossiers** (et sous-dossiers à volonté) qui contiennent des **sites**.
Un site = un automate avec ses réglages (connexion, noms et descriptions des noeuds, notes), son historique de
notes d'intervention et ses visites enregistrées.

Tout est gardé dans le dossier de données de l'utilisateur: %APPDATA%\\DNET Tool sous Windows, ~/.config/dnet-tool
ailleurs.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from .config import Config, config_from_dict, config_to_dict

NO_NAME = "Sans nom"
VERSION = 2


def app_data_dir() -> Path:
    """Dossier de données de l'utilisateur. Reprend automatiquement les données de l'ancien nom (DNET Diag)."""
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
        new, old = base / "DNET Tool", base / "DNET Diag"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        new, old = base / "dnet-tool", base / "dnet-diag"
    if not new.exists() and old.is_dir():
        try:
            shutil.copytree(old, new)              # copie (l'ancien dossier reste intact)
        except OSError:
            pass
    return new


def site_label(cfg: Config) -> str:
    """Nom affiché d'un site dans l'arborescence: « client — site » (ou ce qui est renseigné)."""
    label = " — ".join(x for x in (cfg.client.strip(), cfg.site.strip()) if x)
    return label or NO_NAME


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class ProfileStore:
    """Arborescence dossiers/sites. Écriture atomique; un fichier illisible est ignoré."""

    def __init__(self, directory: Optional[Path] = None):
        self.dir = Path(directory) if directory else app_data_dir()
        self.path = self.dir / "profils.json"
        self._data = {"version": VERSION, "last": "", "items": {}}
        self._load()

    # ---------------------------------------------------------------- lecture / écriture
    def _load(self):
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(d, dict):
            return
        if isinstance(d.get("items"), dict):
            self._data = {"version": VERSION, "last": str(d.get("last", "")), "items": d["items"]}
        elif isinstance(d.get("profils"), dict):                # ancien format (version 1): une liste de clients
            last_name = str(d.get("last", ""))
            for name, cfg in d["profils"].items():
                iid = self._new_id()
                self._data["items"][iid] = {"id": iid, "type": "site", "name": str(name), "parent": None,
                                            "config": cfg, "created": _now(), "interventions": [], "snapshots": []}
                if name == last_name:
                    self._data["last"] = iid
            if d["profils"]:
                try:
                    self._write()
                except OSError:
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

    @staticmethod
    def _new_id() -> str:
        return uuid.uuid4().hex[:10]

    @property
    def items(self) -> dict:
        return self._data["items"]

    # --------------------------------------------------------------------- arborescence
    def get_item(self, iid: str) -> Optional[dict]:
        return self.items.get(iid)

    def is_folder(self, iid: Optional[str]) -> bool:
        it = self.items.get(iid) if iid else None
        return bool(it and it["type"] == "folder")

    def children(self, parent: Optional[str]) -> list:
        """Contenu d'un dossier (None = racine): dossiers d'abord, puis sites, par nom."""
        kids = [it for it in self.items.values() if it.get("parent") == parent]
        return sorted(kids, key=lambda it: (it["type"] != "folder", it["name"].lower()))

    def path_names(self, iid: str) -> list:
        out, seen = [], set()
        while iid and iid in self.items and iid not in seen:
            seen.add(iid)
            out.append(self.items[iid]["name"])
            iid = self.items[iid].get("parent")
        return list(reversed(out))

    def breadcrumb(self, iid: str) -> str:
        """Chemin lisible: « Dossier / Sous-dossier / Site »."""
        return " / ".join(self.path_names(iid))

    def site_ids(self) -> list:
        return [i for i, it in self.items.items() if it["type"] == "site"]

    def _check_parent(self, parent: Optional[str]):
        if parent is not None and not self.is_folder(parent):
            raise ValueError("Le dossier de destination n'existe pas")

    def _sibling_names(self, parent, exclude=None) -> set:
        return {it["name"].lower() for i, it in self.items.items() if it.get("parent") == parent and i != exclude}

    def create_folder(self, name: str, parent: Optional[str] = None) -> str:
        name = name.strip()
        if not name:
            raise ValueError("Donne un nom au dossier")
        self._check_parent(parent)
        if name.lower() in self._sibling_names(parent):
            raise ValueError(f"Il y a déjà « {name} » à cet endroit")
        iid = self._new_id()
        self.items[iid] = {"id": iid, "type": "folder", "name": name, "parent": parent, "created": _now()}
        self._write()
        return iid

    def create_site(self, cfg: Config, parent: Optional[str] = None) -> str:
        self._check_parent(parent)
        iid = self._new_id()
        self.items[iid] = {"id": iid, "type": "site", "name": site_label(cfg), "parent": parent,
                           "config": config_to_dict(cfg), "created": _now(), "interventions": [], "snapshots": []}
        self._data["last"] = iid
        self._write()
        return iid

    def save_site(self, iid: str, cfg: Config):
        """Met à jour les réglages d'un site (et son nom affiché)."""
        it = self.items.get(iid)
        if not it or it["type"] != "site":
            raise KeyError(iid)
        it["config"] = config_to_dict(cfg)
        it["name"] = site_label(cfg)
        self._data["last"] = iid
        self._write()

    def site_config(self, iid: Optional[str]) -> Optional[Config]:
        it = self.items.get(iid) if iid else None
        if not it or it["type"] != "site":
            return None
        try:
            return config_from_dict(it["config"])
        except (ValueError, TypeError, KeyError):
            return None

    def rename_folder(self, iid: str, name: str):
        it = self.items.get(iid)
        name = name.strip()
        if not it or it["type"] != "folder":
            raise KeyError(iid)
        if not name:
            raise ValueError("Donne un nom au dossier")
        if name.lower() in self._sibling_names(it.get("parent"), exclude=iid):
            raise ValueError(f"Il y a déjà « {name} » à cet endroit")
        it["name"] = name
        self._write()

    def descendants(self, iid: str) -> set:
        out, stack = set(), [iid]
        while stack:
            cur = stack.pop()
            for it in self.items.values():
                if it.get("parent") == cur and it["id"] not in out:
                    out.add(it["id"])
                    stack.append(it["id"])
        return out

    def move(self, iid: str, new_parent: Optional[str]):
        it = self.items.get(iid)
        if not it:
            raise KeyError(iid)
        self._check_parent(new_parent)
        if new_parent == iid or (new_parent and new_parent in self.descendants(iid)):
            raise ValueError("Impossible de déplacer un dossier dans lui-même")
        if it["type"] == "folder" and it["name"].lower() in self._sibling_names(new_parent, exclude=iid):
            raise ValueError(f"Il y a déjà « {it['name']} » dans ce dossier")
        it["parent"] = new_parent
        self._write()

    def delete(self, iid: str) -> int:
        """Supprime l'élément et tout ce qu'il contient. Retourne le nombre d'éléments supprimés."""
        if iid not in self.items:
            return 0
        gone = {iid} | self.descendants(iid)
        import shutil
        for g in gone:
            self.items.pop(g, None)
            self.clear_session(g)
            shutil.rmtree(self.attachments_dir / g, ignore_errors=True)
        if self._data.get("last") in gone:
            self._data["last"] = ""
        self._write()
        return len(gone)

    def search(self, text: str) -> list:
        t = text.strip().lower()
        if not t:
            return []
        out = []
        for iid, it in self.items.items():
            hay = " ".join(self.path_names(iid))
            if it["type"] == "site":
                c = it.get("config", {})
                hay += " " + " ".join(str(c.get(k, "")) for k in ("client", "site", "plc_ip", "serial_port", "notes"))
                hay += " " + " ".join(list(c.get("noeuds", {}).values()) + list(c.get("noeuds_desc", {}).values()))
            if t in hay.lower():
                out.append(iid)
        return out

    # ------------------------------------------------------------------- dernier site
    def last(self) -> Optional[str]:
        iid = self._data.get("last", "")
        return iid if iid in self.items and self.items[iid]["type"] == "site" else None

    def last_config(self) -> Optional[Config]:
        return self.site_config(self.last())

    def set_last(self, iid: str):
        if iid in self.items and self._data.get("last") != iid:
            self._data["last"] = iid
            self._write()

    # -------------------------------------------------- historique: notes et visites
    def interventions(self, iid: str) -> list:
        return list(self.items.get(iid, {}).get("interventions", []))

    def add_intervention(self, iid: str, text: str, when: Optional[str] = None) -> dict:
        it = self.items.get(iid)
        if not it or it["type"] != "site":
            raise KeyError(iid)
        text = text.strip()
        if not text:
            raise ValueError("La note est vide")
        entry = {"when": when or _now(), "text": text}
        it.setdefault("interventions", []).append(entry)
        self._write()
        return entry

    def delete_intervention(self, iid: str, index: int):
        lst = self.items[iid].get("interventions", [])
        if 0 <= index < len(lst):
            for att in lst[index].get("attachments", []):
                self._unlink_attachment(att)
            lst.pop(index)
            self._write()

    # ------------------------------------------------------------ pièces jointes des notes
    ATTACH_MAX_BYTES = 15 * 1024 * 1024
    ATTACH_MAX_PER_NOTE = 8
    IMAGE_EXT = (".png", ".jpg", ".jpeg")
    IMAGE_MAX_SIDE = 1600

    @property
    def attachments_dir(self) -> Path:
        return self.dir / "pieces_jointes"

    @staticmethod
    def safe_relative(file) -> Path:
        """Chemin relatif sûr d'une pièce jointe. Refuse les chemins absolus, les lecteurs (C:), les racines
        (/ ou \\), les « .. » et les chemins vides, quelle que soit la plateforme où la sauvegarde a été faite."""
        from pathlib import PurePosixPath, PureWindowsPath
        text = str(file or "")
        for pure in (PurePosixPath(text), PureWindowsPath(text)):
            if not text or pure.anchor or pure.drive or pure.root or ".." in pure.parts:
                raise ValueError("Chemin de pièce jointe invalide")
        return Path(*PureWindowsPath(text).parts)

    def attachment_path(self, att: dict) -> Path:
        """Chemin complet d'une pièce jointe (le fichier est stocké relativement au dossier de données)."""
        return self.attachments_dir / self.safe_relative(att.get("file", ""))

    def _unlink_attachment(self, att: dict):
        try:
            self.attachment_path(att).unlink(missing_ok=True)
        except (OSError, ValueError):
            pass

    def add_attachment(self, iid: str, index: int, source) -> dict:
        """Joint un fichier à la note n° `index` du site. Les photos (PNG, JPEG) sont réduites à 1600 px pour
        garder la base légère; les autres fichiers sont copiés tels quels (15 Mo max, 8 pièces par note)."""
        it = self.items.get(iid)
        notes = it.get("interventions", []) if it and it["type"] == "site" else None
        if notes is None or not 0 <= index < len(notes):
            raise KeyError(iid)
        src = Path(source)
        if not src.is_file():
            raise ValueError("Fichier introuvable.")
        if src.stat().st_size > self.ATTACH_MAX_BYTES:
            raise ValueError("Le fichier est trop gros (15 Mo maximum).")
        note = notes[index]
        if len(note.setdefault("attachments", [])) >= self.ATTACH_MAX_PER_NOTE:
            raise ValueError(f"Maximum {self.ATTACH_MAX_PER_NOTE} pièces jointes par note.")
        att_id = self._new_id()
        ext = src.suffix.lower()
        folder = self.attachments_dir / iid
        folder.mkdir(parents=True, exist_ok=True)
        if ext in self.IMAGE_EXT:
            dest, size = self._store_photo(src, folder / f"{att_id}.jpg")
            name = src.stem + ".jpg"
        else:
            dest = folder / f"{att_id}{ext}"
            import shutil
            shutil.copyfile(src, dest)
            size, name = dest.stat().st_size, src.name
        att = {"id": att_id, "name": name, "file": f"{iid}/{dest.name}", "size": size}
        note["attachments"].append(att)
        self._write()
        return att

    def _store_photo(self, src: Path, dest: Path):
        try:
            from PIL import Image
            with Image.open(src) as im:
                im = im.convert("RGB")
                im.thumbnail((self.IMAGE_MAX_SIDE, self.IMAGE_MAX_SIDE))
                im.save(dest, "JPEG", quality=82, optimize=True)
        except Exception as e:
            dest.unlink(missing_ok=True)
            raise ValueError("Impossible de lire cette image.") from e
        return dest, dest.stat().st_size

    def remove_attachment(self, iid: str, index: int, att_id: str):
        notes = self.items.get(iid, {}).get("interventions", [])
        if not 0 <= index < len(notes):
            return
        keep = []
        for att in notes[index].get("attachments", []):
            if att.get("id") == att_id:
                self._unlink_attachment(att)
            else:
                keep.append(att)
        notes[index]["attachments"] = keep
        self._write()

    def snapshots(self, iid: str) -> list:
        return list(self.items.get(iid, {}).get("snapshots", []))

    def add_snapshot(self, iid: str, snap: dict):
        it = self.items.get(iid)
        if not it or it["type"] != "site":
            raise KeyError(iid)
        it.setdefault("snapshots", []).append(snap)
        del it["snapshots"][:-100]                       # on garde les 100 dernières visites
        self._write()

    def delete_snapshot(self, iid: str, index: int):
        lst = self.items[iid].get("snapshots", [])
        if 0 <= index < len(lst):
            lst.pop(index)
            self._write()

    def last_snapshot(self, iid: Optional[str]) -> Optional[dict]:
        snaps = self.snapshots(iid) if iid else []
        return snaps[-1] if snaps else None

    # ------------------------------------- journal de session persistant (survit à la fermeture)
    SESSION_MAX_LINES = 5000
    SESSION_KEEP_LINES = 3000

    def session_file(self, iid: str) -> Path:
        return self.dir / "sessions" / f"{iid}.jsonl"

    def append_session(self, iid: str, events: list):
        """Ajoute des événements (dicts) à la fin du journal de session du site."""
        if not events or iid not in self.items:
            return
        f = self.session_file(iid)
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            with open(f, "a", encoding="utf-8") as fh:
                for e in events:
                    fh.write(json.dumps(e, ensure_ascii=False) + "\n")
            lines = f.read_text(encoding="utf-8").splitlines()
            if len(lines) > self.SESSION_MAX_LINES:
                f.write_text("\n".join(lines[-self.SESSION_KEEP_LINES:]) + "\n", encoding="utf-8")
        except OSError:
            pass

    def load_session(self, iid: Optional[str], limit: int = 500) -> list:
        """Derniers événements enregistrés (du plus ancien au plus récent). Les lignes illisibles sont ignorées."""
        if not iid:
            return []
        try:
            lines = self.session_file(iid).read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        out = []
        for ln in lines[-limit:]:
            try:
                d = json.loads(ln)
                if isinstance(d, dict) and "when" in d and "text" in d:
                    out.append(d)
            except ValueError:
                continue
        return out

    def clear_session(self, iid: str):
        try:
            self.session_file(iid).unlink(missing_ok=True)
        except OSError:
            pass

    # ------------------------------------------------- sauvegardes automatiques (une par jour)
    @property
    def backups_dir(self) -> Path:
        return self.dir / "sauvegardes"

    def list_backups(self) -> list:
        """Sauvegardes automatiques, de la plus récente à la plus ancienne."""
        if not self.backups_dir.is_dir():
            return []
        return sorted(self.backups_dir.glob("profils-*.json"), reverse=True)

    def auto_backup(self, keep: int = 14, today: Optional[datetime] = None) -> Optional[Path]:
        """Copie la base dans « sauvegardes/ » au plus une fois par jour; garde les `keep` dernières.
        Retourne le fichier créé, ou None (rien à sauvegarder, déjà fait aujourd'hui ou erreur)."""
        if not self.items or not self.path.is_file():
            return None
        day = (today or datetime.now()).strftime("%Y%m%d")
        target = self.backups_dir / f"profils-{day}.json"
        try:
            if target.exists():
                return None
            self.backups_dir.mkdir(parents=True, exist_ok=True)
            target.write_bytes(self.path.read_bytes())
            for old in self.list_backups()[keep:]:
                old.unlink(missing_ok=True)
        except OSError:
            return None
        return target

    # ---------------------------------------------------------- sauvegarde complète
    def export_all(self, path) -> int:
        """Copie de toute la base (clients, dossiers, historiques) vers un fichier.
        Extension .zip: base + pièces jointes (sauvegarde complète). Autre extension: base seule, en .json."""
        path = Path(path)
        if path.suffix.lower() == ".zip":
            import zipfile
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("profils.json", json.dumps(self._data, ensure_ascii=False, indent=2))
                for it in self.items.values():
                    for note in it.get("interventions", []):
                        for att in note.get("attachments", []):
                            try:
                                f = self.attachment_path(att)
                            except ValueError:
                                continue
                            if f.is_file():
                                z.write(f, f"pieces_jointes/{att['file']}")
        else:
            path.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")
        return len(self.site_ids())

    def import_all(self, path) -> int:
        """Ajoute le contenu d'une sauvegarde (.json ou .zip) dans un nouveau dossier « Restauré le … »
        (rien n'est écrasé)."""
        import zipfile
        path = Path(path)
        zf = None
        try:
            if path.suffix.lower() == ".zip":
                zf = zipfile.ZipFile(path)
                d = json.loads(zf.read("profils.json").decode("utf-8"))
            else:
                d = json.loads(path.read_text(encoding="utf-8"))
        except (KeyError, ValueError, OSError, zipfile.BadZipFile):
            if zf:
                zf.close()
            raise ValueError("Ce fichier n'est pas une sauvegarde de DNET Tool")
        try:
            if not isinstance(d, dict) or not isinstance(d.get("items"), dict):
                raise ValueError("Ce fichier n'est pas une sauvegarde de DNET Tool")
            mapping = {old: self._new_id() for old in d["items"]}
            root = self.create_folder(f"Restauré le {datetime.now():%Y-%m-%d %H:%M}")
            n = 0
            for old, it in d["items"].items():
                if not isinstance(it, dict) or it.get("type") not in ("folder", "site"):
                    continue
                new = dict(it)
                new["id"] = mapping[old]
                parent = it.get("parent")
                new["parent"] = mapping.get(parent) if parent in mapping else root
                if it["type"] == "site":
                    new["interventions"] = self._restore_attachments(it.get("interventions", []), new["id"], zf)
                self.items[new["id"]] = new
                n += it["type"] == "site"
            self._write()
            return n
        finally:
            if zf:
                zf.close()

    def _restore_attachments(self, notes: list, new_iid: str, zf) -> list:
        """Recopie les pièces jointes d'une sauvegarde .zip sous le nouveau site; sans .zip, elles sont retirées."""
        out = []
        for note in notes:
            if not isinstance(note, dict):
                continue
            note = dict(note)
            kept = []
            for att in note.get("attachments", []) or []:
                try:
                    rel = self.safe_relative(att["file"])
                    if zf is None:
                        continue
                    data = zf.read(f"pieces_jointes/{rel.as_posix()}")
                except (KeyError, ValueError, OSError):
                    continue
                dest_dir = self.attachments_dir / new_iid
                dest_dir.mkdir(parents=True, exist_ok=True)
                (dest_dir / rel.name).write_bytes(data)
                kept.append(dict(att, file=f"{new_iid}/{rel.name}"))
            if kept:
                note["attachments"] = kept
            else:
                note.pop("attachments", None)
            out.append(note)
        return out

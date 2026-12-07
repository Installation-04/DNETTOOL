"""Lecture minimale d'un fichier EDS (Electronic Data Sheet) pour pré-remplir un noeud.

Seule la section [Device] est lue (VendName, ProdTypeStr, ProdName, Catalog, MajRev, MinRev):
c'est de l'information d'identification, pas de configuration. Le format est de type INI;
une entrée se termine par « ; », les commentaires commencent par « $ » et les chaînes sont
entre guillemets (une entrée peut s'étendre sur plusieurs lignes).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

MAX_BYTES = 2 * 1024 * 1024


@dataclass
class EdsDevice:
    vendor: str = ""
    type_str: str = ""
    product: str = ""
    catalog: str = ""
    revision: str = ""

    @property
    def name(self) -> str:
        return self.product or self.catalog

    @property
    def description(self) -> str:
        parts = [self.catalog if self.catalog and self.catalog != self.product else "", self.vendor, self.type_str]
        text = ", ".join(p for p in parts if p)
        return f"{text} (rév. {self.revision})" if text and self.revision else text


def _read(path: Path) -> str:
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Fichier EDS trop gros (plus de 2 Mo).")
    data = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _entries(text: str) -> dict:
    """{section: {clé en minuscules: valeur}} — entrées terminées par « ; » hors guillemets."""
    out: dict = {}
    section, buf, quoted = "", "", False
    for raw in text.splitlines():
        line = raw if quoted else raw.strip()
        if not quoted:
            if line.startswith("$") or not line:
                continue
            m = re.match(r"^\[(.+?)\]", line)
            if m and not buf:
                section = m.group(1).strip().lower()
                out.setdefault(section, {})
                continue
        for ch in line:
            if ch == '"':
                quoted = not quoted
            if ch == ";" and not quoted:
                key, sep, val = buf.partition("=")
                if sep:
                    out.setdefault(section, {})[key.strip().lower()] = val.strip().strip('"').strip()
                buf = ""
            else:
                buf += ch
        if quoted:
            buf += "\n"
    return out


def parse_eds(path) -> EdsDevice:
    """Lit un .eds; lève ValueError si la section [Device] est absente ou vide."""
    try:
        sections = _entries(_read(Path(path)))
    except OSError as e:
        raise ValueError(f"Lecture impossible: {e}") from e
    dev = sections.get("device")
    if not dev:
        raise ValueError("Pas de section [Device]: ce n'est pas un fichier EDS valide.")
    one = lambda k: " ".join(dev.get(k, "").split())  # noqa: E731
    maj, mino = one("majrev"), one("minrev")
    d = EdsDevice(one("vendname"), one("prodtypestr"), one("prodname"), one("catalog"),
                  f"{maj}.{mino}" if maj and mino else maj)
    if not (d.name or d.vendor):
        raise ValueError("La section [Device] ne contient ni ProdName ni Catalog.")
    return d


def merge_into_entries(text: str, mac: int, dev: EdsDevice) -> str:
    """Ajoute/complète la ligne « mac = nom | description » sans écraser ce qui est déjà saisi."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^\s*(\d{1,2})\s*[=:;,\t ]\s*(.*)$", line)
        if m and int(m.group(1)) == mac:
            name, _, desc = m.group(2).partition("|")
            name = name.strip() or dev.name
            desc = desc.strip() or dev.description
            lines[i] = f"{mac} = {name}" + (f" | {desc}" if desc else "")
            break
    else:
        lines.append(f"{mac} = {dev.name}" + (f" | {dev.description}" if dev.description else ""))
    return "\n".join(lines)

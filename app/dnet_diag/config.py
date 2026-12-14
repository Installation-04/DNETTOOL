"""Configuration client (JSON)."""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


# Chemins du scanner lus par l'outil (relatifs au module, ex. Local:1:<chemin>); surchargeables par site
# quand le module/la version de Logix du client les nomme autrement (clé « scanner_tags » du fichier de réglages).
SCANNER_TAG_DEFAULTS = {
    "dev_status": "I.Status.DeviceStatus",
    "scanner_address": "I.Status.ScannerAddress",
    "scanner_status": "I.Status.ScannerStatus",
    "scrolling_address": "I.Status.ScrollingDeviceAddress",
    "scrolling_status": "I.Status.ScrollingDeviceStatus",
    "status_register": "I.StatusRegister",
}
_TAG_PATH_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*|\[\d{1,3}\])*$")


def clean_scanner_tags(raw) -> dict:
    """Garde seulement les clés connues et les chemins de tag valides (jamais d'espace, de « { » ni de « : »)."""
    out = {}
    for k, v in (raw or {}).items():
        v = str(v).strip()
        if k in SCANNER_TAG_DEFAULTS and v and v != SCANNER_TAG_DEFAULTS[k] and _TAG_PATH_RE.match(v):
            out[k] = v
    return out


@dataclass
class Config:
    client: str = ""
    site: str = ""
    plc_ip: str = ""
    cpu_slot: Optional[int] = None      # None = IP seule (CompactLogix); entier = IP/slot (ControlLogix)
    scanner: str = "Local:1"
    program_scope: Optional[str] = None  # None = tags de contrôleur; sinon nom du programme
    poll_ms: int = 1000
    write_enabled: bool = True          # reset des compteurs disponible par défaut (toujours confirmé à l'écran)
    noeuds: dict = field(default_factory=dict)
    noeuds_scan_list: Optional[list] = None
    path: Optional[Path] = None
    noeuds_desc: dict = field(default_factory=dict)   # MAC -> description / équipement (texte libre)
    notes: str = ""                                    # notes sur le site (texte libre)
    keep_awake: bool = True                             # empêcher la veille du PC pendant la connexion (Windows)
    # Liaison série DF1 (RS-232 / adaptateur USB-série) au lieu d'EtherNet/IP
    comm: str = "ethernet"              # "ethernet" | "serial"
    serial_port: str = ""               # ex. "COM3" ou "/dev/ttyUSB0"
    baud: int = 19200
    parity: str = "N"                   # N / E / O
    stop_bits: int = 1
    df1_crc: bool = False               # False = BCC (défaut Logix), True = CRC
    df1_dst: int = 1
    df1_src: int = 0
    scanner_tags: dict = field(default_factory=dict)    # surcharges des chemins du scanner (voir SCANNER_TAG_DEFAULTS)

    @property
    def is_serial(self) -> bool:
        return self.comm == "serial"

    # ---- noms de tags -------------------------------------------------------
    def tag(self, name: str) -> str:
        """Nom complet d'un tag du standard (contrôleur ou programme)."""
        if self.program_scope:
            return f"Program:{self.program_scope}.{name}"
        return name

    def scanner_tag(self, suffix: str) -> str:
        """Tag de module du scanner, toujours au scope contrôleur: Local:1:I.Status..."""
        return f"{self.scanner}:{suffix}"

    def scanner_path(self, key: str) -> str:
        """Chemin (sans le nom du module) d'un tag du scanner, avec la surcharge du site s'il y en a une."""
        return self.scanner_tags.get(key) or SCANNER_TAG_DEFAULTS[key]

    def comm_path(self, ip: Optional[str] = None) -> str:
        ip = (ip or self.plc_ip).strip()
        if self.cpu_slot is None:
            return ip
        return f"{ip}/{int(self.cpu_slot)}"

    def node_name(self, mac: int) -> str:
        return self.noeuds.get(str(mac), "")

    def node_desc(self, mac: int) -> str:
        return self.noeuds_desc.get(str(mac), "")


def _comm(v) -> str:
    v = str(v).strip().lower()
    if v not in ("ethernet", "serial"):
        raise ValueError(f'"comm" doit être "ethernet" ou "serial" (reçu: {v!r})')
    return v


def _parity(v) -> str:
    v = str(v).strip().upper()[:1] or "N"
    if v not in ("N", "E", "O"):
        raise ValueError('"parity" doit être N, E ou O')
    return v


def parse_node_names(text: str) -> dict:
    """Une ligne par noeud: « 16 = VFD convoyeur 2 » (aussi « 16: nom » ou « 16 nom »)."""
    names = {}
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^(\d{1,2})\s*[=:;,\t ]\s*(.*)$", line)
        if not m:
            raise ValueError(f"Ligne {n}: « {line} » — écrire le numéro puis le nom (ex. 16 = VFD convoyeur 2)")
        mac = int(m.group(1))
        if not 0 <= mac <= 63:
            raise ValueError(f"Ligne {n}: adresse {mac} hors de 0 à 63")
        if m.group(2).strip():
            names[str(mac)] = m.group(2).strip()
    return names


NEWLINE_MARK = " ⏎ "


def parse_node_entries(text: str) -> tuple:
    """Une ligne par noeud: « 16 = Nom | description / équipement ». Retourne (noms, descriptions)."""
    names, descs = {}, {}
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^(\d{1,2})\s*[=:;,\t ]\s*(.*)$", line)
        if not m:
            raise ValueError(f"Ligne {n}: « {line} » — écrire le numéro puis le nom (ex. 16 = VFD convoyeur 2 | PowerFlex 525)")
        mac = int(m.group(1))
        if not 0 <= mac <= 63:
            raise ValueError(f"Ligne {n}: adresse {mac} hors de 0 à 63")
        name, _, desc = m.group(2).partition("|")
        if name.strip():
            names[str(mac)] = name.strip()
        if desc.strip():
            descs[str(mac)] = desc.strip().replace(NEWLINE_MARK.strip(), "\n")
    return names, descs


def format_node_entries(names: dict, descs: dict) -> str:
    macs = sorted({int(k) for k in names} | {int(k) for k in descs})
    lines = []
    for m in macs:
        line = f"{m} = {names.get(str(m), '')}"
        if descs.get(str(m)):
            line += " | " + descs[str(m)].replace("\n", NEWLINE_MARK)
        lines.append(line)
    return "\n".join(lines)


def parse_scan_list(text: str) -> Optional[list]:
    """« 3, 16, 20-24 » -> [3, 16, 20, 21, 22, 23, 24]; vide -> None (affichage automatique)."""
    text = text.strip()
    if not text:
        return None
    out = set()
    for part in re.split(r"[,;\s]+", text):
        if not part:
            continue
        m = re.fullmatch(r"(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?", part)
        if not m:
            raise ValueError(f"« {part} » n'est pas une adresse ou une plage (ex. 3, 16, 20-24)")
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else a
        if not (0 <= a <= 63 and 0 <= b <= 63 and a <= b):
            raise ValueError(f"Plage invalide: {part} (adresses de 0 à 63)")
        out.update(range(a, b + 1))
    return sorted(out)


def format_scan_list(values: Optional[list]) -> str:
    if not values:
        return ""
    out, start, prev = [], None, None
    for v in sorted(values):
        if start is None:
            start = prev = v
        elif v == prev + 1:
            prev = v
        else:
            out.append(str(start) if start == prev else f"{start}-{prev}")
            start = prev = v
    out.append(str(start) if start == prev else f"{start}-{prev}")
    return ", ".join(out)


def default_config_path() -> Path:
    """Où enregistrer config.json par défaut: à côté de l'exécutable (le même endroit que celui lu au démarrage)."""
    base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path.cwd()
    return base / "config.json"


def config_to_dict(cfg: Config) -> dict:
    return {
        "client": cfg.client, "site": cfg.site, "plc_ip": cfg.plc_ip, "cpu_slot": cfg.cpu_slot,
        "scanner": cfg.scanner, "program_scope": cfg.program_scope, "poll_ms": cfg.poll_ms,
        "write_enabled": cfg.write_enabled, "noeuds": dict(cfg.noeuds), "noeuds_scan_list": cfg.noeuds_scan_list,
        "comm": cfg.comm, "serial_port": cfg.serial_port, "baud": cfg.baud, "parity": cfg.parity,
        "stop_bits": cfg.stop_bits, "df1_crc": cfg.df1_crc, "df1_dst": cfg.df1_dst, "df1_src": cfg.df1_src,
        "noeuds_desc": dict(cfg.noeuds_desc), "notes": cfg.notes, "keep_awake": cfg.keep_awake,
        "scanner_tags": dict(cfg.scanner_tags),
    }


def save_config(cfg: Config, path=None) -> Path:
    """Écrit la config en JSON (export). Si le fichier existe, les clés inconnues (ex. « _aide ») sont conservées."""
    p = Path(path or cfg.path or default_config_path())
    data = {}
    if p.is_file():
        try:
            data = json.loads(p.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            data = {}
    data.update(config_to_dict(cfg))
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    cfg.path = p
    return p


def load_config(path) -> Config:
    p = Path(path)
    with open(p, encoding="utf-8-sig") as f:
        d = json.load(f)
    return config_from_dict(d, p)


def config_from_dict(d: dict, p: Optional[Path] = None) -> Config:
    slot = d.get("cpu_slot", None)
    scan = d.get("noeuds_scan_list")
    cfg = Config(
        client=str(d.get("client", "")),
        site=str(d.get("site", "")),
        plc_ip=str(d.get("plc_ip", "")),
        cpu_slot=None if slot in (None, "") else int(slot),
        scanner=str(d.get("scanner", "Local:1")) or "Local:1",
        program_scope=d.get("program_scope") or None,
        poll_ms=max(200, int(d.get("poll_ms", 1000))),
        write_enabled=d.get("write_enabled", True) is True,   # absent = disponible; sinon strictement true
        noeuds={str(k): str(v) for k, v in (d.get("noeuds") or {}).items()},
        noeuds_scan_list=[int(x) for x in scan] if scan else None,
        path=p,
        comm=_comm(d.get("comm", "ethernet")),
        serial_port=str(d.get("serial_port", "") or ""),
        baud=int(d.get("baud", 19200)),
        parity=_parity(d.get("parity", "N")),
        stop_bits=1 if int(d.get("stop_bits", 1)) != 2 else 2,
        df1_crc=d.get("df1_crc") is True,
        df1_dst=int(d.get("df1_dst", 1)) & 0xFF,
        df1_src=int(d.get("df1_src", 0)) & 0xFF,
        noeuds_desc={str(k): str(v) for k, v in (d.get("noeuds_desc") or {}).items()},
        notes=str(d.get("notes", "") or ""),
        keep_awake=d.get("keep_awake", True) is not False,
        scanner_tags=clean_scanner_tags(d.get("scanner_tags") if isinstance(d.get("scanner_tags"), dict) else None),
    )
    return cfg

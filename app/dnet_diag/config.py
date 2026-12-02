"""Configuration client (JSON)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class Config:
    client: str = ""
    site: str = ""
    plc_ip: str = ""
    cpu_slot: Optional[int] = None      # None = IP seule (CompactLogix); entier = IP/slot (ControlLogix)
    scanner: str = "Local:1"
    program_scope: Optional[str] = None  # None = tags de contrôleur; sinon nom du programme
    poll_ms: int = 1000
    write_enabled: bool = False
    noeuds: dict = field(default_factory=dict)
    noeuds_scan_list: Optional[list] = None
    path: Optional[Path] = None
    # Liaison série DF1 (RS-232 / adaptateur USB-série) au lieu d'EtherNet/IP
    comm: str = "ethernet"              # "ethernet" | "serial"
    serial_port: str = ""               # ex. "COM3" ou "/dev/ttyUSB0"
    baud: int = 19200
    parity: str = "N"                   # N / E / O
    stop_bits: int = 1
    df1_crc: bool = False               # False = BCC (défaut Logix), True = CRC
    df1_dst: int = 1
    df1_src: int = 0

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

    def comm_path(self, ip: Optional[str] = None) -> str:
        ip = (ip or self.plc_ip).strip()
        if self.cpu_slot is None:
            return ip
        return f"{ip}/{int(self.cpu_slot)}"

    def node_name(self, mac: int) -> str:
        return self.noeuds.get(str(mac), "")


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


def load_config(path) -> Config:
    p = Path(path)
    with open(p, encoding="utf-8-sig") as f:
        d = json.load(f)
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
        write_enabled=d.get("write_enabled") is True,   # strictement true, jamais "truthy"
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
    )
    return cfg

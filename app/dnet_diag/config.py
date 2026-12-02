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
    )
    return cfg

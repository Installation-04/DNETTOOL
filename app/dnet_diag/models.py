"""Structures de données échangées entre la source (PLC ou démo) et l'UI."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

NODE_COUNT = 64
LOG_SIZE = 20

# Ordre d'affichage des bits de {scanner}:I.StatusRegister
STATUS_BITS = ["Run", "Fault", "DisableNetwork", "DeviceFailure",
               "Autoverify", "CommFailure", "DupNodeFail", "DnetPowerDetect"]


@dataclass
class RawEvent:
    """Une entrée brute du journal DNET_Log (type DNET_Event)."""
    node: int = 0
    code: int = 0
    active: bool = False
    time_on: list = field(default_factory=lambda: [0] * 7)
    time_off: list = field(default_factory=lambda: [0] * 7)


@dataclass
class Snapshot:
    """Résultat d'un cycle de lecture. Les champs à None n'ont pas pu être lus."""
    connected: bool = False
    error: str = ""
    latency_ms: Optional[float] = None
    std_version: Optional[int] = None
    any_fault: Optional[bool] = None
    counts: Optional[list] = None            # DNET_Count[64]
    log: Optional[list] = None               # list[RawEvent] (DNET_Log[20])
    log_idx: Optional[int] = None
    now: Optional[list] = None               # DNET_Now[7] (heure de l'automate)
    status_register: dict = field(default_factory=dict)   # nom du bit -> bool
    device_status: Optional[list] = None     # I.Status.DeviceStatus[64]
    scanner_address: Optional[int] = None
    scanner_status: Optional[int] = None
    scrolling_address: Optional[int] = None
    scrolling_status: Optional[int] = None
    missing: list = field(default_factory=list)  # tags introuvables dans l'automate

    @property
    def standard_installed(self) -> bool:
        """Vrai si les tags du standard DNET_* ont été lus."""
        return self.std_version is not None and not any(
            m.startswith("DNET_") or ".DNET_" in m for m in self.missing)

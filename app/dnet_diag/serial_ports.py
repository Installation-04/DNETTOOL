"""Détection des ports série (COM) disponibles, pour les proposer dans une liste au lieu de les faire taper."""
from __future__ import annotations

import re
from dataclasses import dataclass

SEPARATOR = " — "


@dataclass(frozen=True)
class PortInfo:
    device: str            # "COM3", "/dev/ttyUSB0"
    description: str       # "USB Serial Port (COM3)", "Prolific USB-to-Serial"…

    @property
    def label(self) -> str:
        """Texte affiché dans la liste: « COM3 — USB Serial Port »."""
        desc = re.sub(r"\s*\(%s\)\s*$" % re.escape(self.device), "", (self.description or "").strip())
        if desc and desc.lower() not in ("n/a", self.device.lower()):
            return f"{self.device}{SEPARATOR}{desc}"
        return self.device


def _natural_key(device: str):
    """COM2 avant COM10 (tri naturel)."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", device)]


def list_ports() -> list:
    """Ports série présents sur ce poste, triés (COM2 avant COM10). Liste vide si pyserial ou le système
    ne les énumère pas: l'utilisateur peut toujours taper le nom du port."""
    try:
        from serial.tools import list_ports as lp
        found = [PortInfo(p.device, p.description or "") for p in lp.comports() if p.device]
    except Exception:
        return []
    return sorted(found, key=lambda p: _natural_key(p.device))


def device_from_text(text: str) -> str:
    """Nom du port à partir de ce que contient la liste: « COM3 — USB Serial Port » → « COM3 »."""
    text = (text or "").strip()
    return text.split(SEPARATOR, 1)[0].strip() if SEPARATOR in text else text


def labels(ports=None) -> list:
    return [p.label for p in (list_ports() if ports is None else ports)]

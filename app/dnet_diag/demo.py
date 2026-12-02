"""Source de données simulées (--demo): aucun automate requis."""
from __future__ import annotations

import random
import time
from datetime import datetime, timedelta
from typing import Optional

from . import SUPPORTED_STD_VERSION
from .config import Config
from .models import LOG_SIZE, NODE_COUNT, RawEvent, Snapshot


def to_dint7(dt: Optional[datetime]) -> list:
    if dt is None:
        return [0] * 7
    return [dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second, dt.microsecond]


def demo_config() -> Config:
    return Config(
        client="Client démo", site="Ligne 2 / Local électrique", plc_ip="192.168.1.10",
        scanner="Local:1", poll_ms=1000, write_enabled=True,
        noeuds={"3": "Station I/O A", "5": "Station I/O B", "9": "Capteur laser palettiseur",
                "12": "Îlot de valves", "16": "VFD convoyeur 2"},
        noeuds_scan_list=[3, 5, 9, 12, 16])


class DemoSource:
    """Imite PLCSource: connect() / read() / write() / close()."""

    is_demo = True

    def __init__(self, cfg: Optional[Config] = None):
        self.cfg = cfg or demo_config()
        self.connected = False
        self._t0 = datetime.now()
        # Heure de l'automate = heure du PC + petit décalage (pour montrer qu'on utilise l'heure du PLC)
        self._offset = timedelta(seconds=-37)
        self._counts = [0] * NODE_COUNT
        for n, c in {3: 2, 5: 1, 9: 3, 12: 0, 16: 7}.items():
            self._counts[n] = c
        self._log = self._make_log()

    def _plc_now(self) -> datetime:
        return datetime.now() + self._offset

    def _make_log(self) -> list:
        now = self._t0 + self._offset
        log = [RawEvent() for _ in range(LOG_SIZE)]

        def put(slot, node, code, ago_on_s, dur_s):
            on = now - timedelta(seconds=ago_on_s)
            off = on + timedelta(seconds=dur_s) if dur_s is not None else None
            log[slot] = RawEvent(node=node, code=code, active=dur_s is None,
                                 time_on=to_dint7(on), time_off=to_dint7(off))

        # Journal circulaire: LogIdx = 4. Des entrées jamais écrites restent à 0.
        put(1, 9, 72, 3 * 86400 + 7200, 4)
        put(2, 3, 72, 26 * 3600, 95)
        put(3, 16, 78, 5 * 3600 + 420, 1260)
        put(4, 16, 78, 17 * 60 + 12, None)       # noeud 16, code 78, ACTIF depuis ~17 min
        self._log_idx = 4
        return log

    # -- interface commune -----------------------------------------------------
    def connect(self):
        time.sleep(0.15)
        self.connected = True

    def close(self):
        self.connected = False

    def read(self) -> Snapshot:
        t = time.monotonic()
        time.sleep(0.01 + random.random() * 0.02)
        ds = [0] * NODE_COUNT
        ds[1] = 1                       # adresse du scanner
        for n in (3, 5, 9, 12):
            ds[n] = n
        ds[16] = 78
        any_fault = ds[16] >= 65
        return Snapshot(
            connected=True,
            latency_ms=(time.monotonic() - t) * 1000,
            std_version=SUPPORTED_STD_VERSION,
            any_fault=any_fault,
            counts=list(self._counts),
            log=list(self._log),
            log_idx=self._log_idx,
            now=to_dint7(self._plc_now()),
            status_register={"Run": True, "Fault": False, "DisableNetwork": False,
                             "DeviceFailure": True, "Autoverify": False,
                             "CommFailure": False, "DupNodeFail": False,
                             "DnetPowerDetect": False},
            device_status=ds,
            scanner_address=1, scanner_status=1,
            scrolling_address=16, scrolling_status=78,
        )

    def write(self, tag_name: str, value) -> str:
        """Écriture simulée: seul DNET_ResetCmd est reconnu."""
        if tag_name.split(".")[-1] != "DNET_ResetCmd":
            raise ValueError(f"Écriture refusée: {tag_name}")
        self._counts = [0] * NODE_COUNT
        return "Compteurs remis à zéro (simulation)"

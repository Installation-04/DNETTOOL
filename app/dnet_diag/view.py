"""Modèle de vue: tout ce que l'UI et les exports affichent, calculé une fois par snapshot."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from . import SUPPORTED_STD_VERSION
from .codes import CodeBook
from .config import Config
from .decoders import (build_node_rows, decode_journal, derive_any_fault, faulted_rows,
                       plc_now, scanner_state)
from .models import Snapshot


@dataclass
class ViewModel:
    snap: Snapshot
    cfg: Config
    book: CodeBook
    plc_now: Optional[datetime]
    events: list
    rows: list
    any_fault: Optional[bool]
    scanner_key: str
    scanner_label: str
    notices: list = field(default_factory=list)   # [(niveau 'info'|'warn'|'err', texte)]
    standard_ok: bool = False
    stale: bool = False                           # données périmées (connexion perdue)

    @property
    def faulted(self) -> list:
        return faulted_rows(self.rows)


def build_view(snap: Snapshot, cfg: Config, book: CodeBook) -> ViewModel:
    now = plc_now(snap)
    events = decode_journal(snap.log, snap.log_idx, now)
    rows = build_node_rows(snap, cfg.noeuds, cfg.noeuds_scan_list, book, events)
    skey, slabel = scanner_state(snap)
    vm = ViewModel(snap, cfg, book, now, events, rows, derive_any_fault(snap), skey, slabel)

    if not snap.connected:
        return vm

    dn_missing = [m for m in snap.missing if "DNET_" in m]
    sc_missing = [m for m in snap.missing if "DNET_" not in m]
    if dn_missing:
        vm.notices.append(("warn",
            "Standard DNET non installé dans l'automate (tags absents: "
            + ", ".join(dn_missing[:4]) + (" …" if len(dn_missing) > 4 else "")
            + "). Seul l'état du scanner est affiché. Voir docs/STANDARD.md."))
    elif snap.std_version is None:
        vm.notices.append(("warn", "DNET_StdVersion illisible."))
    elif snap.std_version < 1:
        vm.notices.append(("warn", "DNET_StdVersion = 0: valeur non initialisée dans l'automate "
                           "(mettre 1)."))
    elif snap.std_version > SUPPORTED_STD_VERSION:
        vm.notices.append(("warn",
            f"Le standard installé est en version {snap.std_version}, plus récente que celle "
            f"supportée par l'outil ({SUPPORTED_STD_VERSION}). Mettre l'outil à jour."))
    vm.standard_ok = not dn_missing and snap.std_version is not None and \
        1 <= snap.std_version <= SUPPORTED_STD_VERSION

    if sc_missing:
        vm.notices.append(("err",
            "Tags du scanner introuvables: " + ", ".join(sc_missing[:3])
            + (" …" if len(sc_missing) > 3 else "")
            + f". Vérifier le champ \"scanner\" de la config (actuel: {cfg.scanner})."))
    return vm

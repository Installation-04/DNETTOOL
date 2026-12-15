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
from .i18n import tr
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
    core_missing: list = field(default_factory=list)   # tags DNET_* absents, hors DNET_StdVersion
    stale: bool = False                           # données périmées (connexion perdue)

    @property
    def faulted(self) -> list:
        return faulted_rows(self.rows)


def build_view(snap: Snapshot, cfg: Config, book: CodeBook) -> ViewModel:
    now = plc_now(snap)
    events = decode_journal(snap.log, snap.log_idx, now)
    rows = build_node_rows(snap, cfg.noeuds, cfg.noeuds_scan_list, book, events, cfg.noeuds_desc)
    skey, slabel = scanner_state(snap)
    vm = ViewModel(snap, cfg, book, now, events, rows, derive_any_fault(snap), skey, slabel)

    if not snap.connected:
        return vm

    dn_missing = [m for m in snap.missing if "DNET_" in m]
    sc_missing = [m for m in snap.missing if "DNET_" not in m]
    # Seul DNET_StdVersion manque: le standard est installé et lisible, il manque juste la version.
    core_missing = [m for m in dn_missing if not m.endswith("DNET_StdVersion")]
    version_missing = len(core_missing) != len(dn_missing)
    vm.core_missing = core_missing
    if core_missing:
        vm.notices.append(("warn",
            tr("Standard DNET non installé dans l'automate (tags absents: {tags}). "
               "Seul l'état du scanner est affiché. Voir le guide PDF "
               "(Aide ▸ Guide d'installation du standard automate).").format(
                tags=", ".join(core_missing[:4]) + (" …" if len(core_missing) > 4 else ""))))
    elif version_missing:
        vm.notices.append(("warn",
            tr("Le tag DNET_StdVersion est absent de l'automate; les autres tags du standard sont "
               "lus normalement. Créer DNET_StdVersion (DINT) = 1 au même endroit que les autres "
               "tags (guide PDF d'installation, étape 3).")))
    elif snap.std_version is None:
        vm.notices.append(("warn", tr("DNET_StdVersion illisible.")))
    elif snap.std_version < 1:
        vm.notices.append(("warn", tr("DNET_StdVersion = 0: valeur non initialisée dans "
                                      "l'automate (mettre 1).")))
    elif snap.std_version > SUPPORTED_STD_VERSION:
        vm.notices.append(("warn",
            tr("Le standard installé est en version {v}, plus récente que celle supportée par "
               "l'outil ({max}). Mettre l'outil à jour.").format(
                v=snap.std_version, max=SUPPORTED_STD_VERSION)))
    vm.standard_ok = not core_missing and (version_missing or (
        snap.std_version is not None and 1 <= snap.std_version <= SUPPORTED_STD_VERSION))

    if sc_missing:
        vm.notices.append(("err",
            tr("Tags du scanner introuvables: {tags}. Vérifier le champ \"scanner\" de la config "
               "(actuel: {scanner}).").format(
                tags=", ".join(sc_missing[:3]) + (" …" if len(sc_missing) > 3 else ""),
                scanner=cfg.scanner)))
    return vm

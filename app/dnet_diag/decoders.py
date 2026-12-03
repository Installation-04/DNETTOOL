"""Décodeurs purs (sans I/O): heures, journal circulaire, états des noeuds et du scanner."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from .codes import CodeBook, CodeInfo
from .models import LOG_SIZE, NODE_COUNT, RawEvent, Snapshot

# --------------------------------------------------------------------------- heure


def is_blank_time(arr) -> bool:
    """Vrai si le DINT[7] n'a jamais été écrit (tout à 0) ou est absent."""
    return arr is None or all(int(x) == 0 for x in arr)


def decode_datetime(arr) -> Optional[datetime]:
    """DINT[7] (année, mois, jour, heure, min, sec, µs) -> datetime, ou None si invalide/vide."""
    if arr is None or is_blank_time(arr):
        return None
    vals = [int(x) for x in arr][:7]
    vals += [0] * (7 - len(vals))
    y, mo, d, h, mi, s, us = vals
    try:
        return datetime(y, mo, d, h, mi, s, us)
    except ValueError:
        return None


def format_dt(dt: Optional[datetime], with_seconds: bool = True) -> str:
    if dt is None:
        return "—"
    txt = dt.strftime("%Y-%m-%d %H:%M:%S" if with_seconds else "%Y-%m-%d %H:%M")
    return txt + " (?)" if clock_suspect(dt) else txt


def format_duration(td: Optional[timedelta]) -> str:
    """Durée lisible: '12 s', '5 min 03 s', '2 h 05 min', '3 j 04 h'."""
    if td is None:
        return "—"
    total = int(td.total_seconds())
    if total < 0:
        return "—"
    j, rem = divmod(total, 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    if j:
        return f"{j} j {h:02d} h"
    if h:
        return f"{h} h {m:02d} min"
    if m:
        return f"{m} min {s:02d} s"
    return f"{s} s"


# ------------------------------------------------------------------------ journal

# Un automate dont l'horloge n'a jamais été réglée démarre à une date par défaut (ex. 1998-01-01).
# Une heure antérieure à cette année est jugée non fiable: on l'affiche telle quelle, marquée « ? »,
# et on ne calcule pas de durée (elle serait absurde, ex. 29 ans).
MIN_PLAUSIBLE_YEAR = 2000


def clock_suspect(dt: Optional[datetime]) -> bool:
    return dt is not None and dt.year < MIN_PLAUSIBLE_YEAR


@dataclass
class JournalEvent:
    slot: int                      # index dans DNET_Log
    node: int
    code: int
    active: bool
    time_on: Optional[datetime]
    time_off: Optional[datetime]   # None si active ou invalide
    duration: Optional[timedelta]
    clock_suspect: bool = False    # heure d'apparition ou de disparition non plausible (horloge non réglée)


def _event_duration(on, off, active, now):
    if on is None or clock_suspect(on) or clock_suspect(off):
        return None
    end = now if active else off
    if end is None:
        return None
    d = end - on
    return d if d >= timedelta(0) else None


def decode_journal(raw: Optional[list], log_idx: Optional[int],
                   now: Optional[datetime]) -> list:
    """Journal circulaire -> liste d'événements du plus récent au plus ancien.

    DNET_LogIdx pointe sur la dernière entrée écrite. Les entrées jamais
    écrites (TimeOn tout à 0) sont ignorées. TimeOff n'est lu que si Active = 0.
    Si l'index est invalide, on trie par heure d'apparition décroissante.
    """
    if not raw:
        return []
    n = len(raw)
    idx_ok = log_idx is not None and 0 <= int(log_idx) < n
    slots = [(int(log_idx) - k) % n for k in range(n)] if idx_ok else list(range(n))
    events = []
    for slot in slots:
        ev: RawEvent = raw[slot]
        if is_blank_time(ev.time_on):
            continue
        on = decode_datetime(ev.time_on)
        off = None if ev.active else decode_datetime(ev.time_off)
        events.append(JournalEvent(slot, int(ev.node), int(ev.code), bool(ev.active),
                                   on, off, _event_duration(on, off, bool(ev.active), now),
                                   clock_suspect=clock_suspect(on) or clock_suspect(off)))
    if not idx_ok:
        events.sort(key=lambda e: e.time_on or datetime.min, reverse=True)
    return events


def active_event_for_node(events: list, node: int) -> Optional[JournalEvent]:
    """Faute active la plus récente d'un noeud (events: du plus récent au plus ancien)."""
    for e in events:
        if e.node == node and e.active:
            return e
    return None


def parse_log_value(value) -> list:
    """Convertit la valeur pycomm3 de DNET_Log{20} (liste de dict) en RawEvent."""
    out = []
    for item in value:
        out.append(RawEvent(
            node=int(item.get("Node", 0)),
            code=int(item.get("Code", 0)),
            active=bool(item.get("Active", False)),
            time_on=[int(x) for x in item.get("TimeOn", [0] * 7)],
            time_off=[int(x) for x in item.get("TimeOff", [0] * 7)],
        ))
    return out


# --------------------------------------------------------------------------- noeuds


@dataclass
class NodeRow:
    mac: int
    nom: str
    code: Optional[int]
    info: CodeInfo
    etat: str                       # ok / info / avert / faute / inconnu
    count: Optional[int]
    active_event: Optional[JournalEvent]
    duration: Optional[timedelta]
    equip: str = ""                 # description / équipement saisi par l'utilisateur


ETAT_LABELS = {"ok": "OK", "info": "Info", "avert": "Avertissement",
               "faute": "EN DÉFAUT", "inconnu": "Inconnu"}


def plc_now(snap: Snapshot) -> Optional[datetime]:
    return decode_datetime(snap.now)


def node_ids_to_show(snap: Snapshot, scan_list: Optional[list], events: list) -> list:
    """Noeuds de noeuds_scan_list; sinon ceux dont le statut est ≠ 0 (hors scanner),
    ou qui ont des fautes comptées / au journal."""
    if scan_list:
        return sorted({int(n) for n in scan_list if 0 <= int(n) < NODE_COUNT})
    ids = set()
    ds = snap.device_status
    if ds:
        for i, c in enumerate(ds[:NODE_COUNT]):
            if int(c) != 0 and i != snap.scanner_address:
                ids.add(i)
    if snap.counts:
        ids |= {i for i, c in enumerate(snap.counts[:NODE_COUNT]) if int(c) > 0}
    ids |= {e.node for e in events if 0 <= e.node < NODE_COUNT}
    return sorted(ids)


def build_node_rows(snap: Snapshot, names: dict, scan_list: Optional[list],
                    book: CodeBook, events: list, descs: Optional[dict] = None) -> list:
    rows = []
    for mac in node_ids_to_show(snap, scan_list, events):
        code = int(snap.device_status[mac]) if snap.device_status and mac < len(snap.device_status) else None
        ev = active_event_for_node(events, mac)
        shown = code
        if ev is not None and (code is None or 0 <= code <= 63):
            shown = ev.code           # le scanner est déjà revenu à une valeur "normale"
        info = book.lookup(shown)
        etat = info.severite
        if ev is not None:
            etat = "faute"
        rows.append(NodeRow(
            mac=mac, nom=names.get(str(mac), ""), code=shown, info=info, etat=etat,
            count=int(snap.counts[mac]) if snap.counts and mac < len(snap.counts) else None,
            active_event=ev, duration=ev.duration if ev else None,
            equip=(descs or {}).get(str(mac), "")))
    return rows


# -------------------------------------------------------------------------- scanner


def derive_any_fault(snap: Snapshot) -> Optional[bool]:
    """DNET_AnyFault si lisible; sinon déduit de StatusRegister (standard non installé)."""
    if snap.any_fault is not None:
        return snap.any_fault
    r = snap.status_register
    if not r:
        return None
    return any(r.get(k, False) for k in ("Fault", "DeviceFailure", "CommFailure", "DupNodeFail"))


def scanner_state(snap: Snapshot) -> tuple:
    """(clé, libellé) : run / idle / faulted / disabled / inconnu."""
    r = snap.status_register
    code = snap.scanner_status
    if r:
        if r.get("DisableNetwork") or code == 90:
            return "disabled", "Disabled"
        if r.get("Fault") or code in (81, 97):
            return "faulted", "Faulted"
        if r.get("Run"):
            return "run", "Run"
        return "idle", "Idle"
    return {80: ("idle", "Idle"), 81: ("faulted", "Faulted"), 97: ("faulted", "Faulted"),
            90: ("disabled", "Disabled")}.get(code, ("inconnu", "Inconnu"))


# ----------------------------------------------------------------------- noeuds en défaut


def faulted_rows(rows: list) -> list:
    return [r for r in rows if r.etat == "faute"]

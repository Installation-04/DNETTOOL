"""Analyses calculées à partir d'un ViewModel: pistes de diagnostic, carte du réseau,
événements en direct (session) et statistiques par noeud. Sans I/O ni Tk: testable seul."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from .decoders import active_event_for_node, clock_suspect, format_duration
from .models import NODE_COUNT
from .view import ViewModel

LEVEL_ORDER = {"info": 0, "warn": 1, "err": 2}
MULTI_FAULT_MIN = 3          # nombre de noeuds en défaut qui suggère une cause commune
INTERMITTENT_MIN = 5         # fautes comptées qui suggèrent un problème intermittent
CLOCK_DRIFT_WARN = timedelta(minutes=5)


# ----------------------------------------------------------------------------- pistes
@dataclass
class Hint:
    level: str                      # info / warn / err
    title: str
    detail: str
    nodes: list = field(default_factory=list)


def contiguous_ranges(macs) -> list:
    """[12, 13, 14, 20] -> [(12, 14), (20, 20)]"""
    out, start, prev = [], None, None
    for m in sorted(set(macs)):
        if start is None:
            start = prev = m
        elif m == prev + 1:
            prev = m
        else:
            out.append((start, prev))
            start = prev = m
    if start is not None:
        out.append((start, prev))
    return out


def _fmt_ranges(macs) -> str:
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in contiguous_ranges(macs))


def clock_issue(vm: ViewModel, pc_now: Optional[datetime] = None) -> Optional[str]:
    """Texte court si l'horloge de l'automate semble fausse, sinon None."""
    plc = vm.plc_now
    if plc is None:
        return None
    if clock_suspect(plc):
        return f"horloge de l'automate non réglée ({plc:%Y-%m-%d})"
    drift = (pc_now or datetime.now()) - plc
    if abs(drift) > CLOCK_DRIFT_WARN:
        sign = "en retard" if drift > timedelta(0) else "en avance"
        return f"horloge de l'automate {sign} de {format_duration(abs(drift))} sur le portable"
    return None


FLAP_MIN = 3                 # chutes d'un même noeud dans la fenêtre => problème intermittent
FLAP_WINDOW = timedelta(minutes=60)


def diagnose(vm: ViewModel, pc_now: Optional[datetime] = None, session_events: Optional[list] = None) -> list:
    """Pistes de diagnostic, de la plus grave à la moins grave. Ce sont des pistes à vérifier
    sur place, pas des conclusions."""
    hints: list = []
    snap = vm.snap
    if not snap.connected:
        return hints
    book = vm.book
    faulted = vm.faulted
    macs = [r.mac for r in faulted]

    # Scanner lui-même
    if vm.scanner_key in ("faulted", "disabled", "idle"):
        code = snap.scanner_status
        ci = book.lookup(code) if code is not None else None
        label = {"faulted": "en faulted", "disabled": "en disabled", "idle": "en idle"}[vm.scanner_key]
        detail = (ci.action if ci and ci.connu and ci.severite != "ok" else
                  "Vérifier le mode du contrôleur et le registre de commande du scanner.")
        hints.append(Hint("err" if vm.scanner_key == "faulted" else "warn",
                          f"Le scanner est {label}", detail))
    if snap.scanner_status in (91, 92):
        ci = book.lookup(snap.scanner_status)
        hints.append(Hint("err", f"Réseau: {ci.titre}", ci.action))

    # Plusieurs noeuds en défaut en même temps
    if len(faulted) >= MULTI_FAULT_MIN:
        c72 = [r.mac for r in faulted if r.code == 72]
        c78 = [r.mac for r in faulted if r.code == 78]
        detail = (f"{len(faulted)} noeuds en défaut en même temps ({_fmt_ranges(macs)}): une cause commune est "
                  "plus probable que autant de pannes d'appareils. À vérifier dans l'ordre: "
                  "1) tension 24 Vcc du réseau DeviceNet mesurée au bout du câble (pas seulement à l'alimentation); "
                  "2) câble principal (trunk) coupé, connecteur ou boîte de dérivation décrochés; "
                  "3) deux terminaisons de 121 Ω, une à chaque extrémité (environ 60 Ω mesurés entre CAN_H et CAN_L, réseau hors tension); "
                  "4) blindage mis à la terre à un seul endroit; 5) même baud rate partout.")
        hints.append(Hint("err", "Plusieurs noeuds en défaut en même temps: cause commune probable", detail, macs))
        if c72 and len(c72) >= MULTI_FAULT_MIN:
            hints.append(Hint("warn", f"Code 72 sur {len(c72)} noeuds: ils communiquaient et se sont arrêtés ensemble",
                              f"Noeuds {_fmt_ranges(c72)}. Un événement récent (coupure d'alimentation, câble touché, "
                              "interrupteur de dérivation) est plus probable qu'un défaut propre à chaque appareil.", c72))
        if c78 and len(c78) >= MULTI_FAULT_MIN:
            hints.append(Hint("info", f"Code 78 sur {len(c78)} noeuds: aucune communication depuis le démarrage",
                              f"Noeuds {_fmt_ranges(c78)}. Peut être normal si ces noeuds sont dans la scan list "
                              "mais pas installés: les inhiber ou les retirer de la scan list dans RSNetWorx pour "
                              "supprimer le défaut permanent.", c78))
        runs = [(a, b) for a, b in contiguous_ranges(macs) if b - a + 1 >= MULTI_FAULT_MIN]
        if runs:
            txt = ", ".join(f"{a} à {b}" for a, b in runs)
            hints.append(Hint("info", f"Adresses consécutives en défaut: {txt}",
                              "Si l'ordre des adresses suit l'ordre physique du câble, chercher la coupure ou la "
                              "perte d'alimentation juste avant la première adresse du groupe.", macs))
    elif faulted:
        for r in faulted:
            hints.append(Hint("warn", f"Noeud {r.mac}" + (f" ({r.nom})" if r.nom else "") + f": {r.info.titre}",
                              r.info.action, [r.mac]))

    # Problèmes intermittents (compteurs élevés, noeud actuellement OK)
    inter = sorted((r for r in vm.rows if r.etat != "faute" and (r.count or 0) >= INTERMITTENT_MIN),
                   key=lambda r: -(r.count or 0))[:3]
    for r in inter:
        hints.append(Hint("info", f"Noeud {r.mac}" + (f" ({r.nom})" if r.nom else "") +
                          f": {r.count} fautes depuis le dernier reset",
                          "Problème intermittent probable: connecteur, alimentation du device, bruit électrique, "
                          "câble pincé ou terminaison.", [r.mac]))

    # Noeuds qui « battent » (tombent et reviennent à répétition), vus pendant la session
    for mac, n in flapping_nodes(session_events or []).items():
        r = next((x for x in vm.rows if x.mac == mac), None)
        nom = f" ({r.nom})" if r and r.nom else (f" ({vm.cfg.node_name(mac)})" if vm.cfg.node_name(mac) else "")
        hints.append(Hint("warn", f"Noeud {mac}{nom}: {n} chutes en moins d'une heure",
                          "Il tombe et revient à répétition: problème intermittent probable. À vérifier: connecteur ou "
                          "borne desserrée, câble pincé ou abîmé, alimentation du device, bruit électrique près d'un "
                          "variateur, terminaison ou mise à la terre.", [mac]))

    # Horloge de l'automate
    issue = clock_issue(vm, pc_now)
    if issue:
        hints.append(Hint("warn", issue[0].upper() + issue[1:],
                          "Les heures du journal ne sont fiables que si l'horloge est réglée (Controller Properties > "
                          "Date/Time). Les événements déjà inscrits gardent leur heure."))
    elif any(e.clock_suspect for e in vm.events):
        hints.append(Hint("warn", "Des événements du journal ont une heure non fiable",
                          "Ils ont été inscrits quand l'horloge de l'automate n'était pas réglée: leur durée n'est pas calculée."))

    hints.sort(key=lambda h: -LEVEL_ORDER[h.level])
    if not hints:
        hints.append(Hint("info", "Aucune piste: pas de défaut actif",
                          "Le réseau et le scanner ne signalent rien. Consulter le journal pour les fautes passées."))
    return hints


def flapping_nodes(events: list) -> dict:
    """{MAC: nombre de chutes} pour les noeuds tombés au moins FLAP_MIN fois dans la dernière heure notée."""
    falls = [e for e in events if e.kind == "apparition" and e.node is not None]
    if not falls:
        return {}
    ref = max(e.when for e in events)
    out = {}
    for e in falls:
        if ref - e.when <= FLAP_WINDOW:
            out[e.node] = out.get(e.node, 0) + 1
    return {m: n for m, n in out.items() if n >= FLAP_MIN}


def detected_nodes(vm: ViewModel) -> list:
    """Noeuds présents sur le réseau d'après le scanner (statut ≠ 0, hors scanner), pour remplir la liste à afficher."""
    snap = vm.snap
    macs = set()
    for i, c in enumerate((snap.device_status or [])[:NODE_COUNT]):
        if int(c) != 0 and i != snap.scanner_address:
            macs.add(i)
    return sorted(macs)


def event_to_dict(e: "LiveEvent") -> dict:
    return {"when": e.when.strftime("%Y-%m-%d %H:%M:%S"), "source": e.source, "node": e.node, "name": e.name,
            "kind": e.kind, "text": e.text, "code": e.code}


def event_from_dict(d: dict) -> Optional["LiveEvent"]:
    try:
        return LiveEvent(datetime.strptime(d["when"], "%Y-%m-%d %H:%M:%S"), str(d.get("source", "PC")),
                         d.get("node"), str(d.get("name", "")), str(d.get("kind", "connexion")), str(d["text"]),
                         d.get("code"))
    except (KeyError, ValueError, TypeError):
        return None


# ----------------------------------------------------------------------- carte du réseau
@dataclass
class NodeCell:
    mac: int
    etat: str            # faute / avert / info / ok / absent / scanner
    code: Optional[int]
    nom: str
    in_scan_list: bool


def network_map(vm: ViewModel) -> list:
    """64 cellules (MAC 0-63) avec leur état, indépendamment des noeuds affichés dans la grille."""
    snap = vm.snap
    scan = set(vm.cfg.noeuds_scan_list or [])
    cells = []
    for mac in range(NODE_COUNT):
        code = int(snap.device_status[mac]) if snap.device_status and mac < len(snap.device_status) else None
        ev = active_event_for_node(vm.events, mac)
        if mac == snap.scanner_address:
            etat = "scanner"
        elif ev is not None:
            etat = "faute"
        elif code is None or code == 0:
            etat = "absent"
        else:
            etat = vm.book.lookup(code).severite
            if etat == "inconnu":
                etat = "avert"
        if scan and mac not in scan and etat in ("ok", "absent") and mac != snap.scanner_address:
            etat = "absent"
        cells.append(NodeCell(mac, etat, code, vm.cfg.node_name(mac), (not scan) or mac in scan))
    return cells


# ---------------------------------------------------------------------- session (direct)
@dataclass
class LiveEvent:
    when: datetime
    source: str          # "automate" ou "PC"
    node: Optional[int]
    name: str
    kind: str            # apparition / retour / code / scanner / connexion
    text: str
    code: Optional[int] = None


class SessionTracker:
    """Compare des instantanés successifs et note ce qui change pendant la connexion.
    Utile quand le journal de l'automate est incomplet ou que son horloge n'est pas fiable."""

    MAX_EVENTS = 500

    def __init__(self):
        self.events: list = []
        self._nodes: Optional[dict] = None
        self._scanner: Optional[str] = None
        self._connected: Optional[bool] = None

    def reset(self, previous: Optional[list] = None):
        """Repart de zéro. `previous`: événements d'une session passée (du plus ancien au plus récent)."""
        self.__init__()
        if previous:
            evs = [e for e in (event_from_dict(d) for d in previous) if e is not None]
            self.events = list(reversed(evs))[: self.MAX_EVENTS]

    def _stamp(self, vm: ViewModel, pc_now):
        plc = vm.plc_now
        if plc is not None and not clock_suspect(plc):
            return plc, "automate"
        return (pc_now or datetime.now()), "PC"

    def _add(self, vm, pc_now, node, kind, text, code=None) -> LiveEvent:
        when, src = self._stamp(vm, pc_now)
        ev = LiveEvent(when, src, node, vm.cfg.node_name(node) if node is not None else "", kind, text, code)
        self.events.insert(0, ev)
        del self.events[self.MAX_EVENTS:]
        return ev

    def update(self, vm: ViewModel, pc_now: Optional[datetime] = None) -> list:
        """Retourne les nouveaux événements de ce cycle (le plus récent d'abord)."""
        new: list = []
        snap = vm.snap
        if not snap.connected:
            if self._connected:
                new.append(self._add(vm, pc_now, None, "connexion", "Connexion à l'automate perdue"))
            self._connected = False if self._connected is not None else None
            return new
        if self._connected is False:
            new.append(self._add(vm, pc_now, None, "connexion", "Connexion rétablie"))
        cur = {r.mac: (r.etat == "faute", r.code) for r in vm.rows}
        if self._nodes is None:
            nf = sum(1 for f, _ in cur.values() if f)
            new.append(self._add(vm, pc_now, None, "connexion",
                                 f"Session démarrée: {nf} noeud{'s' if nf > 1 else ''} en défaut"))
        else:
            for mac in sorted(set(cur) | set(self._nodes)):
                was, was_code = self._nodes.get(mac, (False, None))
                now, code = cur.get(mac, (False, None))
                if now and not was:
                    ci = vm.book.lookup(code)
                    new.append(self._add(vm, pc_now, mac, "apparition",
                                         f"Passe en défaut: code {code}, {ci.titre}", code))
                elif was and not now:
                    new.append(self._add(vm, pc_now, mac, "retour", "Retour à la normale", code))
                elif now and was and code != was_code:
                    new.append(self._add(vm, pc_now, mac, "code", f"Le code change: {was_code} → {code}", code))
        if self._scanner is not None and vm.scanner_key != self._scanner:
            new.append(self._add(vm, pc_now, None, "scanner", f"Scanner: {self._scanner} → {vm.scanner_key}"))
        self._nodes, self._scanner, self._connected = cur, vm.scanner_key, True
        return new


# ----------------------------------------------------------------------- statistiques
@dataclass
class NodeStat:
    mac: int
    nom: str
    count: Optional[int]
    events: int
    closed: int
    avg: Optional[timedelta]
    total: Optional[timedelta]
    last_on: Optional[datetime]


def node_stats(vm: ViewModel) -> list:
    """Une ligne par noeud ayant des fautes comptées ou au journal, du plus fautif au moins fautif."""
    counts = vm.snap.counts or []
    macs = {i for i, c in enumerate(counts[:NODE_COUNT]) if int(c) > 0} | {e.node for e in vm.events}
    rows = []
    for mac in macs:
        evs = [e for e in vm.events if e.node == mac]
        closed = [e for e in evs if not e.active and e.duration is not None]
        total = sum((e.duration for e in closed), timedelta(0)) if closed else None
        last = max((e.time_on for e in evs if e.time_on and not e.clock_suspect), default=None)
        rows.append(NodeStat(mac, vm.cfg.node_name(mac), int(counts[mac]) if mac < len(counts) else None,
                             len(evs), len(closed), (total / len(closed)) if closed else None, total, last))
    rows.sort(key=lambda r: (-(r.count or 0), -r.events, r.mac))
    return rows


def bar(value: int, maximum: int, width: int = 20) -> str:
    if not maximum or value <= 0:
        return ""
    return "█" * max(1, round(width * value / maximum))


# ------------------------------------------------------------- visites (historique du site)
def make_snapshot(vm: ViewModel, note: str = "", pc_now: Optional[datetime] = None) -> dict:
    """Photo de l'état du réseau à enregistrer dans l'historique du site (une « visite »)."""
    from .decoders import format_dt
    now = pc_now or datetime.now()
    return {
        "when": now.strftime("%Y-%m-%d %H:%M:%S"),
        "plc_time": format_dt(vm.plc_now) if vm.plc_now else None,
        "any_fault": bool(vm.any_fault) or bool(vm.faulted),
        "scanner": vm.scanner_label,
        "faulted": [{"mac": r.mac, "code": r.code, "nom": r.nom} for r in vm.faulted],
        "counts": {str(i): int(c) for i, c in enumerate((vm.snap.counts or [])[:NODE_COUNT]) if int(c) > 0},
        "note": note.strip(),
    }


def delta_since(vm: ViewModel, snap: Optional[dict]) -> dict:
    """Fautes supplémentaires par noeud depuis la visite enregistrée (MAC -> écart, seulement ≠ 0)."""
    if not snap:
        return {}
    old = {int(k): int(v) for k, v in snap.get("counts", {}).items()}
    out = {}
    for i, c in enumerate((vm.snap.counts or [])[:NODE_COUNT]):
        d = int(c) - old.get(i, 0)
        if d != 0:
            out[i] = d
    return out


def describe_snapshot(snap: dict) -> str:
    """Résumé d'une visite pour la liste de l'historique."""
    f = snap.get("faulted", [])
    state = (f"{len(f)} noeud{'s' if len(f) > 1 else ''} en défaut" if f
             else ("défaut DeviceNet" if snap.get("any_fault") else "réseau OK"))
    total = sum(int(v) for v in snap.get("counts", {}).values())
    txt = f"{state}; scanner {snap.get('scanner', '?')}; {total} faute{'s' if total > 1 else ''} comptée{'s' if total > 1 else ''}"
    if snap.get("note"):
        txt += f" — {snap['note']}"
    return txt


# ------------------------------------------------------------------------- tendances
def fault_occurrences(vm: Optional[ViewModel], session_events=None) -> list:
    """Apparitions de fautes (heure, noeud) venant du journal de l'automate (heures fiables seulement) et des
    événements de session enregistrés; une même faute vue des deux côtés (même noeud, moins de 3 minutes
    d'écart) n'est comptée qu'une fois."""
    raw = []
    if vm is not None:
        raw += [(e.time_on, e.node) for e in vm.events if e.time_on and not e.clock_suspect]
    raw += [(e.when, e.node) for e in (session_events or []) if e.kind == "apparition" and e.node is not None]
    raw.sort(key=lambda r: (r[1], r[0]))
    out = []
    for when, node in raw:
        if out and out[-1][1] == node and abs((when - out[-1][0]).total_seconds()) < 180:
            continue
        out.append((when, node))
    out.sort()
    return out


def trend_by_day(occurrences: list, days: int = 7, today=None) -> list:
    """[(date, nombre de fautes)] pour les `days` derniers jours, aujourd'hui compris (du plus ancien au plus récent)."""
    from datetime import date as _date, timedelta as _td
    end = today or datetime.now().date()
    if isinstance(end, datetime):
        end = end.date()
    counts = {end - _td(days=i): 0 for i in range(days)}
    for when, _node in occurrences:
        d = when.date()
        if d in counts:
            counts[d] += 1
    return sorted(counts.items())


def trend_by_hour(occurrences: list) -> list:
    """Nombre de fautes par heure de la journée (24 valeurs): montre les moments à risque (quart de travail, démarrage)."""
    hours = [0] * 24
    for when, _node in occurrences:
        hours[when.hour] += 1
    return hours


def worst_nodes(occurrences: list, since=None, limit: int = 3) -> list:
    """[(noeud, nombre de fautes)] les plus fréquents depuis `since` (datetime) ou sur tout l'historique."""
    counts: dict = {}
    for when, node in occurrences:
        if since is None or when >= since:
            counts[node] = counts.get(node, 0) + 1
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]


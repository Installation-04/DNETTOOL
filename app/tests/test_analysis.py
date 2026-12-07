from datetime import datetime, timedelta

from dnet_diag.analysis import (SessionTracker, bar, clock_issue, contiguous_ranges, diagnose,
                                network_map, node_stats)
from dnet_diag.config import Config
from dnet_diag.demo import DemoSource, demo_config, to_dint7
from dnet_diag.models import RawEvent, Snapshot
from dnet_diag.view import build_view

PC = datetime(2026, 12, 2, 10, 32, 0)


def real_world_snapshot(codes=None):
    """Scénario vu sur un vrai automate: 15 noeuds en défaut, horloge non réglée au démarrage."""
    codes = codes or {1: 72, 2: 72, 12: 78, 13: 72, 14: 72, 15: 78, 16: 78, 17: 78, 18: 78, 19: 72, 20: 72,
                      21: 72, 22: 72, 23: 72, 24: 78}
    ds = [0] * 64
    for k, v in codes.items():
        ds[k] = v
    log = [RawEvent() for _ in range(20)]
    for i, node in enumerate(sorted(codes), start=1):
        log[i] = RawEvent(node, codes[node], True, [1998, 1, 1, 0, 31, 35, 0], [0] * 7)
    return Snapshot(connected=True, std_version=1, any_fault=True, counts=[0] * 64, log=log, log_idx=15,
                    now=to_dint7(datetime(2026, 12, 2, 10, 31, 35)), device_status=ds, scanner_address=0,
                    scanner_status=0, status_register={"Run": True, "Fault": False, "DisableNetwork": False,
                                                      "DeviceFailure": True, "CommFailure": False,
                                                      "DupNodeFail": False})


def test_contiguous_ranges():
    assert contiguous_ranges([14, 12, 13, 20, 1, 2]) == [(1, 2), (12, 14), (20, 20)]
    assert contiguous_ranges([]) == []


def test_real_world_many_nodes_points_to_common_cause(book):
    vm = build_view(real_world_snapshot(), Config(), book)
    hints = diagnose(vm, PC)
    assert hints[0].level == "err" and "cause commune" in hints[0].title
    assert "24 Vcc" in hints[0].detail and "121" in hints[0].detail
    titles = " | ".join(h.title for h in hints)
    assert "Code 72 sur" in titles and "Code 78 sur" in titles
    assert "Adresses consécutives en défaut" in titles
    assert any("non fiable" in h.title or "horloge" in h.title.lower() for h in hints)   # 1998 signalé


def test_single_fault_gives_node_specific_hint(book):
    cfg = demo_config()
    vm = build_view(DemoSource(cfg).read(), cfg, book)
    hints = diagnose(vm, PC.replace(year=2026))
    assert any(h.nodes == [16] and "Esclave absent" in h.title for h in hints)
    assert not any("cause commune" in h.title for h in hints)


def test_no_fault_no_hint_noise(book):
    cfg = demo_config()
    s = DemoSource(cfg).read()
    s.device_status[16] = 16
    s.any_fault = False
    s.log[4].active = False
    s.log[4].time_off = s.log[4].time_on
    s.status_register["DeviceFailure"] = False
    s.counts = [0] * 64                                   # sinon la piste « intermittent » est légitime
    vm = build_view(s, cfg, book)
    now = datetime(*s.now[:6])
    hints = diagnose(vm, now)
    assert len(hints) == 1 and "Aucune piste" in hints[0].title


def test_intermittent_counter_hint(book):
    cfg = demo_config()
    s = DemoSource(cfg).read()
    s.counts[9] = 12
    vm = build_view(s, cfg, book)
    assert any(h.nodes == [9] and "12 fautes" in h.title for h in diagnose(vm, datetime(*s.now[:6])))


def test_scanner_idle_and_bus_off_hints(book):
    cfg = demo_config()
    s = DemoSource(cfg).read()
    s.status_register["Run"] = False
    s.scanner_status = 91
    vm = build_view(s, cfg, book)
    hints = diagnose(vm, datetime(*s.now[:6]))
    assert any("scanner est en idle" in h.title for h in hints)
    assert any("Bus-off" in h.title for h in hints)


def test_clock_issue(book):
    cfg = demo_config()
    s = DemoSource(cfg).read()
    vm = build_view(s, cfg, book)
    assert clock_issue(vm, datetime(*s.now[:6])) is None
    assert "en retard" in clock_issue(vm, datetime(*s.now[:6]) + timedelta(hours=2))
    s.now = [1998, 1, 1, 0, 0, 5, 0]
    assert "non réglée" in clock_issue(build_view(s, cfg, book), PC)


def test_network_map(book):
    vm = build_view(real_world_snapshot(), Config(), book)
    cells = network_map(vm)
    assert len(cells) == 64
    assert cells[0].etat == "scanner" and cells[16].etat == "faute" and cells[5].etat == "absent"
    cfg = demo_config()
    vm = build_view(DemoSource(cfg).read(), cfg, book)
    cells = network_map(vm)
    assert cells[1].etat == "scanner" and cells[16].etat == "faute" and cells[3].etat == "ok"
    assert cells[7].etat == "absent" and cells[16].nom == "VFD convoyeur 2"


# ---------------------------------------------------------------- session
def test_session_tracker_detects_transitions(book):
    cfg = demo_config()
    tr = SessionTracker()
    s = DemoSource(cfg).read()
    first = tr.update(build_view(s, cfg, book), PC)
    assert [e.kind for e in first] == ["connexion"] and "1 noeud en défaut" in first[0].text   # base de départ

    s2 = DemoSource(cfg).read()                                   # noeud 5 tombe, 16 change de code
    s2.device_status[5] = 72
    s2.device_status[16] = 72
    new = tr.update(build_view(s2, cfg, book), PC)
    kinds = {(e.node, e.kind) for e in new}
    assert (5, "apparition") in kinds and (16, "code") in kinds
    assert next(e for e in new if e.node == 5).text.startswith("Passe en défaut: code 72")

    s3 = DemoSource(cfg).read()                                   # 5 revient, 16 revient
    s3.device_status[16] = 16
    s3.log[4].active = False
    s3.log[4].time_off = s3.log[4].time_on
    s3.any_fault = False
    new = tr.update(build_view(s3, cfg, book), PC)
    assert {(e.node, e.kind) for e in new} == {(5, "retour"), (16, "retour")}
    assert tr.events[0].when and len(tr.events) == 5


def test_session_tracker_connection_loss_and_scanner_change(book):
    cfg = demo_config()
    tr = SessionTracker()
    tr.update(build_view(DemoSource(cfg).read(), cfg, book), PC)
    lost = tr.update(build_view(Snapshot(connected=False, error="x"), cfg, book), PC)
    assert lost[0].kind == "connexion" and "perdue" in lost[0].text
    assert tr.update(build_view(Snapshot(connected=False), cfg, book), PC) == []      # pas de doublon
    s = DemoSource(cfg).read()
    s.status_register["Run"] = False
    back = tr.update(build_view(s, cfg, book), PC)
    assert {e.kind for e in back} == {"connexion", "scanner"}


def test_session_uses_pc_time_when_plc_clock_is_unset(book):
    cfg = demo_config()
    tr = SessionTracker()
    s = DemoSource(cfg).read()
    s.now = [1998, 1, 1, 0, 0, 5, 0]
    ev = tr.update(build_view(s, cfg, book), PC)[0]
    assert ev.source == "PC" and ev.when == PC
    s2 = DemoSource(cfg).read()                          # l'horloge est réglée: on passe à l'heure de l'automate
    s2.status_register["Run"] = False
    ev2 = tr.update(build_view(s2, cfg, book), PC)[0]
    assert ev2.kind == "scanner" and ev2.source == "automate"


# -------------------------------------------------------------- statistiques
def test_node_stats(book):
    cfg = demo_config()
    vm = build_view(DemoSource(cfg).read(), cfg, book)
    st = node_stats(vm)
    assert [r.mac for r in st][:2] == [16, 9]                      # 7 puis 3 fautes
    r16 = st[0]
    assert r16.count == 7 and r16.events == 2 and r16.closed == 1 and r16.avg == timedelta(minutes=21)
    assert 3 in [r.mac for r in st] and 12 not in [r.mac for r in st]


def test_bar():
    assert bar(5, 10, 20) == "█" * 10 and bar(0, 10) == "" and bar(1, 1000, 20) == "█"


# --------------------------------------------------------------- visites enregistrées
def test_snapshot_delta_and_description(book):
    from dnet_diag.analysis import delta_since, describe_snapshot, make_snapshot
    cfg = demo_config()
    s = DemoSource(cfg).read()
    vm = build_view(s, cfg, book)
    snap = make_snapshot(vm, "  Arrivé sur place  ", PC)
    assert snap["when"] == "2026-12-02 10:32:00" and snap["faulted"] == [{"mac": 16, "code": 78, "nom": "VFD convoyeur 2"}]
    assert snap["counts"]["16"] == 7 and "12" not in snap["counts"] and snap["note"] == "Arrivé sur place"
    assert delta_since(vm, snap) == {}
    s2 = DemoSource(cfg).read()
    s2.counts[16] = 10
    s2.counts[12] = 2
    s2.counts[3] = 0                                                  # remis à zéro depuis la visite
    assert delta_since(build_view(s2, cfg, book), snap) == {16: 3, 12: 2, 3: -2}
    assert delta_since(vm, None) == {}
    d = describe_snapshot(snap)
    assert "1 noeud en défaut" in d and "13 fautes comptées" in d and "Arrivé sur place" in d


# ------------------------------------------------ noeuds qui « battent », session persistante
def _fall(node, minute, kind="apparition"):
    from dnet_diag.analysis import LiveEvent
    return LiveEvent(datetime(2026, 12, 2, 3, minute, 0), "PC", node, "", kind, "x", 72)


def test_flapping_node_hint(book):
    from dnet_diag.analysis import flapping_nodes
    evs = [_fall(5, 1), _fall(5, 8), _fall(5, 20), _fall(9, 3), _fall(9, 4), _fall(5, 21, "retour")]
    assert flapping_nodes(evs) == {5: 3}                         # 9 est tombé 2 fois seulement
    old = [_fall(5, 1), _fall(5, 2)] + [LiveEventAt(5, datetime(2026, 12, 2, 6, 0, 0))]
    assert flapping_nodes(old) == {}                             # trop espacées (> 60 min entre la 1re et la dernière)
    cfg = demo_config()
    vm = build_view(DemoSource(cfg).read(), cfg, book)
    hints = diagnose(vm, datetime(*vm.snap.now[:6]), session_events=evs)
    h = next(h for h in hints if "3 chutes" in h.title)
    assert h.nodes == [5] and "intermittent" in h.detail and h.level == "warn"


def LiveEventAt(node, when):
    from dnet_diag.analysis import LiveEvent
    return LiveEvent(when, "PC", node, "", "apparition", "x", 72)


def test_detected_nodes_and_event_roundtrip(book):
    from dnet_diag.analysis import detected_nodes, event_from_dict, event_to_dict
    cfg = demo_config()
    vm = build_view(DemoSource(cfg).read(), cfg, book)
    assert detected_nodes(vm) == [3, 5, 9, 12, 16]               # le scanner (adresse 1) est exclu
    e = _fall(7, 5)
    back = event_from_dict(event_to_dict(e))
    assert back == e
    assert event_from_dict({"when": "pas une date", "text": "x"}) is None and event_from_dict({}) is None


def test_tracker_reset_with_previous_events():
    from dnet_diag.analysis import SessionTracker, event_to_dict
    tr = SessionTracker()
    prev = [event_to_dict(_fall(5, 1)), event_to_dict(_fall(6, 2)), {"when": "mauvais", "text": "x"}]
    tr.reset(previous=prev)
    assert [e.node for e in tr.events] == [6, 5]                 # le plus récent d'abord, l'événement invalide est ignoré
    tr.reset()
    assert tr.events == []


# ------------------------------------------------------------------ tendances
def _live(node, when, kind="apparition"):
    from dnet_diag.analysis import LiveEvent
    return LiveEvent(when, "PC", node, "", kind, "t")


def test_fault_occurrences_dedupes_journal_and_session(demo_vm):
    from dnet_diag.analysis import fault_occurrences
    j = [e for e in demo_vm.events if e.time_on and not e.clock_suspect]
    assert j, "la démonstration doit avoir des fautes au journal"
    same = _live(j[0].node, j[0].time_on + timedelta(seconds=40))       # même faute vue par la session
    other = _live(j[0].node, j[0].time_on + timedelta(minutes=30))      # une autre faute plus tard
    occ = fault_occurrences(demo_vm, [same, other, _live(5, datetime(2026, 1, 1), kind="retour")])
    base = fault_occurrences(demo_vm, [])
    assert len(occ) == len(base) + 1                                    # +1 seulement: l'autre faute
    assert occ == sorted(occ)


def test_trend_by_day_and_hour():
    from dnet_diag.analysis import trend_by_day, trend_by_hour
    today = datetime(2026, 12, 7, 15, 0)
    occ = [(today, 1), (today.replace(hour=3), 2), (today - timedelta(days=2), 1), (today - timedelta(days=40), 1)]
    days = trend_by_day(occ, 7, today.date())
    assert len(days) == 7 and days[-1] == (today.date(), 2) and days[-3][1] == 1 and sum(n for _d, n in days) == 3
    hours = trend_by_hour(occ)
    assert len(hours) == 24 and hours[15] == 3 and hours[3] == 1 and sum(hours) == 4


def test_worst_nodes_orders_and_filters():
    from dnet_diag.analysis import worst_nodes
    now = datetime(2026, 12, 7)
    occ = [(now, 9), (now, 9), (now, 4), (now - timedelta(days=30), 4), (now - timedelta(days=30), 4)]
    assert worst_nodes(occ) == [(4, 3), (9, 2)]
    assert worst_nodes(occ, since=now - timedelta(days=7)) == [(9, 2), (4, 1)]
    assert worst_nodes(occ, limit=1) == [(4, 3)]

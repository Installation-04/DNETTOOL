from datetime import datetime, timedelta

import pytest

from dnet_diag.codes import CodeBook
from dnet_diag.decoders import (active_event_for_node, build_node_rows, decode_datetime,
                                decode_journal, derive_any_fault, format_duration,
                                is_blank_time, parse_log_value, scanner_state)
from dnet_diag.models import RawEvent, Snapshot


def t(y=2026, mo=12, d=2, h=10, mi=0, s=0, us=0):
    return [y, mo, d, h, mi, s, us]


# ------------------------------------------------------------------ heure
def test_decode_datetime_ok():
    assert decode_datetime([2026, 12, 2, 13, 37, 5, 250000]) == datetime(2026, 12, 2, 13, 37, 5, 250000)


def test_decode_datetime_microseconds_are_microseconds():
    dt = decode_datetime([2026, 1, 1, 0, 0, 0, 999999])
    assert dt.microsecond == 999999


@pytest.mark.parametrize("arr", [None, [0] * 7, [2026, 13, 1, 0, 0, 0, 0],
                                 [2026, 2, 30, 0, 0, 0, 0], [2026, 1, 1, 25, 0, 0, 0],
                                 [2026, 1, 1, 0, 0, 0, 1_000_000]])
def test_decode_datetime_invalid_or_blank(arr):
    assert decode_datetime(arr) is None


def test_is_blank_time():
    assert is_blank_time([0] * 7) and is_blank_time(None)
    assert not is_blank_time(t())


def test_format_duration():
    assert format_duration(timedelta(seconds=12)) == "12 s"
    assert format_duration(timedelta(minutes=5, seconds=3)) == "5 min 03 s"
    assert format_duration(timedelta(hours=2, minutes=5)) == "2 h 05 min"
    assert format_duration(timedelta(days=3, hours=4)) == "3 j 04 h"
    assert format_duration(None) == "—"
    assert format_duration(timedelta(seconds=-5)) == "—"


# ----------------------------------------------------------------- journal
def blank_log(n=20):
    return [RawEvent() for _ in range(n)]


def ev(node, code, on, off=None, active=False):
    return RawEvent(node=node, code=code, active=active, time_on=on,
                    time_off=off if off is not None else [0] * 7)


NOW = datetime(2026, 12, 2, 12, 0, 0)


def test_journal_empty_ignores_never_written():
    assert decode_journal(blank_log(), 0, NOW) == []
    assert decode_journal(None, 0, NOW) == []


def test_journal_order_newest_first_from_logidx():
    log = blank_log()
    log[1] = ev(3, 72, t(h=8), t(h=8, mi=5))
    log[2] = ev(16, 78, t(h=9), t(h=9, mi=30))
    log[3] = ev(5, 78, t(h=10), t(h=10, mi=1))
    out = decode_journal(log, 3, NOW)
    assert [e.node for e in out] == [5, 16, 3]


def test_journal_circular_wrap():
    log = blank_log()
    # 20 entrées pleines; la plus récente est en slot 4, l'ancienne en slot 5
    for i in range(20):
        log[i] = ev(i, 78, t(h=0, mi=i), t(h=0, mi=i, s=30))
    # slot 4 = le plus récent => ordre 4,3,2,1,0,19,18,...,5
    out = decode_journal(log, 4, NOW)
    assert [e.slot for e in out][:6] == [4, 3, 2, 1, 0, 19]
    assert out[-1].slot == 5
    assert len(out) == 20


def test_journal_active_duration_uses_plc_time_not_pc():
    log = blank_log()
    log[7] = ev(16, 78, t(h=11, mi=30), active=True)
    out = decode_journal(log, 7, NOW)
    assert out[0].active and out[0].time_off is None
    assert out[0].duration == timedelta(minutes=30)


def test_journal_timeoff_ignored_when_active():
    log = blank_log()
    log[2] = ev(16, 78, t(h=11), off=t(h=5), active=True)   # TimeOff = résidu
    e = decode_journal(log, 2, NOW)[0]
    assert e.time_off is None and e.duration == timedelta(hours=1)


def test_journal_closed_event_duration():
    log = blank_log()
    log[0] = ev(3, 72, t(h=8, mi=0, s=0), t(h=8, mi=2, s=30))
    e = decode_journal(log, 0, NOW)[0]
    assert not e.active and e.duration == timedelta(minutes=2, seconds=30)


def test_journal_negative_duration_is_none():
    log = blank_log()
    log[0] = ev(3, 72, t(h=9), t(h=8))
    assert decode_journal(log, 0, NOW)[0].duration is None


def test_journal_active_without_plc_time():
    log = blank_log()
    log[0] = ev(3, 72, t(h=9), active=True)
    assert decode_journal(log, 0, None)[0].duration is None


def test_journal_invalid_index_falls_back_to_time_sort():
    log = blank_log()
    log[0] = ev(1, 78, t(h=8))
    log[5] = ev(2, 78, t(h=10))
    log[9] = ev(3, 78, t(h=9))
    assert [e.node for e in decode_journal(log, None, NOW)] == [2, 3, 1]
    assert [e.node for e in decode_journal(log, 99, NOW)] == [2, 3, 1]


def test_active_event_for_node():
    log = blank_log()
    log[1] = ev(16, 78, t(h=8), t(h=8, mi=5))
    log[2] = ev(16, 78, t(h=9), active=True)
    events = decode_journal(log, 2, NOW)
    assert active_event_for_node(events, 16).slot == 2
    assert active_event_for_node(events, 3) is None


def test_parse_log_value_from_pycomm3_dicts():
    value = [{"Node": 16, "Code": 78, "Active": True, "TimeOn": t(), "TimeOff": [0] * 7},
             {"Node": 0, "Code": 0, "Active": False}]
    raw = parse_log_value(value)
    assert raw[0].node == 16 and raw[0].active is True and raw[0].time_on == t()
    assert raw[1].time_on == [0] * 7


# ------------------------------------------------------------------- codes
@pytest.fixture(scope="module")
def book():
    return CodeBook.load()


EXPECTED = [65, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84,
            85, 86, 87, 88, 89, 90, 91, 92, 95, 97, 98, 99]


@pytest.mark.parametrize("code", EXPECTED)
def test_all_required_codes_defined(book, code):
    ci = book.lookup(code)
    assert ci.connu and ci.titre and ci.action
    assert ci.categorie in ("noeud", "reseau", "scanner", "etat")
    assert ci.severite in ("info", "avert", "faute")


def test_codes_0_to_63_are_addresses(book):
    for c in (0, 16, 63):
        ci = book.lookup(c)
        assert ci.severite == "ok" and "Adresse" in ci.titre


@pytest.mark.parametrize("code", [64, 66, 93, 94, 96, 100, 255, -1])
def test_unknown_code_message(book, code):
    ci = book.lookup(code)
    assert not ci.connu
    assert ci.titre == f"Code inconnu ({code}), voir le manuel 1769-UM009"


def test_search(book):
    assert [c.code for c in book.search("bus-off")] == [91]
    assert any(c.code == 78 for c in book.search("78"))
    assert len(book.search("")) == len(EXPECTED) + 1


def test_bits_scanner_dnetpower_flagged(book):
    d = {b["nom"]: b for b in book.bits_scanner}
    assert d["DnetPowerDetect"]["a_valider"] is True
    assert len(d) == 8


# ------------------------------------------------------------------- noeuds
def snap_with(status=None, counts=None, **kw):
    ds = [0] * 64
    for k, v in (status or {}).items():
        ds[k] = v
    cn = [0] * 64
    for k, v in (counts or {}).items():
        cn[k] = v
    return Snapshot(connected=True, device_status=ds, counts=cn, scanner_address=1, **kw)


def test_node_rows_scan_list_and_active(book):
    log = blank_log()
    log[4] = ev(16, 78, t(h=11, mi=45), active=True)
    s = snap_with({3: 3, 16: 78}, {16: 4, 3: 1}, log=log, log_idx=4, now=t(h=12))
    events = decode_journal(s.log, s.log_idx, NOW)
    rows = build_node_rows(s, {"16": "VFD convoyeur 2"}, [3, 16], book, events)
    assert [r.mac for r in rows] == [3, 16]
    assert rows[0].etat == "ok" and rows[0].count == 1
    r16 = rows[1]
    assert r16.etat == "faute" and r16.code == 78 and r16.nom == "VFD convoyeur 2"
    assert r16.duration == timedelta(minutes=15)


def test_node_rows_without_scan_list_uses_nonzero_status(book):
    s = snap_with({5: 78, 9: 9}, {})
    rows = build_node_rows(s, {}, None, book, [])
    assert [r.mac for r in rows] == [5, 9]


def test_node_rows_excludes_scanner_address(book):
    s = snap_with({1: 1, 5: 78}, {})
    assert [r.mac for r in build_node_rows(s, {}, None, book, [])] == [5]


def test_node_fault_from_code_without_journal(book):
    s = snap_with({7: 72})
    assert build_node_rows(s, {}, [7], book, [])[0].etat == "faute"


# ------------------------------------------------------------------ scanner
def test_scanner_state():
    reg = lambda **k: {n: k.get(n, False) for n in
                       ["Run", "Fault", "DisableNetwork", "DeviceFailure"]}
    assert scanner_state(Snapshot(status_register=reg(Run=True)))[0] == "run"
    assert scanner_state(Snapshot(status_register=reg()))[0] == "idle"
    assert scanner_state(Snapshot(status_register=reg(Run=True, Fault=True)))[0] == "faulted"
    assert scanner_state(Snapshot(status_register=reg(DisableNetwork=True)))[0] == "disabled"
    assert scanner_state(Snapshot(status_register={}, scanner_status=80))[0] == "idle"
    assert scanner_state(Snapshot())[0] == "inconnu"


def test_derive_any_fault():
    assert derive_any_fault(Snapshot(any_fault=True)) is True
    assert derive_any_fault(Snapshot(any_fault=None, status_register={"DeviceFailure": True})) is True
    assert derive_any_fault(Snapshot(any_fault=None, status_register={"Run": True})) is False
    assert derive_any_fault(Snapshot()) is None


# ------------------------------------------------ horloge de l'automate non réglée
def test_unset_plc_clock_is_flagged_not_29_years():
    """Observé sur un vrai automate: faute apparue à 1998-01-01 (horloge par défaut)."""
    log = blank_log()
    log[1] = ev(16, 78, [1998, 1, 1, 0, 31, 35, 0], active=True)
    log[2] = ev(3, 72, [1998, 1, 1, 0, 40, 0, 0], [1998, 1, 1, 0, 41, 0, 0])
    log[3] = ev(5, 72, t(h=9), t(h=9, mi=2))                       # événement normal
    out = decode_journal(log, 3, NOW)
    assert [e.clock_suspect for e in out] == [False, True, True]
    assert out[1].duration is None and out[2].duration is None      # pas de durée absurde
    assert out[0].duration == timedelta(minutes=2)
    from dnet_diag.decoders import format_dt
    assert format_dt(out[2].time_on).endswith("(?)")


def test_node_row_keeps_fault_state_with_suspect_clock(book):
    log = blank_log()
    log[1] = ev(16, 78, [1998, 1, 1, 0, 31, 35, 0], active=True)
    s = snap_with({16: 78}, {})
    events = decode_journal(log, 1, NOW)
    row = build_node_rows(s, {}, [16], book, events)[0]
    assert row.etat == "faute" and row.duration is None and row.active_event.clock_suspect

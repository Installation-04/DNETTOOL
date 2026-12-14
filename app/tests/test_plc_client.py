"""PLCSource testé contre un faux LogixDriver (pas d'automate): vérifie la logique
de lecture, les tags absents, le fallback membre par membre et la reconnexion."""
import queue
import time
from collections import namedtuple

import pytest

from dnet_diag.config import Config
from dnet_diag.demo import to_dint7
from dnet_diag.plc_client import Poller, PLCSource
from dnet_diag.view import build_view

Tag = namedtuple("Tag", "tag value type error")
NOW = [2026, 12, 2, 12, 0, 0, 0]


class FakePLC:
    def __init__(self, values, struct_log=True):
        self.values = dict(values)
        self.struct_log = struct_log
        self.writes = []
        self.requests = []

    def read(self, *names):
        self.requests.append(names)
        out = []
        for n in names:
            if n in self.values:
                out.append(Tag(n, self.values[n], "X", None))
            else:
                out.append(Tag(n, None, None, f"Tag doesn't exist - {n}"))
        return out

    def write(self, *items):
        self.writes.extend(items)
        return Tag(items[0][0], items[0][1], "BOOL", None)


def full_values(cfg, struct_log=True):
    v = {
        cfg.tag("DNET_AnyFault"): True,
        cfg.tag("DNET_Count{64}"): [0] * 15 + [7] + [0] * 48,
        cfg.tag("DNET_LogIdx"): 1,
        cfg.tag("DNET_Now{7}"): NOW,
        cfg.tag("DNET_StdVersion"): 1,
        cfg.scanner_tag("I.Status.DeviceStatus{64}"): [0] * 16 + [78] + [0] * 47,
        cfg.scanner_tag("I.Status.ScannerAddress"): 1,
        cfg.scanner_tag("I.Status.ScannerStatus"): 1,
        cfg.scanner_tag("I.Status.ScrollingDeviceAddress"): 16,
        cfg.scanner_tag("I.Status.ScrollingDeviceStatus"): 78,
    }
    for b, val in dict(Run=True, Fault=False, DisableNetwork=False, DeviceFailure=True, Autoverify=False,
                       CommFailure=False, DupNodeFail=False, DnetPowerDetect=False).items():
        v[cfg.scanner_tag(f"I.StatusRegister.{b}")] = val
    log = [{"Node": 0, "Code": 0, "Active": False, "TimeOn": [0] * 7, "TimeOff": [0] * 7} for _ in range(20)]
    log[1] = {"Node": 16, "Code": 78, "Active": True, "TimeOn": [2026, 12, 2, 11, 45, 0, 0], "TimeOff": [0] * 7}
    if struct_log:
        v[cfg.tag("DNET_Log{20}")] = log
    else:
        for i, e in enumerate(log):
            for m in ("Node", "Code", "Active"):
                v[cfg.tag(f"DNET_Log[{i}].{m}")] = e[m]
            v[cfg.tag(f"DNET_Log[{i}].TimeOn{{7}}")] = e["TimeOn"]
            v[cfg.tag(f"DNET_Log[{i}].TimeOff{{7}}")] = e["TimeOff"]
    return v


def source(cfg, plc):
    s = PLCSource(cfg, "1.2.3.4")
    s.plc = plc
    s.connected = True
    return s


def test_full_read_single_request(book):
    cfg = Config(plc_ip="1.2.3.4", noeuds_scan_list=[16])
    plc = FakePLC(full_values(cfg))
    snap = source(cfg, plc).read()
    assert len(plc.requests) == 1                       # une seule requête read() multiple
    assert snap.missing == [] and snap.std_version == 1 and snap.any_fault is True
    assert snap.counts[15] == 7 and snap.device_status[16] == 78
    assert snap.status_register["DeviceFailure"] is True and len(snap.status_register) == 8
    vm = build_view(snap, cfg, book)
    assert vm.standard_ok and vm.faulted[0].mac == 16
    assert vm.events[0].duration.total_seconds() == 900       # 15 min, selon DNET_Now


def test_log_member_fallback(book):
    cfg = Config(plc_ip="1.2.3.4")
    plc = FakePLC(full_values(cfg, struct_log=False))
    snap = source(cfg, plc).read()
    assert snap.log is not None and snap.log[1].node == 16 and snap.log[1].active
    assert "DNET_Log" not in " ".join(snap.missing)


def test_standard_not_installed(book):
    cfg = Config(plc_ip="1.2.3.4")
    vals = {k: v for k, v in full_values(cfg).items() if "DNET_" not in k}
    snap = source(cfg, FakePLC(vals)).read()
    assert snap.connected and snap.std_version is None and snap.counts is None
    vm = build_view(snap, cfg, book)
    assert not vm.standard_ok
    assert any("Standard DNET non installé" in t for _, t in vm.notices)
    assert vm.any_fault is True        # déduit de StatusRegister.DeviceFailure -> pas de plantage
    assert vm.events == []


def test_only_version_tag_missing_is_not_reported_as_not_installed(book):
    """Cas vu sur un vrai automate: tous les tags du standard sont là sauf DNET_StdVersion."""
    cfg = Config(plc_ip="1.2.3.4", noeuds_scan_list=[16])
    vals = full_values(cfg)
    del vals[cfg.tag("DNET_StdVersion")]
    snap = source(cfg, FakePLC(vals)).read()
    vm = build_view(snap, cfg, book)
    assert snap.std_version is None and snap.standard_installed
    assert vm.core_missing == [] and vm.standard_ok
    texts = " ".join(t for _, t in vm.notices)
    assert "non installé" not in texts and "DNET_StdVersion est absent" in texts
    assert vm.faulted and vm.events                       # journal et noeuds toujours affichés


def test_newer_standard_warns(book):
    cfg = Config(plc_ip="1.2.3.4")
    vals = full_values(cfg)
    vals[cfg.tag("DNET_StdVersion")] = 2
    vm = build_view(source(cfg, FakePLC(vals)).read(), cfg, book)
    assert any("plus récente" in t for _, t in vm.notices)


def test_scanner_tags_missing(book):
    cfg = Config(plc_ip="1.2.3.4", scanner="Local:9")
    vals = {k: v for k, v in full_values(Config()).items()}      # valeurs pour Local:1 seulement
    snap = source(cfg, FakePLC(vals)).read()
    vm = build_view(snap, cfg, book)
    assert any("Tags du scanner introuvables" in t and "Local:9" in t for _, t in vm.notices)


def test_program_scope_names():
    cfg = Config(plc_ip="1.2.3.4", program_scope="MainProgram")
    plc = FakePLC(full_values(cfg))
    snap = source(cfg, plc).read()
    assert snap.missing == [] and snap.std_version == 1
    assert "Program:MainProgram.DNET_Count{64}" in plc.requests[0]


def test_write_refused_unless_enabled():
    cfg = Config(plc_ip="1.2.3.4", write_enabled=False)         # désactivé explicitement pour ce site
    plc = FakePLC({})
    with pytest.raises(PermissionError):
        source(cfg, plc).write("DNET_ResetCmd", True)
    assert plc.writes == []
    cfg.write_enabled = True
    s = source(cfg, plc)
    s.write("DNET_ResetCmd", True)
    assert plc.writes == [("DNET_ResetCmd", True)]
    with pytest.raises(PermissionError):
        s.write("DNET_Count[0]", 5)         # jamais autre chose que le reset


def test_poller_reconnects_after_failure():
    class Flaky:
        is_demo = True
        connected = False
        calls = 0

        def connect(self):
            self.connected = True

        def close(self):
            self.connected = False

        def read(self):
            self.calls += 1
            if self.calls == 2:
                raise ConnectionError("câble débranché")
            from dnet_diag.models import Snapshot
            return Snapshot(connected=True)

        def write(self, tag, value):
            return "ok"

    q = queue.Queue()
    p = Poller(Flaky(), 200, q)
    p.start()
    seen = []
    t0 = time.time()
    while time.time() - t0 < 8 and len(seen) < 3:
        try:
            kind, snap = q.get(timeout=1)
            seen.append(snap.connected)
        except queue.Empty:
            pass
    p.stop()
    assert seen[:3] == [True, False, True]


def test_poller_write_roundtrip():
    from dnet_diag.demo import DemoSource
    q = queue.Queue()
    src = DemoSource()
    p = Poller(src, 200, q)
    p.start()
    p.request_write("DNET_ResetCmd", True)
    msgs = []
    t0 = time.time()
    while time.time() - t0 < 5 and not any(m[0] == "write" for m in msgs):
        try:
            msgs.append(q.get(timeout=1))
        except queue.Empty:
            pass
    p.stop()
    assert any(m[0] == "write" and m[1] for m in msgs)
    assert sum(src._counts) == 0


def test_scanner_tag_override_changes_requested_tags():
    cfg = Config(plc_ip="1.2.3.4", scanner="Local:2", scanner_tags={"dev_status": "I.DeviceStatus", "status_register": "I.SR"})
    std, sc = source(cfg, FakePLC({}))._tag_lists()
    assert sc["dev_status"] == "Local:2:I.DeviceStatus{64}"
    assert sc["bit_Fault"] == "Local:2:I.SR.Fault"
    assert sc["scanner_status"] == "Local:2:I.Status.ScannerStatus"       # non surchargé: défaut

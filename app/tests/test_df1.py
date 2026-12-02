import pytest

from df1_sim import Df1Sim
from test_plc_client import FakePLC, full_values, source
from dnet_diag.config import Config
from dnet_diag.df1 import (ACK, DLE, ETX, NAK, STX, Df1Driver, Df1Error, Df1Parser, Df1TimeoutError,
                           bcc, build_frame, crc16, encode_ioi, split_count)
from dnet_diag.plc_client import PLCSource
from dnet_diag.view import build_view


# ------------------------------------------------------------------ couche lien
def test_frame_matches_rslogix_capture():
    """Capture RSLogix 5000 (Unconnected Send, DST=01, SRC=10h): le DLE de SRC est doublé,
    CMD=0B, STS=0, TNSW=0676h, FNC=0, Extra=0, service 52h, 2 mots de chemin."""
    msg = bytes([0x01, 0x10, 0x0B, 0x00, 0x76, 0x06, 0x00, 0x00, 0x52, 0x02, 0x20, 0x06, 0x24, 0x01])
    assert build_frame(msg).hex(" ").startswith("10 02 01 10 10 0b 00 76 06 00 00 52 02 20 06 24 01")


@pytest.mark.parametrize("crc", [False, True])
def test_frame_roundtrip_with_dle_stuffing(crc):
    msg = bytes([1, 0x10, 0x0B, 0, 0x10, 0x10, 0x10, 3, 2, 0x10])      # beaucoup de 0x10 et 0x03
    f = build_frame(msg, crc)
    assert f[:2] == bytes([DLE, STX]) and f.count(bytes([DLE, DLE])) >= 4
    ev = Df1Parser(crc).feed(f)
    assert ev == [("frame", msg, True)]


@pytest.mark.parametrize("crc", [False, True])
def test_bad_checksum_flagged(crc):
    f = bytearray(build_frame(b"\x01\x00\x0b\x00\x01\x00", crc))
    f[-1] ^= 0x55
    assert Df1Parser(crc).feed(bytes(f))[0][2] is False


def test_parser_ack_nak_split_chunks():
    p = Df1Parser()
    evs = p.feed(bytes([DLE])) + p.feed(bytes([ACK, DLE, NAK]))
    assert evs == [("ack",), ("nak",)]
    f = build_frame(b"\x00\x01\x4b\x00\x02\x00")
    evs = []
    for b in f:                                  # octet par octet
        evs += p.feed(bytes([b]))
    assert evs[0][0] == "frame" and evs[0][2]


def test_bcc_and_crc_values():
    assert bcc(bytes([1, 2, 3])) == 0xFA
    assert crc16(b"123456789") == 0xBB3D          # CRC-16/ARC (polynôme 0xA001), valeur de référence standard


# ---------------------------------------------------------------------- CIP
def test_encode_ioi():
    assert encode_ioi("DNET_Count").hex() == "910a" + b"DNET_Count".hex()
    assert encode_ioi("abc").hex() == "9103616263" + "00"                  # nom impair -> octet de remplissage
    assert encode_ioi("Local:1:I.Status.DeviceStatus[5]").hex().endswith("2805")
    assert encode_ioi("T[300]").hex().endswith("29002c01")
    assert split_count("Tab{64}") == ("Tab", 64) and split_count("x") == ("x", None)
    assert len(encode_ioi("Program:MainProgram.DNET_Count")) % 2 == 0


# ----------------------------------------------------------------------- pilote
def tags():
    return {"DNET_StdVersion": (0xC4, 1), "DNET_AnyFault": (0xC1, True),
            "DNET_Count": (0xC4, list(range(64))), "Local:1:I.StatusRegister.Run": (0xC1, True)}


def driver(sim, **kw):
    d = Df1Driver("SIM", serial_port=sim, timeout=0.5, **kw)
    d.open()
    return d


@pytest.mark.parametrize("crc", [False, True])
def test_read_scalar_bool_array_chunked(crc):
    sim = Df1Sim(tags(), use_crc=crc)
    d = driver(sim, use_crc=crc)
    assert d.device_name == "1769-L32E"
    ver, af, cnt, run = d.read("DNET_StdVersion", "DNET_AnyFault", "DNET_Count{64}", "Local:1:I.StatusRegister.Run")
    assert ver.value == 1 and af.value is True and run.value is True
    assert cnt.value == list(range(64))
    reads = [r for r in sim.requests if r[1].startswith("DNET_Count")]
    assert reads == [(0x4C, "DNET_Count", 32), (0x4C, "DNET_Count[32]", 32)]      # 2 blocs <= 244 octets


def test_missing_tag_is_tag_error_not_exception():
    d = driver(Df1Sim(tags()))
    t = d.read("DNET_Inconnu")
    assert t.value is None and "introuvable" in t.error


def test_nak_then_retry_succeeds():
    d = driver(Df1Sim(tags(), corrupt_first_reply=False))
    d._port.corrupt_first_reply = True
    t = d.read("DNET_StdVersion")
    assert t.value == 1


def test_timeout_raises_connection_error():
    sim = Df1Sim(tags(), silent=True)
    with pytest.raises(Df1TimeoutError) as e:
        driver(sim)
    assert "baud" in str(e.value) and isinstance(e.value, ConnectionError)


def test_fragmented_reply_reported():
    d = driver(Df1Sim(tags()))
    d._port.fragment = True
    t = d.read("DNET_StdVersion")                  # erreur de ce tag, pas une perte de lien
    assert t.value is None and "fragment" in t.error
    assert not issubclass(Df1Error, ConnectionError)


def test_write_bool():
    sim = Df1Sim({**tags(), "DNET_ResetCmd": (0xC1, False)})
    d = driver(sim)
    r = d.write(("DNET_ResetCmd", True))
    assert r.error is None and sim.tags["DNET_ResetCmd"][1] is True
    assert d.write(("DNET_Pas_La", True)).error


# ---------------------------------------------------- PLCSource en liaison série
def sim_from_values(values):
    t = {}
    for name, v in values.items():
        base = name.split("{")[0]
        if isinstance(v, bool):
            t[base] = (0xC1, v)
        elif isinstance(v, list):
            t[base] = (0xC4, v)
        else:
            t[base] = (0xC4, v)
    return Df1Sim(t)


def serial_source(cfg, sim):
    s = PLCSource(cfg, "SIM")
    s.plc = Df1Driver("SIM", serial_port=sim, timeout=0.5)
    s.plc.open()
    s.connected = True
    return s


def test_plcsource_serial_full_read(book):
    cfg = Config(comm="serial", serial_port="SIM", noeuds_scan_list=[16])
    sim = sim_from_values(full_values(cfg, struct_log=False))
    snap = serial_source(cfg, sim).read()
    assert snap.missing == [] and snap.std_version == 1 and snap.counts[15] == 7
    assert snap.device_status[16] == 78 and snap.status_register["DeviceFailure"] is True
    assert snap.log[1].node == 16 and snap.log[1].active and snap.log[1].time_on[:3] == [2026, 12, 2]
    vm = build_view(snap, cfg, book)
    assert vm.faulted[0].mac == 16 and vm.events[0].duration.total_seconds() == 900


def test_serial_log_cached_until_change(book):
    cfg = Config(comm="serial", serial_port="SIM")
    sim = sim_from_values(full_values(cfg, struct_log=False))
    src = serial_source(cfg, sim)
    src.read()
    n1 = len([r for r in sim.requests if "DNET_Log[" in r[1]])
    assert n1 == 100                                      # 20 entrées x 5 membres, une seule fois
    src.read()
    assert len([r for r in sim.requests if "DNET_Log[" in r[1]]) == n1       # cache: rien relu
    sim.tags["DNET_Count"] = (0xC4, [0] * 15 + [8] + [0] * 48)               # une faute de plus
    src.read()
    assert len([r for r in sim.requests if "DNET_Log[" in r[1]]) == 2 * n1    # changement -> relecture


def test_serial_standard_not_installed(book):
    cfg = Config(comm="serial", serial_port="SIM")
    vals = {k: v for k, v in full_values(cfg, struct_log=False).items() if "DNET_" not in k}
    snap = serial_source(cfg, sim_from_values(vals)).read()
    vm = build_view(snap, cfg, book)
    assert any("Standard DNET non installé" in t for _, t in vm.notices) and vm.any_fault is True


def test_serial_timeout_propagates_to_poller_as_disconnect():
    cfg = Config(comm="serial", serial_port="SIM")
    sim = sim_from_values(full_values(cfg, struct_log=False))
    src = serial_source(cfg, sim)
    sim.silent = True
    with pytest.raises(ConnectionError):
        src.read()


def test_serial_write_reset_needs_write_enabled():
    cfg = Config(comm="serial", serial_port="SIM", write_enabled=False)
    sim = Df1Sim({"DNET_ResetCmd": (0xC1, False)})
    src = serial_source(cfg, sim)
    with pytest.raises(PermissionError):
        src.write("DNET_ResetCmd", True)
    cfg.write_enabled = True
    src.write("DNET_ResetCmd", True)
    assert sim.tags["DNET_ResetCmd"][1] is True

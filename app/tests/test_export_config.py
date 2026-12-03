import csv

import pytest

from dnet_diag.config import Config, load_config
from dnet_diag.export import counters_csv, journal_csv, pdf_report, summary_text
from dnet_diag.models import Snapshot
from dnet_diag.view import build_view


def test_demo_view(demo_vm):
    assert demo_vm.any_fault is True
    assert [r.mac for r in demo_vm.faulted] == [16]
    assert demo_vm.faulted[0].code == 78
    assert [e.node for e in demo_vm.events] == [16, 16, 3, 9]       # plus récent d'abord
    assert demo_vm.events[0].active and demo_vm.events[0].duration.total_seconds() > 900
    assert demo_vm.scanner_label == "Run" and demo_vm.standard_ok


def test_journal_csv(tmp_path, demo_vm):
    p = tmp_path / "j.csv"
    assert journal_csv(p, demo_vm) == 4
    rows = list(csv.reader(open(p, encoding="utf-8-sig"), delimiter=";"))
    assert rows[0][0] == "Noeud" and rows[1][0] == "16" and rows[1][8] == "Active"
    assert journal_csv(p, demo_vm, node_filter=3) == 1


def test_counters_csv(tmp_path, demo_vm):
    p = tmp_path / "c.csv"
    assert counters_csv(p, demo_vm) == 4          # noeud 12 = 0 est omis
    rows = list(csv.reader(open(p, encoding="utf-8-sig"), delimiter=";"))
    assert ["16", "VFD convoyeur 2", "7"] in rows


def test_pdf(tmp_path, demo_vm):
    p = tmp_path / "r.pdf"
    pdf_report(p, demo_vm)
    assert p.read_bytes().startswith(b"%PDF") and p.stat().st_size > 2000


def test_pdf_offline(tmp_path, book):
    vm = build_view(Snapshot(connected=False, error="x"), Config(), book)
    p = tmp_path / "r.pdf"
    pdf_report(p, vm)
    assert p.read_bytes().startswith(b"%PDF")


def test_summary(demo_vm):
    t = summary_text(demo_vm)
    assert "Noeud 16 (VFD convoyeur 2): code 78" in t
    assert "Action recommandée" in t and "heure automate" in t


def test_summary_no_fault(book):
    from dnet_diag.demo import DemoSource, demo_config
    cfg = demo_config()
    s = DemoSource(cfg).read()
    s.device_status[16] = 16
    s.any_fault = False
    s.log[4].active = False
    s.log[4].time_off = s.log[4].time_on
    vm = build_view(s, cfg, book)
    assert summary_text(vm).splitlines()[1].startswith("Aucun défaut DeviceNet actif")


# ---------------------------------------------------------------------- config
def test_comm_path():
    assert Config(plc_ip="10.0.0.5", cpu_slot=None).comm_path() == "10.0.0.5"
    assert Config(plc_ip="10.0.0.5", cpu_slot=2).comm_path() == "10.0.0.5/2"
    assert Config(cpu_slot=0).comm_path("1.2.3.4") == "1.2.3.4/0"


def test_tag_names():
    c = Config(scanner="SDN_Remote")
    assert c.tag("DNET_Count") == "DNET_Count"
    assert c.scanner_tag("I.Status.DeviceStatus") == "SDN_Remote:I.Status.DeviceStatus"
    c = Config(program_scope="MainProgram")
    assert c.tag("DNET_Count") == "Program:MainProgram.DNET_Count"
    assert c.scanner_tag("I.Fault") == "Local:1:I.Fault"      # tag de module: toujours scope contrôleur


@pytest.mark.parametrize("val,expected", [(True, True), (False, False), ("true", False), (1, False), (None, True)])
def test_write_enabled_strict(tmp_path, val, expected):
    import json
    p = tmp_path / "c.json"
    d = {"plc_ip": "1.1.1.1"}
    if val is not None:
        d["write_enabled"] = val
    p.write_text(json.dumps(d))
    assert load_config(p).write_enabled is expected


def test_example_config_loads():
    from pathlib import Path
    cfg = load_config(Path(__file__).resolve().parents[2] / "config" / "exemple_client.json")
    assert cfg.write_enabled is True and cfg.noeuds_scan_list == [3, 16]


# --------------------------------------------------------------- config série
def test_serial_example_config():
    from pathlib import Path
    cfg = load_config(Path(__file__).resolve().parents[2] / "config" / "exemple_serie.json")
    assert cfg.is_serial and cfg.serial_port == "COM3" and cfg.baud == 19200
    assert cfg.parity == "N" and cfg.df1_crc is False and cfg.write_enabled is True


def test_ethernet_is_default_and_bad_comm_rejected(tmp_path):
    import json
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"plc_ip": "1.1.1.1"}))
    assert not load_config(p).is_serial
    p.write_text(json.dumps({"comm": "usb"}))
    with pytest.raises(ValueError):
        load_config(p)
    p.write_text(json.dumps({"comm": "serial", "parity": "X"}))
    with pytest.raises(ValueError):
        load_config(p)


def test_serial_port_open_failure_is_connection_error():
    from dnet_diag.df1 import Df1Driver
    with pytest.raises(ConnectionError, match="Impossible d'ouvrir"):
        Df1Driver("/dev/ttyINEXISTANT").open()


# ------------------------------------------- saisie client / noeuds depuis l'interface
def test_parse_node_names():
    from dnet_diag.config import parse_node_names
    assert parse_node_names("16 = VFD convoyeur 2\n3: Station I/O A\n# note\n\n12 Îlot de valves\n20 =") == {
        "16": "VFD convoyeur 2", "3": "Station I/O A", "12": "Îlot de valves"}
    for bad in ("VFD sans numéro", "64 = trop grand"):
        with pytest.raises(ValueError):
            parse_node_names(bad)


def test_parse_scan_list_and_format():
    from dnet_diag.config import format_scan_list, parse_scan_list
    assert parse_scan_list("3, 16, 20-22") == [3, 16, 20, 21, 22]
    assert parse_scan_list("  ") is None and parse_scan_list("5;5 4") == [4, 5]
    assert format_scan_list([3, 16, 20, 21, 22]) == "3, 16, 20-22" and format_scan_list(None) == ""
    for bad in ("abc", "70", "9-3", "1-99"):
        with pytest.raises(ValueError):
            parse_scan_list(bad)


def test_save_config_roundtrip_keeps_unknown_keys(tmp_path):
    import json
    from dnet_diag.config import save_config
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"_aide": "garder", "plc_ip": "1.1.1.1", "write_enabled": True}))
    cfg = load_config(p)
    cfg.client, cfg.site, cfg.noeuds, cfg.noeuds_scan_list = "ACME", "Ligne 2", {"16": "VFD"}, [3, 16]
    save_config(cfg)
    d = json.loads(p.read_text(encoding="utf-8"))
    assert d["_aide"] == "garder" and d["client"] == "ACME" and d["write_enabled"] is True
    again = load_config(p)
    assert again.noeuds == {"16": "VFD"} and again.noeuds_scan_list == [3, 16] and again.site == "Ligne 2"


def test_save_config_new_file_next_to_given_path(tmp_path):
    from dnet_diag.config import save_config
    cfg = Config(plc_ip="2.2.2.2", client="X")
    p = save_config(cfg, tmp_path / "nouveau.json")
    assert p.is_file() and cfg.path == p and load_config(p).client == "X"


def test_summary_and_pdf_include_hints(tmp_path, book):
    from dnet_diag.export import session_csv
    from dnet_diag.analysis import SessionTracker
    from test_analysis import real_world_snapshot
    vm = build_view(real_world_snapshot(), Config(client="ACME"), book)
    txt = summary_text(vm)
    assert "Pistes:" in txt and "cause commune" in txt
    pdf_report(tmp_path / "r.pdf", vm)
    assert (tmp_path / "r.pdf").read_bytes().startswith(b"%PDF")
    tr = SessionTracker()
    tr.update(vm)
    assert session_csv(tmp_path / "s.csv", tr.events) == 1


def test_counters_reset_is_available_by_default():
    assert Config().write_enabled is True


def test_keep_awake_default_and_roundtrip():
    from dnet_diag.config import config_from_dict, config_to_dict
    assert Config().keep_awake is True
    d = config_to_dict(Config(keep_awake=False))
    assert config_from_dict(d).keep_awake is False and config_from_dict({}).keep_awake is True


def test_power_is_a_noop_outside_windows(monkeypatch):
    import sys
    from dnet_diag import power
    monkeypatch.setattr(sys, "platform", "linux")
    assert power.keep_awake(True) is False and power.keep_awake(False) is False

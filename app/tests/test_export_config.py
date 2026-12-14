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


# ------------------------------------------------------------- PDF: entreprise et comparaison
def _png(path, size=(120, 60)):
    from PIL import Image
    Image.new("RGB", size, (20, 90, 160)).save(path)
    return str(path)


def test_pdf_with_branding_and_logo(tmp_path, demo_vm):
    plain, branded = tmp_path / "a.pdf", tmp_path / "b.pdf"
    from dnet_diag.export import pdf_report
    pdf_report(plain, demo_vm)
    pdf_report(branded, demo_vm, branding={"name": "Automatisation Tremblay", "contact": "514-555-0100\ninfo@exemple.ca",
                                           "logo": _png(tmp_path / "logo.png")})
    assert branded.read_bytes().startswith(b"%PDF") and branded.stat().st_size > plain.stat().st_size


def test_pdf_with_unreadable_logo_still_builds(tmp_path, demo_vm):
    from dnet_diag.export import pdf_report
    bad = tmp_path / "logo.png"
    bad.write_bytes(b"pas une image")
    pdf_report(tmp_path / "c.pdf", demo_vm, branding={"name": "X", "logo": str(bad)})
    assert (tmp_path / "c.pdf").stat().st_size > 1000


def test_pdf_since_last_visit_section(tmp_path, demo_vm):
    from dnet_diag.analysis import make_snapshot
    from dnet_diag.export import _since_visit, pdf_report
    old = make_snapshot(demo_vm)
    old["faulted"] = [{"mac": 5, "code": 78, "nom": "x"}]            # le 5 était en défaut avant, plus maintenant
    old["counts"] = {"16": 2}                                        # le noeud 16 a maintenant 7 fautes: +5
    pdf_report(tmp_path / "d.pdf", demo_vm, last_visit=old)
    assert (tmp_path / "d.pdf").stat().st_size > 1000

    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    ss = getSampleStyleSheet()
    items = _since_visit(demo_vm, old, ss["Heading2"], ss["BodyText"], ss["BodyText"], lambda h, d, w: ("table", h, d), mm)
    text = " ".join(getattr(i, "text", "") for i in items)
    assert "Rétablis" in text and "5 (" in text
    assert any(isinstance(i, tuple) and ["Noeud", "Nom", "Fautes comptées depuis"] == i[1] and any(r[2] == "+5" for r in i[2])
               for i in items)


def test_pdf_embeds_note_photos(tmp_path, demo_vm):
    from dnet_diag.export import pdf_report
    root = tmp_path / "pj"
    (root / "s1").mkdir(parents=True)
    _png(root / "s1" / "a.png", (400, 300))
    notes = [{"when": "2026-12-01 10:00:00", "text": "Armoire ouverte",
              "attachments": [{"id": "1", "name": "a.png", "file": "s1/a.png", "size": 1},
                              {"id": "2", "name": "schema.pdf", "file": "s1/schema.pdf", "size": 1},
                              {"id": "3", "name": "x.png", "file": "../hors.png", "size": 1}]}]
    plain, with_photo = tmp_path / "a.pdf", tmp_path / "b.pdf"
    pdf_report(plain, demo_vm, notes)
    pdf_report(with_photo, demo_vm, notes, attachments_root=root)
    assert with_photo.stat().st_size > plain.stat().st_size + 500                # la photo est dans le PDF


def test_scanner_tags_override_roundtrip_and_validation(tmp_path):
    from dnet_diag.config import SCANNER_TAG_DEFAULTS, clean_scanner_tags, config_from_dict, config_to_dict
    cfg = Config()
    assert cfg.scanner_path("dev_status") == SCANNER_TAG_DEFAULTS["dev_status"] and config_to_dict(cfg)["scanner_tags"] == {}
    d = {"scanner_tags": {"dev_status": "I.DeviceStatus", "status_register": "I.StatusRegister",   # 2e = valeur par défaut
                          "inconnu": "I.X", "scanner_status": "I.Status; DROP", "scrolling_status": "{x}",
                          "scanner_address": ""}}
    c = config_from_dict(d)
    assert c.scanner_tags == {"dev_status": "I.DeviceStatus"}
    assert c.scanner_path("dev_status") == "I.DeviceStatus" and c.scanner_path("scanner_status").endswith("ScannerStatus")
    again = config_from_dict(config_to_dict(c))
    assert again.scanner_tags == c.scanner_tags
    assert clean_scanner_tags(None) == {} and clean_scanner_tags({"dev_status": "I.A[3].B"}) == {"dev_status": "I.A[3].B"}
    assert config_from_dict({"scanner_tags": "pas un dict"}).scanner_tags == {}

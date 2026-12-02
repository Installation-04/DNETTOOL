"""Test de fumée de l'UI en mode démo. Nécessite un affichage (xvfb-run -a pytest)."""
import os
import time
import tkinter

import pytest

from dnet_diag.demo import demo_config


def _pump(app, seconds):
    t0 = time.time()
    while time.time() - t0 < seconds:
        app.update()
        time.sleep(0.02)


@pytest.fixture
def app(book):
    try:
        tkinter.Tk().destroy()
    except tkinter.TclError:
        pytest.skip("pas d'affichage (lancer avec xvfb-run)")
    from dnet_diag.ui.app import App
    a = App(demo_config(), book, demo=True, autoconnect=True)
    _pump(a, 1.5)
    yield a
    a._on_close()


def test_demo_renders(app):
    assert app.lbl_banner.cget("text") == "DÉFAUT DEVICENET"
    rows = [app.tree_nodes.item(i, "values") for i in app.tree_nodes.get_children()]
    r16 = next(r for r in rows if str(r[1]) == "16")
    assert "EN DÉFAUT" in r16[0] and str(r16[3]) == "78" and r16[2] == "VFD convoyeur 2"
    assert len(app.tree_journal.get_children()) == 4
    assert len(app.tree_scanner.get_children()) >= 12
    assert "ms" in app.lbl_conn.cget("text")


def test_node_click_opens_detail(app):
    app.tree_nodes.selection_set("n16")
    app._show_node("n16")
    _pump(app, 0.3)
    assert app.detail_win.winfo_exists()
    txt = app.detail_txt.get("1.0", "end")
    assert "Esclave absent" in txt and "Action recommandée" in txt and "alimentation" in txt


def test_journal_filter(app):
    app.filter_var.set("16 — VFD convoyeur 2")
    app._render_journal()
    assert len(app.tree_journal.get_children()) == 2


def test_codes_search(app):
    app.search_var.set("bus-off")
    app.update()
    assert len(app.tree_codes.get_children()) == 1


def test_theme_toggle(app):
    app.theme_switch.deselect()
    app.toggle_theme()
    _pump(app, 0.3)
    assert app.mode == "light"


def test_copy_summary(app):
    app.copy_summary()
    assert "Noeud 16" in app.clipboard_get()


def test_reset_flow_confirm_and_cancel(app, monkeypatch):
    from dnet_diag.ui import app as appmod
    assert str(app.btn_reset.cget("state")) == "normal"          # demo: write_enabled = True
    monkeypatch.setattr(appmod.messagebox, "askyesno", lambda *a, **k: False)
    before = sum(app.vm.snap.counts)
    app.reset_counters()
    _pump(app, 1.5)
    assert sum(app.vm.snap.counts) == before                      # annulé: rien n'est écrit
    monkeypatch.setattr(appmod.messagebox, "askyesno", lambda *a, **k: True)
    app.reset_counters()
    _pump(app, 2.5)
    assert sum(app.vm.snap.counts) == 0


def test_reset_disabled_without_write_enabled(book):
    try:
        tkinter.Tk().destroy()
    except tkinter.TclError:
        pytest.skip("pas d'affichage")
    from dnet_diag.ui.app import App
    cfg = demo_config()
    cfg.write_enabled = False
    a = App(cfg, book, demo=True, autoconnect=True)
    _pump(a, 1.5)
    assert str(a.btn_reset.cget("state")) == "disabled"
    a._on_close()


# -------------------------------------------------------------- nouveaux onglets et réglages
def test_new_tabs_render(app):
    for name in ("Réseau", "Session", "Statistiques", "Diagnostic"):
        app.tabs.set(name)
        _pump(app, 0.3)
    assert len(app._map_rects) == 64
    assert "Esclave absent" in app.txt_diag.get("1.0", "end")
    assert any(app.tree_stats.item(i, "values")[0] == "16" for i in app.tree_stats.get_children())
    assert len(app.tree_session.get_children()) >= 1                 # « Session démarrée »


def test_map_click_opens_detail(app):
    app.tabs.set("Réseau")
    _pump(app, 0.4)
    x0, y0, x1, y1, mac = next(r for r in app._map_rects if r[4] == 16)

    class Ev:
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
    app._on_map_click(Ev)
    _pump(app, 0.3)
    assert app.detail_win.winfo_exists() and app.detail_mac == 16


def test_only_faults_filter(app):
    n_all = len(app.tree_nodes.get_children())
    app.only_faults.select()
    app._render_nodes(app.vm)
    assert 0 < len(app.tree_nodes.get_children()) < n_all


def test_client_dialog_applies_names_and_scan_list(app):
    app.apply_client_settings("ACME inc.", "Ligne 3", "16 = Convoyeur principal\n3 = Station A", "3, 16")
    _pump(app, 0.3)
    assert "ACME inc." in app.title() and "Ligne 3" in app.title()
    rows = {str(app.tree_nodes.item(i, "values")[1]): app.tree_nodes.item(i, "values")[2]
            for i in app.tree_nodes.get_children()}
    assert rows == {"3": "Station A", "16": "Convoyeur principal"}
    assert "ACME inc." in app.lbl_banner_sub.cget("text")
    with pytest.raises(ValueError):
        app.apply_client_settings("", "", "pas valide", "")


def test_client_dialog_opens(app):
    app.open_client_dialog()
    _pump(app, 0.5)
    assert app.client_win.winfo_exists()
    app.client_win.destroy()


def test_rename_node_from_detail_window(app, tmp_path):
    app._show_node("n16")
    _pump(app, 0.4)
    assert app.detail_name.get() == "VFD convoyeur 2"
    app.detail_name.delete(0, "end")
    app.detail_name.insert(0, "Nouveau nom")
    app._save_node_name()
    _pump(app, 0.4)
    assert app.cfg.noeuds["16"] == "Nouveau nom"
    vals = [app.tree_nodes.item(i, "values") for i in app.tree_nodes.get_children()]
    assert any(v[2] == "Nouveau nom" for v in vals)


def test_session_records_new_fault_and_alert(app, monkeypatch):
    beeps = []
    monkeypatch.setattr(app, "_alert", lambda: beeps.append(1))
    app.sound_switch.select()
    src = app.poller.source
    src.read_orig = src.read

    def faulty():
        s = src.read_orig()
        s.device_status[5] = 72
        return s
    src.read = faulty
    _pump(app, 2.8)
    texts = [app.tree_session.item(i, "values")[4] for i in app.tree_session.get_children()]
    assert any("Passe en défaut: code 72" in t for t in texts)
    assert beeps                                                      # alerte déclenchée


# ----------------------------------------- clients mémorisés automatiquement (mode réel, sans connexion)
@pytest.fixture
def real_app(book, tmp_path):
    try:
        tkinter.Tk().destroy()
    except tkinter.TclError:
        pytest.skip("pas d'affichage")
    from dnet_diag.config import Config
    from dnet_diag.profiles import ProfileStore
    from dnet_diag.ui.app import App
    store = ProfileStore(tmp_path / "donnees")
    a = App(Config(), book, demo=False, autoconnect=False, store=store)
    _pump(a, 0.3)
    a.store_ref = store
    yield a
    a._on_close()


def test_settings_are_remembered_without_any_json_file(real_app):
    a, store = real_app, real_app.store_ref
    a.apply_client_settings("ACME inc.", "Ligne 3", "16 = Convoyeur\n3 = Station A", "3, 16",
                            comm="ethernet", plc_ip="192.168.1.11", cpu_slot="", scanner="Local:1",
                            program_scope="", poll_ms="1500", write_enabled=False, baud="19200", parity="N",
                            df1_crc=False, serial_port="")
    assert store.names() == ["ACME inc."]
    saved = store.get("ACME inc.")
    assert saved.plc_ip == "192.168.1.11" and saved.noeuds["16"] == "Convoyeur" and saved.poll_ms == 1500
    assert a.ip_var.get() == "192.168.1.11" and a.profile_var.get() == "ACME inc."
    # relance de l'application: le dernier client revient tout seul
    assert store.last().client == "ACME inc."


def test_switch_between_clients_and_new_client(real_app):
    a, store = real_app, real_app.store_ref
    a.apply_client_settings("Client A", "", "1 = Un", "", plc_ip="10.0.0.1")
    a._on_profile_select("＋ Nouveau client…")
    _pump(a, 0.3)
    assert a.cfg.client == "" and a.ip_var.get() == ""
    a.client_win.destroy()
    a.apply_client_settings("Client B", "", "2 = Deux", "", plc_ip="10.0.0.2")
    assert store.names() == ["Client A", "Client B"]
    a._on_profile_select("Client A")
    _pump(a, 0.3)
    assert a.cfg.noeuds == {"1": "Un"} and a.ip_var.get() == "10.0.0.1" and "Client A" in a.title()


def test_rename_client_replaces_old_profile(real_app):
    a, store = real_app, real_app.store_ref
    a.apply_client_settings("Ancien nom", "", "", "", plc_ip="10.0.0.1")
    a.apply_client_settings("Nouveau nom", "", "", "", plc_ip="10.0.0.1")
    assert store.names() == ["Nouveau nom"]


def test_invalid_connection_settings_are_rejected(real_app):
    a = real_app
    for bad in (dict(cpu_slot="x"), dict(baud="vite"), dict(parity="Z"), dict(scanner="Local 1;"),
                dict(program_scope="a b"), dict(poll_ms="50")):
        with pytest.raises(ValueError):
            a.apply_client_settings("X", "", "", "", **bad)


def test_serial_settings_switch_the_target_field(real_app):
    a = real_app
    a.apply_client_settings("Banc série", "", "", "", comm="serial", serial_port="COM3", baud="9600", parity="E",
                            df1_crc=True)
    assert a.cfg.is_serial and a.ip_var.get() == "COM3" and "9600" in a.lbl_target.cget("text")
    assert a.store_ref.get("Banc série").df1_crc is True


def test_rename_node_is_remembered(real_app):
    a = real_app
    a.apply_client_settings("ACME", "", "", "", plc_ip="1.1.1.1")
    a.detail_mac = 16
    a._open_detail()
    _pump(a, 0.3)
    a.detail_name.insert(0, "Convoyeur 2")
    a._save_node_name()
    assert a.store_ref.get("ACME").noeuds["16"] == "Convoyeur 2"

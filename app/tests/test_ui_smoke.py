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
    assert "EN DÉFAUT" in r16[0] and str(r16[4]) == "78" and r16[2] == "VFD convoyeur 2"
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
    monkeypatch.setattr(appmod, "ask_yes_no", lambda *a, **k: False)
    before = sum(app.vm.snap.counts)
    app.reset_counters()
    _pump(app, 1.5)
    assert sum(app.vm.snap.counts) == before                      # annulé: rien n'est écrit
    monkeypatch.setattr(appmod, "ask_yes_no", lambda *a, **k: True)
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


# ------------------- dossiers, sites et historique mémorisés automatiquement (mode réel, sans connexion)
@pytest.fixture
def real_app(book, tmp_path):
    try:
        tkinter.Tk().destroy()
    except tkinter.TclError:
        pytest.skip("pas d'affichage")
    from dnet_diag.config import Config
    from dnet_diag.demo import DemoSource
    from dnet_diag.profiles import ProfileStore
    from dnet_diag.ui.app import App
    store = ProfileStore(tmp_path / "donnees")
    a = App(Config(), book, demo=False, autoconnect=False, store=store,
            source_factory=lambda cfg: DemoSource(demo_config()))
    _pump(a, 0.3)
    a.store_ref = store
    yield a
    a._on_close()


def test_first_site_is_created_and_remembered_without_any_json_file(real_app):
    a, store = real_app, real_app.store_ref
    a.apply_client_settings("ACME inc.", "Ligne 3", "16 = Convoyeur | PowerFlex 525, 5 HP\n3 = Station A", "3, 16",
                            notes="Local à droite de l'entrée", comm="ethernet", plc_ip="192.168.1.11", cpu_slot="",
                            scanner="Local:1", program_scope="", poll_ms="1500", write_enabled=False, baud="19200",
                            parity="N", df1_crc=False, serial_port="")
    assert [i["name"] for i in store.children(None)] == ["ACME inc. — Ligne 3"]
    c = store.site_config(a.site_id)
    assert c.plc_ip == "192.168.1.11" and c.noeuds["16"] == "Convoyeur" and c.noeuds_desc["16"] == "PowerFlex 525, 5 HP"
    assert c.notes.startswith("Local") and c.poll_ms == 1500
    assert a.ip_var.get() == "192.168.1.11" and "ACME inc. — Ligne 3" in a.lbl_site.cget("text")
    assert store.last_config().client == "ACME inc."                    # relance: le dernier site revient seul


def test_folders_subfolders_and_sites_in_the_sidebar_tree(real_app):
    a, store = real_app, real_app.store_ref
    papetiere = a.create_folder("Papetière")
    a.current_folder = papetiere
    sub = a.create_folder("Ligne 1")
    assert store.breadcrumb(sub) == "Papetière / Ligne 1"
    a.current_folder = sub
    a.new_site()                                  # crée un site dans le sous-dossier, client = nom du dossier
    _pump(a, 0.5)
    assert a.client_win.winfo_exists()
    a.client_win.destroy()
    assert store.get_item(a.site_id)["parent"] == sub and a.cfg.client == "Ligne 1"
    a.apply_client_settings("Papetière ABC", "Ligne 1", "", "", plc_ip="10.1.1.1")
    tree = a.tree_sites
    assert tree.exists(papetiere) and tree.exists(sub) and tree.exists(a.site_id)
    assert tree.parent(a.site_id) == sub and tree.parent(sub) == papetiere
    assert "Papetière ABC — Ligne 1" in a.lbl_site.cget("text")
    a.current_folder = papetiere
    assert a.create_folder("ligne 1") is None                            # doublon (même parent, casse ignorée): refusé
    assert len(store.children(papetiere)) == 1


def test_select_site_in_tree_switches_to_it(real_app):
    a, store = real_app, real_app.store_ref
    a.apply_client_settings("Client A", "", "1 = Un", "", plc_ip="10.0.0.1")
    first = a.site_id
    a.current_folder = None
    a.new_site()
    a.client_win.destroy()
    a.apply_client_settings("Client B", "", "2 = Deux", "", plc_ip="10.0.0.2")
    assert a.site_id != first and a.ip_var.get() == "10.0.0.2"
    a.tree_sites.selection_set(first)
    _pump(a, 0.4)
    assert a.site_id == first and a.cfg.noeuds == {"1": "Un"} and a.ip_var.get() == "10.0.0.1" and "Client A" in a.title()


def test_move_and_delete_from_the_ui(real_app):
    a, store = real_app, real_app.store_ref
    a.apply_client_settings("X", "", "", "", plc_ip="1.1.1.1")
    s = a.site_id
    f = a.create_folder("Dossier")
    a.move_item(s, f)
    assert store.get_item(s)["parent"] == f and a.tree_sites.parent(s) == f
    a.move_item(f, f)                                                  # refusé (dans lui-même), pas de plantage
    assert store.get_item(f)["parent"] is None
    a.remove_item(f)                                                   # supprime le dossier et son site (le courant)
    assert store.children(None) == [] and a.site_id is None and a.cfg.client == ""


def test_tree_search_filters_by_name_ip_and_notes(real_app):
    a, store = real_app, real_app.store_ref
    a.apply_client_settings("Alpha", "", "", "", notes="clé chez le gardien", plc_ip="10.7.7.7")
    a.current_folder = None
    a.new_site()
    a.client_win.destroy()
    a.apply_client_settings("Beta", "", "", "", plc_ip="10.8.8.8")
    a.site_search.set("gardien")
    _pump(a, 0.3)
    assert len(a.tree_sites.get_children()) == 1 and "Alpha" in a.tree_sites.item(a.tree_sites.get_children()[0], "text")
    a.site_search.set("")
    _pump(a, 0.3)
    assert len(a.tree_sites.get_children()) == 2


def test_node_description_from_detail_window_and_grid_column(real_app):
    a = real_app
    a.apply_client_settings("ACME", "", "", "", plc_ip="1.1.1.1")
    a.connect()
    _pump(a, 2.0)                                                      # source de démonstration injectée
    a.detail_mac = 16
    a._open_detail()
    _pump(a, 0.4)
    a.detail_name.insert(0, "Convoyeur 2")
    a.detail_desc.insert("1.0", "PowerFlex 525\nmoteur 5 HP")
    a._save_node_name()
    _pump(a, 0.5)
    c = a.store_ref.site_config(a.site_id)
    assert c.noeuds["16"] == "Convoyeur 2" and c.noeuds_desc["16"] == "PowerFlex 525\nmoteur 5 HP"
    vals = [a.tree_nodes.item(i, "values") for i in a.tree_nodes.get_children()]
    assert any(v[2] == "Convoyeur 2" and v[3] == "PowerFlex 525 moteur 5 HP" for v in vals)


def test_history_notes_and_visits_with_delta(real_app):
    a, store = real_app, real_app.store_ref
    a.apply_client_settings("ACME", "", "", "", plc_ip="1.1.1.1")
    a.connect()
    _pump(a, 2.0)
    a.add_note("Mesuré 24,1 V au bout du câble")
    a.save_visit("Arrivée sur place")
    _pump(a, 0.5)
    assert len(store.interventions(a.site_id)) == 1 and len(store.snapshots(a.site_id)) == 1
    rows = [a.tree_history.item(i, "values") for i in a.tree_history.get_children()]
    assert {r[1] for r in rows} == {"Note", "Visite"}
    # une faute de plus sur le noeud 16 depuis la visite -> écart « +1 » dans Statistiques
    src = a.poller.source
    src._counts[16] += 1
    _pump(a, 2.5)
    st = {a.tree_stats.item(i, "values")[0]: a.tree_stats.item(i, "values")[3] for i in a.tree_stats.get_children()}
    assert st["16"] == "+1"
    # sélection d'une entrée -> détail; suppression
    a.tree_history.selection_set(a.tree_history.get_children()[0])
    _pump(a, 0.2)
    assert a.txt_history.get("1.0", "end").strip()
    a.remove_history("Note", 0)
    assert store.interventions(a.site_id) == []


def test_history_disabled_without_saved_site(book):
    try:
        tkinter.Tk().destroy()
    except tkinter.TclError:
        pytest.skip("pas d'affichage")
    from dnet_diag.ui.app import App
    a = App(demo_config(), book, demo=True, autoconnect=True)
    _pump(a, 1.0)
    assert a.tree_sites is None and not a._history_enabled()
    a.add_note("x")                                                    # pas de plantage: simple message
    a._on_close()


def test_invalid_connection_settings_are_rejected(real_app):
    a = real_app
    for bad in (dict(cpu_slot="x"), dict(baud="vite"), dict(parity="Z"), dict(scanner="Local 1;"),
                dict(program_scope="a b"), dict(poll_ms="50")):
        with pytest.raises(ValueError):
            a.apply_client_settings("X", "", "", "", **bad)
    with pytest.raises(ValueError):
        a.apply_client_settings("X", "", "ligne sans numéro", "")


def test_serial_settings_switch_the_target_field(real_app):
    a = real_app
    a.apply_client_settings("Banc série", "", "", "", comm="serial", serial_port="COM3", baud="9600", parity="E",
                            df1_crc=True)
    assert a.cfg.is_serial and a.ip_var.get() == "COM3" and "9600" in a.lbl_target.cget("text")
    assert a.store_ref.site_config(a.site_id).df1_crc is True


def test_sidebar_can_be_hidden(real_app):
    a = real_app
    _pump(a, 0.3)
    assert a.sidebar.winfo_ismapped()
    a.toggle_sidebar()
    _pump(a, 0.3)
    assert not a.sidebar.winfo_ismapped()
    a.toggle_sidebar()
    _pump(a, 0.3)
    assert a.sidebar.winfo_ismapped()


def test_reset_button_is_available_by_default_on_a_new_site(real_app):
    a = real_app
    a.apply_client_settings("ACME", "", "", "", plc_ip="1.1.1.1")
    a.connect()
    _pump(a, 2.0)
    assert a.cfg.write_enabled is True and str(a.btn_reset.cget("state")) == "normal"
    a.apply_client_settings("ACME", "", "", "", write_enabled=False)    # on peut le désactiver pour un site
    _pump(a, 0.5)
    assert str(a.btn_reset.cget("state")) == "disabled"


def test_automatic_backup_is_made_at_startup(book, tmp_path):
    try:
        tkinter.Tk().destroy()
    except tkinter.TclError:
        pytest.skip("pas d'affichage")
    from dnet_diag.config import Config
    from dnet_diag.profiles import ProfileStore
    from dnet_diag.ui.app import App
    store = ProfileStore(tmp_path / "d")
    store.create_site(Config(client="ACME"))
    a = App(store.last_config(), book, demo=False, store=store)
    _pump(a, 0.3)
    assert len(store.list_backups()) == 1
    a._on_close()


# ------------------------------------------------ surveillance longue: session persistante, veille, historique noeud
def test_session_events_survive_a_restart_and_flapping_is_flagged(real_app, book):
    from dnet_diag.ui.app import App
    a, store = real_app, real_app.store_ref
    a.apply_client_settings("ACME", "", "", "", plc_ip="1.1.1.1")
    a.connect()
    _pump(a, 2.0)
    src = a.poller.source
    orig = src.read
    state = {"down": False}

    def flap():
        s = orig()
        if state["down"]:
            s.device_status[5] = 72
        return s
    src.read = flap
    for _ in range(3):                                       # le noeud 5 tombe et revient 3 fois
        state["down"] = True
        _pump(a, 2.2)
        state["down"] = False
        _pump(a, 2.2)
    texts = [a.tree_session.item(i, "values")[4] for i in a.tree_session.get_children()]
    assert sum("Passe en défaut" in t for t in texts) == 3
    assert "3 chutes" in a.txt_diag.get("1.0", "end")        # piste « intermittent »
    saved = store.load_session(a.site_id)
    assert sum(e["kind"] == "apparition" for e in saved) == 3
    site, cfg = a.site_id, a.cfg
    a._on_close()
    from dnet_diag.demo import DemoSource
    b = App(store.site_config(site), book, demo=False, store=store, source_factory=lambda c: DemoSource(c))
    _pump(b, 0.4)
    prev = [b.tree_session.item(i, "values")[4] for i in b.tree_session.get_children()]
    assert sum("Passe en défaut" in t for t in prev) == 3     # relu depuis le disque au démarrage
    b._clear_session()
    assert store.load_session(site) == [] and b.tree_session.get_children() == ()
    b._on_close()


def test_keep_awake_follows_the_connection(real_app, monkeypatch):
    from dnet_diag import power
    calls = []
    monkeypatch.setattr(power, "keep_awake", lambda on: calls.append(on) or True)
    a = real_app
    a.apply_client_settings("ACME", "", "", "", plc_ip="1.1.1.1", keep_awake=True)
    a.connect()
    _pump(a, 1.0)
    a.disconnect()
    assert calls[0] is True and calls[-1] is False
    calls.clear()
    a.apply_client_settings("ACME", "", "", "", keep_awake=False)
    a.connect()
    _pump(a, 1.0)
    assert True not in calls                                   # désactivé pour ce site
    a.disconnect()


def test_node_detail_shows_its_history_and_fill_scan_list(real_app):
    import customtkinter as ctk
    a = real_app
    a.apply_client_settings("ACME", "", "", "", plc_ip="1.1.1.1")
    a.connect()
    _pump(a, 2.0)
    a._show_node("n16")
    _pump(a, 0.5)
    txt = a.detail_txt.get("1.0", "end")
    assert "Historique de ce noeud" in txt and "Journal:" in txt and "toujours actif" in txt
    entry = ctk.CTkEntry(a)
    a._fill_scan_list(entry)
    assert entry.get() == "3, 5, 9, 12, 16"
    a.disconnect()
    entry2 = ctk.CTkEntry(a)
    a._fill_scan_list(entry2)                                  # pas connecté: simple message
    assert entry2.get() == ""


# ------------------------------------------------------- boîtes de dialogue en français (pas celles du système)
def test_french_yes_no_and_string_dialogs(app):
    from dnet_diag.ui.dialogs import StringDialog, YesNoDialog
    d = YesNoDialog(app, "Supprimer", "Supprimer ce site ?", yes="Supprimer", no="Annuler", danger=True)
    _pump(app, 0.3)
    assert d.btn_yes.cget("text") == "Supprimer" and d.btn_no.cget("text") == "Annuler"
    d.btn_yes.invoke()
    assert d.result is True
    d2 = YesNoDialog(app, "t", "m")                            # défauts en français, « Non » par défaut
    assert d2.btn_yes.cget("text") == "Oui" and d2.btn_no.cget("text") == "Non"
    d2._cancel()
    assert d2.result is False
    s1 = StringDialog(app, "Nouveau dossier", "Nom du dossier :", "Initial")
    _pump(app, 0.3)
    assert s1.btn_ok.cget("text") == "OK" and s1.btn_cancel.cget("text") == "Annuler"
    s1.entry.delete(0, "end")
    s1.entry.insert(0, "Papetière")
    s1.btn_ok.invoke()
    assert s1.result == "Papetière"
    s2 = StringDialog(app, "t", "p")
    s2._cancel()
    assert s2.result is None


def test_no_english_system_dialogs_left_in_the_ui():
    """Les messagebox/simpledialog de Tk suivent la langue de Windows (Yes/No, Cancel): on utilise les nôtres."""
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "dnet_diag" / "ui" / "app.py").read_text(encoding="utf-8")
    assert "messagebox" not in src and "simpledialog" not in src

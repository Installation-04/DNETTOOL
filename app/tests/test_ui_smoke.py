"""Interface principale (tkinter/ttk, style Windows classique). Nécessite un affichage: xvfb-run -a pytest."""
import time
import tkinter

import pytest

from dnet_diag import APP_NAME, __version__
from dnet_diag.config import Config
from dnet_diag.demo import DemoSource, demo_config
from dnet_diag.prefs import Preferences
from dnet_diag.profiles import ProfileStore


def _pump(app, seconds):
    t0 = time.time()
    while time.time() - t0 < seconds:
        app.update()
        time.sleep(0.02)


def _wait(app, cond, timeout=6.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        app.update()
        if cond():
            return True
        time.sleep(0.02)
    return False


def _need_display():
    try:
        tkinter.Tk().destroy()
    except tkinter.TclError:
        pytest.skip("pas d'affichage (lancer avec xvfb-run)")


def menu_labels(menu):
    out = []
    for i in range(menu.index("end") + 1):
        if menu.type(i) != "separator":
            out.append(menu.entrycget(i, "label"))
    return out


def menu_index(menu, label):
    for i in range(menu.index("end") + 1):
        if menu.type(i) != "separator" and menu.entrycget(i, "label") == label:
            return i
    raise KeyError(label)


@pytest.fixture
def app(book):
    _need_display()
    from dnet_diag.ui.app import App
    a = App(demo_config(), book, demo=True, autoconnect=True)
    _pump(a, 1.5)
    yield a
    a._on_close()


@pytest.fixture
def real_app(book, tmp_path):
    """Application « réelle » (sites mémorisés, préférences sur disque) alimentée par la source de démonstration."""
    _need_display()
    from dnet_diag.ui.app import App
    store = ProfileStore(tmp_path / "donnees")
    prefs = Preferences(tmp_path / "prefs")
    checks = []

    def fake_check(include_prereleases=True):
        from dnet_diag.updater import UpdateResult
        checks.append(include_prereleases)
        return UpdateResult("a_jour", __version__)
    a = App(Config(), book, demo=False, store=store, source_factory=lambda cfg: DemoSource(demo_config()),
            prefs=prefs, update_checker=fake_check)
    _pump(a, 0.3)
    a.store_ref, a.prefs_ref, a.checks = store, prefs, checks
    yield a
    a._on_close()


# ============================================================ affichage de base (démo)
def test_demo_renders(app):
    assert app.lbl_banner.cget("text") == "DÉFAUT DEVICENET"
    rows = [app.tree_nodes.item(i, "values") for i in app.tree_nodes.get_children()]
    r16 = next(r for r in rows if str(r[1]) == "16")
    assert "EN DÉFAUT" in r16[0] and str(r16[4]) == "78" and r16[2] == "VFD convoyeur 2"
    assert len(app.tree_journal.get_children()) == 4
    assert len(app.tree_scanner.get_children()) >= 12
    assert "ms" in app.lbl_conn.cget("text") and "Heure automate" in app.lbl_plc.cget("text")
    assert APP_NAME in app.title() and "MODE DÉMO" in app.title()


def test_node_click_opens_detail(app):
    app.tree_nodes.selection_set("n16")
    app._show_node("n16")
    _pump(app, 0.3)
    assert app.detail_win.winfo_exists()
    txt = app.detail_txt.get()
    assert "Esclave absent" in txt and "Action recommandée" in txt and "alimentation" in txt


def test_journal_filter(app):
    app.filter_var.set("16 — VFD convoyeur 2")
    app._render_journal()
    assert len(app.tree_journal.get_children()) == 2


def test_codes_search(app):
    app.search_var.set("bus-off")
    app.update()
    assert len(app.tree_codes.get_children()) == 1


def test_theme_toggle_is_remembered(real_app):
    a = real_app
    assert a.mode == "clair" and not a.var_dark.get()
    a.var_dark.set(True)
    a.toggle_theme()
    _pump(a, 0.3)
    assert a.mode == "sombre" and Preferences(a.prefs_ref.dir).get("theme") == "sombre"
    a.var_dark.set(False)
    a.toggle_theme()
    assert a.mode == "clair"


def test_copy_summary(app):
    app.copy_summary()
    assert "Noeud 16" in app.clipboard_get()


def test_reset_flow_confirm_and_cancel(app, monkeypatch):
    from dnet_diag.ui import app as appmod
    assert str(app.btn_reset.cget("state")) == "normal"          # démo: autorisé
    monkeypatch.setattr(appmod, "ask_yes_no", lambda *a, **k: False)
    before = sum(app.vm.snap.counts)
    app.reset_counters()
    _pump(app, 1.5)
    assert sum(app.vm.snap.counts) == before                      # annulé: rien n'est écrit
    monkeypatch.setattr(appmod, "ask_yes_no", lambda *a, **k: True)
    app.reset_counters()
    _pump(app, 2.5)
    assert sum(app.vm.snap.counts) == 0


def test_reset_disabled_when_turned_off_for_the_site(book):
    _need_display()
    from dnet_diag.ui.app import App
    cfg = demo_config()
    cfg.write_enabled = False
    a = App(cfg, book, demo=True, autoconnect=True)
    _pump(a, 1.5)
    assert str(a.btn_reset.cget("state")) == "disabled"
    assert str(a.menu_conn.entrycget(menu_index(a.menu_conn, "Remettre les compteurs à zéro…"), "state")) == "disabled"
    a._on_close()


def test_new_tabs_render(app):
    for name in ("Réseau", "Session", "Statistiques", "Historique", "Diagnostic"):
        app.select_tab(name)
        _pump(app, 0.3)
    assert len(app._map_rects) == 64
    assert "Esclave absent" in app.txt_diag.get()
    assert any(app.tree_stats.item(i, "values")[0] == "16" for i in app.tree_stats.get_children())
    assert len(app.tree_session.get_children()) >= 1                 # « Session démarrée »


def test_map_click_opens_detail(app):
    app.select_tab("Réseau")
    _pump(app, 0.4)
    x0, y0, x1, y1, mac = next(r for r in app._map_rects if r[4] == 16)

    class Ev:
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
    app._on_map_click(Ev)
    _pump(app, 0.3)
    assert app.detail_win.winfo_exists() and app.detail_mac == 16


def test_only_faults_filter(app):
    n_all = len(app.tree_nodes.get_children())
    app.var_only_faults.set(True)
    app._render_nodes(app.vm)
    assert 0 < len(app.tree_nodes.get_children()) < n_all


# ===================================================================== barre de menus
def test_menu_bar_is_a_classic_windows_menu(app):
    top = menu_labels(app.menubar)
    assert top == ["Fichier", "Édition", "Affichage", "Connexion", "Options", "Aide"]
    f = menu_labels(app.menu_file)
    assert "Quitter" in f and "Rapport PDF…" in f and "Sauvegarder tous les sites…" in f and "Nouveau site…" in f
    assert "Réglages du site…" in menu_labels(app.menu_edit) and "Copier le résumé" in menu_labels(app.menu_edit)
    assert menu_labels(app.menu_tabs) == ["Noeuds", "Réseau", "Journal", "Session", "Statistiques", "Historique",
                                          "Diagnostic", "Scanner", "Codes"]
    o = menu_labels(app.menu_options)
    assert "Alerte sonore à chaque nouvelle faute" in o and "Vérifier les mises à jour au démarrage" in o
    h = menu_labels(app.menu_help)
    assert f"À propos de {APP_NAME}…" in h and "Rechercher les mises à jour…" in h
    assert app.menu_file.entrycget(menu_index(app.menu_file, "Quitter"), "accelerator") == "Alt+F4"
    assert app.menu_conn.entrycget(0, "accelerator") == "F5"


def test_menu_entries_follow_the_connection_state(app):
    assert menu_labels(app.menu_conn)[0] == "Déconnecter"            # démo connectée
    app.menu_conn.invoke(0)
    _pump(app, 0.4)
    assert app.poller is None and menu_labels(app.menu_conn)[0] == "Connecter"
    assert str(app.menu_file.entrycget(menu_index(app.menu_file, "Rapport PDF…"), "state")) == "disabled"
    assert str(app.btn_pdf.cget("state")) == "disabled"
    app.menu_conn.invoke(0)
    _pump(app, 1.5)
    assert app.poller is not None and str(app.btn_pdf.cget("state")) == "normal"


def test_keyboard_shortcuts_and_tabs(app):
    # Sous Windows, les événements clavier simulés vont à la fenêtre qui a le focus.
    app.focus_force()
    _pump(app, 0.2)
    app.event_generate("<Control-Key-2>", when="now")
    _pump(app, 0.2)
    assert app.tabs.select() == str(app.tab_frames["Réseau"])
    app.select_tab("Codes")
    assert app.tabs.tab(app.tabs.select(), "text") == "Codes"
    app.menu_tabs.invoke(menu_index(app.menu_tabs, "Journal"))
    assert app.tabs.tab(app.tabs.select(), "text") == "Journal"


def test_options_menu_persists_preferences(real_app):
    a = real_app
    a.menu_options.invoke(menu_index(a.menu_options, "Alerte sonore à chaque nouvelle faute"))
    a.menu_options.invoke(menu_index(a.menu_options, "Vérifier les mises à jour au démarrage"))
    a.menu_options.invoke(menu_index(a.menu_options, "Inclure les préversions"))
    p = Preferences(a.prefs_ref.dir)
    assert p.get("sound") is True and p.get("check_updates") is False and p.get("include_prereleases") is False


def test_options_menu_per_site_settings(real_app):
    a = real_app
    a.apply_client_settings("ACME", "", "", "", plc_ip="1.1.1.1")
    a.menu_options.invoke(menu_index(a.menu_options, "Empêcher la mise en veille du PC pendant la connexion"))
    a.menu_options.invoke(menu_index(a.menu_options, "Autoriser la remise à zéro des compteurs (ce site)"))
    c = a.store_ref.site_config(a.site_id)
    assert c.keep_awake is False and c.write_enabled is False


def test_sidebar_can_be_hidden_and_is_remembered(real_app):
    a = real_app
    _pump(a, 0.3)
    shown = lambda: str(a.sidebar) in [str(p) for p in a.paned.panes()]
    assert shown()
    a.var_sidebar.set(False)
    a.toggle_sidebar()
    assert not shown() and Preferences(a.prefs_ref.dir).get("sidebar") is False
    a.focus_search()                                           # le raccourci Ctrl+F rouvre le panneau
    assert shown()


# ============================================ réglages du site (feuille de propriétés)
def test_settings_dialog_tabs_and_apply(real_app):
    a, store = real_app, real_app.store_ref
    a.open_client_dialog()
    _pump(a, 0.4)
    d = a.client_win
    assert [d.nb.tab(i, "text") for i in range(d.nb.index("end"))] == ["Général", "Connexion", "Noeuds", "Options"]
    d.e_client.insert(0, "ACME inc.")
    d.e_site.insert(0, "Ligne 3")
    d.t_notes.set("Local à droite de l'entrée")
    d.e_ip.insert(0, "192.168.1.11")
    d.e_scan.insert(0, "3, 16")
    d.t_names.set("16 = Convoyeur | PowerFlex 525\n3 = Station A")
    assert d.apply() is True
    c = store.site_config(a.site_id)
    assert c.client == "ACME inc." and c.plc_ip == "192.168.1.11" and c.noeuds_desc["16"] == "PowerFlex 525"
    assert c.notes.startswith("Local") and c.noeuds_scan_list == [3, 16]
    assert "ACME inc." in a.title() and a.ip_var.get() == "192.168.1.11"
    d.ok()
    _pump(a, 0.2)
    assert not d.winfo_exists()


def test_settings_dialog_import_eds(real_app, tmp_path):
    a = real_app
    a.open_client_dialog()
    _pump(a, 0.4)
    d = a.client_win
    f = tmp_path / "x.eds"
    f.write_text('[Device]\n VendName = "ACME";\n ProdName = "Drive 9";\n', encoding="utf-8")
    d.t_names.set("16 = Convoyeur")
    d.import_eds(str(f), 16)
    assert d.t_names.get().strip() == "16 = Convoyeur | ACME"
    d.import_eds(str(f), 4)
    assert "4 = Drive 9 | ACME" in d.t_names.get()
    d.destroy()


def test_settings_dialog_rejects_bad_input_and_keeps_open(real_app):
    a = real_app
    a.open_client_dialog()
    _pump(a, 0.3)
    d = a.client_win
    d.e_slot.insert(0, "x")
    assert d.apply() is False and "Slot" in d.msg.cget("text")
    d.ok()
    assert d.winfo_exists()                                      # reste ouvert tant que la saisie est invalide
    d.e_slot.delete(0, "end")
    d.t_names.set("ligne sans numéro")
    assert d.apply() is False
    d.destroy()


def test_settings_dialog_comm_toggle_serial_fields(real_app):
    a = real_app
    a.open_client_dialog(tab=1)
    _pump(a, 0.3)
    d = a.client_win
    assert d.nb.index(d.nb.select()) == 1
    assert str(d.e_port.cget("state")) == "disabled" and str(d.e_ip.cget("state")) == "normal"
    d.var_comm.set("serial")
    assert str(d.e_port.cget("state")) == "normal" and str(d.e_ip.cget("state")) == "disabled"
    d.e_port.insert(0, "COM3")
    d.cb_baud.set("9600")
    d.cb_par.set("E")
    d.cb_crc.set("CRC")
    assert d.apply() is True
    assert a.cfg.is_serial and a.ip_var.get() == "COM3" and "9600" in a.lbl_target.cget("text")
    assert a.store_ref.site_config(a.site_id).df1_crc is True
    d.destroy()


# ========================= sites, dossiers et historique mémorisés automatiquement (mode réel)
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
    assert store.last_config().client == "ACME inc."


def test_folders_subfolders_and_sites_in_the_tree(real_app):
    a, store = real_app, real_app.store_ref
    papetiere = a.create_folder("Papetière")
    a.current_folder = papetiere
    sub = a.create_folder("Ligne 1")
    assert store.breadcrumb(sub) == "Papetière / Ligne 1"
    a.current_folder = sub
    a.new_site()
    _pump(a, 0.5)
    assert a.client_win.winfo_exists()
    a.client_win.destroy()
    assert store.get_item(a.site_id)["parent"] == sub and a.cfg.client == "Ligne 1"
    a.apply_client_settings("Papetière ABC", "Ligne 1", "", "", plc_ip="10.1.1.1")
    tree = a.tree_sites
    assert tree.exists(papetiere) and tree.exists(sub) and tree.exists(a.site_id)
    assert tree.parent(a.site_id) == sub and tree.parent(sub) == papetiere
    a.current_folder = papetiere
    assert a.create_folder("ligne 1") is None                            # doublon refusé
    assert len(store.children(papetiere)) == 1


def test_select_site_in_tree_switches_to_it(real_app):
    a = real_app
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
    a.move_item(f, f)                                                  # refusé, pas de plantage
    assert store.get_item(f)["parent"] is None
    a.remove_item(f)
    assert store.children(None) == [] and a.site_id is None and a.cfg.client == ""


def test_tree_search_filters_by_name_ip_and_notes(real_app):
    a = real_app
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
    _pump(a, 2.0)
    a.detail_mac = 16
    a._open_detail()
    _pump(a, 0.4)
    a.detail_name.insert(0, "Convoyeur 2")
    a.detail_desc.set("PowerFlex 525\nmoteur 5 HP")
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
    src = a.poller.source
    src._counts[16] += 1
    _pump(a, 2.5)
    st = {a.tree_stats.item(i, "values")[0]: a.tree_stats.item(i, "values")[3] for i in a.tree_stats.get_children()}
    assert st["16"] == "+1"
    a.tree_history.selection_set(a.tree_history.get_children()[0])
    _pump(a, 0.2)
    assert a.txt_history.get().strip()
    a.remove_history("Note", 0)
    assert store.interventions(a.site_id) == []


def test_history_disabled_without_saved_site(app):
    assert app.tree_sites is None and not app._history_enabled()
    app.add_note("x")                                                   # pas de plantage: simple message


def test_invalid_connection_settings_are_rejected(real_app):
    a = real_app
    for bad in (dict(cpu_slot="x"), dict(baud="vite"), dict(parity="Z"), dict(scanner="Local 1;"),
                dict(program_scope="a b"), dict(poll_ms="50")):
        with pytest.raises(ValueError):
            a.apply_client_settings("X", "", "", "", **bad)
    with pytest.raises(ValueError):
        a.apply_client_settings("X", "", "ligne sans numéro", "")


def test_reset_button_available_by_default_and_can_be_turned_off(real_app):
    a = real_app
    a.apply_client_settings("ACME", "", "", "", plc_ip="1.1.1.1")
    a.connect()
    _pump(a, 2.0)
    assert a.cfg.write_enabled is True and str(a.btn_reset.cget("state")) == "normal"
    a.apply_client_settings("ACME", "", "", "", write_enabled=False)
    _pump(a, 0.5)
    assert str(a.btn_reset.cget("state")) == "disabled" and a.var_write.get() is False


def test_automatic_backup_is_made_at_startup(book, tmp_path):
    _need_display()
    from dnet_diag.ui.app import App
    store = ProfileStore(tmp_path / "d")
    store.create_site(Config(client="ACME"))
    a = App(store.last_config(), book, demo=False, store=store)
    _pump(a, 0.3)
    assert len(store.list_backups()) == 1
    a._on_close()


# ------------------------------------------------ surveillance longue: session persistante, veille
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
    for _ in range(3):
        state["down"] = True
        _pump(a, 2.2)
        state["down"] = False
        _pump(a, 2.2)
    texts = [a.tree_session.item(i, "values")[4] for i in a.tree_session.get_children()]
    assert sum("Passe en défaut" in t for t in texts) == 3
    assert "3 chutes" in a.txt_diag.get()
    assert sum(e["kind"] == "apparition" for e in store.load_session(a.site_id)) == 3
    site = a.site_id
    a._on_close()
    b = App(store.site_config(site), book, demo=False, store=store, source_factory=lambda c: DemoSource(c))
    _pump(b, 0.4)
    prev = [b.tree_session.item(i, "values")[4] for i in b.tree_session.get_children()]
    assert sum("Passe en défaut" in t for t in prev) == 3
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
    assert True not in calls
    a.disconnect()


def test_node_detail_shows_its_history_and_fill_scan_list(real_app):
    from tkinter import ttk
    a = real_app
    a.apply_client_settings("ACME", "", "", "", plc_ip="1.1.1.1")
    a.connect()
    _pump(a, 2.0)
    a._show_node("n16")
    _pump(a, 0.5)
    txt = a.detail_txt.get()
    assert "Historique de ce noeud" in txt and "Journal:" in txt and "toujours actif" in txt
    entry = ttk.Entry(a)
    a._fill_scan_list(entry)
    assert entry.get() == "3, 5, 9, 12, 16"
    a.disconnect()
    entry2 = ttk.Entry(a)
    a._fill_scan_list(entry2)
    assert entry2.get() == ""


# ============================================ mises à jour et « À propos »
def fake_release(tag="v0.2.0-beta.1", body="- Nouvelle interface\n- Installateur Windows"):
    from dnet_diag.updater import Asset, ReleaseInfo
    return ReleaseInfo(tag, tag.lstrip("v"), f"DNET Tool {tag}", body, f"https://github.com/x/{tag}", True,
                       "2026-12-10T10:00:00Z",
                       [Asset(f"DNET_Tool_Setup_{tag}.exe", "https://x/setup", 25_000_000),
                        Asset("SHA256SUMS.txt", "https://x/sums", 300)])


def test_about_dialog_shows_version_and_system_info(app):
    app.show_about()
    _pump(app, 0.4)
    from dnet_diag.ui.updates import AboutDialog
    d = [w for w in app.winfo_children() if isinstance(w, AboutDialog)][0]
    text = d.info.get()
    assert __version__ in text and APP_NAME in text and "Python" in text and "Données" in text
    d.copy_info()
    assert __version__ in app.clipboard_get()
    d.destroy()


def test_update_dialog_up_to_date(real_app):
    from dnet_diag.ui.updates import UpdateDialog
    a = real_app
    d = UpdateDialog(a)
    assert _wait(a, lambda: "dernière version" in d.lbl_status.cget("text"))
    assert a.checks == [True]                                       # préversions incluses par défaut
    assert a.prefs_ref.get("last_update_check") != ""               # la vérification est notée (1 fois par jour)
    d.destroy()


def test_update_dialog_error_offers_retry(real_app):
    from dnet_diag.ui.updates import UpdateDialog
    from dnet_diag.updater import UpdateResult
    a = real_app
    a.update_checker = lambda include_prereleases=True: UpdateResult("erreur", __version__, error="Impossible de joindre GitHub")
    d = UpdateDialog(a)
    assert _wait(a, lambda: "Impossible de vérifier" in d.lbl_status.cget("text"))
    assert "Impossible de joindre GitHub" in d.lbl_status.cget("text") and d.btn_retry.winfo_ismapped()
    assert d.btn_github.winfo_ismapped()                            # télécharger à la main reste possible (ex. erreur de certificat)
    assert a.prefs_ref.get("last_update_check") == ""               # une erreur n'est pas comptée comme vérification
    d.destroy()


def test_update_dialog_new_version_download_verify_install(real_app, monkeypatch, tmp_path):
    from dnet_diag import updater
    from dnet_diag.ui import updates as updmod
    from dnet_diag.updater import UpdateResult
    a = real_app
    rel = fake_release()
    a.update_checker = lambda include_prereleases=True: UpdateResult("nouvelle_version", __version__, rel)
    monkeypatch.setattr(updater, "downloads_dir", lambda: tmp_path)
    progress_seen = []

    def fake_download(url, dest, progress=None, cancel=None, timeout=30):
        dest.write_bytes(b"installateur")
        progress(6, 12)
        progress(12, 12)
        progress_seen.append(url)
        return dest
    monkeypatch.setattr(updater, "download_file", fake_download)
    monkeypatch.setattr(updater, "fetch_text", lambda url, timeout=12: "somme")
    monkeypatch.setattr(updater, "verify_download", lambda path, name, sums: True)
    launched = []
    monkeypatch.setattr(updater, "run_installer", lambda path, silent=True: launched.append((path.name, silent)))
    monkeypatch.setattr(updater, "is_installed_copy", lambda: True)
    monkeypatch.setattr(updmod, "ask_yes_no", lambda *a_, **k: True)
    closed = []
    monkeypatch.setattr(a, "_on_close", lambda: closed.append(True))

    d = updmod.UpdateDialog(a)
    assert _wait(a, lambda: "nouvelle version est disponible" in d.lbl_status.cget("text"))
    assert rel.tag in d.lbl_status.cget("text") and "23.8 Mo" in d.lbl_status.cget("text")
    assert "Nouvelle interface" in d.notes.get() and d.btn_download.winfo_ismapped()
    assert "Mise à jour disponible" in a.menu_help.entrycget(a.UPDATE_MENU_INDEX, "label")
    d.btn_download.invoke()
    assert _wait(a, lambda: "vérifié" in d.lbl_status.cget("text"))
    assert progress_seen == ["https://x/setup"] and (tmp_path / "DNET_Tool_Setup_v0.2.0-beta.1.exe").is_file()
    assert d.btn_install.winfo_ismapped() and d.btn_folder.winfo_ismapped()
    d.btn_install.invoke()
    assert launched == [("DNET_Tool_Setup_v0.2.0-beta.1.exe", True)]      # installation silencieuse (copie installée)
    assert closed == [True]


def test_update_dialog_checksum_failure_blocks_install(real_app, monkeypatch, tmp_path):
    from dnet_diag import updater
    from dnet_diag.ui import updates as updmod
    from dnet_diag.updater import UpdateResult, UpdateError
    a = real_app
    rel = fake_release()
    a.update_checker = lambda include_prereleases=True: UpdateResult("nouvelle_version", __version__, rel)
    dl = tmp_path / "telechargements"
    dl.mkdir()
    monkeypatch.setattr(updater, "downloads_dir", lambda: dl)
    monkeypatch.setattr(updater, "download_file", lambda url, dest, progress=None, cancel=None, timeout=30: dest.write_bytes(b"x") or dest)
    monkeypatch.setattr(updater, "fetch_text", lambda url, timeout=12: "somme")
    monkeypatch.setattr(updater, "verify_download", lambda path, name, sums: False)
    d = updmod.UpdateDialog(a)
    assert _wait(a, lambda: d.btn_download.winfo_ismapped())
    d.btn_download.invoke()
    assert _wait(a, lambda: "Échec" in d.lbl_status.cget("text"))
    assert "SHA-256" in d.lbl_status.cget("text") and not d.btn_install.winfo_ismapped()
    assert list(dl.iterdir()) == []                           # le fichier suspect est supprimé
    d.destroy()


def test_startup_update_check_marks_the_menu_without_popup(real_app):
    from dnet_diag.updater import UpdateResult
    a = real_app
    a.update_checker = lambda include_prereleases=True: UpdateResult("nouvelle_version", __version__, fake_release())
    a._startup_update_check()
    assert _wait(a, lambda: a.update_result is not None)
    assert "Mise à jour disponible : v0.2.0-beta.1" in a.menu_help.entrycget(a.UPDATE_MENU_INDEX, "label")
    assert "Nouvelle version disponible" in a.lbl_msg.cget("text")


def test_automatic_check_at_startup_only_when_due(book, tmp_path):
    _need_display()
    from dnet_diag.ui.app import App
    from dnet_diag.updater import UpdateResult
    calls = []

    def checker(include_prereleases=True):
        calls.append(1)
        return UpdateResult("a_jour", __version__)
    store = ProfileStore(tmp_path / "d")
    prefs = Preferences(tmp_path / "p")
    a = App(Config(), book, demo=False, store=store, prefs=prefs, update_checker=checker)
    a.after_cancel  # (planification interne: on déclenche directement le délai de 2,5 s)
    assert prefs.update_check_due() is True
    a._startup_update_check()
    assert _wait(a, lambda: calls)
    a._on_close()
    prefs.mark_update_checked()
    assert prefs.update_check_due() is False                       # déjà vérifié aujourd'hui: pas de nouvel appel
    prefs.set("check_updates", False)
    prefs.set("last_update_check", "")
    assert prefs.update_check_due() is False                       # désactivé dans Options


# ============================================ boîtes de dialogue en français, pas de CustomTkinter
def test_french_yes_no_and_string_dialogs(app):
    from dnet_diag.ui.dialogs import StringDialog, YesNoDialog
    d = YesNoDialog(app, "Supprimer", "Supprimer ce site ?", yes="Supprimer", no="Annuler")
    _pump(app, 0.3)
    assert d.btn_yes.cget("text") == "Supprimer" and d.btn_no.cget("text") == "Annuler"
    d.btn_yes.invoke()
    assert d.result is True
    d2 = YesNoDialog(app, "t", "m")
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


def test_no_system_dialogs_and_no_customtkinter_left():
    """Les messagebox/simpledialog de Tk suivent la langue de Windows (Yes/No, Cancel); CustomTkinter est retiré."""
    from pathlib import Path
    ui = Path(__file__).resolve().parents[1] / "dnet_diag" / "ui"
    for f in ui.glob("*.py"):
        src = f.read_text(encoding="utf-8")
        assert "messagebox" not in src and "simpledialog" not in src and "customtkinter" not in src, f.name
    reqs = (Path(__file__).resolve().parents[1] / "requirements.txt").read_text(encoding="utf-8")
    assert "customtkinter" not in reqs


# ============================================================ support et exports CSV
def test_support_info_copied_without_client_name(real_app):
    a = real_app
    a.apply_client_settings("ClientSecret SA", "Usine X", "", "", plc_ip="10.9.8.7")
    a.copy_support_info()
    txt = a.clipboard_get()
    assert "DNET Tool" in txt and "10.9.8.7" in txt
    assert "ClientSecret" not in txt and "Usine X" not in txt


def test_help_menu_has_support_entries(real_app):
    a = real_app
    labels = [a.menu_help.entrycget(i, "label") for i in range(a.menu_help.index("end") + 1)
              if a.menu_help.type(i) == "command"]
    assert "Copier les infos de support" in labels and "Ouvrir le dossier des journaux" in labels
    assert "Mise à jour" not in a.menu_help.entrycget(a.UPDATE_MENU_INDEX, "label")      # l'index n'a pas bougé
    assert a.menu_help.entrycget(a.UPDATE_MENU_INDEX, "label").startswith("Rechercher")


def test_export_all_csv_from_menu(real_app, monkeypatch, tmp_path):
    from tkinter import filedialog
    a = real_app
    a.connect()
    _pump(a, 1.0)
    out = tmp_path / "csv"
    monkeypatch.setattr(filedialog, "askdirectory", lambda **k: str(out))
    a.export_all()
    names = sorted(p.name.split("_", 2)[2] for p in out.glob("*.csv"))
    assert "journal.csv" in names and "statistiques.csv" in names and "compteurs.csv" in names


def test_export_menu_entries_exist(real_app):
    ex = real_app.menu_export if hasattr(real_app, "menu_export") else None
    labels = []
    for i in range(real_app.menu_file.index("end") + 1):
        if real_app.menu_file.type(i) == "cascade":
            sub = real_app.nametowidget(real_app.menu_file.entrycget(i, "menu"))
            labels += [sub.entrycget(j, "label") for j in range(sub.index("end") + 1) if sub.type(j) == "command"]
    assert "Statistiques par noeud (CSV)…" in labels and "Historique du site (CSV)…" in labels
    assert "Tout exporter en CSV dans un dossier…" in labels


def test_company_dialog_saves_branding_and_pdf_uses_it(real_app, monkeypatch, tmp_path):
    from PIL import Image
    from tkinter import filedialog
    from dnet_diag.ui import app as app_mod
    a = real_app
    logo = tmp_path / "logo.png"
    Image.new("RGB", (50, 25), (9, 9, 9)).save(logo)
    orig = app_mod.CompanyDialog

    class Auto(orig):                      # remplit le dialogue puis valide, comme le ferait l'utilisateur
        def __init__(self, parent, *args):
            super().__init__(parent, *args)
            self.name.insert(0, "Automatisation Tremblay")
            self.contact.insert("1.0", "514-555-0100")
            self.set_picked_logo(str(logo))
            self.after(50, self._ok)
    monkeypatch.setattr(app_mod, "CompanyDialog", Auto)
    a.edit_company()
    b = a.prefs_ref.branding()
    assert b["name"] == "Automatisation Tremblay" and b["contact"] == "514-555-0100" and b["logo"].endswith("logo.png")
    a.connect()
    _pump(a, 1.0)
    out = tmp_path / "r.pdf"
    monkeypatch.setattr(filedialog, "asksaveasfilename", lambda **k: str(out))
    a.export_pdf()
    assert out.read_bytes().startswith(b"%PDF")


def test_company_menu_entry_exists(real_app):
    labels = [real_app.menu_options.entrycget(i, "label") for i in range(real_app.menu_options.index("end") + 1)
              if real_app.menu_options.type(i) == "command"]
    assert "Mon entreprise (rapports PDF)…" in labels


# ============================================================ tendances et clignotement
def test_stats_trend_chart_and_modes(app):
    _pump(app, 0.3)
    assert app.chart.title.startswith("Fautes par jour (7")
    assert len(app.chart.data) == 7
    app.var_trend.set("30")
    app._render_stats(app.vm)
    assert len(app.chart.data) == 30 and "30 derniers jours" in app.chart.title
    app.var_trend.set("heure")
    app._render_stats(app.vm)
    assert len(app.chart.data) == 24 and "heure" in app.chart.title
    app.chart.update()                                    # le dessin ne plante pas, même sans données


def test_flash_option_persists_and_flashes_on_new_fault(real_app, monkeypatch):
    from dnet_diag import power
    a = real_app
    calls = []
    monkeypatch.setattr(power, "flash_taskbar", lambda hwnd, count=5: calls.append(hwnd) or True)
    a.menu_options.invoke(menu_index(a.menu_options, "Faire clignoter la barre des tâches à une nouvelle faute"))
    assert Preferences(a.prefs_ref.dir).get("flash") is False
    a.menu_options.invoke(menu_index(a.menu_options, "Faire clignoter la barre des tâches à une nouvelle faute"))
    assert Preferences(a.prefs_ref.dir).get("flash") is True
    a.connect()
    _pump(a, 2.0)
    assert not calls                                      # la faute déjà présente au départ n'est pas « nouvelle »
    src = a.poller.source
    orig = src.read

    def fall():
        snap = orig()
        snap.device_status[5] = 72                        # le noeud 5 tombe
        return snap
    src.read = fall
    _pump(a, 2.2)
    assert calls, "une nouvelle faute doit faire clignoter la barre des tâches"
    a.menu_options.invoke(menu_index(a.menu_options, "Faire clignoter la barre des tâches à une nouvelle faute"))
    calls.clear()
    src.read = orig
    _pump(a, 2.2)
    src.read = fall
    _pump(a, 2.2)
    assert not calls                                      # option décochée: pas de clignotement


def test_flash_taskbar_is_noop_off_windows():
    from dnet_diag import power
    import sys
    if not sys.platform.startswith("win"):
        assert power.flash_taskbar(1234) is False


# ============================================================ pièces jointes
def test_attach_photo_to_note_and_open_remove(real_app, monkeypatch, tmp_path):
    from PIL import Image
    from dnet_diag.ui import app as app_mod
    a = real_app
    a.apply_client_settings("ACME", "", "", "", plc_ip="1.1.1.1")
    a.add_note("Câble remplacé")
    a.select_tab("Historique")
    _pump(a, 0.3)
    a.attach_to_note([str(tmp_path / "absent.png")])                      # aucune note sélectionnée: rien ne plante
    row = a.tree_history.get_children()[0]
    a.tree_history.selection_set(row)
    photo = tmp_path / "photo.jpg"
    Image.new("RGB", (2400, 1800), (5, 5, 5)).save(photo)
    a.attach_to_note([str(photo), str(tmp_path / "absent.png")])         # une bonne, une introuvable
    notes = a.store_ref.interventions(a.site_id)
    assert len(notes[0]["attachments"]) == 1
    txt = a.tree_history.item(a.tree_history.get_children()[0], "values")[2]
    assert "1 pièce jointe" in txt
    assert "photo.jpg" in a.txt_history.get()
    opened = []
    monkeypatch.setattr("dnet_diag.ui.updates.open_folder", lambda p: opened.append(str(p)))
    a.open_attachment(notes[0]["attachments"][0])
    assert opened and opened[0].endswith(".jpg")
    monkeypatch.setattr(app_mod, "ask_yes_no", lambda *args, **k: True)
    a.remove_attachment(0, notes[0]["attachments"][0])
    assert not a.store_ref.interventions(a.site_id)[0]["attachments"]


def test_backup_dialog_defaults_to_zip_with_attachments(real_app, monkeypatch, tmp_path):
    from PIL import Image
    from tkinter import filedialog
    a = real_app
    a.apply_client_settings("ACME", "", "", "", plc_ip="1.1.1.1")
    a.add_note("n")
    photo = tmp_path / "p.png"
    Image.new("RGB", (100, 100)).save(photo)
    a.store_ref.add_attachment(a.site_id, 0, photo)
    target = tmp_path / "sauvegarde.zip"
    seen = {}
    monkeypatch.setattr(filedialog, "asksaveasfilename", lambda **k: seen.update(k) or str(target))
    a.backup_all()
    assert seen["defaultextension"] == ".zip" and target.is_file()
    import zipfile
    assert any(n.startswith("pieces_jointes/") for n in zipfile.ZipFile(target).namelist())


# ============================================================ choix du port COM (mode série)
def _fake_ports(monkeypatch, ports):
    from dnet_diag import serial_ports
    monkeypatch.setattr(serial_ports, "list_ports", lambda: [serial_ports.PortInfo(d, desc) for d, desc in ports])


def test_toolbar_shows_port_list_in_serial_mode(real_app, monkeypatch):
    a = real_app
    _fake_ports(monkeypatch, [("COM3", "USB Serial Port (COM3)"), ("COM11", "Prolific USB-to-Serial")])
    assert a.ip_entry.winfo_manager() == "pack" and a.port_combo.winfo_manager() == ""     # Ethernet: champ IP
    a.apply_client_settings("ACME", "", "", "", comm="serial", serial_port="COM3", baud=19200)
    _pump(a, 0.2)
    assert a.port_combo.winfo_manager() == "pack" and a.ip_entry.winfo_manager() == ""
    assert list(a.port_combo.cget("values")) == ["COM3 — USB Serial Port", "COM11 — Prolific USB-to-Serial"]
    assert a.ip_var.get() == "COM3" and "Port série" in a.lbl_target.cget("text")
    a.port_combo.set("COM11 — Prolific USB-to-Serial")
    a.port_combo.event_generate("<<ComboboxSelected>>")
    assert a.ip_var.get() == "COM11"                                  # seul le nom du port est gardé
    a.apply_client_settings("ACME", "", "", "", comm="ethernet", plc_ip="1.2.3.4")
    assert a.ip_entry.winfo_manager() == "pack" and a.port_combo.winfo_manager() == ""


def test_connect_uses_device_even_if_label_was_typed(real_app, monkeypatch):
    a = real_app
    _fake_ports(monkeypatch, [("COM7", "Adaptateur")])
    a.apply_client_settings("ACME", "", "", "", comm="serial", serial_port="COM1", baud=9600)
    seen = []

    a.source_factory = None
    monkeypatch.setattr(app_mod_plc(), "PLCSource", lambda cfg, ip: (seen.append(ip), DemoSource(demo_config()))[1])
    a.ip_var.set("COM7 — Adaptateur")
    a.connect()
    assert seen == ["COM7"] and a.cfg.serial_port == "COM7"
    a.disconnect()


def app_mod_plc():
    from dnet_diag.ui import app as app_mod
    return app_mod


def test_refresh_button_reports_ports(real_app, monkeypatch):
    a = real_app
    a.apply_client_settings("ACME", "", "", "", comm="serial", serial_port="", baud=19200)
    _fake_ports(monkeypatch, [])
    a._refresh_ports_clicked()
    assert "Aucun port série détecté" in a.lbl_msg.cget("text")
    _fake_ports(monkeypatch, [("COM5", "x"), ("COM6", "y")])
    a._refresh_ports_clicked()
    assert "2 ports série détectés" in a.lbl_msg.cget("text") and "COM5, COM6" in a.lbl_msg.cget("text")


def test_settings_dialog_port_list_and_saves_device(real_app, monkeypatch):
    a = real_app
    _fake_ports(monkeypatch, [("COM3", "USB Serial Port (COM3)")])
    a.apply_client_settings("ACME", "", "", "", comm="serial", serial_port="", baud=19200)
    a.open_client_dialog(tab=1)
    _pump(a, 0.2)
    dlg = a.settings_dialog if hasattr(a, "settings_dialog") else [w for w in a.winfo_children() if w.winfo_class() == "Toplevel"][-1]
    assert list(dlg.e_port.cget("values")) == ["COM3 — USB Serial Port"]
    assert "1 port détecté" in dlg.lbl_ports.cget("text")
    dlg.e_port.set("COM3 — USB Serial Port")                         # choix dans la liste
    assert dlg.values()["serial_port"] == "COM3"
    dlg.e_port.set("COM42")                                          # saisie libre toujours possible
    assert dlg.values()["serial_port"] == "COM42"
    _fake_ports(monkeypatch, [])
    dlg.refresh_ports()
    assert "Aucun port série détecté" in dlg.lbl_ports.cget("text")
    dlg.destroy()


def test_english_menus_tabs_and_language_option(book, tmp_path):
    """Langue « en » au démarrage: menus, barre d'outils et onglets traduits; l'option de langue est enregistrée."""
    _need_display()
    from dnet_diag import i18n
    from dnet_diag.ui.app import App
    prefs = Preferences(tmp_path / "prefs")
    i18n.set_language("en")
    a = None
    try:
        a = App(Config(), book, demo=True, source_factory=lambda cfg: DemoSource(demo_config()), prefs=prefs)
        _pump(a, 0.3)
        labels = [a.menubar.entrycget(i, "label") for i in range(a.menubar.index("end") + 1)]
        assert labels == ["File", "Edit", "View", "Connection", "Options", "Help"]
        assert a.btn_pdf.cget("text") == "PDF report" and a.btn_connect.cget("text") == "Connect"
        assert [a.tabs.tab(i, "text") for i in range(a.tabs.index("end"))][:3] == ["Nodes", "Network", "Log"]
        a.select_tab("Journal")                               # les clés internes restent en français
        a.var_lang.set("fr")
        a._on_language("fr")
        assert prefs.get("language") == "fr"
        assert "restart" in a.lbl_msg.cget("text").lower()
    finally:
        if a is not None:
            a._on_close()
        i18n.set_language("fr")

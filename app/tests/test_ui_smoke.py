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

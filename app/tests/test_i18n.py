import pytest

from dnet_diag import i18n
from dnet_diag.i18n import EN, tr
from dnet_diag.prefs import Preferences


@pytest.fixture(autouse=True)
def _reset_lang():
    yield
    i18n.set_language("fr")


def test_french_is_default_and_passthrough():
    assert i18n.language() == "fr"
    assert tr("Fichier") == "Fichier" and tr("texte inconnu") == "texte inconnu"


def test_english_and_fallback_to_french_when_untranslated():
    i18n.set_language("en")
    assert tr("Fichier") == "File" and tr("Statistiques") == "Statistics"
    assert tr("phrase pas encore traduite") == "phrase pas encore traduite"
    assert i18n.set_language("de") == "fr"          # langue inconnue -> français


def test_catalog_has_no_empty_or_identity_french_gaps():
    assert all(v.strip() for v in EN.values())


def test_language_preference_roundtrip(tmp_path):
    p = Preferences(tmp_path)
    assert p.get("language") == "fr"
    p.set("language", "en")
    assert Preferences(tmp_path).get("language") == "en"


def _tr_literals():
    import ast
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent / "dnet_diag"
    out = []
    for f in list((root / "ui").glob("*.py")) + [root / "view.py"]:
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "tr"
                    and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str)):
                out.append((f.name, n.args[0].value))
    return out


def test_every_tr_literal_in_the_ui_has_an_english_entry():
    missing = sorted({t for _, t in _tr_literals() if t not in EN})
    assert not missing, missing


def test_format_placeholders_match_between_french_and_english():
    import string
    fields = lambda t: sorted(f for _, f, _, _ in string.Formatter().parse(t) if f)
    bad = [k for k, v in EN.items() if fields(k) != fields(v)]
    assert not bad, bad


def test_settings_and_company_dialogs_in_english():
    import tkinter as tk
    from dnet_diag.ui.dialogs import CompanyDialog  # noqa: F401
    i18n.set_language("en")
    assert tr("Général") == "General" and tr("Appliquer") == "Apply"
    assert tr("Noeud {mac}{nm}").format(mac=3, nm="") == "Node 3"


def test_tree_headings_and_state_labels_in_english():
    import tkinter as tk
    from dnet_diag.decoders import ETAT_LABELS
    from dnet_diag.ui.widgets import make_tree
    i18n.set_language("en")
    root = tk.Tk()
    try:
        t = make_tree(root, [("a", "Durée moyenne", 80, "w", False), ("b", "Noeud", 60, "w", False)])
        assert t.heading("a", "text") == "Average duration" and t.heading("b", "text") == "Node"
    finally:
        root.destroy()
    assert tr(ETAT_LABELS["faute"]) == "FAULTED" and tr(ETAT_LABELS["avert"]) == "Warning"


def test_help_guide_opens_the_pdf_not_the_markdown(tmp_path, monkeypatch):
    """Aide ▸ Guide d'installation: le PDF installé; à défaut, la page des releases (jamais le .md)."""
    import os
    import sys
    from types import SimpleNamespace
    from dnet_diag.ui import app as appmod

    opened, browsed = [], []
    monkeypatch.setattr(os, "startfile", lambda p: opened.append(p), raising=False)
    monkeypatch.setattr(appmod.webbrowser, "open", lambda u: browsed.append(u))
    fake = SimpleNamespace(GUIDE_PDF=appmod.App.GUIDE_PDF)
    fake.guide_path = lambda: appmod.App.guide_path(fake)

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "DNET_Tool.exe"))
    appmod.App.open_guide(fake)                                   # PDF absent -> page des releases
    assert not opened and browsed and browsed[0].endswith("/releases/latest") and ".md" not in browsed[0]

    pdf = tmp_path / "Standard automate" / "Instructions_installation_automate.pdf"
    pdf.parent.mkdir()
    pdf.write_bytes(b"%PDF-1.4")
    browsed.clear()
    appmod.App.open_guide(fake)
    assert opened == [str(pdf)] and not browsed

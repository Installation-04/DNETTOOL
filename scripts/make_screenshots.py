#!/usr/bin/env python3
"""Régénère les captures du README (docs/images) avec des données fictives.
Linux: xvfb-run -a python scripts/make_screenshots.py   (rendu « clam », proche du rendu Windows)"""
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

from dnet_diag import __version__  # noqa: E402
from dnet_diag.analysis import make_snapshot  # noqa: E402
from dnet_diag.codes import CodeBook  # noqa: E402
from dnet_diag.config import Config  # noqa: E402
from dnet_diag.demo import DemoSource, demo_config, to_dint7  # noqa: E402
from dnet_diag.models import RawEvent  # noqa: E402
from dnet_diag.prefs import Preferences  # noqa: E402
from dnet_diag.profiles import ProfileStore  # noqa: E402
from dnet_diag.ui.app import App  # noqa: E402
from dnet_diag.ui.snapshot import grab_window  # noqa: E402
from dnet_diag.updater import Asset, ReleaseInfo, UpdateResult  # noqa: E402
from dnet_diag.view import build_view  # noqa: E402

OUT = ROOT / "docs" / "images"
W, H = 1280, 780


def pump(a, seconds):
    t = time.time()
    while time.time() - t < seconds:
        a.update()
        time.sleep(0.02)


def shot(app, name):
    grab_window(app, str(OUT / f"{name}.png"))
    print(name)


def site_cfg(client, site, ip, names, descs, notes):
    return Config(client=client, site=site, plc_ip=ip, scanner="Local:1", noeuds=names, noeuds_desc=descs, notes=notes)


def fill_store(store):
    """Quelques dossiers, sous-dossiers et sites fictifs."""
    papet = store.create_folder("Papetière ABC")
    l1 = store.create_folder("Ligne 1", papet)
    store.create_folder("Ligne 2", papet)
    usine = store.create_folder("Usine Tremblay")
    store.create_site(site_cfg("Usine Tremblay", "Emballage", "192.168.20.10", {}, {}, ""), usine)
    names = {"3": "Station I/O A", "5": "Station I/O B", "9": "Capteur laser palettiseur", "12": "Îlot de valves",
             "16": "VFD convoyeur 2"}
    descs = {"3": "Point I/O 1734, armoire A, 24 Vcc", "5": "Point I/O 1734, armoire B",
             "9": "Laser SICK DT50, palettiseur", "12": "Festo CPX, 8 valves, côté quai",
             "16": "PowerFlex 525, moteur 5 HP, convoyeur 2, local B"}
    notes = ("Local électrique à droite de l'entrée B; la clé est au poste de garde.\n"
             "Contact: Marc (maintenance) 418 555-0142. Réseau DeviceNet 125 kbps, terminaisons aux noeuds 3 et 24.")
    sid = store.create_site(site_cfg("Papetière ABC", "Ligne 1 — convoyeurs", "192.168.10.11", names, descs, notes), l1)
    store.add_intervention(sid, "Remplacé le connecteur du noeud 16 (broche CAN_L oxydée). Mesuré 24,1 V au bout du câble.",
                           "2026-11-18 14:20:00")
    store.add_intervention(sid, "Terminaison de 121 Ω ajoutée au noeud 24 (manquante).", "2026-11-25 09:05:00")
    snap = make_snapshot(build_view(DemoSource(demo_config()).read(), demo_config(), CodeBook.load()),
                         "Avant le changement du câble principal", datetime(2026, 11, 25, 9, 30))
    snap["counts"] = {"16": 4, "9": 3, "3": 2, "5": 1}
    store.add_snapshot(sid, snap)
    store.set_last(sid)
    return sid, store.site_config(sid)


def fake_update(include_prereleases=True):
    rel = ReleaseInfo("v0.2.0-beta.1", "0.2.0-beta.1", "DNET Tool v0.2.0-beta.1",
                      "- Nouvelle interface: menus Fichier, Édition, Affichage, Connexion, Options et Aide.\n"
                      "- Installateur Windows (Menu Démarrer, désinstallation).\n"
                      "- Mises à jour intégrées avec contrôle SHA-256.", "https://github.com/Installation-04/DNETTOOL/releases",
                      True, "2026-12-10T10:00:00Z",
                      [Asset("DNET_Tool_Setup_v0.2.0-beta.1.exe", "https://x/s", 24_900_000), Asset("SHA256SUMS.txt", "https://x/h", 300)])
    return UpdateResult("nouvelle_version", __version__, rel)


def make_app(theme, store, update_checker=None):
    sid, cfg = fill_store(store)
    a = App(cfg, CodeBook.load(), demo=False, theme=theme, store=store, source_factory=lambda c: DemoSource(c),
            prefs=Preferences(persist=False), update_checker=update_checker or (lambda include_prereleases=True: UpdateResult("a_jour", __version__)))
    a.geometry(f"{W}x{H}+0+0")
    pump(a, 0.6)
    a.ip_var.set(cfg.plc_ip)
    a.connect()
    pump(a, 2.2)
    return a


def inject_outage(a):
    """Panne de réseau simulée: les noeuds 12 à 19 décrochent ensemble (codes 72 et 78)."""
    src = a.poller.source
    orig = src.read

    def read():
        s = orig()
        now = datetime(*s.now[:6])
        for n in range(12, 20):
            s.device_status[n] = 72 if n % 3 else 78
            s.counts[n] = max(s.counts[n], 1)
        s.any_fault = True
        for i, n in enumerate(range(12, 20)):
            s.log[5 + i] = RawEvent(n, s.device_status[n], True, to_dint7(now - timedelta(seconds=140)), [0] * 7)
        s.log_idx = 12
        return s
    src.read = read


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        a = make_app("clair", ProfileStore(Path(tmp) / "a"), fake_update)
        a.select_tab("Noeuds"); pump(a, 0.5); shot(a, "noeuds")
        a.select_tab("Historique"); pump(a, 0.5)
        a.tree_history.selection_set(a.tree_history.get_children()[-1]); pump(a, 0.3); shot(a, "historique")
        # Menu Fichier ouvert (menu natif posé sous la barre de menus)
        a.select_tab("Noeuds"); pump(a, 0.3)
        a.menu_file.post(a.winfo_rootx() + 6, a.winfo_rooty()); pump(a, 0.5); shot(a, "menu-fichier"); a.menu_file.unpost()
        a.menu_help.post(a.winfo_rootx() + 330, a.winfo_rooty()); pump(a, 0.5); shot(a, "menu-aide"); a.menu_help.unpost()
        inject_outage(a)
        pump(a, 3.0)
        for tab, name in (("Réseau", "reseau"), ("Journal", "journal"), ("Session", "session"),
                          ("Statistiques", "statistiques"), ("Diagnostic", "diagnostic"),
                          ("Scanner", "scanner"), ("Codes", "codes")):
            a.select_tab(tab); pump(a, 0.7); shot(a, name)
        a.select_tab("Noeuds"); pump(a, 0.4)
        a._show_node("n16"); pump(a, 0.6)
        a.detail_win.geometry("620x600+420+60"); pump(a, 0.5); shot(a, "detail-noeud")
        a.detail_win.destroy(); pump(a, 0.3)
        a.open_client_dialog(tab=1); pump(a, 0.8)
        a.client_win.geometry("660x600+300+60"); pump(a, 0.6); shot(a, "reglages-connexion")
        a.client_win.select_tab(2); pump(a, 0.4); shot(a, "reglages-noeuds")
        a.client_win.destroy(); pump(a, 0.3)
        a.check_updates_dialog(); pump(a, 1.5)
        for w in a.winfo_children():
            if w.winfo_class() == "Toplevel":
                w.geometry("560x470+360+110")
        pump(a, 0.5); shot(a, "mises-a-jour")
        for w in list(a.winfo_children()):
            if w.winfo_class() == "Toplevel":
                w.destroy()
        a.show_about(); pump(a, 0.8)
        for w in a.winfo_children():
            if w.winfo_class() == "Toplevel":
                w.geometry("520x380+380+160")
        pump(a, 0.5); shot(a, "a-propos")
        a._on_close()

        b = make_app("sombre", ProfileStore(Path(tmp) / "b"))
        b.select_tab("Noeuds"); pump(b, 0.5); shot(b, "noeuds-sombre")
        b._on_close()


if __name__ == "__main__":
    main()

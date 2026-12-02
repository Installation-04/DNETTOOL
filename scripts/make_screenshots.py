#!/usr/bin/env python3
"""Régénère les captures du README (docs/images) avec des données fictives.
Linux: xvfb-run -a python scripts/make_screenshots.py"""
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

from PIL import ImageGrab  # noqa: E402

from dnet_diag.analysis import make_snapshot  # noqa: E402
from dnet_diag.codes import CodeBook  # noqa: E402
from dnet_diag.config import Config  # noqa: E402
from dnet_diag.demo import DemoSource, demo_config, to_dint7  # noqa: E402
from dnet_diag.models import RawEvent  # noqa: E402
from dnet_diag.profiles import ProfileStore  # noqa: E402
from dnet_diag.ui.app import App  # noqa: E402
from dnet_diag.view import build_view  # noqa: E402

OUT = ROOT / "docs" / "images"
W, H = 1500, 800


def pump(a, seconds):
    t = time.time()
    while time.time() - t < seconds:
        a.update()
        time.sleep(0.02)


def shot(name):
    ImageGrab.grab(bbox=(0, 0, W, H)).save(OUT / f"{name}.png")
    print(name)


def site_cfg(client, site, ip, names, descs, notes):
    c = Config(client=client, site=site, plc_ip=ip, scanner="Local:1", noeuds=names, noeuds_desc=descs, notes=notes)
    return c


def fill_store(store):
    """Quelques dossiers, sous-dossiers et sites fictifs."""
    papet = store.create_folder("Papetière ABC")
    l1 = store.create_folder("Ligne 1", papet)
    store.create_folder("Ligne 2", papet)
    usine = store.create_folder("Usine Tremblay")
    store.create_site(site_cfg("Usine Tremblay", "Emballage", "192.168.20.10", {}, {}, ""), usine)
    store.create_site(site_cfg("Papetière ABC", "Ligne 2 — presse", "192.168.10.22", {}, {}, ""),
                      store.children(papet)[1]["id"])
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
    cfg = store.site_config(sid)
    snap = make_snapshot(build_view(DemoSource(demo_config()).read(), demo_config(), CodeBook.load()),
                         "Avant le changement du câble principal", datetime(2026, 11, 25, 9, 30))
    snap["counts"] = {"16": 4, "9": 3, "3": 2, "5": 1}
    store.add_snapshot(sid, snap)
    store.set_last(sid)
    return sid, cfg


def make_app(theme, store):
    sid, cfg = fill_store(store)
    a = App(cfg, CodeBook.load(), demo=False, theme=theme, store=store,
            source_factory=lambda c: DemoSource(c))
    a.geometry(f"{W}x{H}+0+0")
    pump(a, 0.5)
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
        a = make_app("dark", ProfileStore(Path(tmp) / "a"))
        a.tabs.set("Noeuds"); pump(a, 0.5); shot("noeuds-dark")
        a.tabs.set("Historique"); pump(a, 0.5)
        a.tree_history.selection_set(a.tree_history.get_children()[-1]); pump(a, 0.3); shot("historique-dark")
        inject_outage(a)
        pump(a, 3.0)
        for tab, name in (("Réseau", "reseau-dark"), ("Journal", "journal-dark"), ("Session", "session-dark"),
                          ("Statistiques", "statistiques-dark"), ("Diagnostic", "diagnostic-dark"),
                          ("Scanner", "scanner-dark"), ("Codes", "codes-dark")):
            a.tabs.set(tab); pump(a, 0.7); shot(name)
        a.tabs.set("Noeuds"); pump(a, 0.4)
        a._show_node("n16"); pump(a, 0.6)
        a.detail_win.geometry("640x640+420+80"); pump(a, 0.5); shot("detail-noeud-dark")
        a.detail_win.destroy(); pump(a, 0.3)
        a.open_client_dialog(); pump(a, 0.8)
        a.client_win.geometry("640x780+420+10"); pump(a, 0.6); shot("reglages-dark")
        a._on_close()
        b = make_app("light", ProfileStore(Path(tmp) / "b"))
        b.tabs.set("Noeuds"); pump(b, 0.5); shot("noeuds-light")
        b._on_close()


if __name__ == "__main__":
    main()

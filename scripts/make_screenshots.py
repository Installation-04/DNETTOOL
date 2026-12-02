#!/usr/bin/env python3
"""Régénère les captures du README (docs/images) à partir du mode démo. Linux: xvfb-run -a python scripts/make_screenshots.py"""
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

from PIL import ImageGrab  # noqa: E402

from dnet_diag.codes import CodeBook  # noqa: E402
from dnet_diag.demo import demo_config, to_dint7  # noqa: E402
from dnet_diag.models import RawEvent  # noqa: E402
from dnet_diag.ui.app import App  # noqa: E402

OUT = ROOT / "docs" / "images"
BOX = (0, 0, 1240, 800)


def pump(a, seconds):
    t = time.time()
    while time.time() - t < seconds:
        a.update()
        time.sleep(0.02)


def shot(name):
    ImageGrab.grab(bbox=BOX).save(OUT / f"{name}.png")
    print(name)


def make_app(theme):
    cfg = demo_config()
    cfg.noeuds_scan_list = None                      # affichage automatique des noeuds
    a = App(cfg, CodeBook.load(), demo=True, theme=theme, autoconnect=True)
    a.geometry("1240x800+0+0")
    pump(a, 1.8)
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
    a = make_app("dark")
    a.tabs.set("Noeuds"); pump(a, 0.5); shot("noeuds-dark")
    inject_outage(a)
    pump(a, 3.0)                                       # la session note la panne
    for tab, name in (("Réseau", "reseau-dark"), ("Journal", "journal-dark"), ("Session", "session-dark"),
                      ("Statistiques", "statistiques-dark"), ("Diagnostic", "diagnostic-dark"),
                      ("Scanner", "scanner-dark"), ("Codes", "codes-dark")):
        a.tabs.set(tab); pump(a, 0.7); shot(name)
    a.tabs.set("Noeuds"); pump(a, 0.4)
    a._show_node("n16"); pump(a, 0.6)
    a.detail_win.geometry("620x520+310+200"); pump(a, 0.5); shot("detail-noeud-dark")
    a.detail_win.destroy(); pump(a, 0.3)
    a.open_client_dialog(); pump(a, 0.8)
    a.client_win.geometry("640x760+300+20"); pump(a, 0.6); shot("reglages-dark")
    a._on_close()

    b = make_app("light")
    b.tabs.set("Noeuds"); pump(b, 0.5); shot("noeuds-light")
    b._on_close()


if __name__ == "__main__":
    main()

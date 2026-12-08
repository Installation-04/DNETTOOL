"""Point d'entrée: python -m dnet_diag [--demo] [--config fichier.json]."""
from __future__ import annotations

import argparse
import sys

from . import APP_NAME, __version__, applog, i18n, single_instance
from .codes import CodeBook
from .config import Config, default_config_path, load_config
from .demo import demo_config
from .prefs import Preferences
from .profiles import ProfileStore


def _default_config_path():
    p = default_config_path()
    return p if p.is_file() else None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="dnet_tool", description=f"{APP_NAME} - diagnostic DeviceNet (1769-SDN/B)")
    ap.add_argument("--demo", action="store_true", help="données simulées, sans automate")
    ap.add_argument("--config", help="fichier de réglages d'un site (JSON), usage avancé")
    ap.add_argument("--ip", help="adresse IP de l'automate (remplace les réglages)")
    ap.add_argument("--serial", metavar="PORT", help="liaison série DF1 (ex. COM3) au lieu d'EtherNet/IP")
    ap.add_argument("--baud", type=int, help="baud rate de la liaison série (défaut 19200)")
    ap.add_argument("--theme", choices=["light", "dark", "clair", "sombre"],
                    help="thème (sinon celui des préférences: clair par défaut)")
    ap.add_argument("--connect", action="store_true", help="se connecter dès le démarrage")
    ap.add_argument("--tab", help=argparse.SUPPRESS)
    ap.add_argument("--screenshot", help=argparse.SUPPRESS)   # dev: sauve une capture puis quitte
    ap.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    args = ap.parse_args(argv)

    from .profiles import app_data_dir
    applog.setup(None if args.demo else app_data_dir())      # journal en fichier (pas en démonstration)
    applog.install_excepthooks()
    single_instance.acquire()                               # permet à l'installateur de détecter l'application ouverte
    book = CodeBook.load()
    store = None if args.demo else ProfileStore()          # sites mémorisés automatiquement
    prefs = Preferences(persist=not args.demo)
    i18n.set_language(prefs.get("language"))
    if args.config:                                         # option avancée: partir d'un fichier de réglages
        cfg = load_config(args.config)
    elif args.demo:
        cfg = demo_config()
    else:
        cfg = store.last_config()
        if cfg is None:                                     # ancienne installation: config.json à côté de l'exe
            legacy = _default_config_path()
            cfg = load_config(legacy) if legacy else Config()
            if legacy:
                store.create_site(cfg)
    if args.ip:
        cfg.plc_ip = args.ip
    if args.serial:
        cfg.comm, cfg.serial_port = "serial", args.serial
    if args.baud:
        cfg.baud = args.baud

    from .ui.app import App   # import tardif: les tests de décodeurs n'ont pas besoin de Tk
    app = App(cfg, book, demo=args.demo, theme=args.theme, autoconnect=args.demo or args.connect,
              store=store, prefs=prefs)
    if args.tab:
        app.select_tab(args.tab)
    if args.screenshot:
        from .ui.snapshot import schedule_screenshot
        schedule_screenshot(app, args.screenshot)
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())

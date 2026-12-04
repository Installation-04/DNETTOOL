"""Journal de l'application (fichier) et infos de support à copier dans un courriel ou un billet.

Le journal est un fichier texte tournant (3 x 512 Ko) dans le dossier de données de l'utilisateur.
Il contient les évènements techniques (connexion, erreurs, mises à jour, remise à zéro, exports), jamais
le nom du client ni les notes du site.
"""
from __future__ import annotations

import logging
import logging.handlers
import platform
import sys
import threading
from pathlib import Path
from typing import Optional

from . import APP_NAME, REPO, __version__

LOGGER_NAME = "dnet_tool"
_FILE_HANDLER: Optional[logging.Handler] = None
_LOG_PATH: Optional[Path] = None


def get_logger(name: str = "") -> logging.Logger:
    return logging.getLogger(f"{LOGGER_NAME}.{name}" if name else LOGGER_NAME)


def log_dir(data_dir: Path) -> Path:
    return Path(data_dir) / "journaux"


def log_path() -> Optional[Path]:
    """Fichier de journal actuellement utilisé (None si la journalisation en fichier est désactivée)."""
    return _LOG_PATH


def setup(data_dir: Optional[Path]) -> Optional[Path]:
    """Active le journal en fichier dans data_dir/journaux. data_dir=None: désactivé (mode démo, tests).

    Peut être appelée plusieurs fois: l'ancien fichier est fermé. Ne lève jamais d'erreur (un disque en
    lecture seule ne doit pas empêcher l'application de démarrer)."""
    global _FILE_HANDLER, _LOG_PATH
    logger = get_logger()
    logger.setLevel(logging.INFO)
    logger.propagate = False
    shutdown()
    if data_dir is None:
        return None
    try:
        folder = log_dir(data_dir)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "dnet_tool.log"
        h = logging.handlers.RotatingFileHandler(path, maxBytes=512 * 1024, backupCount=3, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S"))
        logger.addHandler(h)
        _FILE_HANDLER, _LOG_PATH = h, path
    except OSError:
        return None
    logger.info("Démarrage de %s %s (%s)", APP_NAME, __version__, platform_label())
    return _LOG_PATH


def shutdown():
    """Ferme le fichier de journal (utile aux tests, et pour libérer le fichier sous Windows)."""
    global _FILE_HANDLER, _LOG_PATH
    logger = get_logger()
    if _FILE_HANDLER is not None:
        logger.removeHandler(_FILE_HANDLER)
        try:
            _FILE_HANDLER.close()
        except Exception:
            pass
    _FILE_HANDLER, _LOG_PATH = None, None


def info(msg: str, *args):
    get_logger().info(msg, *args)


def warning(msg: str, *args):
    get_logger().warning(msg, *args)


def error(msg: str, *args, exc_info=False):
    get_logger().error(msg, *args, exc_info=exc_info)


def install_excepthooks():
    """Les exceptions non gérées (fenêtre ou fils d'exécution) vont au journal au lieu de disparaître."""
    previous = sys.excepthook

    def _hook(tp, val, tb):
        get_logger().error("Exception non gérée", exc_info=(tp, val, tb))
        previous(tp, val, tb)

    sys.excepthook = _hook

    def _thread_hook(args):
        get_logger().error("Exception non gérée dans le fil %s", getattr(args.thread, "name", "?"),
                           exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    threading.excepthook = _thread_hook


def platform_label() -> str:
    try:
        return f"{platform.system()} {platform.release()} {platform.version()}, {platform.machine()}"
    except Exception:
        return sys.platform


def tail(n: int = 60) -> list:
    """Les n dernières lignes du journal courant (liste vide si indisponible)."""
    if _LOG_PATH is None:
        return []
    try:
        with open(_LOG_PATH, "r", encoding="utf-8", errors="replace") as f:
            return [ln.rstrip("\n") for ln in f.readlines()[-n:]]
    except OSError:
        return []


def support_info(state: Optional[dict] = None, log_lines: int = 40) -> str:
    """Texte à coller dans un courriel ou un billet. Ne contient ni nom de client, ni notes, ni noms de sites.

    state: dictionnaire facultatif {libellé: valeur} décrivant la configuration technique et l'état
    de la connexion (fourni par l'application)."""
    frozen = bool(getattr(sys, "frozen", False))
    lines = [
        f"{APP_NAME} {__version__}",
        f"Dépôt: https://github.com/{REPO}",
        f"Système: {platform_label()}",
        f"Python: {platform.python_version()}" + (" (exécutable empaqueté)" if frozen else ""),
    ]
    if state:
        lines.append("")
        lines.append("État:")
        for k, v in state.items():
            lines.append(f"- {k}: {v}")
    recent = tail(log_lines)
    lines.append("")
    if recent:
        lines.append(f"Dernières lignes du journal ({len(recent)}):")
        lines.extend(recent)
    else:
        lines.append("Journal: aucune ligne disponible.")
    return "\n".join(lines)

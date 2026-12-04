"""Mutex nommé Windows: permet à l'installateur (AppMutex) de détecter que l'application est ouverte
et de proposer de la fermer pendant une mise à jour. Sans effet hors Windows."""
from __future__ import annotations

import sys

MUTEX_NAME = "DNETToolMutex"
_handle = None


def acquire() -> bool:
    """Crée le mutex. Retourne True si c'est la première instance (ou hors Windows)."""
    global _handle
    if not sys.platform.startswith("win"):
        return True
    try:
        import ctypes
        _handle = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)
        return ctypes.windll.kernel32.GetLastError() != 183          # ERROR_ALREADY_EXISTS
    except Exception:
        return True

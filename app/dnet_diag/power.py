"""Empêche la mise en veille de Windows pendant une surveillance longue (ex. laisser le portable branché la nuit)."""
from __future__ import annotations

import sys

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def keep_awake(on: bool) -> bool:
    """Active ou désactive le maintien en éveil. Sans effet (False) hors Windows. L'écran peut s'éteindre."""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        flags = ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0)
        return bool(ctypes.windll.kernel32.SetThreadExecutionState(flags))
    except Exception:
        return False


def flash_taskbar(hwnd: int, count: int = 5) -> bool:
    """Fait clignoter le bouton de l'application dans la barre des tâches (jusqu'à ce qu'on la ramène au premier plan).
    Sans effet (False) hors Windows."""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        from ctypes import wintypes

        class FLASHWINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("hwnd", wintypes.HWND), ("dwFlags", wintypes.DWORD),
                        ("uCount", wintypes.UINT), ("dwTimeout", wintypes.DWORD)]
        FLASHW_ALL, FLASHW_TIMERNOFG = 0x3, 0xC          # fenêtre + barre des tâches, jusqu'au retour au premier plan
        info = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, FLASHW_ALL | FLASHW_TIMERNOFG, count, 0)
        ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
        return True
    except Exception:
        return False


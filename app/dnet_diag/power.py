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

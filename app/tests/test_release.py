import importlib.util
from pathlib import Path

import dnet_diag

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("check_release", ROOT / "scripts" / "check_release.py")
cr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cr)


def test_current_version_is_released_consistently():
    assert cr.check(dnet_diag.__version__) == []


def test_mismatch_and_missing_section_detected():
    assert cr.check("9.9.9")                      # __version__ et CHANGELOG ne suivent pas
    assert cr.check("v1.0")                       # format invalide

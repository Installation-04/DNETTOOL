import json
from datetime import datetime, timedelta

import pytest

from dnet_diag.prefs import DEFAULTS, Preferences


def test_defaults_and_persistence(tmp_path):
    p = Preferences(tmp_path)
    assert p.get("theme") == "clair" and p.get("sound") is False and p.get("check_updates") is True
    p.set("sound", True)
    p.set("theme", "sombre")
    again = Preferences(tmp_path)
    assert again.get("sound") is True and again.get("theme") == "sombre"
    with pytest.raises(KeyError):
        p.set("inconnu", 1)
    with pytest.raises(KeyError):
        p.set("sound", "oui")                                        # mauvais type refusé


def test_corrupt_or_foreign_values_are_ignored(tmp_path):
    (tmp_path / "preferences.json").write_text(json.dumps({"sound": "peut-être", "theme": "sombre", "x": 1}), encoding="utf-8")
    p = Preferences(tmp_path)
    assert p.get("sound") is False and p.get("theme") == "sombre"
    (tmp_path / "preferences.json").write_text("{pas du json", encoding="utf-8")
    assert Preferences(tmp_path).get("theme") == DEFAULTS["theme"]


def test_update_check_due_once_a_day(tmp_path):
    p = Preferences(tmp_path)
    now = datetime(2026, 12, 4, 9, 0, 0)
    assert p.update_check_due(now) is True                           # jamais vérifié
    p.mark_update_checked(now)
    assert p.update_check_due(now + timedelta(hours=3)) is False
    assert p.update_check_due(now + timedelta(hours=25)) is True
    p.set("check_updates", False)
    assert p.update_check_due(now + timedelta(days=10)) is False     # désactivé dans Options


def test_old_data_folder_is_adopted(tmp_path, monkeypatch):
    from dnet_diag.profiles import ProfileStore, app_data_dir
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    import os
    old = tmp_path / ("DNET Diag" if os.name == "nt" else "dnet-diag")
    old.mkdir()
    (old / "profils.json").write_text(json.dumps({"version": 2, "last": "", "items": {
        "a": {"id": "a", "type": "site", "name": "Ancien client", "parent": None, "config": {"client": "Ancien client"}}}}),
        encoding="utf-8")
    new = app_data_dir()
    assert new.name in ("DNET Tool", "dnet-tool") and (new / "profils.json").is_file()
    assert (old / "profils.json").is_file()                          # l'ancien dossier reste intact
    assert ProfileStore().children(None)[0]["name"] == "Ancien client"
    (new / "profils.json").write_text("{}", encoding="utf-8")        # les données nouvelles ne sont plus écrasées
    assert app_data_dir() == new and (new / "profils.json").read_text(encoding="utf-8") == "{}"


def test_branding_logo_is_copied_and_cleared(tmp_path):
    from PIL import Image
    src = tmp_path / "mon logo.PNG"
    Image.new("RGB", (40, 20), (1, 2, 3)).save(src)
    p = Preferences(tmp_path / "prefs")
    dest = p.set_logo(src)
    assert dest.startswith(str(tmp_path / "prefs")) and p.branding()["logo"] == dest
    assert Preferences(tmp_path / "prefs").branding()["logo"] == dest          # mémorisé
    src.unlink()
    assert p.branding()["logo"] == dest                                        # la copie reste utilisable
    p.clear_logo()
    assert p.branding()["logo"] == ""


@pytest.mark.parametrize("name,content,msg", [("x.gif", b"GIF89a", "PNG ou JPEG"), ("x.png", b"pas une image", "lire"),
                                              ("x.png", b"0" * (2 * 1024 * 1024 + 1), "trop gros")])
def test_branding_logo_rejected(tmp_path, name, content, msg):
    f = tmp_path / name
    f.write_bytes(content)
    with pytest.raises(ValueError, match=msg):
        Preferences(tmp_path / "prefs").set_logo(f)


def test_branding_defaults_empty():
    assert Preferences(persist=False).branding() == {"name": "", "contact": "", "logo": ""}

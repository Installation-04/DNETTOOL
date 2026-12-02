import json

from dnet_diag.config import Config
from dnet_diag.profiles import NO_NAME, ProfileStore, app_data_dir


def cfg(client="ACME", ip="1.1.1.1", **kw):
    c = Config(client=client, plc_ip=ip)
    for k, v in kw.items():
        setattr(c, k, v)
    return c


def test_save_get_last_and_names(tmp_path):
    st = ProfileStore(tmp_path)
    assert st.names() == [] and st.last() is None
    st.save(cfg("B client", noeuds={"16": "VFD"}, noeuds_scan_list=[3, 16], write_enabled=True))
    st.save(cfg("a client", "2.2.2.2"))
    assert st.names() == ["a client", "B client"]                       # tri insensible à la casse
    assert st.last().client == "a client"
    b = st.get("B client")
    assert b.noeuds == {"16": "VFD"} and b.noeuds_scan_list == [3, 16] and b.write_enabled is True
    st2 = ProfileStore(tmp_path)                                         # nouvelle session: tout est relu
    assert st2.names() == st.names() and st2.last().plc_ip == "2.2.2.2"


def test_empty_client_name_gets_a_default_key(tmp_path):
    st = ProfileStore(tmp_path)
    assert st.save(Config()) == NO_NAME and st.names() == [NO_NAME]


def test_rename_replaces_and_delete_clears_last(tmp_path):
    st = ProfileStore(tmp_path)
    st.save(cfg("Ancien"))
    st.save(cfg("Nouveau"), replace="Ancien")
    assert st.names() == ["Nouveau"]
    st.delete("Nouveau")
    assert st.names() == [] and st.last() is None


def test_corrupt_or_foreign_file_is_ignored(tmp_path):
    (tmp_path / "profils.json").write_text("{pas du json", encoding="utf-8")
    st = ProfileStore(tmp_path)
    assert st.names() == []
    st.save(cfg())                                                       # et on peut réécrire par-dessus
    assert ProfileStore(tmp_path).names() == ["ACME"]
    (tmp_path / "profils.json").write_text(json.dumps({"profils": {"X": {"comm": "usb"}}}), encoding="utf-8")
    assert ProfileStore(tmp_path).get("X") is None                       # profil invalide: pas de plantage


def test_write_is_atomic_no_leftover_tmp(tmp_path):
    st = ProfileStore(tmp_path)
    for i in range(5):
        st.save(cfg(f"C{i}"))
    assert [p.name for p in tmp_path.iterdir()] == ["profils.json"]


def test_app_data_dir_is_per_user(monkeypatch, tmp_path):
    import os
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    d = app_data_dir()
    assert d.parent == tmp_path and d.name in ("dnet-diag", "DNET Diag")

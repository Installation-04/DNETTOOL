import json

import pytest

from dnet_diag.config import Config
from dnet_diag.profiles import NO_NAME, ProfileStore, app_data_dir, site_label


def cfg(client="ACME", site="", ip="1.1.1.1", **kw):
    c = Config(client=client, site=site, plc_ip=ip)
    for k, v in kw.items():
        setattr(c, k, v)
    return c


def test_site_label():
    assert site_label(cfg("ACME", "Ligne 2")) == "ACME — Ligne 2"
    assert site_label(cfg("ACME")) == "ACME" and site_label(cfg("", "L1")) == "L1" and site_label(Config()) == NO_NAME


def test_create_and_read_back(tmp_path):
    st = ProfileStore(tmp_path)
    assert st.children(None) == [] and st.last() is None
    f = st.create_folder("Clients actifs")
    sub = st.create_folder("Québec", f)
    s1 = st.create_site(cfg("ACME", "Ligne 2", noeuds={"16": "VFD"}, noeuds_desc={"16": "PowerFlex 525"},
                            notes="Local électrique à droite"), sub)
    assert st.breadcrumb(s1) == "Clients actifs / Québec / ACME — Ligne 2"
    again = ProfileStore(tmp_path)                                    # nouvelle session
    c = again.site_config(s1)
    assert c.noeuds["16"] == "VFD" and c.noeuds_desc["16"] == "PowerFlex 525" and c.notes.startswith("Local")
    assert again.last() == s1 and again.last_config().client == "ACME"
    assert [i["name"] for i in again.children(f)] == ["Québec"]
    assert [i["name"] for i in again.children(sub)] == ["ACME — Ligne 2"]


def test_children_sorted_folders_first(tmp_path):
    st = ProfileStore(tmp_path)
    st.create_site(cfg("aaa"))
    st.create_folder("Zeta")
    st.create_folder("alpha")
    st.create_site(cfg("Bbb"))
    assert [(i["type"], i["name"]) for i in st.children(None)] == [
        ("folder", "alpha"), ("folder", "Zeta"), ("site", "aaa"), ("site", "Bbb")]


def test_folder_validation(tmp_path):
    st = ProfileStore(tmp_path)
    f = st.create_folder("A")
    with pytest.raises(ValueError):
        st.create_folder("  ")
    with pytest.raises(ValueError):
        st.create_folder("a")                                         # doublon (insensible à la casse)
    with pytest.raises(ValueError):
        st.create_folder("B", "inexistant")
    st.rename_folder(f, "Renommé")
    assert st.get_item(f)["name"] == "Renommé"
    with pytest.raises(ValueError):
        st.create_site(cfg(), "inexistant")


def test_save_site_renames_label_and_keeps_extras(tmp_path):
    st = ProfileStore(tmp_path)
    s = st.create_site(cfg("Ancien"))
    st.add_intervention(s, "Remplacé le connecteur du noeud 16")
    c = st.site_config(s)
    c.client = "Nouveau"
    st.save_site(s, c)
    assert st.get_item(s)["name"] == "Nouveau" and len(st.interventions(s)) == 1


def test_move_and_cycle_protection(tmp_path):
    st = ProfileStore(tmp_path)
    a, b = st.create_folder("A"), st.create_folder("B")
    ab = st.create_folder("AB", a)
    s = st.create_site(cfg("S"), a)
    st.move(s, b)
    assert st.get_item(s)["parent"] == b
    st.move(s, None)
    assert st.get_item(s)["parent"] is None
    with pytest.raises(ValueError):
        st.move(a, ab)                                                # dans son propre sous-dossier
    with pytest.raises(ValueError):
        st.move(a, a)
    st.move(ab, b)
    assert st.breadcrumb(ab) == "B / AB"


def test_delete_folder_removes_everything_inside_and_clears_last(tmp_path):
    st = ProfileStore(tmp_path)
    f = st.create_folder("A")
    sub = st.create_folder("B", f)
    st.create_site(cfg("S1"), sub)
    s2 = st.create_site(cfg("S2"))
    st.create_site(cfg("S3"), f)
    st.set_last(st.site_ids()[0])
    assert st.delete(f) == 4                                          # A, B, S1, S3
    assert [i["name"] for i in st.children(None)] == ["S2"] and st.site_ids() == [s2]
    assert st.delete("inexistant") == 0


def test_search_finds_names_ip_notes_and_node_descriptions(tmp_path):
    st = ProfileStore(tmp_path)
    f = st.create_folder("Papetière")
    s = st.create_site(cfg("ACME", "Ligne 2", ip="10.9.8.7", noeuds={"16": "Convoyeur"},
                           noeuds_desc={"16": "PowerFlex 525 5HP"}, notes="clé au poste de garde"), f)
    for q in ("acme", "10.9.8.7", "powerflex", "poste de garde", "papet"):
        assert s in st.search(q), q
    assert st.search("zzz") == [] and st.search("  ") == []


def test_interventions_and_snapshots(tmp_path):
    st = ProfileStore(tmp_path)
    s = st.create_site(cfg())
    st.add_intervention(s, "Nettoyé la borne du noeud 12", when="2026-12-01 09:00:00")
    st.add_intervention(s, "Mesuré 24,1 V au bout du câble", when="2026-12-02 10:00:00")
    with pytest.raises(ValueError):
        st.add_intervention(s, "   ")
    assert [e["text"][:6] for e in st.interventions(s)] == ["Nettoy", "Mesuré"]
    st.delete_intervention(s, 0)
    assert len(st.interventions(s)) == 1
    for i in range(105):
        st.add_snapshot(s, {"when": f"2026-01-01 00:00:{i % 60:02d}", "n": i})
    assert len(st.snapshots(s)) == 100 and st.last_snapshot(s)["n"] == 104 and st.last_snapshot(None) is None
    st.delete_snapshot(s, 0)
    assert len(st.snapshots(s)) == 99
    assert ProfileStore(tmp_path).last_snapshot(s)["n"] == 104         # relu depuis le disque


def test_migration_from_flat_v1_profiles(tmp_path):
    (tmp_path / "profils.json").write_text(json.dumps({
        "version": 1, "last": "B client", "profils": {
            "A client": {"client": "A client", "plc_ip": "1.1.1.1"},
            "B client": {"client": "B client", "plc_ip": "2.2.2.2", "noeuds": {"3": "Station"}}}}), encoding="utf-8")
    st = ProfileStore(tmp_path)
    assert sorted(i["name"] for i in st.children(None)) == ["A client", "B client"]
    assert st.last_config().plc_ip == "2.2.2.2" and st.last_config().noeuds == {"3": "Station"}
    assert json.loads((tmp_path / "profils.json").read_text(encoding="utf-8"))["version"] == 2   # réécrit en v2


def test_corrupt_file_is_ignored_and_atomic_write(tmp_path):
    (tmp_path / "profils.json").write_text("{pas du json", encoding="utf-8")
    st = ProfileStore(tmp_path)
    assert st.children(None) == []
    for i in range(5):
        st.create_site(cfg(f"C{i}"))
    assert [p.name for p in tmp_path.iterdir()] == ["profils.json"]
    (tmp_path / "profils.json").write_text(json.dumps({"items": {"x": {"id": "x", "type": "site", "name": "X",
                                                      "parent": None, "config": {"comm": "usb"}}}}), encoding="utf-8")
    bad = ProfileStore(tmp_path)
    assert bad.site_config("x") is None                                # profil invalide: pas de plantage


def test_export_and_import_all(tmp_path):
    st = ProfileStore(tmp_path / "a")
    f = st.create_folder("Clients")
    s = st.create_site(cfg("ACME", noeuds={"1": "Un"}), f)
    st.add_intervention(s, "note")
    out = tmp_path / "sauvegarde.json"
    assert st.export_all(out) == 1
    other = ProfileStore(tmp_path / "b")
    other.create_site(cfg("Existant"))
    assert other.import_all(out) == 1
    names = [i["name"] for i in other.children(None)]
    assert "Existant" in names and any(n.startswith("Restauré le") for n in names)       # rien n'est écrasé
    restored = next(i for i in other.children(None) if i["name"].startswith("Restauré"))
    inner = other.children(restored["id"])[0]                                              # dossier « Clients »
    site = other.children(inner["id"])[0]
    assert other.site_config(site["id"]).noeuds == {"1": "Un"} and other.interventions(site["id"])[0]["text"] == "note"
    bad = tmp_path / "x.json"
    bad.write_text("[]")
    with pytest.raises(ValueError):
        other.import_all(bad)


def test_app_data_dir_is_per_user(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    d = app_data_dir()
    assert d.parent == tmp_path and d.name in ("dnet-tool", "DNET Tool")


def test_auto_backup_once_a_day_and_rotation(tmp_path):
    from datetime import datetime, timedelta
    st = ProfileStore(tmp_path)
    assert st.auto_backup() is None                                     # rien à sauvegarder
    st.create_site(cfg("ACME"))
    day = datetime(2026, 12, 1, 10, 0)
    first = st.auto_backup(today=day)
    assert first is not None and first.name == "profils-20261201.json" and first.is_file()
    assert st.auto_backup(today=day + timedelta(hours=3)) is None       # déjà faite aujourd'hui
    for i in range(2, 20):
        st.auto_backup(keep=5, today=day + timedelta(days=i))
    names = [p.name for p in st.list_backups()]
    assert len(names) == 5 and names == sorted(names, reverse=True) and names[0] == "profils-20261220.json"
    # une sauvegarde automatique se restaure comme n'importe quelle sauvegarde
    other = ProfileStore(tmp_path / "autre")
    assert other.import_all(st.list_backups()[0]) == 1


def test_session_log_persists_rotates_and_is_cleaned_up(tmp_path):
    st = ProfileStore(tmp_path)
    s = st.create_site(cfg("ACME"))
    assert st.load_session(s) == [] and st.load_session(None) == []
    ev = lambda i: {"when": f"2026-12-02 10:00:{i % 60:02d}", "source": "PC", "node": i % 64, "name": "",
                    "kind": "apparition", "text": f"évén. {i}", "code": 72}
    st.append_session(s, [ev(1), ev(2)])
    st.append_session(s, [ev(3)])
    assert [e["text"] for e in st.load_session(s)] == ["évén. 1", "évén. 2", "évén. 3"]
    assert [e["text"] for e in ProfileStore(tmp_path).load_session(s, limit=2)] == ["évén. 2", "évén. 3"]
    with open(st.session_file(s), "a", encoding="utf-8") as f:                 # ligne corrompue: ignorée
        f.write("{pas du json\n")
    assert len(st.load_session(s)) == 3
    st.append_session(s, [ev(i) for i in range(5100)])                         # rotation au-delà de 5000 lignes
    assert len(st.session_file(s).read_text(encoding="utf-8").splitlines()) <= 3004
    st.append_session("inconnu", [ev(1)])                                      # site inexistant: ignoré
    assert not st.session_file("inconnu").exists()
    st.clear_session(s)
    assert st.load_session(s) == []
    st.append_session(s, [ev(1)])
    st.delete(s)
    assert not st.session_file(s).exists()                                     # supprimé avec le site


# ------------------------------------------------------------ pièces jointes
def _img(path, size=(3000, 2000)):
    from PIL import Image
    Image.new("RGB", size, (30, 120, 200)).save(path)
    return path


def _site_with_note(tmp_path):
    from dnet_diag.config import Config
    st = ProfileStore(tmp_path / "data")
    sid = st.create_site(Config(client="ACME"))
    st.add_intervention(sid, "Câble remplacé")
    return st, sid


def test_photo_is_downscaled_and_stored(tmp_path):
    from PIL import Image
    st, sid = _site_with_note(tmp_path)
    att = st.add_attachment(sid, 0, _img(tmp_path / "IMG 001.PNG"))
    f = st.attachment_path(att)
    assert f.is_file() and f.suffix == ".jpg" and att["name"] == "IMG 001.jpg" and att["size"] == f.stat().st_size
    with Image.open(f) as im:
        assert max(im.size) == 1600
    assert ProfileStore(tmp_path / "data").interventions(sid)[0]["attachments"][0]["id"] == att["id"]   # persisté


def test_other_files_are_copied_as_is(tmp_path):
    st, sid = _site_with_note(tmp_path)
    src = tmp_path / "schema.pdf"
    src.write_bytes(b"%PDF-1.4 contenu")
    att = st.add_attachment(sid, 0, src)
    assert st.attachment_path(att).read_bytes() == b"%PDF-1.4 contenu" and att["name"] == "schema.pdf"


@pytest.mark.parametrize("name,content,msg", [("x.png", b"pas une image", "lire"),
                                              ("gros.bin", b"0" * (15 * 1024 * 1024 + 1), "trop gros")])
def test_attachment_rejected(tmp_path, name, content, msg):
    st, sid = _site_with_note(tmp_path)
    f = tmp_path / name
    f.write_bytes(content)
    with pytest.raises(ValueError, match=msg):
        st.add_attachment(sid, 0, f)
    assert not st.interventions(sid)[0].get("attachments")
    assert not list((tmp_path / "data" / "pieces_jointes").rglob("*.*"))        # rien de laissé sur le disque


def test_attachment_limit_per_note(tmp_path):
    st, sid = _site_with_note(tmp_path)
    f = tmp_path / "a.txt"
    f.write_text("x")
    for _ in range(st.ATTACH_MAX_PER_NOTE):
        st.add_attachment(sid, 0, f)
    with pytest.raises(ValueError, match="Maximum"):
        st.add_attachment(sid, 0, f)


def test_remove_attachment_and_delete_note_and_site_clean_files(tmp_path):
    st, sid = _site_with_note(tmp_path)
    f = tmp_path / "a.txt"
    f.write_text("x")
    a1, a2 = st.add_attachment(sid, 0, f), st.add_attachment(sid, 0, f)
    st.remove_attachment(sid, 0, a1["id"])
    assert not st.attachment_path(a1).exists() and st.attachment_path(a2).exists()
    assert [a["id"] for a in st.interventions(sid)[0]["attachments"]] == [a2["id"]]
    st.delete_intervention(sid, 0)
    assert not st.attachment_path(a2).exists()
    st.add_intervention(sid, "autre")
    st.add_attachment(sid, 0, f)
    st.delete(sid)
    assert not (tmp_path / "data" / "pieces_jointes" / sid).exists()


def test_attachment_path_rejects_traversal(tmp_path):
    st, _ = _site_with_note(tmp_path)
    for bad in ("../profils.json", "/etc/passwd", "\\\\serveur\\partage\\x", "C:\\Windows\\x.txt", "C:x.txt", "a/../../b", "", "..\\x"):
        with pytest.raises(ValueError):
            st.attachment_path({"file": bad})


def test_zip_backup_roundtrip_keeps_attachments(tmp_path):
    st, sid = _site_with_note(tmp_path)
    att = st.add_attachment(sid, 0, _img(tmp_path / "p.jpg", (800, 600)))
    zpath = tmp_path / "tout.zip"
    assert st.export_all(zpath) == 1
    other = ProfileStore(tmp_path / "autre_poste")
    assert other.import_all(zpath) == 1
    new_sid = other.site_ids()[0]
    new_att = other.interventions(new_sid)[0]["attachments"][0]
    assert new_sid != sid and other.attachment_path(new_att).is_file()
    assert other.attachment_path(new_att).read_bytes() == st.attachment_path(att).read_bytes()


def test_json_backup_drops_attachments_but_keeps_notes(tmp_path):
    st, sid = _site_with_note(tmp_path)
    st.add_attachment(sid, 0, _img(tmp_path / "p.jpg", (300, 200)))
    st.export_all(tmp_path / "base.json")
    other = ProfileStore(tmp_path / "autre")
    other.import_all(tmp_path / "base.json")
    notes = other.interventions(other.site_ids()[0])
    assert notes[0]["text"] == "Câble remplacé" and "attachments" not in notes[0]


def test_zip_import_ignores_hostile_entries_and_bad_zip(tmp_path):
    import zipfile
    z = tmp_path / "mauvais.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("profils.json", json.dumps({"items": {"s1": {"type": "site", "id": "s1", "parent": "", "config": {},
            "interventions": [{"when": "2026-01-01 00:00:00", "text": "n", "attachments": [
                {"id": "a", "name": "x", "file": "../../evil.txt", "size": 1}]}]}}}))
        zf.writestr("evil.txt", "x")
    st = ProfileStore(tmp_path / "d")
    st.import_all(z)
    assert "attachments" not in st.interventions(st.site_ids()[0])[0]
    notzip = tmp_path / "x.zip"
    notzip.write_bytes(b"pas un zip")
    with pytest.raises(ValueError, match="sauvegarde"):
        st.import_all(notzip)

import csv
import logging

import pytest

from dnet_diag import applog
from dnet_diag.export import export_all_csv, history_csv, stats_csv


@pytest.fixture(autouse=True)
def _clean():
    yield
    applog.shutdown()


def _rows(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f, delimiter=";"))


def test_setup_writes_log_file(tmp_path):
    p = applog.setup(tmp_path)
    assert p == tmp_path / "journaux" / "dnet_tool.log" and applog.log_path() == p
    applog.info("Connexion %s", "test")
    for h in logging.getLogger("dnet_tool").handlers:
        h.flush()
    txt = p.read_text(encoding="utf-8")
    assert "Démarrage de DNET Tool" in txt and "Connexion test" in txt


def test_disabled_without_directory(tmp_path):
    assert applog.setup(None) is None and applog.log_path() is None
    applog.info("rien")                                 # ne plante pas
    assert applog.tail() == []


def test_setup_twice_does_not_duplicate_handlers(tmp_path):
    applog.setup(tmp_path)
    applog.setup(tmp_path)
    files = [h for h in logging.getLogger("dnet_tool").handlers if isinstance(h, logging.FileHandler)]
    assert len(files) == 1


def test_unwritable_directory_does_not_crash(tmp_path):
    blocker = tmp_path / "fichier"
    blocker.write_text("x")
    assert applog.setup(blocker) is None                # « dossier » impossible à créer: on continue sans journal


def test_support_info_has_no_client_data(tmp_path):
    applog.setup(tmp_path)
    applog.error("Échec de lecture")
    txt = applog.support_info({"Liaison": "EtherNet/IP 10.0.0.5", "Connexion": "ouverte"})
    assert "DNET Tool" in txt and "Liaison: EtherNet/IP 10.0.0.5" in txt and "Échec de lecture" in txt
    assert "Dernières lignes du journal" in txt


def test_support_info_without_log():
    assert "aucune ligne" in applog.support_info()


def test_tail_limits_lines(tmp_path):
    applog.setup(tmp_path)
    for i in range(30):
        applog.info("ligne %d", i)
    assert len(applog.tail(5)) == 5 and applog.tail(5)[-1].endswith("ligne 29")


def test_log_rotation_keeps_files_small(tmp_path):
    applog.setup(tmp_path)
    for i in range(6000):
        applog.info("remplissage %05d %s", i, "x" * 100)
    files = sorted((tmp_path / "journaux").glob("dnet_tool.log*"))
    assert 2 <= len(files) <= 4 and all(f.stat().st_size < 600 * 1024 for f in files)


def test_unhandled_thread_exception_is_logged(tmp_path):
    import threading
    applog.setup(tmp_path)
    applog.install_excepthooks()

    def boom():
        raise RuntimeError("panne simulée")
    t = threading.Thread(target=boom, name="fil-test")
    t.start()
    t.join()
    assert any("panne simulée" in ln for ln in applog.tail(30))


# ----------------------------------------------------------------------------- CSV
def test_stats_csv(tmp_path, demo_vm):
    n = stats_csv(tmp_path / "s.csv", demo_vm)
    rows = _rows(tmp_path / "s.csv")
    assert n >= 1 and len(rows) == n + 1 and rows[0][0] == "Noeud"
    r16 = next(r for r in rows[1:] if r[0] == "16")
    assert r16[2] == "7"                                # compteur de fautes du noeud 16 en démonstration


def test_history_csv_sorted_and_mixed(tmp_path):
    notes = [{"when": "2026-12-02 10:00:00", "text": "Remplacé le câble; testé"}]
    visits = [{"when": "2026-12-01 09:00:00", "note": "", "faulted": [{"mac": 16}], "any_fault": True,
               "scanner": "Run", "counts": {"16": 3, "5": 1}}]
    n = history_csv(tmp_path / "h.csv", notes, visits)
    rows = _rows(tmp_path / "h.csv")
    assert n == 2 and [r[1] for r in rows[1:]] == ["Visite", "Note"]
    assert rows[1][4] == "16" and "4 faute" in rows[1][3] and rows[2][2] == "Remplacé le câble; testé"


def test_export_all_csv_creates_available_files(tmp_path, demo_vm):
    made = export_all_csv(tmp_path / "out", demo_vm, [], [{"when": "2026-12-02 10:00:00", "text": "n"}], [], prefix="x_")
    assert [p.name for p in made] == ["x_journal.csv", "x_compteurs.csv", "x_statistiques.csv", "x_historique.csv"]
    assert all(p.is_file() for p in made)
    only = export_all_csv(tmp_path / "out2", None, [], [{"when": "w", "text": "n"}], [])
    assert [p.name for p in only] == ["historique.csv"]

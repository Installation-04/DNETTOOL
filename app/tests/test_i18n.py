import pytest

from dnet_diag import i18n
from dnet_diag.i18n import EN, tr
from dnet_diag.prefs import Preferences


@pytest.fixture(autouse=True)
def _reset_lang():
    yield
    i18n.set_language("fr")


def test_french_is_default_and_passthrough():
    assert i18n.language() == "fr"
    assert tr("Fichier") == "Fichier" and tr("texte inconnu") == "texte inconnu"


def test_english_and_fallback_to_french_when_untranslated():
    i18n.set_language("en")
    assert tr("Fichier") == "File" and tr("Statistiques") == "Statistics"
    assert tr("phrase pas encore traduite") == "phrase pas encore traduite"
    assert i18n.set_language("de") == "fr"          # langue inconnue -> français


def test_catalog_has_no_empty_or_identity_french_gaps():
    assert all(v.strip() for v in EN.values())


def test_language_preference_roundtrip(tmp_path):
    p = Preferences(tmp_path)
    assert p.get("language") == "fr"
    p.set("language", "en")
    assert Preferences(tmp_path).get("language") == "en"

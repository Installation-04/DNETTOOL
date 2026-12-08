import pytest

from dnet_diag import eds

SAMPLE = '''$ commentaire
[File]
 DescText = "x";
[Device]
 VendCode = 1;
 VendName = "Allen-Bradley";
 ProdTypeStr = "Photoelectric
   Sensor";
 ProdName = "Series 9000";
 Catalog = "42GNP-9010";
 MajRev = 1; MinRev = 2;
[IO_Info]
 Default = 0;
'''


def _write(tmp_path, text, enc="utf-8"):
    p = tmp_path / "a.eds"
    p.write_bytes(text.encode(enc))
    return p


def test_parse_device_section(tmp_path):
    d = eds.parse_eds(_write(tmp_path, SAMPLE))
    assert (d.vendor, d.type_str, d.product, d.catalog, d.revision) == (
        "Allen-Bradley", "Photoelectric Sensor", "Series 9000", "42GNP-9010", "1.2")
    assert d.name == "Series 9000"
    assert d.description == "42GNP-9010, Allen-Bradley, Photoelectric Sensor (rév. 1.2)"


def test_parse_cp1252_and_semicolon_in_quotes(tmp_path):
    p = _write(tmp_path, '[Device]\n VendName = "Société; Inc";\n ProdName = "Variateur é";\n', "cp1252")
    d = eds.parse_eds(p)
    assert d.vendor == "Société; Inc" and d.product == "Variateur é"


def test_rejects_non_eds_and_oversize(tmp_path, monkeypatch):
    with pytest.raises(ValueError):
        eds.parse_eds(_write(tmp_path, "juste du texte"))
    with pytest.raises(ValueError):
        eds.parse_eds(_write(tmp_path, "[Device]\n VendCode = 1;\n"))
    with pytest.raises(ValueError):
        eds.parse_eds(tmp_path / "absent.eds")
    monkeypatch.setattr(eds, "MAX_BYTES", 5)
    with pytest.raises(ValueError):
        eds.parse_eds(_write(tmp_path, SAMPLE))


def test_merge_keeps_existing_and_adds_new(tmp_path):
    d = eds.parse_eds(_write(tmp_path, SAMPLE))
    assert eds.merge_into_entries("3 = Mon nom | ma desc", 3, d) == "3 = Mon nom | ma desc"
    assert eds.merge_into_entries("3 = Mon nom", 3, d).startswith("3 = Mon nom | 42GNP-9010")
    out = eds.merge_into_entries("3 = A", 5, d).splitlines()
    assert out[0] == "3 = A" and out[1].startswith("5 = Series 9000 | ")

import importlib.util
import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec_ = importlib.util.spec_from_file_location("make_l5x", ROOT / "plc" / "make_l5x.py")
m = importlib.util.module_from_spec(spec_)
spec_.loader.exec_module(m)


@pytest.fixture(scope="module")
def spec():
    return m.load_spec()


def test_template_respects_logix_rules(spec):
    st = m.render_st("Local:1")
    assert m.check_st_rules(st, spec) == []


def test_rules_detect_known_logix_errors(spec):
    assert m.check_st_rules("x := DNET_Count[DNET_LogPos[i]];", spec)            # tableau dans index
    assert m.check_st_rules("x := Local:1:I.Status.DeviceFailureRegister[n].[i MOD 8];", spec)
    assert m.check_st_rules("DNET_Inconnu := 1;", spec)


def test_spec_matches_requirements(spec):
    names = {t["name"]: t for t in spec["tags"]}
    assert set(names) == {"i", "n", "b", "p", "DNET_Failed", "DNET_FailedPrev", "DNET_Count", "DNET_LogPos",
                          "DNET_Now", "DNET_Log", "DNET_LogIdx", "DNET_AnyFault", "DNET_ResetCmd", "DNET_StdVersion"}
    assert names["DNET_Log"]["type"] == "DNET_Event" and names["DNET_Log"]["dim"] == 20
    assert names["DNET_StdVersion"]["value"] == 1
    assert all(t["description"] for t in spec["tags"]) and all(x["description"] for x in spec["udt"]["members"])
    assert [x["name"] for x in spec["udt"]["members"]] == ["Node", "Code", "Active", "TimeOn", "TimeOff"]


@pytest.mark.parametrize("scanner", ["Local:1", "Local:4", "SDN_Remote"])
def test_generate_all_files(tmp_path, scanner):
    files = m.generate(scanner, "MainProgram", "DNET_STATUS", "PCL_200", out_dir=tmp_path)
    assert set(files) == {"DNET_Event_UDT.L5X", "DNET_tags.csv", "DNET_STATUS.st", "DNET_Programme_ST.L5X",
                          "DNET_STATUS_ladder.txt", "DNET_STATUS_ladder.L5X", "DNET_Programme_Ladder.L5X",
                          "Instructions_installation_automate.pdf"}
    st = (tmp_path / "DNET_STATUS.st").read_text(encoding="utf-8")
    assert "{SCANNER}" not in st and f"{scanner}:I.Status.DeviceStatus[i]" in st
    assert "Local:1" not in st or scanner == "Local:1"
    for f in ("DNET_Event_UDT.L5X", "DNET_Programme_ST.L5X"):
        ET.parse(tmp_path / f)                              # XML bien formé


def test_udt_l5x_structure(tmp_path):
    m.generate("Local:1", "MainProgram", "DNET_STATUS", "PCL_200", out_dir=tmp_path)
    root = ET.parse(tmp_path / "DNET_Event_UDT.L5X").getroot()
    assert root.get("TargetType") == "DataType" and root.get("TargetName") == "DNET_Event"
    dt = root.find("Controller/DataTypes/DataType")
    assert dt.get("Use") == "Target"
    mem = {x.get("Name"): x for x in dt.findall("Members/Member")}
    host = next(n for n, x in mem.items() if x.get("Hidden") == "true")
    assert mem["Active"].get("DataType") == "BIT" and mem["Active"].get("Target") == host
    assert mem["TimeOn"].get("Dimension") == "7" and mem["TimeOff"].get("Dimension") == "7"
    assert mem["Node"].find("Description").text.startswith("Adresse MAC ID")


@pytest.mark.parametrize("scope", ["program", "controller"])
def test_full_l5x_tag_scope(tmp_path, scope):
    m.generate("Local:1", "MainProgram", "DNET_STATUS", "PCL_200", tag_scope=scope, out_dir=tmp_path)
    c = ET.parse(tmp_path / "DNET_Programme_ST.L5X").getroot().find("Controller")
    prog = c.find("Programs/Program")
    in_prog = prog.find("Tags") is not None
    in_ctrl = c.find("Tags") is not None
    assert (in_prog, in_ctrl) == ((True, False) if scope == "program" else (False, True))
    tags = (prog.find("Tags") if in_prog else c.find("Tags"))
    assert len(tags) == 14
    ver = next(t for t in tags if t.get("Name") == "DNET_StdVersion")
    assert ver.find("Data[@Format='L5K']").text == "1"
    assert next(t for t in tags if t.get("Name") == "DNET_Log").get("DataType") == "DNET_Event"
    assert prog.get("MainRoutineName") == "DNET_STATUS"
    assert prog.get("Name") == "DNET_Diag" and prog.get("Name") != "MainProgram"      # programme à importer, distinct de l'existant
    lines = prog.findall("Routines/Routine/STContent/Line")
    assert [int(x.get("Number")) for x in lines] == list(range(len(lines)))


def test_csv_tag_import(tmp_path):
    m.generate("Local:1", "MainProgram", "DNET_STATUS", "PCL_200", out_dir=tmp_path)
    raw = (tmp_path / "DNET_tags.csv").read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")                         # pas de BOM
    txt = raw.decode("cp1252")
    assert "TYPE,SCOPE,NAME,DESCRIPTION,DATATYPE,SPECIFIER,ATTRIBUTES" in txt
    rows = [l for l in txt.splitlines() if l.startswith("TAG,")]
    assert len(rows) == 14
    assert any(re.match(r'TAG,MainProgram,DNET_Log,".*",DNET_Event\[20\],,', r) for r in rows)
    m.generate("Local:1", "MainProgram", "DNET_STATUS", "PCL_200", tag_scope="controller", out_dir=tmp_path)
    assert "TAG,,DNET_Count," in (tmp_path / "DNET_tags.csv").read_text(encoding="cp1252")


@pytest.mark.parametrize("kw", [dict(scanner="Local:1; DROP"), dict(program="1abc"), dict(routine="a b"),
                                dict(controller="x" * 50)])
def test_invalid_names_rejected(tmp_path, kw):
    args = dict(scanner="Local:1", program="MainProgram", routine="DNET_STATUS", controller="PCL_200", out_dir=tmp_path)
    args.update(kw)
    with pytest.raises(ValueError):
        m.generate(**args)


def test_main_cli(tmp_path, capsys):
    assert m.main(["--scanner", "Local:1", "--out-dir", str(tmp_path)]) == 0
    assert m.main(["--scanner", "bad name", "--out-dir", str(tmp_path)]) == 2


def test_every_line_and_text_element_has_cdata(tmp_path):
    """Studio 5000 refuse l'import (« Required CDATA for element 'Line' ») si une ligne vide n'a pas de CDATA."""
    import re
    out = tmp_path
    m.main(["--language", "both", "--out-dir", str(out), "--no-guide"])
    for f in out.glob("*.L5X"):
        txt = f.read_text(encoding="utf-8")
        assert not re.search(r"<(Line|Text|Description)\b[^>]*/>", txt), f.name
        for tag in ("Line", "Text", "Description"):
            for hit in re.finditer(rf"<{tag}\b[^>]*>(.*?)</{tag}>", txt, re.S):
                assert hit.group(1).startswith("<![CDATA["), (f.name, tag, hit.group(1)[:40])


@pytest.mark.parametrize("name", ["DNET_Programme_ST.L5X", "DNET_Programme_Ladder.L5X"])
def test_program_files_reference_the_udt_instead_of_redefining_it(tmp_path, name):
    """Redéfinir DNET_Event dans le programme faisait planter Logix Designer V36.03 (0x80004003)."""
    m.generate("Local:1", "MainProgram", "DNET_STATUS", "PCL_200", language="both", out_dir=tmp_path)
    dts = ET.parse(tmp_path / name).getroot().findall("Controller/DataTypes/DataType")
    assert len(dts) == 1 and dts[0].get("Use") == "Reference" and dts[0].get("Name") == "DNET_Event"
    assert not list(dts[0])                                     # aucune définition de membres
    assert (tmp_path / "DNET_Event_UDT.L5X").exists()           # la définition vient du fichier UDT

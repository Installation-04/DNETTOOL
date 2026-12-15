"""Version FBD: un bloc (Add-On Instruction) qui contient la logique + une routine FBD qui l'appelle.

Pas de Studio 5000 ici: on vérifie la forme (ordre des éléments exigé par Studio, fils cohérents, broches câblées)."""
import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
spec_ = importlib.util.spec_from_file_location("make_l5x", ROOT / "plc" / "make_l5x.py")
m = importlib.util.module_from_spec(spec_)
spec_.loader.exec_module(m)

# Ordre des enfants d'une feuille FBD imposé par Studio 5000 (XMLSrv_E_ELEMENT_OUT_OF_ORDER sinon)
SHEET_ORDER = ["CustomProperties", "Description", "LanguageElements", "IRef", "ORef", "ICon", "OCon", "Block",
               "Function", "AddOnInstruction", "GSV", "SSV", "JSR", "SBR", "RET", "Wire", "FeedbackWire", "TextBox",
               "Attachment"]


@pytest.fixture(params=["sdn_sint", "sdn_int"])
def files(tmp_path, request):
    m.generate("Local:1", "MainProgram", "DNET_STATUS", "PCL_200", out_dir=tmp_path, language="fbd",
               profile=request.param, guide=False)
    return tmp_path, request.param


def test_fbd_language_produces_block_routine_and_program(files):
    d, _ = files
    assert {p.name for p in d.iterdir()} >= {"DNET_Diag_AOI.L5X", "DNET_STATUS_fbd.L5X", "DNET_Programme_FBD.L5X",
                                              "DNET_Event_UDT.L5X"}
    assert not (d / "DNET_STATUS.st").exists() and not (d / "DNET_Programme_Ladder.L5X").exists()


def _sheet(path):
    root = ET.parse(path).getroot()
    sheets = root.findall(".//FBDContent/Sheet")
    assert len(sheets) == 1
    return root, sheets[0]


@pytest.mark.parametrize("name", ["DNET_STATUS_fbd.L5X", "DNET_Programme_FBD.L5X"])
def test_sheet_children_follow_the_schema_order(files, name):
    d, _ = files
    _, sheet = _sheet(d / name)
    idx = [SHEET_ORDER.index(c.tag) for c in sheet]
    assert idx == sorted(idx)


@pytest.mark.parametrize("name", ["DNET_STATUS_fbd.L5X", "DNET_Programme_FBD.L5X"])
def test_every_pin_is_wired_to_an_existing_element(files, name):
    d, _ = files
    _, sheet = _sheet(d / name)
    ids = [int(e.get("ID")) for e in sheet if e.get("ID") is not None]
    assert len(ids) == len(set(ids))                                  # IDs uniques dans la feuille
    block = sheet.find("AddOnInstruction")
    assert block.get("Name") == m.AOI_NAME and block.get("Operand") == m.AOI_INSTANCE
    aoi = ET.parse(d / f"{m.AOI_NAME}.L5X").getroot()
    params = {p.get("Name"): p for p in aoi.findall(".//Parameters/Parameter")}
    wired = {}
    for w in sheet.findall("Wire"):
        assert int(w.get("FromID")) in ids and int(w.get("ToID")) == int(block.get("ID"))
        wired[w.get("ToParam")] = int(w.get("FromID"))
    assert set(wired) <= set(params)                                  # aucune broche inventée
    for n, p in params.items():
        if p.get("Usage") == "Input" and n != "EnableIn":
            assert n in wired, f"entrée non câblée: {n}"
        if p.get("Usage") == "InOut":                                 # par référence: argument, pas de fil
            assert n not in wired, f"un InOut ne se câble pas: {n}"
    args = {a.get("Name"): a.get("Argument") for a in block.findall("InOutParameter")}
    assert set(args) == {n for n, p in params.items() if p.get("Usage") == "InOut"}
    assert all(args.values())
    assert args["DeviceFailureRegister"].endswith("DeviceFailureRegister") and args["DNET_Failed"] == "DNET_Failed"
    assert len(set(wired.values())) == len(wired)                     # une source par broche
    for i in sheet.findall("IRef"):
        assert i.get("Operand")


def test_aoi_definition_shape_and_register_layout(files):
    d, profile = files
    aoi = ET.parse(d / f"{m.AOI_NAME}.L5X").getroot()
    assert aoi.get("TargetType") == "AddOnInstructionDefinition" and aoi.get("TargetName") == m.AOI_NAME
    definition = aoi.find(".//AddOnInstructionDefinition")
    assert definition.get("Use") == "Target" and definition.get("Name") == m.AOI_NAME
    assert [c.tag for c in definition if c.tag in ("Description", "Parameters", "LocalTags", "Routines")] == \
        ["Description", "Parameters", "LocalTags", "Routines"]
    params = {p.get("Name"): p for p in definition.findall("Parameters/Parameter")}
    assert params["EnableIn"].get("Usage") == "Input" and params["EnableOut"].get("Usage") == "Output"
    reg = params["DeviceFailureRegister"]
    assert (reg.get("DataType"), reg.get("Dimensions")) == (("SINT", "8") if profile == "sdn_sint" else ("INT", "4"))
    assert params["DNET_Log"].get("DataType") == "DNET_Event" and params["DNET_Log"].get("Usage") == "InOut"
    assert {x.get("Name") for x in definition.findall("LocalTags/LocalTag")} == {"i", "n", "b", "p"}
    assert not (set(params) & {"i", "n", "b", "p", "DNET_StdVersion"})
    st = "\n".join((line.text or "") for line in definition.findall("Routines/Routine[@Name='Logic']/STContent/Line"))
    assert "{" not in st and "Local:1" not in st                        # un bloc ne lit pas les tags du dehors
    assert f"i / {8 if profile == 'sdn_sint' else 16}" in st
    for n in params:
        if n not in ("EnableIn", "EnableOut"):
            assert n in st, f"la broche {n} n'est pas utilisée dans la logique"


def test_program_declares_the_instance_and_references_the_block(files):
    d, _ = files
    root = ET.parse(d / "DNET_Programme_FBD.L5X").getroot()
    ref = root.find("Controller/AddOnInstructionDefinitions/AddOnInstructionDefinition")
    assert ref.get("Use") == "Reference" and ref.get("Name") == m.AOI_NAME
    udt = root.find("Controller/DataTypes/DataType")
    assert udt.get("Use") == "Reference" and not list(udt)
    tags = {t.get("Name"): t for t in root.findall(".//Program/Tags/Tag")}
    assert tags[m.AOI_INSTANCE].get("DataType") == m.AOI_NAME
    assert len(tags) == 15                                             # 14 tags du standard + l'instance
    prog = root.find(".//Program")
    assert prog.get("MainRoutineName") == "DNET_STATUS" and prog.find("Routines/Routine").get("Type") == "FBD"
    assert prog.get("Name") == "DNET_Diag"


def test_routine_file_uses_the_same_envelope_as_a_studio_5000_export(files):
    d, _ = files
    root = ET.parse(d / "DNET_STATUS_fbd.L5X").getroot()
    assert root.get("TargetType") == "Routine" and root.get("TargetSubType") == "FBD"
    assert root.get("SoftwareRevision") == "36.00"
    r = root.find("Controller/Programs/Program/Routines/Routine")
    assert r.get("Use") == "Target" and r.get("Type") == "FBD"
    fbd = r.find("FBDContent")
    assert fbd.get("SheetSize") == "B - 11 x 17 in" and fbd.get("SheetOrientation") == "Landscape"


def test_explicit_software_revision_is_kept(tmp_path):
    m.generate("Local:1", "MainProgram", "DNET_STATUS", "PCL_200", out_dir=tmp_path, language="fbd",
               sw_rev="32.00", guide=False)
    assert ET.parse(tmp_path / "DNET_Diag_AOI.L5X").getroot().get("SoftwareRevision") == "32.00"


def test_all_language_generates_every_version(tmp_path):
    files = m.generate("Local:1", "MainProgram", "DNET_STATUS", "PCL_200", out_dir=tmp_path, language="all",
                       guide=False)
    assert {"DNET_Programme_ST.L5X", "DNET_Programme_Ladder.L5X", "DNET_Programme_FBD.L5X", "DNET_Diag_AOI.L5X",
            "DNET_STATUS.st", "DNET_STATUS_ladder.txt"} <= set(files)


def test_guide_covers_the_fbd_block(tmp_path):
    files = m.generate("Local:1", "MainProgram", "DNET_STATUS", "PCL_200", out_dir=tmp_path, language="all")
    if "Instructions_installation_automate.pdf" not in files:
        pytest.skip("reportlab absent")
    assert (tmp_path / "Instructions_installation_automate.pdf").stat().st_size > 5000


def test_inout_parameters_carry_no_external_access(files):
    """Studio 5000 refuse ExternalAccess sur un paramètre InOut (« Incompatible External Access Value »)."""
    d, _ = files
    definition = ET.parse(d / f"{m.AOI_NAME}.L5X").getroot().find(".//AddOnInstructionDefinition")
    for p in definition.findall("Parameters/Parameter"):
        if p.get("Usage") == "InOut":
            assert p.get("ExternalAccess") is None, p.get("Name")

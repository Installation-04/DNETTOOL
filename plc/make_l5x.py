#!/usr/bin/env python3
"""Génère le standard DNET pour Studio 5000 à partir de tags.json et dnet_status.st.

Fichiers produits (dans --out-dir; --language st | ladder | fbd | both | all):
  DNET_Event_UDT.L5X               UDT DNET_Event (Import Data Type)
  DNET_tags.csv                    tags, format "Tag Import/Export" de Studio 5000
  DNET_STATUS.st                   routine ST (copier-coller)
  DNET_STATUS_ladder.txt           routine ladder, une échelle par ligne (texte neutre, copier-coller)
  DNET_STATUS_ladder.L5X           EXPÉRIMENTAL: routine ladder à importer (Import Routine)
  DNET_Programme_ST.L5X            PROGRAMME à importer (clic droit sur une tâche > Import Program…), routine ST
  DNET_Programme_Ladder.L5X        PROGRAMME à importer, routine ladder (même nom de programme: en choisir un)
  Instructions_installation_automate.pdf  guide d'installation (si reportlab est installé)

--profile choisit la disposition des tags du scanner (plc/scanner_profiles.json).

Aucune dépendance externe (Python 3.8+).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,39}$")
SCANNER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,39}(:\d{1,3})?$")   # Local:1 | SDN_Remote
DEFAULT_SW_REV = "20.00"   # un L5X plus ancien s'importe dans un Studio plus récent, pas l'inverse


# ------------------------------------------------------------------------- données
def load_spec(path: Path = HERE / "tags.json") -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_profiles(path: Path = HERE / "scanner_profiles.json") -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def resolve_profile(name: str = "", path: Path = HERE / "scanner_profiles.json") -> dict:
    data = load_profiles(path)
    key = name or data["default"]
    if key not in data["profiles"]:
        raise ValueError(f"Profil de scanner inconnu: {key!r} (choix: {', '.join(data['profiles'])})")
    prof = dict(data["profiles"][key])
    prof["name"] = key
    return prof


def scanner_paths(scanner: str, profile: dict) -> dict:
    """Chemins complets des tags du scanner (ex. Local:1:I.Status.DeviceStatus)."""
    return {"FAULT": f"{scanner}:{profile['fault']}", "SREG": f"{scanner}:{profile['status_register']}",
            "FAILREG": f"{scanner}:{profile['failure_register']}",
            "DEVSTATUS": f"{scanner}:{profile['device_status']}", "BITS": str(int(profile["failure_bits"]))}


def render_st(scanner: str, st_path: Path = HERE / "dnet_status.st", profile: dict = None) -> str:
    profile = profile or resolve_profile()
    text = st_path.read_text(encoding="utf-8")
    for key, val in scanner_paths(scanner, profile).items():
        text = text.replace("{" + key + "}", val)
    if "{" in text:
        raise ValueError("Marqueur {…} non résolu dans la routine ST")
    return text.rstrip("\n") + "\n"


def check_st_rules(text: str, spec: dict) -> list:
    """Vérifie les contraintes Logix connues + que chaque tag utilisé existe dans tags.json."""
    problems = []
    for m in re.finditer(r"\[([^\]]*)\]", text):
        if "[" in m.group(1):
            problems.append(f"Index de tableau contenant un autre tableau: {m.group(0)}")
    for m in re.finditer(r"\.\[([^\]]*)\]", text):
        if not re.fullmatch(r"[A-Za-z_]\w*", m.group(1)):
            problems.append(f"Index de bit non simple: .[{m.group(1)}]")
    known = {t["name"] for t in spec["tags"]}
    for name in set(re.findall(r"\bDNET_\w+", text)):
        if name not in known:
            problems.append(f"Tag utilisé mais absent de tags.json: {name}")
    for name in ("i", "n", "b", "p"):
        if name not in known:
            problems.append(f"Tag de travail manquant: {name}")
    return problems


# ----------------------------------------------------------------------------- L5X
def _cdata(text: str) -> str:
    return "<![CDATA[" + text.replace("]]>", "]]]]><![CDATA[>") + "]]>"


def _host_name(udt_name: str) -> str:
    return ("ZZZZZZZZZZ" + udt_name)[:20] + "0"      # membre SINT caché qui porte les BOOL


def udt_xml(spec: dict, use: str = "") -> str:
    u = spec["udt"]
    host = _host_name(u["name"])
    out = [f'<DataType{use} Name="{u["name"]}" Family="NoFamily" Class="User">',
           f"<Description>{_cdata(u['description'])}</Description>", "<Members>"]
    host_done = False
    for m in u["members"]:
        desc = f"<Description>{_cdata(m['description'])}</Description>"
        if m["type"] == "BOOL":
            if not host_done:
                out.append(f'<Member Name="{host}" DataType="SINT" Dimension="0" Radix="Decimal" '
                           f'Hidden="true" ExternalAccess="Read/Write"/>')
                host_done = True
            out.append(f'<Member Name="{m["name"]}" DataType="BIT" Dimension="0" Radix="Decimal" '
                       f'Hidden="false" Target="{host}" BitNumber="0" ExternalAccess="Read/Write">{desc}</Member>')
        else:
            out.append(f'<Member Name="{m["name"]}" DataType="{m["type"]}" Dimension="{m.get("dim", 0)}" '
                       f'Radix="Decimal" Hidden="false" ExternalAccess="Read/Write">{desc}</Member>')
    out += ["</Members>", "</DataType>"]
    return "\n".join(out)


def tag_xml(t: dict) -> str:
    dt = t["type"]
    attrs = f'Name="{t["name"]}" TagType="Base" DataType="{dt}"'
    if "dim" in t:
        attrs += f' Dimensions="{t["dim"]}"'
    if dt in ("DINT", "BOOL"):
        attrs += ' Radix="Decimal"'
    attrs += ' Constant="false" ExternalAccess="Read/Write"'
    parts = [f"<Tag {attrs}>", f"<Description>{_cdata(t['description'])}</Description>"]
    if "value" in t:     # valeur initiale (DNET_StdVersion); les autres tags: zéros par défaut
        parts.append(f'<Data Format="L5K">{_cdata(str(t["value"]))}</Data>')
        parts.append(f'<Data Format="Decorated"><DataValue DataType="{dt}" Radix="Decimal" '
                     f'Value="{t["value"]}"/></Data>')
    parts.append("</Tag>")
    return "\n".join(parts)


def _root(target_type: str, target_name: str, ctrl: str, sw_rev: str, body: str) -> str:
    stamp = datetime.now().strftime("%a %b %d %H:%M:%S %Y")
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<RSLogix5000Content SchemaRevision="1.0" SoftwareRevision="{sw_rev}" '
            f'TargetName="{target_name}" TargetType="{target_type}" ContainsContext="true" '
            f'ExportDate="{stamp}" ExportOptions="NoRawData L5KData DecoratedData Context Dependencies '
            f'ForceProtectedEncoding AllProjDocTrans">\n'
            f'<Controller Use="Context" Name="{ctrl}">\n{body}\n</Controller>\n'
            '</RSLogix5000Content>\n')


def udt_reference_xml(spec: dict) -> str:
    """Le programme importé ne redéfinit pas le type: il y fait référence (l'UDT s'importe d'abord).

    Redéfinir le type en « Context » dans le L5X du programme faisait planter Logix Designer V36.03
    (erreur 0x80004003); la référence, comme dans un export de Studio 5000, s'importe sans problème.
    """
    u = spec["udt"]["name"]
    return f'<DataTypes Use="Context">\n<DataType Use="Reference" Name="{u}" Family="NoFamily" Class="User"/>\n</DataTypes>'


def udt_l5x(spec, ctrl, sw_rev) -> str:
    target = ' Use="Target"'
    body = f'<DataTypes Use="Context">\n{udt_xml(spec, use=target)}\n</DataTypes>'
    return _root("DataType", spec["udt"]["name"], ctrl, sw_rev, body)


def st_lines_xml(text: str) -> str:
    lines = []
    for i, line in enumerate(text.rstrip("\n").split("\n")):
        # Studio 5000 exige un bloc CDATA même pour une ligne vide (« Required CDATA for element 'Line' »)
        lines.append(f'<Line Number="{i}">{_cdata(line.rstrip())}</Line>')
    return "\n".join(lines)


def full_l5x(spec, ctrl, sw_rev, program, routine, tag_scope, st_text) -> str:
    tags = "\n".join(tag_xml(t) for t in spec["tags"])
    dts = udt_reference_xml(spec)
    routine_xml = (f'<Routines>\n<Routine Name="{routine}" Type="ST">\n<STContent>\n'
                   f'{st_lines_xml(st_text)}\n</STContent>\n</Routine>\n</Routines>')
    ctrl_tags = f'<Tags Use="Context">\n{tags}\n</Tags>\n' if tag_scope == "controller" else ""
    prog_tags = f"<Tags>\n{tags}\n</Tags>\n" if tag_scope == "program" else ""
    body = (f'{dts}\n{ctrl_tags}<Programs Use="Context">\n'
            f'<Program Use="Target" Name="{program}" TestEdits="false" MainRoutineName="{routine}" '
            f'Disabled="false" UseAsFolder="false">\n{prog_tags}{routine_xml}\n</Program>\n</Programs>')
    return _root("Program", program, ctrl, sw_rev, body)


# ------------------------------------------------------------------------ ladder
LOG_SIZE = 20
STATUS_BITS = ("Fault", "DeviceFailure", "CommFailure", "DupNodeFail")


def ladder_rungs(scanner: str, profile: dict = None) -> list:
    """Routine ladder équivalente à dnet_status.st, dépliée par noeud (adresses constantes, sans boucle).

    Chaque rung est du texte neutre Logix (une instruction après l'autre, terminé par « ; »).
    """
    profile = profile or resolve_profile()
    pa = scanner_paths(scanner, profile)
    bits = int(pa["BITS"])
    rungs = ["GSV(WallClockTime,,LocalDateTime,DNET_Now[0]);"]
    branch = ",".join([f"NEQ({pa['FAULT']},0)"] + [f"XIC({pa['SREG']}.{b})" for b in STATUS_BITS])
    rungs.append(f"[{branch}]OTE(DNET_AnyFault);")
    for i in range(64):
        w, b = divmod(i, bits)
        rungs.append(f"XIC({pa['FAILREG']}[{w}].{b})OTE(DNET_Failed[{i}]);")
        rungs.append(
            f"XIC(DNET_Failed[{i}])XIO(DNET_FailedPrev[{i}])"
            f"ADD(DNET_Count[{i}],1,DNET_Count[{i}])"
            f"ADD(DNET_LogIdx,1,DNET_LogIdx)MOD(DNET_LogIdx,{LOG_SIZE},DNET_LogIdx)"
            f"MOV({i},DNET_Log[DNET_LogIdx].Node)"
            f"MOV({pa['DEVSTATUS']}[{i}],DNET_Log[DNET_LogIdx].Code)"
            f"OTL(DNET_Log[DNET_LogIdx].Active)"
            f"COP(DNET_Now[0],DNET_Log[DNET_LogIdx].TimeOn[0],7)"
            f"MOV(DNET_LogIdx,DNET_LogPos[{i}]);")
        rungs.append(
            f"XIO(DNET_Failed[{i}])XIC(DNET_FailedPrev[{i}])"
            f"MOV(DNET_LogPos[{i}],p)"
            f"COP(DNET_Now[0],DNET_Log[p].TimeOff[0],7)"
            f"OTU(DNET_Log[p].Active);")
        rungs.append(f"XIC(DNET_Failed[{i}])OTE(DNET_FailedPrev[{i}]);")
    rungs.append("XIC(DNET_ResetCmd)FLL(0,DNET_Count[0],64)OTU(DNET_ResetCmd);")
    return rungs


def check_ladder_rules(rungs: list, spec: dict) -> list:
    """Contrôles de forme (parenthèses, « ; » final) + chaque tag DNET_ utilisé existe dans tags.json."""
    problems = []
    known = {t["name"] for t in spec["tags"]}
    for n, r in enumerate(rungs):
        if not r.endswith(";") or r.count("(") != r.count(")") or r.count("[") != r.count("]"):
            problems.append(f"Rung {n}: parenthèses/crochets ou « ; » final incorrects")
        for m in re.finditer(r"\[([^\]]*)\]", r):
            if "[" in m.group(1) and not m.group(1).startswith(("NEQ", "XIC")):
                problems.append(f"Rung {n}: index de tableau contenant un autre tableau: {m.group(0)}")
        for name in set(re.findall(r"\bDNET_\w+", r)):
            if name not in known:
                problems.append(f"Rung {n}: tag utilisé mais absent de tags.json: {name}")
    return problems


def ladder_rll_xml(rungs: list, routine: str, use: str = "") -> str:
    out = [f'<Routine{use} Name="{routine}" Type="RLL">', "<RLLContent>"]
    for n, r in enumerate(rungs):
        out.append(f'<Rung Number="{n}" Type="N">\n<Text>{_cdata(r)}</Text>\n</Rung>')
    out += ["</RLLContent>", "</Routine>"]
    return "\n".join(out)


def ladder_routine_l5x(rungs, ctrl, sw_rev, program, routine) -> str:
    """Routine seule, pour Import Routine (clic droit sur le programme > Add > Import Routine…)."""
    body = (f'<Programs Use="Context">\n<Program Use="Context" Name="{program}">\n<Routines Use="Context">\n'
            f'{ladder_rll_xml(rungs, routine, use=' Use="Target"')}\n'
            f'</Routines>\n</Program>\n</Programs>')
    return _root("Routine", routine, ctrl, sw_rev, body)


def full_ladder_l5x(spec, ctrl, sw_rev, program, routine, tag_scope, rungs) -> str:
    tags = "\n".join(tag_xml(t) for t in spec["tags"])
    dts = udt_reference_xml(spec)
    routine_xml = f"<Routines>\n{ladder_rll_xml(rungs, routine)}\n</Routines>"
    ctrl_tags = f'<Tags Use="Context">\n{tags}\n</Tags>\n' if tag_scope == "controller" else ""
    prog_tags = f"<Tags>\n{tags}\n</Tags>\n" if tag_scope == "program" else ""
    body = (f'{dts}\n{ctrl_tags}<Programs Use="Context">\n'
            f'<Program Use="Target" Name="{program}" TestEdits="false" MainRoutineName="{routine}" '
            f'Disabled="false" UseAsFolder="false">\n{prog_tags}{routine_xml}\n</Program>\n</Programs>')
    return _root("Program", program, ctrl, sw_rev, body)


# ------------------------------------------------------------------------------ FBD + bloc (AOI)
AOI_NAME = "DNET_Diag_AOI"          # le bloc (Add-On Instruction)
AOI_INSTANCE = "DNET_Diag_Inst"     # son tag d'instance, dans le programme
FBD_SW_REV = "36.00"                # les fichiers FBD/AOI sont écrits pour Studio 5000 v36 (essayé sur 36.03)
AOI_HIDDEN = {"i", "n", "b", "p", "DNET_StdVersion"}      # variables de travail: locales au bloc / hors bloc


def aoi_parameters(spec: dict, profile: dict) -> list:
    """Broches du bloc: (nom, type, dimension, usage, description).

    Les valeurs du scanner entrent par valeur (Input); les tags du standard y sont reliés par référence (InOut):
    ils restent des tags du programme, donc l'outil DNET Tool les lit comme avant."""
    bits = int(profile["failure_bits"])
    out = [("Fault", "DINT", None, "Input", "Scanner: mot de faute (Local:1:I.Fault)"),
           ("StFault", "BOOL", None, "Input", "Scanner: StatusRegister.Fault"),
           ("StDeviceFailure", "BOOL", None, "Input", "Scanner: StatusRegister.DeviceFailure"),
           ("StCommFailure", "BOOL", None, "Input", "Scanner: StatusRegister.CommFailure"),
           ("StDupNodeFail", "BOOL", None, "Input", "Scanner: StatusRegister.DupNodeFail"),
           ("DeviceFailureRegister", "SINT" if bits == 8 else "INT", 64 // bits, "InOut",
            "Scanner: registre de défaut des noeuds (Local:1:I.Status.DeviceFailureRegister)"),
           ("DeviceStatus", profile.get("device_status_type", "SINT"), 64, "InOut",
            "Scanner: code d'état de chaque noeud (Local:1:I.Status.DeviceStatus)")]
    for t in spec["tags"]:
        if t["name"] not in AOI_HIDDEN:
            out.append((t["name"], t["type"], t.get("dim"), "InOut", t["description"]))
    return out


def _aoi_param_xml(name, dt, dim, usage, desc) -> str:
    attrs = f'Name="{name}" TagType="Base" DataType="{dt}"'
    if dim:
        attrs += f' Dimensions="{dim}"'
    attrs += f' Usage="{usage}"'
    if dt in ("DINT", "BOOL", "SINT", "INT"):
        attrs += ' Radix="Decimal"'
    req = "true" if usage == "InOut" else "false"
    # Un paramètre InOut est une référence: Studio n'accepte pas d'ExternalAccess dessus
    # (« Incompatible External Access Value »), les exports de Studio l'omettent.
    ext = "" if usage == "InOut" else ' ExternalAccess="Read Only"'
    return (f'<Parameter {attrs} Required="{req}" Visible="true"{ext}>\n'
            f"<Description>{_cdata(desc)}</Description>\n</Parameter>")


def aoi_st(scanner: str, profile: dict, st_path: Path = HERE / "dnet_status.st") -> str:
    """Le même ST que la routine, mais le scanner est lu par les broches du bloc (un bloc ne voit pas les tags du dehors)."""
    text = st_path.read_text(encoding="utf-8")
    for bit in STATUS_BITS:
        text = text.replace("{SREG}." + bit, "St" + bit)
    text = (text.replace("{FAULT}", "Fault").replace("{FAILREG}", "DeviceFailureRegister")
            .replace("{DEVSTATUS}", "DeviceStatus").replace("{BITS}", str(int(profile["failure_bits"]))))
    if "{" in text:
        raise ValueError("Marqueur {…} non résolu dans le ST du bloc")
    return text.rstrip("\n") + "\n"


def aoi_l5x(spec, ctrl, sw_rev, scanner, profile, st_path: Path = HERE / "dnet_status.st") -> str:
    now = "2026-01-01T00:00:00.000Z"
    params = [
        '<Parameter Name="EnableIn" TagType="Base" DataType="BOOL" Usage="Input" Radix="Decimal" Required="false" '
        'Visible="false" ExternalAccess="Read Only"><Description><![CDATA[Enable Input - System Defined Parameter]]>'
        "</Description></Parameter>",
        '<Parameter Name="EnableOut" TagType="Base" DataType="BOOL" Usage="Output" Radix="Decimal" Required="false" '
        'Visible="false" ExternalAccess="Read Only"><Description><![CDATA[Enable Output - System Defined Parameter]]>'
        "</Description></Parameter>"]
    params += [_aoi_param_xml(*p) for p in aoi_parameters(spec, profile)]
    local = []
    for name in ("i", "n", "b", "p"):
        t = next(x for x in spec["tags"] if x["name"] == name)
        local.append(f'<LocalTag Name="{name}" DataType="{t["type"]}" Radix="Decimal" ExternalAccess="None">\n'
                     f"<Description>{_cdata(t['description'])}</Description>\n</LocalTag>")
    body = (f"{udt_reference_xml(spec)}\n<AddOnInstructionDefinitions Use=\"Context\">\n"
            f'<AddOnInstructionDefinition Use="Target" Name="{AOI_NAME}" Revision="1.0" ExecutePrescan="false" '
            f'ExecutePostscan="false" ExecuteEnableInFalse="false" CreatedDate="{now}" CreatedBy="DNET Tool" '
            f'EditedDate="{now}" EditedBy="DNET Tool" SoftwareRevision="v{sw_rev}">\n'
            f"<Description>{_cdata('Suivi de fautes DeviceNet (scanner 1769-SDN/B): compteurs, journal, heures')}</Description>\n"
            f"<Parameters>\n" + "\n".join(params) + "\n</Parameters>\n<LocalTags>\n" + "\n".join(local) +
            f'\n</LocalTags>\n<Routines>\n<Routine Name="Logic" Type="ST">\n<STContent>\n'
            f"{st_lines_xml(aoi_st(scanner, profile, st_path))}\n</STContent>\n</Routine>\n</Routines>\n"
            "</AddOnInstructionDefinition>\n</AddOnInstructionDefinitions>")
    return _root("AddOnInstructionDefinition", AOI_NAME, ctrl, sw_rev, body)


def fbd_sheet_xml(scanner: str, profile: dict, spec: dict) -> str:
    """Une feuille FBD: le bloc entouré de ses IRef (un par broche) et de ses fils.

    Ordre des éléments imposé par Studio 5000 (XMLSrv_E_ELEMENT_OUT_OF_ORDER sinon): IRef, ORef, …, AddOnInstruction, Wire."""
    pa = scanner_paths(scanner, profile)
    source = {"Fault": pa["FAULT"], "DeviceFailureRegister": pa["FAILREG"], "DeviceStatus": pa["DEVSTATUS"]}
    for bit in STATUS_BITS:
        source["St" + bit] = f"{pa['SREG']}.{bit}"
    params = list(aoi_parameters(spec, profile))
    inputs = [p[0] for p in params if p[3] == "Input"]
    block_id = len(inputs)
    irefs, wires, args = [], [], []
    for i, name in enumerate(inputs):                # les entrées (par valeur) se câblent depuis un IRef
        irefs.append(f'<IRef ID="{i}" X="40" Y="{40 + 40 * i}" Operand="{source.get(name, name)}"/>')
        wires.append(f'<Wire FromID="{i}" ToID="{block_id}" ToParam="{name}"/>')
    for name, _dt, _dim, usage, _desc in params:     # les InOut (par référence) ne se câblent pas: un argument
        if usage == "InOut":
            args.append(f'<InOutParameter Name="{name}" Argument="{source.get(name, name)}"/>')
    block = (f'<AddOnInstruction Name="{AOI_NAME}" ID="{block_id}" X="520" Y="40" Operand="{AOI_INSTANCE}">\n'
             + "\n".join(args) + "\n</AddOnInstruction>")
    return '<Sheet Number="1">\n' + "\n".join(irefs + [block] + wires) + "\n</Sheet>"


def fbd_routine_xml(scanner, profile, spec, routine, use="") -> str:
    return (f'<Routine{use} Name="{routine}" Type="FBD">\n'
            f'<FBDContent SheetSize="B - 11 x 17 in" SheetOrientation="Landscape">\n'
            f"{fbd_sheet_xml(scanner, profile, spec)}\n</FBDContent>\n</Routine>")


def fbd_routine_l5x(spec, ctrl, sw_rev, program, routine, scanner, profile) -> str:
    """Routine seule (même enveloppe qu'un export de Studio 5000 v36), pour Add > Import Routine…"""
    body = (f'<Programs Use="Context">\n<Program Use="Context" Name="{program}">\n<Routines Use="Context">\n'
            f'{fbd_routine_xml(scanner, profile, spec, routine, use=' Use="Target"')}\n</Routines>\n</Program>\n</Programs>')
    return _root("Routine", routine, ctrl, sw_rev, body).replace(
        'TargetType="Routine"', 'TargetType="Routine" TargetSubType="FBD"', 1)


def full_fbd_l5x(spec, ctrl, sw_rev, program, routine, tag_scope, scanner, profile) -> str:
    tags = "\n".join(tag_xml(t) for t in spec["tags"])
    inst = (f'<Tag Name="{AOI_INSTANCE}" TagType="Base" DataType="{AOI_NAME}" Constant="false" '
            f'ExternalAccess="Read/Write">\n<Description>{_cdata("Instance du bloc de suivi des fautes DeviceNet")}'
            f"</Description>\n</Tag>")
    ctrl_tags = f'<Tags Use="Context">\n{tags}\n{inst}\n</Tags>\n' if tag_scope == "controller" else ""
    prog_tags = f"<Tags>\n{tags}\n{inst}\n</Tags>\n" if tag_scope == "program" else ""
    aoi_ref = (f'<AddOnInstructionDefinitions Use="Context">\n<AddOnInstructionDefinition Use="Reference" '
               f'Name="{AOI_NAME}"/>\n</AddOnInstructionDefinitions>')
    body = (f'{udt_reference_xml(spec)}\n{aoi_ref}\n{ctrl_tags}<Programs Use="Context">\n'
            f'<Program Use="Target" Name="{program}" TestEdits="false" MainRoutineName="{routine}" '
            f'Disabled="false" UseAsFolder="false">\n{prog_tags}<Routines>\n'
            f"{fbd_routine_xml(scanner, profile, spec, routine)}\n</Routines>\n</Program>\n</Programs>")
    return _root("Program", program, ctrl, sw_rev, body)


# ----------------------------------------------------------------------------- CSV
def tags_csv(spec, ctrl, sw_rev, scope_name: str) -> str:
    """Format 'Tag Import/Export' de Studio 5000. scope_name vide = contrôleur."""
    def q(s):
        return '"' + s.replace('"', '""') + '"'
    lines = ['remark,"CSV-Import-Export"',
             f'remark,"Date = {datetime.now().strftime("%a %b %d %H:%M:%S %Y")}"',
             f'remark,"Version = RSLogix 5000 v{sw_rev}"',
             'remark,"Owner = DNET standard"', 'remark,"Company = "', "",
             "0.3", "TYPE,SCOPE,NAME,DESCRIPTION,DATATYPE,SPECIFIER,ATTRIBUTES"]
    for t in spec["tags"]:
        dt = t["type"] + (f"[{t['dim']}]" if "dim" in t else "")
        radix = "Decimal" if t["type"] in ("DINT", "BOOL") else None
        attrs = "(" + (f"RADIX := {radix}, " if radix else "") + "Constant := false, ExternalAccess := Read/Write)"
        lines.append(f"TAG,{scope_name},{t['name']},{q(t['description'])},{dt},,{q(attrs)}")
    return "\r\n".join(lines) + "\r\n"


# ----------------------------------------------------------------------------- main
LANGUAGES = ("st", "ladder", "fbd", "both", "all")   # both = ST + ladder; all = ST + ladder + FBD


def generate(scanner, program, routine, controller, tag_scope="program", sw_rev=DEFAULT_SW_REV,
             out_dir=Path("out"), spec_path=HERE / "tags.json", st_path=HERE / "dnet_status.st",
             language="both", profile="", guide=True, import_program="DNET_Diag") -> dict:
    for label, val, rx in (("--scanner", scanner, SCANNER_RE), ("--program", program, NAME_RE),
                           ("--import-program", import_program, NAME_RE),
                           ("--routine", routine, NAME_RE), ("--controller-name", controller, NAME_RE)):
        if not rx.match(val):
            raise ValueError(f"{label} invalide: {val!r}")
    if language not in LANGUAGES:
        raise ValueError(f"--language invalide: {language!r} (st, ladder, fbd, both ou all)")
    prof = resolve_profile(profile)
    spec = load_spec(spec_path)
    files = {
        "DNET_Event_UDT.L5X": udt_l5x(spec, controller, sw_rev),
        "DNET_tags.csv": tags_csv(spec, controller, sw_rev, program if tag_scope == "program" else ""),
    }
    if language in ("st", "both", "all"):
        st = render_st(scanner, st_path, prof)
        problems = check_st_rules(st, spec)
        if problems:
            raise ValueError("Routine ST non conforme:\n  " + "\n  ".join(problems))
        files[f"{routine}.st"] = st
        files["DNET_Programme_ST.L5X"] = full_l5x(spec, controller, sw_rev, import_program, routine, tag_scope, st)
    if language in ("ladder", "both", "all"):
        rungs = ladder_rungs(scanner, prof)
        problems = check_ladder_rules(rungs, spec)
        if problems:
            raise ValueError("Routine ladder non conforme:\n  " + "\n  ".join(problems[:10]))
        files[f"{routine}_ladder.txt"] = "\r\n".join(rungs) + "\r\n"
        files[f"{routine}_ladder.L5X"] = ladder_routine_l5x(rungs, controller, sw_rev, program, routine)
        files["DNET_Programme_Ladder.L5X"] = full_ladder_l5x(spec, controller, sw_rev, import_program, routine,
                                                                     tag_scope, rungs)
    if language in ("fbd", "all"):
        rev = FBD_SW_REV if sw_rev == DEFAULT_SW_REV else sw_rev
        files[f"{AOI_NAME}.L5X"] = aoi_l5x(spec, controller, rev, scanner, prof, st_path)
        files[f"{routine}_fbd.L5X"] = fbd_routine_l5x(spec, controller, rev, program, routine, scanner, prof)
        files["DNET_Programme_FBD.L5X"] = full_fbd_l5x(spec, controller, rev, import_program, routine, tag_scope,
                                                       scanner, prof)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        if name.endswith(".L5X"):
            ET.fromstring(content.encode("utf-8"))      # au minimum: XML bien formé
        # CSV en Windows-1252 sans BOM (encodage ANSI de l'import de tags de Studio 5000)
        (out_dir / name).write_bytes(content.encode("cp1252" if name.endswith(".csv") else "utf-8"))
    result = {name: out_dir / name for name in files}
    if guide:
        pdf = _write_guide(out_dir, scanner, program, routine, controller, tag_scope, sw_rev, language, prof,
                           list(files), len(ladder_rungs(scanner, prof)) if language != "st" else 0, import_program)
        if pdf is not None:
            result[pdf.name] = pdf
    return result


def _write_guide(out_dir, scanner, program, routine, controller, tag_scope, sw_rev, language, prof, names, n_rungs,
                 import_program="DNET_Diag"):
    """Guide PDF d'installation; ignoré (avec un avis) si reportlab n'est pas installé."""
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("make_guide_pdf", HERE / "make_guide_pdf.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.build_guide(Path(out_dir) / mod.GUIDE_NAME, scanner=scanner, program=program, routine=routine,
                               controller=controller, tag_scope=tag_scope, sw_rev=sw_rev, language=language,
                               profile=prof, files=names, n_rungs=n_rungs, import_program=import_program)
    except ImportError:
        print("Avis: reportlab absent, le guide PDF n'a pas été généré (pip install reportlab).", file=sys.stderr)
        return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scanner", default="Local:1", help='chemin du scanner, ex. "Local:1" ou SDN_Remote')
    ap.add_argument("--program", default="MainProgram",
                    help="programme EXISTANT qui reçoit la routine (méthode alternative: copier-coller / import de routine)")
    ap.add_argument("--import-program", default="DNET_Diag",
                    help="nom du PROGRAMME à importer (méthode recommandée); avec --tag-scope program, "
                         "c'est la valeur du champ « Programme » des réglages du site dans DNET Tool")
    ap.add_argument("--routine", default="DNET_STATUS", help="nom de la routine")
    ap.add_argument("--controller-name", default="Controller", help="nom du contrôleur (informatif)")
    ap.add_argument("--tag-scope", choices=["program", "controller"], default="program")
    ap.add_argument("--sw-revision", default=DEFAULT_SW_REV, help="révision Logix du fichier (ex. 20.00, 32.00)")
    ap.add_argument("--language", choices=LANGUAGES, default="all",
                    help="st, ladder, fbd, both (ST + ladder) ou all (défaut): quelles versions générer")
    ap.add_argument("--profile", default="", help="disposition des tags du scanner (voir scanner_profiles.json)")
    ap.add_argument("--no-guide", action="store_true", help="ne pas générer le guide PDF")
    ap.add_argument("--out-dir", default="out")
    a = ap.parse_args(argv)
    try:
        files = generate(a.scanner, a.program, a.routine, a.controller_name, a.tag_scope,
                         a.sw_revision, Path(a.out_dir), language=a.language, profile=a.profile,
                         guide=not a.no_guide, import_program=a.import_program)
    except ValueError as e:
        print(f"Erreur: {e}", file=sys.stderr)
        return 2
    for name, p in files.items():
        print(f"  {p}")
    print("\nVoir docs/STANDARD.md et le guide PDF. Rappel: les L5X de programme/routine sont EXPÉRIMENTAUX")
    print("(non testés dans Studio 5000); la voie de repli: UDT .L5X + tags .csv + routine .st ou ladder (copier-coller).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

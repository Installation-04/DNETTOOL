#!/usr/bin/env python3
"""Génère le standard DNET pour Studio 5000 à partir de tags.json et dnet_status.st.

Fichiers produits (dans --out-dir):
  DNET_Event_UDT.L5X          UDT DNET_Event (Import Data Type)
  DNET_tags.csv               tags, format "Tag Import/Export" de Studio 5000
  DNET_STATUS.st              routine ST avec {SCANNER} remplacé (copier-coller)
  DNET_programme_complet.L5X  EXPÉRIMENTAL: programme complet (UDT + tags + routine)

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


def render_st(scanner: str, st_path: Path = HERE / "dnet_status.st") -> str:
    text = st_path.read_text(encoding="utf-8").replace("{SCANNER}", scanner)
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


def udt_l5x(spec, ctrl, sw_rev) -> str:
    target = ' Use="Target"'
    body = f'<DataTypes Use="Context">\n{udt_xml(spec, use=target)}\n</DataTypes>'
    return _root("DataType", spec["udt"]["name"], ctrl, sw_rev, body)


def st_lines_xml(text: str) -> str:
    lines = []
    for i, line in enumerate(text.rstrip("\n").split("\n")):
        lines.append(f'<Line Number="{i}"/>' if not line.strip()
                     else f'<Line Number="{i}">{_cdata(line.rstrip())}</Line>')
    return "\n".join(lines)


def full_l5x(spec, ctrl, sw_rev, program, routine, tag_scope, st_text) -> str:
    tags = "\n".join(tag_xml(t) for t in spec["tags"])
    context = ' Use="Context"'
    dts = f'<DataTypes Use="Context">\n{udt_xml(spec, use=context)}\n</DataTypes>'
    routine_xml = (f'<Routines>\n<Routine Name="{routine}" Type="ST">\n<STContent>\n'
                   f'{st_lines_xml(st_text)}\n</STContent>\n</Routine>\n</Routines>')
    ctrl_tags = f'<Tags Use="Context">\n{tags}\n</Tags>\n' if tag_scope == "controller" else ""
    prog_tags = f"<Tags>\n{tags}\n</Tags>\n" if tag_scope == "program" else ""
    body = (f'{dts}\n{ctrl_tags}<Programs Use="Context">\n'
            f'<Program Use="Target" Name="{program}" TestEdits="false" MainRoutineName="{routine}" '
            f'Disabled="false" UseAsFolder="false">\n{prog_tags}{routine_xml}\n</Program>\n</Programs>')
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
def generate(scanner, program, routine, controller, tag_scope="program", sw_rev=DEFAULT_SW_REV,
             out_dir=Path("out"), spec_path=HERE / "tags.json", st_path=HERE / "dnet_status.st") -> dict:
    for label, val, rx in (("--scanner", scanner, SCANNER_RE), ("--program", program, NAME_RE),
                           ("--routine", routine, NAME_RE), ("--controller-name", controller, NAME_RE)):
        if not rx.match(val):
            raise ValueError(f"{label} invalide: {val!r}")
    spec = load_spec(spec_path)
    st = render_st(scanner, st_path)
    problems = check_st_rules(st, spec)
    if problems:
        raise ValueError("Routine ST non conforme:\n  " + "\n  ".join(problems))
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "DNET_Event_UDT.L5X": udt_l5x(spec, controller, sw_rev),
        "DNET_tags.csv": tags_csv(spec, controller, sw_rev, program if tag_scope == "program" else ""),
        f"{routine}.st": st,
        "DNET_programme_complet.L5X": full_l5x(spec, controller, sw_rev, program, routine, tag_scope, st),
    }
    for name, content in files.items():
        if name.endswith(".L5X"):
            ET.fromstring(content.encode("utf-8"))      # au minimum: XML bien formé
        # CSV en Windows-1252 sans BOM (encodage ANSI de l'import de tags de Studio 5000)
        (out_dir / name).write_bytes(content.encode("cp1252" if name.endswith(".csv") else "utf-8"))
    return {name: out_dir / name for name in files}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scanner", default="Local:1", help='chemin du scanner, ex. "Local:1" ou SDN_Remote')
    ap.add_argument("--program", default="MainProgram", help="programme qui reçoit la routine (et les tags si --tag-scope program)")
    ap.add_argument("--routine", default="DNET_STATUS", help="nom de la routine")
    ap.add_argument("--controller-name", default="Controller", help="nom du contrôleur (informatif)")
    ap.add_argument("--tag-scope", choices=["program", "controller"], default="program")
    ap.add_argument("--sw-revision", default=DEFAULT_SW_REV, help="révision Logix du fichier (ex. 20.00, 32.00)")
    ap.add_argument("--out-dir", default="out")
    a = ap.parse_args(argv)
    try:
        files = generate(a.scanner, a.program, a.routine, a.controller_name, a.tag_scope,
                         a.sw_revision, Path(a.out_dir))
    except ValueError as e:
        print(f"Erreur: {e}", file=sys.stderr)
        return 2
    for name, p in files.items():
        print(f"  {p}")
    print("\nVoir docs/STANDARD.md. Rappel: le L5X complet est EXPÉRIMENTAL (non testé dans Studio 5000);")
    print("la voie sûre est: UDT .L5X + tags .csv + routine .st (copier-coller).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

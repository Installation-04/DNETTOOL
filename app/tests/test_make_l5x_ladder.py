"""Version ladder du standard: équivalence avec la logique ST (simulateur), profils de scanner, L5X et guide PDF."""
import importlib.util
import random
import re
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec_ = importlib.util.spec_from_file_location("make_l5x", ROOT / "plc" / "make_l5x.py")
m = importlib.util.module_from_spec(spec_)
spec_.loader.exec_module(m)

SCANNER = "Local:1"


# ------------------------------------------------------------------ mini-simulateur de texte neutre
class Sim:
    """Exécute le sous-ensemble d'instructions ladder utilisé par le standard (XIC XIO NEQ OTE OTL OTU ADD MOD MOV COP FLL GSV)."""

    def __init__(self, rungs):
        self.rungs = [self._parse(r) for r in rungs]
        self.t = {}
        self.clock = (2026, 12, 14, 0, 0, 0, 0)

    @staticmethod
    def _parse(text):
        assert text.endswith(";")
        text = text[:-1]
        branch = None
        if text.startswith("["):
            end = text.index("]OT")
            branch = [(op, [a.strip() for a in args.split(",")])
                      for op, args in re.findall(r"(\w+)\(([^)]*)\)", text[1:end])]
            text = text[end + 1:]
        seq, i = [], 0
        while i < len(text):
            j = text.index("(", i)
            k = text.index(")", j)
            seq.append((text[i:j], [a.strip() for a in text[j + 1:k].split(",")]))
            i = k + 1
        return branch, seq

    def key(self, name):
        """Résout les index faits d'un tag: DNET_Log[DNET_LogIdx].Node -> DNET_Log[3].Node."""
        return re.sub(r"\[([A-Za-z_]\w*)\]", lambda mo: f"[{self.t.get(mo.group(1), 0)}]", name)

    def val(self, a):
        return int(a) if re.fullmatch(r"-?\d+", a) else self.t.get(self.key(a), 0)

    def _cond(self, op, args):
        if op == "XIC":
            return bool(self.t.get(self.key(args[0]), 0))
        if op == "XIO":
            return not self.t.get(self.key(args[0]), 0)
        if op == "NEQ":
            return self.val(args[0]) != self.val(args[1])
        raise AssertionError(op)

    def scan(self):
        for branch, seq in self.rungs:
            ok = any(self._cond(*b) for b in branch) if branch else True
            for op, args in seq:
                if op in ("XIC", "XIO", "NEQ"):
                    ok = ok and self._cond(op, args)
                elif op == "OTE":
                    self.t[self.key(args[0])] = 1 if ok else 0
                elif not ok:
                    continue
                elif op == "OTL":
                    self.t[self.key(args[0])] = 1
                elif op == "OTU":
                    self.t[self.key(args[0])] = 0
                elif op == "ADD":
                    self.t[self.key(args[2])] = self.val(args[0]) + self.val(args[1])
                elif op == "MOD":
                    self.t[self.key(args[2])] = self.val(args[0]) % self.val(args[1])
                elif op == "MOV":
                    self.t[self.key(args[1])] = self.val(args[0])
                elif op == "COP":
                    src, dst, n = args[0], args[1], int(args[2])
                    sb, si = re.match(r"(.*)\[(\d+)\]$", src).groups()
                    db, di = re.match(r"(.*)\[(\d+)\]$", dst).groups()
                    for j in range(n):
                        self.t[self.key(f"{db}[{int(di) + j}]")] = self.t.get(self.key(f"{sb}[{int(si) + j}]"), 0)
                elif op == "FLL":
                    base, i0 = re.match(r"(.*)\[(\d+)\]$", args[1]).groups()
                    for j in range(int(args[2])):
                        self.t[f"{base}[{int(i0) + j}]"] = self.val(args[0])
                elif op == "GSV":
                    for j, v in enumerate(self.clock):
                        self.t[f"DNET_Now[{j}]"] = v
                else:
                    raise AssertionError(f"instruction non gérée: {op}")


def reference_scan(s, failed_now, status, regs_fault, clock):
    """Logique de dnet_status.st, écrite à la main (référence)."""
    for j, v in enumerate(clock):
        s[f"Now{j}"] = v
    for i in range(64):
        s["failed"][i] = failed_now[i]
        if s["failed"][i] and not s["prev"][i]:
            s["count"][i] += 1
            s["idx"] = (s["idx"] + 1) % 20
            e = s["log"][s["idx"]]
            e.update(node=i, code=status[i], active=1, on=clock)
            s["pos"][i] = s["idx"]
        elif not s["failed"][i] and s["prev"][i]:
            e = s["log"][s["pos"][i]]
            e["off"] = clock
            e["active"] = 0
        s["prev"][i] = s["failed"][i]
    if s.get("reset"):
        s["count"] = [0] * 64
        s["reset"] = 0


def new_ref():
    return {"failed": [0] * 64, "prev": [0] * 64, "count": [0] * 64, "pos": [0] * 64, "idx": 0,
            "log": [dict(node=0, code=0, active=0, on=(0,) * 7, off=(0,) * 7) for _ in range(20)]}


@pytest.mark.parametrize("profile", ["sdn_sint", "sdn_int"])
def test_ladder_matches_st_logic(profile):
    prof = m.resolve_profile(profile)
    bits = prof["failure_bits"]
    sim = Sim(m.ladder_rungs(SCANNER, prof))
    ref = new_ref()
    rnd = random.Random(7)
    failed = [0] * 64
    for step in range(400):
        for i in rnd.sample(range(64), rnd.randint(0, 4)):          # quelques noeuds changent d'état
            failed[i] ^= 1
        status = [rnd.choice([0, 78, 72, 91]) for _ in range(64)]
        clock = (2026, 12, 14, step // 3600, step // 60 % 60, step % 60, 0)
        sim.clock = clock
        for i in range(64):
            sim.t[f"{SCANNER}:I.Status.DeviceFailureRegister[{i // bits}].{i % bits}"] = failed[i]
            sim.t[f"{SCANNER}:I.Status.DeviceStatus[{i}]"] = status[i]
        fault = rnd.random() < 0.2
        sim.t[f"{SCANNER}:I.StatusRegister.CommFailure"] = int(fault)
        if step == 250:                                              # remise à zéro des compteurs
            sim.t["DNET_ResetCmd"] = 1
            ref["reset"] = 1
        sim.scan()
        reference_scan(ref, failed, status, fault, clock)
        assert sim.t["DNET_AnyFault"] == int(fault)
        assert sim.t.get("DNET_ResetCmd", 0) == 0                    # le ladder remet la commande à zéro
    assert sum(ref["count"]) > 20 and ref["idx"] != 0 and any(e["off"][0] for e in ref["log"])   # le scénario exerce vraiment la logique
    for i in range(64):
        assert sim.t.get(f"DNET_Count[{i}]", 0) == ref["count"][i], i
        assert sim.t.get(f"DNET_LogPos[{i}]", 0) == ref["pos"][i], i
    assert sim.t["DNET_LogIdx"] == ref["idx"]
    for k, e in enumerate(ref["log"]):
        assert sim.t.get(f"DNET_Log[{k}].Node", 0) == e["node"]
        assert sim.t.get(f"DNET_Log[{k}].Code", 0) == e["code"]
        assert sim.t.get(f"DNET_Log[{k}].Active", 0) == e["active"]
        assert tuple(sim.t.get(f"DNET_Log[{k}].TimeOn[{j}]", 0) for j in range(7)) == tuple(e["on"])
        assert tuple(sim.t.get(f"DNET_Log[{k}].TimeOff[{j}]", 0) for j in range(7)) == tuple(e["off"])


def test_ladder_any_fault_branch():
    sim = Sim(m.ladder_rungs(SCANNER))
    sim.scan()
    assert sim.t["DNET_AnyFault"] == 0
    for src in ("I.StatusRegister.Fault", "I.StatusRegister.DeviceFailure", "I.StatusRegister.CommFailure",
                "I.StatusRegister.DupNodeFail", "I.Fault"):
        sim.t[f"{SCANNER}:{src}"] = 1
        sim.scan()
        assert sim.t["DNET_AnyFault"] == 1, src
        sim.t[f"{SCANNER}:{src}"] = 0
        sim.scan()
        assert sim.t["DNET_AnyFault"] == 0, src


# ------------------------------------------------------------------ profils et fichiers
def test_profiles_differ_only_by_register_layout():
    a, b = m.resolve_profile("sdn_sint"), m.resolve_profile("sdn_int")
    assert a["failure_bits"] == 8 and b["failure_bits"] == 16
    assert m.render_st(SCANNER, profile=a) != m.render_st(SCANNER, profile=b)
    assert "n := i / 16;" in m.render_st(SCANNER, profile=b) and "n := i / 8;" in m.render_st(SCANNER, profile=a)
    ra, rb = m.ladder_rungs(SCANNER, a), m.ladder_rungs(SCANNER, b)
    assert any("DeviceFailureRegister[7].7)" in r for r in ra)            # noeud 63 en octets
    assert any("DeviceFailureRegister[3].15)" in r for r in rb)           # noeud 63 en mots
    assert len(ra) == len(rb) == 2 + 64 * 4 + 1


def test_unknown_profile_and_language_rejected(tmp_path):
    with pytest.raises(ValueError):
        m.resolve_profile("nimporte")
    with pytest.raises(ValueError):
        m.generate(SCANNER, "MainProgram", "DNET_STATUS", "PCL_200", out_dir=tmp_path, language="plc")


def test_ladder_rules_detect_problems():
    spec = m.load_spec()
    assert m.check_ladder_rules(m.ladder_rungs(SCANNER), spec) == []
    assert m.check_ladder_rules(["XIC(DNET_Failed[0]OTE(DNET_Failed[1]);"], spec)
    assert m.check_ladder_rules(["XIC(DNET_Inconnu)OTE(DNET_Failed[1]);"], spec)
    assert m.check_ladder_rules(["MOV(1,DNET_Count[DNET_Log[2].Node]);"], spec)


@pytest.mark.parametrize("language,expected", [
    ("st", {"DNET_STATUS.st", "DNET_Programme_ST.L5X"}),
    ("ladder", {"DNET_STATUS_ladder.txt", "DNET_STATUS_ladder.L5X", "DNET_Programme_Ladder.L5X"}),
])
def test_language_choice(tmp_path, language, expected):
    files = m.generate(SCANNER, "MainProgram", "DNET_STATUS", "PCL_200", out_dir=tmp_path, language=language,
                       guide=False)
    assert set(files) == {"DNET_Event_UDT.L5X", "DNET_tags.csv"} | expected


def test_ladder_l5x_structure(tmp_path):
    m.generate(SCANNER, "MainProgram", "DNET_STATUS", "PCL_200", out_dir=tmp_path, language="ladder", guide=False)
    txt = (tmp_path / "DNET_STATUS_ladder.txt").read_text(encoding="utf-8").splitlines()
    root = ET.parse(tmp_path / "DNET_STATUS_ladder.L5X").getroot()
    assert root.get("TargetType") == "Routine" and root.get("TargetName") == "DNET_STATUS"
    r = root.find("Controller/Programs/Program/Routines/Routine")
    assert r.get("Use") == "Target" and r.get("Type") == "RLL"
    rungs = r.findall("RLLContent/Rung")
    assert [x.get("Number") for x in rungs] == [str(i) for i in range(len(txt))]
    assert [x.find("Text").text for x in rungs] == txt
    full = ET.parse(tmp_path / "DNET_Programme_Ladder.L5X").getroot().find("Controller/Programs/Program")
    assert full.get("MainRoutineName") == "DNET_STATUS" and full.find("Routines/Routine").get("Type") == "RLL"
    assert full.get("Name") == "DNET_Diag"
    assert len(full.find("Tags")) == 14


def test_guide_pdf_generated_and_reflects_settings(tmp_path):
    pytest.importorskip("reportlab")
    files = m.generate("SDN_Remote", "Ligne3", "DNET_DIAG", "PCL_9", out_dir=tmp_path, profile="sdn_int")
    pdf = files["Instructions_installation_automate.pdf"]
    data = pdf.read_bytes()
    assert data.startswith(b"%PDF") and len(data) > 3000
    # le texte du PDF est compressé: on vérifie le contenu en rendant le guide sans compression via la fonction de texte
    spec = importlib.util.spec_from_file_location("g", ROOT / "plc" / "make_guide_pdf.py")
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    steps = g._steps("both", "DNET_DIAG", "Ligne3", "SDN_Remote", 259)
    assert any("DNET_DIAG.st" in s for s in steps) and any("DNET_DIAG_ladder.txt" in s for s in steps)
    assert g._steps("st", "R", "P", "S", 0) and "--" not in g._steps("ladder", "R", "P", "S", 5)


def test_import_program_name_is_configurable_and_validated(tmp_path):
    m.generate(SCANNER, "MainProgram", "DNET_STATUS", "PCL_200", out_dir=tmp_path, import_program="Diag_DNET", guide=False)
    for f in ("DNET_Programme_ST.L5X", "DNET_Programme_Ladder.L5X"):
        root = ET.parse(tmp_path / f).getroot()
        assert root.get("TargetType") == "Program" and root.get("TargetName") == "Diag_DNET"
        assert root.find("Controller/Programs/Program").get("Use") == "Target"
    with pytest.raises(ValueError):
        m.generate(SCANNER, "MainProgram", "DNET_STATUS", "PCL_200", out_dir=tmp_path, import_program="1 mauvais")
    assert m.main(["--out-dir", str(tmp_path), "--import-program", "Autre", "--no-guide"]) == 0
    assert ET.parse(tmp_path / "DNET_Programme_ST.L5X").getroot().get("TargetName") == "Autre"


def test_guide_describes_program_import_first(tmp_path):
    pytest.importorskip("reportlab")
    import subprocess
    files = m.generate(SCANNER, "MainProgram", "DNET_STATUS", "PCL_200", out_dir=tmp_path, import_program="Diag_X")
    pdf = files["Instructions_installation_automate.pdf"]
    try:
        txt = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        pytest.skip("pdftotext indisponible")
    assert "importer le programme" in txt and "Import Program" in txt and "Diag_X" in txt
    assert txt.index("importer le programme") < txt.index("Méthode alternative")
    assert "DNET_Programme_ST.L5X" in txt and "DNET_Programme_Ladder.L5X" in txt


def test_cli_language_and_profile(tmp_path):
    assert m.main(["--out-dir", str(tmp_path), "--language", "ladder", "--profile", "sdn_int", "--no-guide"]) == 0
    assert (tmp_path / "DNET_STATUS_ladder.txt").exists() and not (tmp_path / "DNET_STATUS.st").exists()
    assert m.main(["--out-dir", str(tmp_path), "--profile", "x"]) == 2

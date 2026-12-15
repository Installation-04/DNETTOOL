"""Guide PDF d'installation du standard DNET dans l'automate (Studio 5000 / RSLogix 5000).

Appelé par make_l5x.py avec les valeurs réellement utilisées pour générer les fichiers (scanner, programme,
routine, profil des tags), pour que le guide corresponde au paquet. Nécessite reportlab.
"""
from __future__ import annotations

from pathlib import Path

GUIDE_NAME = "Instructions_installation_automate.pdf"


def _steps(language: str, routine: str, program: str, scanner: str, n_rungs: int) -> list:
    st = [
        f"Dans l'arborescence, clic droit sur le programme « {program} » > Add > Routine. Type: Structured Text, "
        f"nom: {routine}.",
        f"Ouvrir le fichier {routine}.st, tout copier, et le coller dans la routine. Vérifier (Verify) sans erreur.",
    ]
    ld = [
        f"Option A (recommandée): clic droit sur le programme « {program} » > Add > Routine. Type: Ladder Diagram, "
        f"nom: {routine}. Ouvrir la routine, double-cliquer une échelle vide pour passer en édition de texte, "
        f"choisir le mode Neutral Text (selon la version de Studio 5000, le menu peut différer), puis coller le contenu de {routine}_ladder.txt (une échelle par ligne, "
        f"{n_rungs} échelles). Les tags doivent exister avant de coller (étapes 1 et 2 ci-dessus), sinon le collage échoue. Contrôler que les échelles "
        f"sont dans le bon ordre.",
        f"Option B (expérimentale): clic droit sur le programme > Add > Import Routine… et choisir "
        f"{routine}_ladder.L5X. Si l'import est refusé, utiliser l'option A.",
    ]
    if language == "st":
        return st
    if language == "ladder":
        return ld
    if language == "fbd":
        return []
    return st + ["--"] + ld


def build_guide(path, scanner="Local:1", program="MainProgram", routine="DNET_STATUS", controller="Controller",
                tag_scope="program", sw_rev="20.00", language="both", profile=None, files=None, n_rungs=0,
                import_program="DNET_Diag"):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    profile = profile or {"name": "sdn_sint", "label": "", "failure_bits": 8}
    files = files or []
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], fontSize=18, spaceAfter=6)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=13, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=10, leading=14)
    small = ParagraphStyle("s", parent=body, fontSize=8.5, leading=11, textColor=colors.HexColor("#555555"))
    warn = ParagraphStyle("w", parent=body, backColor=colors.HexColor("#FFF4D6"), borderPadding=5, spaceBefore=4)

    def P(t, st=body):
        return Paragraph(t, st)

    def lst(items, bullet="bullet"):
        return ListFlowable([ListItem(P(i), leftIndent=14) for i in items], bulletType=bullet, leftIndent=14)

    def table(rows, widths):
        t = Table([[P(c, small if r else small) for c in row] for r, row in enumerate(rows)], colWidths=widths)
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BBBBBB")),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF5")),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return t

    bits = int(profile.get("failure_bits", 8))
    story = [P("DNET — Installation du standard dans l'automate", h1),
             P(f"Contrôleur: <b>{controller}</b> · Scanner: <b>{scanner}</b> · Programme: <b>{program}</b> · "
               f"Routine: <b>{routine}</b> · Révision du fichier: <b>{sw_rev}</b>", body),
             P("Ce guide accompagne les fichiers générés dans le même dossier. Il s'adresse à un technicien qui "
               "connaît Studio 5000 / RSLogix 5000.", small)]

    story += [P("1. Choisir la version de la routine", h2)]
    story.append(table([
        ["", "Texte structuré (ST)", "Ladder"],
        ["Taille", "Environ 40 lignes, une boucle sur les 64 noeuds", f"{n_rungs or 258} échelles, une série par noeud, sans boucle"],
        ["Lecture en ligne", "Moins visuelle", "Chaque noeud se suit à l'écran (bits allumés)"],
        ["Installation", f"Importer {'DNET_Programme_ST.L5X'} (ou copier-coller de {routine}.st)", f"Importer DNET_Programme_Ladder.L5X (ou coller {routine}_ladder.txt)"],
        ["Comportement", "Identique", "Identique (mêmes tags, mêmes compteurs et journal)"],
    ], [1.1 * inch, 2.7 * inch, 2.7 * inch]))
    story.append(P("Les deux versions utilisent les mêmes tags: choisir celle que le client ou l'équipe de "
                   "maintenance préfère lire. Ne pas installer les deux en même temps.", small))

    story += [P("2. Préparation", h2), lst([
        "Studio 5000 connecté au projet du client (hors ligne de préférence; une modification en ligne de la "
        "logique demande l'accord du client).",
        f"Le nom exact du scanner dans l'arborescence d'E/S: <b>{scanner}</b> (à comparer avec le projet).",
        "L'horloge de l'automate à l'heure (Controller Properties > Date/Time): les heures du journal viennent de "
        "GSV WallClockTime.",
        f"Les fichiers sont écrits pour la révision <b>{sw_rev}</b>: un fichier plus ancien s'importe dans un "
        "Studio plus récent, mais pas l'inverse. Si le projet est plus ancien, regénérer avec l'option "
        "--sw-revision."])]

    def numbered(items, start=1):
        return ListFlowable([ListItem(P(i), leftIndent=18) for i in items], bulletType="1", start=start,
                            leftIndent=18)

    st_file, ld_file, fbd_file = "DNET_Programme_ST.L5X", "DNET_Programme_Ladder.L5X", "DNET_Programme_FBD.L5X"
    pick = {"st": st_file, "ladder": ld_file, "fbd": fbd_file,
            "both": f"{st_file} (ST) ou {ld_file} (ladder)",
            "all": f"{st_file} (ST), {ld_file} (ladder) ou {fbd_file} (FBD)"}.get(language, st_file)
    where = ("dans le programme importé (scope programme)" if tag_scope == "program"
             else "au scope contrôleur")
    story += [P("3. Méthode recommandée: importer le programme", h2),
              P(f"Le programme <b>{import_program}</b> contient les tags, la routine {routine} (ST ou ladder selon le "
                f"fichier) et sa routine principale. Il se planifie dans une tâche et s'exécute seul: <b>aucune "
                f"modification de la logique existante du client</b> (pas de JSR à ajouter).", body),
              numbered([
        "Importer l'UDT: Data Types > User-Defined > clic droit > Import Data Type… > DNET_Event_UDT.L5X. "
        "Vérifier les 5 membres (Node, Code, Active, TimeOn[7], TimeOff[7]). À faire d'abord: le programme "
        "utilise ce type.",
        f"Choisir la tâche qui exécutera le programme (tâche continue ou périodique du projet, à confirmer avec le "
        f"client; la détection se fait au scan: une faute plus courte qu'un scan n'est pas vue).",
        f"Clic droit sur cette tâche > Import Program… et choisir <b>{pick}</b>. Dans la fenêtre Import "
        f"Configuration, garder le nom final <b>{import_program}</b> (le changer seulement s'il est déjà pris; "
        f"dans ce cas, noter le nouveau nom pour l'outil, étape 6).",
        "Vérifier (Verify Controller): zéro erreur, puis télécharger selon la procédure du client.",
        "Contrôler en ligne: DNET_StdVersion = 1, DNET_Now change à chaque scan et DNET_AnyFault suit le scanner. "
        "Provoquer un défaut avec l'accord du client (débrancher un module) et regarder DNET_Count[n] et DNET_Log.",
        f"Dans DNET Tool (Réglages du site > Connexion): champ <b>Programme</b> = "
        f"<b>{import_program if tag_scope == 'program' else '(vide: tags au scope contrôleur)'}</b>; "
        f"scanner = <b>{scanner}</b>."]),
              P("Ne pas importer les deux fichiers de programme (ST et ladder): ils portent le même nom. Le menu "
                "exact peut différer selon la version de Studio 5000. Le fichier DNET_tags.csv ne sert qu'à la méthode "
                f"alternative 3b (son scope est le programme existant « {program} », pas {import_program}).", small)]
    if language in ("both", "all"):
        story.append(P("Les fichiers de programme font la même chose: importer celui qui correspond à la "
                       "version choisie à la section 1.", small))

    story += [P("3b. Méthode alternative: ajouter une routine à un programme existant", h2),
              P(f"À utiliser si le client ne veut pas d'un programme de plus, ou si l'import de programme est "
                f"refusé. La routine {routine} s'ajoute dans le programme existant <b>{program}</b> et doit être "
                f"appelée par un JSR.", body), numbered([
        "Importer l'UDT (comme ci-dessus).",
        f"Importer les tags: Tools > Import Tags… > DNET_tags.csv "
        f"({'scope programme « ' + program + ' »' if tag_scope == 'program' else 'scope contrôleur'}). Mettre "
        "DNET_StdVersion = 1 (le CSV ne porte pas de valeur initiale).",
        f"Créer la routine {routine} dans le programme {program}, selon la version choisie à la section 1:"])]
    steps = _steps(language, routine, program, scanner, n_rungs)
    if "--" in steps:
        i = steps.index("--")
        story += [P("<b>Version ST</b>", body), lst(steps[:i]), Spacer(1, 4),
                  P("<b>Version ladder</b>", body), lst(steps[i + 1:])]
    elif steps:
        story.append(lst(steps))
    story += [Spacer(1, 4), numbered([
        f"Appeler la routine: dans la routine principale du programme, ajouter un JSR vers {routine}, après la "
        "logique existante (une fois par scan).",
        "Vérifier, télécharger et contrôler en ligne comme aux étapes 4 et 5 ci-dessus."], start=4),
              P(f"Dans DNET Tool, le champ Programme est alors <b>{program if tag_scope == 'program' else '(vide)'}</b>.",
                small)]

    if language in ("fbd", "all"):
        story += [P("3c. Version FBD (bloc DNET_Diag_AOI)", h2),
                  P("Le bloc <b>DNET_Diag_AOI</b> est une Add-On Instruction qui contient toute la logique (ST à "
                    "l'intérieur). La routine FBD n'a qu'une feuille: le bloc, ses broches reliées au scanner et aux "
                    "tags du standard. Les tags restent dans le programme, donc DNET Tool les lit comme pour le ST "
                    "et le ladder (champ Programme inchangé).", body),
                  numbered([
                      "Importer l'UDT DNET_Event_UDT.L5X (comme à la section 3).",
                      "Importer le bloc: Assets > Add-On Instructions > clic droit > Import Add-On Instruction… > "
                      "DNET_Diag_AOI.L5X. Version de Studio 5000 du fichier: 36.00 (importable en v36 ou plus récent; "
                      "pour une version plus ancienne, regénérer avec --sw-revision).",
                      f"Importer le programme: clic droit sur la tâche > Import Program… > {fbd_file}. "
                      f"Ou, dans un programme existant: Add > Import Routine… > {routine}_fbd.L5X.",
                      "Si un message demande l'instance du bloc, elle s'appelle DNET_Diag_Inst. Vérifier (Verify) "
                      "sans erreur, puis contrôler en ligne comme aux étapes 4 et 5 de la section 3."]),
                  P("Version FBD non encore essayée dans Studio 5000 au moment de la génération: valider sur une copie "
                    "du projet. Si l'import est refusé, utiliser la version ST.", warn)]

    story += [P("4. Compatibilité entre versions et modules", h2),
              P(f"Les noms et la disposition des tags du scanner peuvent varier selon le module, la version de "
                f"Logix et le profil de module installé. Ces fichiers ont été générés avec le profil "
                f"<b>{profile.get('name', '')}</b>: registre de défaut par élément de <b>{bits} bits</b> "
                f"(DeviceFailureRegister[{'n'}] avec n = noeud / {bits}, bit = noeud modulo {bits}).", body),
              P("Avant d'installer, ouvrir le Tag Editor du client, scope contrôleur, et développer "
                f"{scanner}:I. Comparer avec le tableau ci-dessous:", body)]
    story.append(table([
        ["Tag attendu", "À vérifier"],
        [f"{scanner}:I.Fault", "existe (DINT)"],
        [f"{scanner}:I.StatusRegister.Fault / DeviceFailure / CommFailure / DupNodeFail", "4 bits existent"],
        [f"{scanner}:I.Status.DeviceStatus[0..63]", "64 éléments (code d'état par noeud)"],
        [f"{scanner}:I.Status.DeviceFailureRegister", f"type des éléments: {'SINT (8 bits)' if bits == 8 else 'INT (16 bits)'}"],
    ], [4.0 * inch, 2.5 * inch]))
    story.append(P("Si le type de DeviceFailureRegister est différent (SINT[8] ou INT[4]), regénérer les fichiers "
                   "avec l'autre profil: <b>python plc/make_l5x.py --profile sdn_int</b> (ou sdn_sint). Si les noms "
                   "diffèrent d'une autre façon, modifier plc/scanner_profiles.json et regénérer.", body))
    story.append(P("Côté DNET Tool: si le scanner du client n'expose pas les mêmes noms pour l'état des noeuds, "
                   "les chemins lus par l'outil se changent dans le fichier de réglages du site (clé "
                   "« scanner_tags »; voir docs/STANDARD.md).", body))
    story.append(P("Les profils fournis n'ont pas tous été validés sur matériel: le profil « sdn_int » repose sur une "
                   "source tierce non confirmée par Rockwell. Valider sur une copie du projet avant de livrer.", warn))

    story += [P("5. Si ça ne passe pas", h2), lst([
        "Erreur à la vérification sur un index de tableau ou de bit: ne pas modifier la routine à la main; "
        "regénérer (le générateur refuse une routine qui viole les contraintes Logix connues).",
        "L'import du programme échoue: revenir à la méthode alternative (3b), qui ne dépend que de l'UDT, du CSV et "
        "du copier-coller. Les L5X de programme et de routine sont expérimentaux (non testés dans Studio 5000).",
        "Heures « 1998-01-01 » dans l'outil: l'horloge de l'automate n'était pas réglée.",
        "L'outil dit « Standard DNET non installé »: tags DNET_* absents, ou mauvais scope (champ Programme des "
        "réglages du site)."])]

    if files:
        story += [P("Fichiers du paquet", h2), lst([f"<font face='Courier'>{n}</font>" for n in files])]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(path), pagesize=letter, leftMargin=0.8 * inch, rightMargin=0.8 * inch,
                            topMargin=0.7 * inch, bottomMargin=0.7 * inch, title="DNET — Installation du standard",
                            author="DNET Tool")

    def footer(c, d):
        c.saveState()
        c.setFont("Helvetica", 8)
        c.setFillColor(colors.HexColor("#777777"))
        c.drawString(0.8 * inch, 0.45 * inch, f"DNET Tool — standard automate — page {d.page}")
        c.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return Path(path)

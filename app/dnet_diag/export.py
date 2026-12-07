"""Exports: CSV (journal, compteurs, statistiques, session, historique), résumé texte et rapport PDF."""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape

from .analysis import LEVEL_ORDER, delta_since, diagnose, node_stats
from .decoders import ETAT_LABELS, format_dt, format_duration
from .models import NODE_COUNT
from .view import ViewModel


def _writer(f):
    # ';' + BOM UTF-8: s'ouvre directement dans Excel en version française.
    return csv.writer(f, delimiter=";", lineterminator="\r\n")


def journal_csv(path, vm: ViewModel, node_filter=None) -> int:
    n = 0
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = _writer(f)
        w.writerow(["Noeud", "Nom", "Code", "Description", "Apparition", "Disparition",
                    "Durée (s)", "Durée", "État"])
        for e in vm.events:
            if node_filter is not None and e.node != node_filter:
                continue
            w.writerow([e.node, vm.cfg.node_name(e.node), e.code, vm.book.lookup(e.code).titre,
                        format_dt(e.time_on).replace("—", ""),
                        format_dt(e.time_off).replace("—", ""),
                        "" if e.duration is None else int(e.duration.total_seconds()),
                        format_duration(e.duration).replace("—", ""),
                        "Active" if e.active else "Terminée"])
            n += 1
    return n


def counters_csv(path, vm: ViewModel) -> int:
    counts = vm.snap.counts
    n = 0
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = _writer(f)
        w.writerow(["Noeud", "Nom", "Compteur de fautes"])
        for mac in range(NODE_COUNT):
            c = counts[mac] if counts else ""
            if c in (0, ""):
                continue
            w.writerow([mac, vm.cfg.node_name(mac), c])
            n += 1
    return n


def session_csv(path, events) -> int:
    """Événements notés pendant la connexion (du plus ancien au plus récent)."""
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = _writer(f)
        w.writerow(["Heure", "Source de l'heure", "Noeud", "Nom", "Type", "Événement"])
        for e in reversed(events):
            w.writerow([e.when.strftime("%Y-%m-%d %H:%M:%S"), e.source, "" if e.node is None else e.node,
                        e.name, e.kind, e.text])
    return len(events)


def stats_csv(path, vm: ViewModel) -> int:
    """Une ligne par noeud ayant des fautes (mêmes chiffres que l'onglet Statistiques)."""
    rows = node_stats(vm)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = _writer(f)
        w.writerow(["Noeud", "Nom", "Compteur de fautes", "Fautes au journal", "Fautes terminées",
                    "Durée moyenne (s)", "Durée totale (s)", "Dernière apparition"])
        for r in rows:
            w.writerow([r.mac, r.nom, "" if r.count is None else r.count, r.events, r.closed,
                        "" if r.avg is None else int(r.avg.total_seconds()),
                        "" if r.total is None else int(r.total.total_seconds()),
                        format_dt(r.last_on).replace("—", "") if r.last_on else ""])
    return len(rows)


def history_csv(path, interventions: list, snapshots: list) -> int:
    """Notes d'intervention et visites enregistrées d'un site, de la plus ancienne à la plus récente."""
    rows = [(i.get("when", ""), "Note", i.get("text", ""), "", "") for i in interventions]
    for s in snapshots:
        total = sum(int(v) for v in s.get("counts", {}).values())
        nodes = ", ".join(str(x.get("mac")) for x in s.get("faulted", []))
        rows.append((s.get("when", ""), "Visite",
                     s.get("note", "") or ("Réseau OK" if not s.get("faulted") and not s.get("any_fault")
                                           else "Défaut DeviceNet"),
                     f"scanner {s.get('scanner', '?')}; {total} faute(s) comptée(s)", nodes))
    rows.sort(key=lambda r: r[0])
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = _writer(f)
        w.writerow(["Date", "Type", "Texte", "Détails", "Noeuds en défaut"])
        for r in rows:
            w.writerow(r)
    return len(rows)


def export_all_csv(folder, vm: Optional[ViewModel], session_events=None,
                   interventions: Optional[list] = None, snapshots: Optional[list] = None,
                   prefix: str = "") -> list:
    """Écrit tous les CSV disponibles dans folder; retourne la liste des fichiers créés."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    made = []

    def target(name):
        return folder / f"{prefix}{name}.csv"

    if vm is not None:
        for name, fn in (("journal", journal_csv), ("compteurs", counters_csv), ("statistiques", stats_csv)):
            p = target(name)
            fn(p, vm)
            made.append(p)
    if session_events:
        p = target("session")
        session_csv(p, session_events)
        made.append(p)
    if interventions or snapshots:
        p = target("historique")
        history_csv(p, interventions or [], snapshots or [])
        made.append(p)
    return made


# ------------------------------------------------------------------------- résumé


def summary_text(vm: ViewModel) -> str:
    """Texte court à coller dans un rapport d'intervention."""
    lines = []
    when = format_dt(vm.plc_now) + " (heure automate)" if vm.plc_now else \
        datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " (heure PC)"
    head = f"DeviceNet - {when}"
    if vm.cfg.client or vm.cfg.site:
        head += " - " + " / ".join(x for x in (vm.cfg.client, vm.cfg.site) if x)
    lines.append(head)
    if not vm.snap.connected:
        lines.append("Automate non connecté: aucune donnée.")
        return "\n".join(lines)
    faulted = vm.faulted
    if not faulted and not vm.any_fault:
        lines.append(f"Aucun défaut DeviceNet actif (scanner: {vm.scanner_label}).")
        if vm.events:
            e = vm.events[0]
            lines.append(f"Dernière faute: noeud {e.node} code {e.code} le {format_dt(e.time_on)}.")
        return "\n".join(lines)
    lines.append(f"Défaut DeviceNet actif (scanner: {vm.scanner_label}).")
    for r in faulted:
        who = f"Noeud {r.mac}" + (f" ({r.nom}" + (f", {r.equip}" if r.equip else "") + ")" if r.nom else
                                  (f" ({r.equip})" if r.equip else ""))
        who = who.replace("\n", " ")
        if not r.active_event:
            since = ""
        elif r.active_event.clock_suspect:
            since = f", depuis {format_dt(r.active_event.time_on)} (heure de l'automate non fiable)"
        else:
            since = f", depuis {format_dt(r.active_event.time_on)} ({format_duration(r.duration)})"
        lines.append(f"- {who}: code {r.code}, {r.info.titre}{since}.")
        lines.append(f"  Action recommandée: {r.info.action}")
    if not faulted:
        lines.append("Aucun noeud identifié: vérifier l'état du scanner et du réseau.")
    tips = [h for h in diagnose(vm) if LEVEL_ORDER[h.level] >= 1][:2]
    if tips:
        lines.append("Pistes: " + " / ".join(h.title for h in tips))
    return "\n".join(lines)


# ---------------------------------------------------------------------------- PDF

_PDF_SUBST = {"—": "-", "–": "-", "≠": "<>", "…": "...", "●": "*", "→": "->", "≥": ">="}


def _p(text) -> str:
    s = str(text)
    for k, v in _PDF_SUBST.items():
        s = s.replace(k, v)
    return escape(s)


def pdf_report(path, vm: ViewModel, interventions: Optional[list] = None, branding: Optional[dict] = None,
               last_visit: Optional[dict] = None, attachments_root: Optional[Path] = None):
    """branding: {name, contact, logo} (en-tête et pied de page); last_visit: visite enregistrée pour la comparaison."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    ss = getSampleStyleSheet()
    small = ParagraphStyle("small", parent=ss["BodyText"], fontSize=8, leading=10)
    body = ParagraphStyle("body", parent=ss["BodyText"], fontSize=10, leading=13)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], spaceBefore=10, spaceAfter=4)
    doc = SimpleDocTemplate(str(path), pagesize=letter, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=15 * mm, bottomMargin=15 * mm,
                            title="Rapport de diagnostic DeviceNet", author="DNET Tool")
    branding = branding or {}
    company = (branding.get("name") or "").strip()
    el = []
    head = _branding_header(branding, ss, body, small, mm, colors)
    if head is not None:
        el += [head, Spacer(1, 6)]
    el.append(Paragraph("Rapport de diagnostic DeviceNet", ss["Title"]))

    info = [["Client", vm.cfg.client or "-"], ["Site", vm.cfg.site or "-"],
            ["Date du rapport", datetime.now().strftime("%Y-%m-%d %H:%M")],
            ["Heure de l'automate", format_dt(vm.plc_now)],
            ["Scanner", f"{vm.cfg.scanner} (état: {vm.scanner_label})"]]
    if vm.cfg.notes:
        info.append(["Notes du site", vm.cfg.notes])
    t = Table([[Paragraph(_p(a), body), Paragraph(_p(b), body)] for a, b in info],
              colWidths=[45 * mm, 130 * mm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                           ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke)]))
    el += [t, Spacer(1, 6)]

    def build():
        doc.build(el, onFirstPage=_footer(company), onLaterPages=_footer(company))

    if not vm.snap.connected:
        el.append(Paragraph("Automate non connecté: aucune donnée disponible.", body))
        build()
        return
    fault = bool(vm.any_fault) or bool(vm.faulted)
    col = "#b00020" if fault else "#1b7f3b"
    el.append(Paragraph(f'<font color="{col}"><b>{"DÉFAUT DEVICENET" if fault else "DeviceNet OK"}</b></font>',
                        ParagraphStyle("st", parent=ss["Heading1"])))
    for _, txt in vm.notices:
        el.append(Paragraph(_p(txt), small))

    def table(header, data, widths, bad_rows=()):
        rows = [[Paragraph(f"<b>{_p(h)}</b>", small) for h in header]]
        rows += [[Paragraph(_p(c), small) for c in r] for r in data]
        tb = Table(rows, colWidths=widths, repeatRows=1)
        st = [("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
              ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
              ("VALIGN", (0, 0), (-1, -1), "TOP")]
        for i in bad_rows:
            st.append(("BACKGROUND", (0, i + 1), (-1, i + 1), colors.HexColor("#fde0e0")))
        tb.setStyle(TableStyle(st))
        return tb

    hints = [h for h in diagnose(vm) if LEVEL_ORDER[h.level] >= 1]
    if hints:
        el.append(Paragraph("Pistes de diagnostic", h2))
        for h in hints:
            el.append(Paragraph(f"<b>{_p(h.title)}</b>", body))
            el.append(Paragraph(_p(h.detail), small))
            el.append(Spacer(1, 3))

    el.append(Paragraph("Noeuds en défaut", h2))
    if vm.faulted:
        data = [[r.mac, r.nom, r.code, r.info.titre, format_dt(r.active_event.time_on) if r.active_event else "-",
                 format_duration(r.duration), r.info.action] for r in vm.faulted]
        el.append(table(["Noeud", "Nom", "Code", "Description", "Depuis", "Durée", "Action recommandée"],
                        data, [12 * mm, 24 * mm, 11 * mm, 40 * mm, 28 * mm, 18 * mm, 47 * mm]))
    else:
        el.append(Paragraph("Aucun noeud en défaut.", body))

    el.append(Paragraph("État des noeuds", h2))
    if vm.rows:
        data = [[r.mac, r.nom, r.equip.replace("\n", " "), r.code if r.code is not None else "-",
                 ETAT_LABELS.get(r.etat, r.etat), "-" if r.count is None else r.count] for r in vm.rows]
        bad = [i for i, r in enumerate(vm.rows) if r.etat == "faute"]
        el.append(table(["Noeud", "Nom", "Équipement", "Code", "État", "Fautes"], data,
                        [14 * mm, 38 * mm, 62 * mm, 14 * mm, 30 * mm, 18 * mm], bad))

    if interventions:
        el.append(Paragraph("Notes d'intervention récentes", h2))
        for e in sorted(interventions, key=lambda e: e["when"], reverse=True)[:8]:
            el.append(Paragraph(f"<b>{_p(e['when'][:16])}</b> - {_p(e['text'])}", small))
            el += _note_photos(e, attachments_root, mm, small)
            others = [a["name"] for a in e.get("attachments", []) if not str(a.get("file", "")).lower().endswith((".jpg", ".jpeg", ".png"))]
            if others:
                el.append(Paragraph("Fichiers joints (non inclus): " + _p(", ".join(others)), small))
            el.append(Spacer(1, 2))

    if last_visit:
        el += _since_visit(vm, last_visit, h2, body, small, table, mm)

    el.append(Paragraph("Journal des fautes (du plus récent au plus ancien)", h2))
    if vm.events:
        data = [[e.node, vm.cfg.node_name(e.node), e.code, format_dt(e.time_on),
                 "active" if e.active else format_dt(e.time_off), format_duration(e.duration)]
                for e in vm.events]
        bad = [i for i, e in enumerate(vm.events) if e.active]
        el.append(table(["Noeud", "Nom", "Code", "Apparition", "Disparition", "Durée"], data,
                        [14 * mm, 50 * mm, 14 * mm, 38 * mm, 38 * mm, 22 * mm], bad))
    else:
        el.append(Paragraph("Journal vide.", body))
    build()



def _note_photos(note: dict, root, mm, small) -> list:
    """Photos jointes à une note (4 au plus, en rangée) pour le rapport PDF; les fichiers manquants sont ignorés."""
    from reportlab.lib.utils import ImageReader
    from reportlab.platypus import Image, Table, TableStyle
    if root is None:
        return []
    imgs = []
    for att in note.get("attachments", []):
        from .profiles import ProfileStore
        try:
            f = Path(root) / ProfileStore.safe_relative(att.get("file", ""))
        except ValueError:
            continue
        if f.suffix.lower() not in (".jpg", ".jpeg", ".png") or not f.is_file():
            continue
        try:
            iw, ih = ImageReader(str(f)).getSize()
        except Exception:
            continue
        w = 42 * mm
        h = min(w * ih / iw, 55 * mm)
        imgs.append(Image(str(f), width=h * iw / ih, height=h))
        if len(imgs) == 4:
            break
    if not imgs:
        return []
    t = Table([imgs])
    t.hAlign = "LEFT"
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return [t]


def _footer(company: str):
    """Pied de page: « Préparé par <entreprise> » et numéro de page."""
    def draw(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillGray(0.4)
        left = f"Préparé par {company}" if company else "DNET Tool"
        canvas.drawString(doc.leftMargin, 8 * 2.835, left)
        canvas.drawRightString(doc.pagesize[0] - doc.rightMargin, 8 * 2.835, f"Page {doc.page}")
        canvas.restoreState()
    return draw


def _branding_header(branding: dict, ss, body, small, mm, colors):
    """Logo + nom + coordonnées de l'entreprise en haut de la première page (None si rien n'est configuré)."""
    from reportlab.platypus import Image, Paragraph, Table, TableStyle
    name = (branding.get("name") or "").strip()
    contact = (branding.get("contact") or "").strip()
    logo_path = branding.get("logo") or ""
    cells = []
    if logo_path and Path(logo_path).is_file():
        try:
            from reportlab.lib.utils import ImageReader
            iw, ih = ImageReader(str(logo_path)).getSize()
            h = 16 * mm
            w = min(h * iw / ih, 45 * mm)
            cells.append(Image(str(logo_path), width=w, height=w * ih / iw))
        except Exception:
            pass                                       # logo illisible: le rapport se fait quand même
    text = []
    if name:
        text.append(Paragraph(f"<b>{_p(name)}</b>", body))
    for line in contact.splitlines():
        if line.strip():
            text.append(Paragraph(_p(line.strip()), small))
    if text:
        cells.append(text)
    if not cells:
        return None
    t = Table([cells], colWidths=[None] * len(cells))
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 10), ("LINEBELOW", (0, 0), (-1, -1), 0.5, colors.lightgrey)]))
    t.hAlign = "LEFT"
    return t


def _since_visit(vm: ViewModel, visit: dict, h2, body, small, table, mm) -> list:
    """Section « Depuis la dernière visite »: noeuds en défaut avant/maintenant et fautes ajoutées par noeud."""
    from reportlab.platypus import Paragraph, Spacer
    el = [Paragraph(f"Depuis la dernière visite ({_p(str(visit.get('when', ''))[:16])})", h2)]
    before = {int(x.get("mac")) for x in visit.get("faulted", []) if x.get("mac") is not None}
    now = {r.mac for r in vm.faulted}
    fixed, new, still = sorted(before - now), sorted(now - before), sorted(before & now)

    def nodes(lst):
        return ", ".join(f"{m} ({vm.cfg.node_name(m)})" for m in lst) if lst else "aucun"
    el.append(Paragraph(f"<b>Avant:</b> {len(before)} noeud(s) en défaut ({_p(nodes(sorted(before)))})", small))
    el.append(Paragraph(f"<b>Maintenant:</b> {len(now)} noeud(s) en défaut ({_p(nodes(sorted(now)))})", small))
    el.append(Paragraph(f"<b>Rétablis:</b> {_p(nodes(fixed))} — <b>Nouveaux:</b> {_p(nodes(new))} — "
                        f"<b>Toujours en défaut:</b> {_p(nodes(still))}", small))
    delta = delta_since(vm, visit)
    if delta:
        data = [[m, vm.cfg.node_name(m), f"{d:+d}"] for m, d in sorted(delta.items(), key=lambda kv: -abs(kv[1]))]
        el += [Spacer(1, 4), table(["Noeud", "Nom", "Fautes comptées depuis"], data, [14 * mm, 70 * mm, 50 * mm])]
    else:
        el.append(Paragraph("Aucune variation des compteurs de fautes depuis cette visite.", small))
    return el


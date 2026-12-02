"""Fenêtre principale (CustomTkinter + ttk.Treeview)."""
from __future__ import annotations

import queue
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Optional

import customtkinter as ctk

from .. import SUPPORTED_STD_VERSION, __version__
from ..codes import CodeBook
from ..config import Config, load_config
from ..decoders import ETAT_LABELS, format_dt, format_duration
from ..demo import DemoSource
from ..export import counters_csv, journal_csv, pdf_report, summary_text
from ..models import STATUS_BITS, Snapshot
from ..plc_client import PLCSource, Poller
from ..view import ViewModel, build_view
from .theme import PALETTES, apply_tree_style, configure_row_tags

FONT = "Segoe UI"
CATEGORIES = {"noeud": "Noeud", "reseau": "Réseau", "scanner": "Scanner", "etat": "État"}
SEVERITES = {"ok": "Normal", "info": "Information", "avert": "Avertissement", "faute": "Faute"}
BIT_FAULT_IF_SET = {"Fault", "DeviceFailure", "CommFailure", "DupNodeFail", "DisableNetwork"}


def sync_tree(tree: ttk.Treeview, items: list):
    """Met à jour un Treeview sur place (pas de scintillement, sélection conservée)."""
    ids = [i[0] for i in items]
    if list(tree.get_children()) != ids:
        sel = [s for s in tree.selection() if s in ids]
        tree.delete(*tree.get_children())
        for iid, vals, tags in items:
            tree.insert("", "end", iid=iid, values=vals, tags=tags)
        if sel:
            tree.selection_set(sel)
    else:
        for iid, vals, tags in items:
            tree.item(iid, values=vals, tags=tags)


def make_tree(parent, columns: list) -> ttk.Treeview:
    """columns: [(id, titre, largeur, ancrage, stretch)]"""
    frame = tk.Frame(parent, bd=0, highlightthickness=0)
    frame.pack(fill="both", expand=True)
    tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings",
                        selectmode="browse")
    for cid, title, width, anchor, stretch in columns:
        tree.heading(cid, text=title)
        tree.column(cid, width=width, anchor=anchor, stretch=stretch, minwidth=40)
    sb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    return tree


class App(ctk.CTk):
    def __init__(self, cfg: Config, book: CodeBook, demo: bool = False,
                 theme: str = "dark", autoconnect: bool = False):
        super().__init__()
        self.cfg = cfg
        self.book = book
        self.demo = demo
        self.mode = theme if theme in ("dark", "light") else "dark"
        ctk.set_appearance_mode(self.mode)
        self.title(f"DNET Diag {__version__} — Diagnostic DeviceNet" + ("  [MODE DÉMO]" if demo else ""))
        self.geometry("1240x800")
        self.minsize(1000, 660)

        self.queue: "queue.Queue" = queue.Queue()
        self.poller: Optional[Poller] = None
        self.vm: Optional[ViewModel] = None
        self.ever_connected = False
        self.detail_win: Optional[ctk.CTkToplevel] = None
        self.detail_mac: Optional[int] = None
        self._toast_job = None

        self._build()
        self._restyle()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(150, self._drain)
        self._render(None)
        if autoconnect:
            self.after(300, self.connect)

    # ------------------------------------------------------------------ construction
    def _build(self):
        self.configure(fg_color=PALETTES[self.mode]["bg"])
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # 1. Barre de connexion
        bar = ctk.CTkFrame(self, corner_radius=8)
        bar.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        self.lbl_target = ctk.CTkLabel(bar, text="", font=(FONT, 14))
        self.lbl_target.pack(side="left", padx=(12, 6), pady=10)
        self.ip_var = tk.StringVar(value="démo" if self.demo else self._target_default())
        self._refresh_target_label()
        self.ip_entry = ctk.CTkEntry(bar, textvariable=self.ip_var, width=170, font=(FONT, 14),
                                     state="disabled" if self.demo else "normal")
        self.ip_entry.pack(side="left", padx=4)
        self.btn_connect = ctk.CTkButton(bar, text="Connecter", width=120, font=(FONT, 14, "bold"),
                                         command=self.toggle_connect)
        self.btn_connect.pack(side="left", padx=8)
        self.lbl_conn = ctk.CTkLabel(bar, text="● Non connecté", font=(FONT, 14), anchor="w")
        self.lbl_conn.pack(side="left", padx=10)
        self.theme_switch = ctk.CTkSwitch(bar, text="Mode sombre", font=(FONT, 13),
                                          command=self.toggle_theme)
        self.theme_switch.pack(side="right", padx=12)
        if self.mode == "dark":
            self.theme_switch.select()
        if not self.demo:
            ctk.CTkButton(bar, text="Config…", width=90, font=(FONT, 13), fg_color="gray40",
                          hover_color="gray30", command=self.load_config_dialog).pack(side="right", padx=4)

        # 2. Bandeau d'état global
        self.banner = ctk.CTkFrame(self, corner_radius=10, height=96)
        self.banner.grid(row=1, column=0, sticky="ew", padx=12, pady=6)
        self.banner.grid_propagate(False)
        self.banner.grid_columnconfigure(0, weight=1)
        self.banner.grid_rowconfigure(0, weight=1)
        self.lbl_banner = ctk.CTkLabel(self.banner, text="NON CONNECTÉ", text_color="white",
                                       font=(FONT, 38, "bold"), anchor="w")
        self.lbl_banner.grid(row=0, column=0, sticky="w", padx=22)
        side = ctk.CTkFrame(self.banner, fg_color="transparent")
        side.grid(row=0, column=1, sticky="e", padx=18)
        self.lbl_scanner = ctk.CTkLabel(side, text="Scanner : —", text_color="white",
                                        font=(FONT, 20, "bold"), anchor="e")
        self.lbl_scanner.pack(anchor="e")
        self.lbl_banner_sub = ctk.CTkLabel(side, text="", text_color="white", font=(FONT, 13), anchor="e")
        self.lbl_banner_sub.pack(anchor="e")

        # 3. Onglets
        self.tabs = ctk.CTkTabview(self, corner_radius=8)
        self.tabs.grid(row=2, column=0, sticky="nsew", padx=12, pady=6)
        self.tabs._segmented_button.configure(font=(FONT, 15, "bold"))
        for name in ("Noeuds", "Journal", "Scanner", "Codes"):
            self.tabs.add(name)
        self._build_nodes_tab(self.tabs.tab("Noeuds"))
        self._build_journal_tab(self.tabs.tab("Journal"))
        self._build_scanner_tab(self.tabs.tab("Scanner"))
        self._build_codes_tab(self.tabs.tab("Codes"))

        # 4. Barre d'actions + messages
        foot = ctk.CTkFrame(self, corner_radius=8)
        foot.grid(row=3, column=0, sticky="ew", padx=12, pady=(6, 12))
        foot.grid_columnconfigure(0, weight=1)
        btns = ctk.CTkFrame(foot, fg_color="transparent")
        btns.grid(row=0, column=0, sticky="w", padx=8, pady=8)
        for text, cmd in (("CSV journal", self.export_journal), ("CSV compteurs", self.export_counters),
                          ("Rapport PDF", self.export_pdf), ("Copier résumé", self.copy_summary)):
            ctk.CTkButton(btns, text=text, width=130, font=(FONT, 13, "bold"),
                          command=cmd).pack(side="left", padx=4)
        self.btn_reset = ctk.CTkButton(btns, text="Reset compteurs", width=150, font=(FONT, 13, "bold"),
                                       fg_color="#8d3b3b", hover_color="#a84a4a",
                                       command=self.reset_counters)
        self.btn_reset.pack(side="left", padx=(24, 4))
        self.lbl_reset_hint = ctk.CTkLabel(btns, text="", font=(FONT, 12), text_color="gray60")
        self.lbl_reset_hint.pack(side="left", padx=6)
        self.lbl_msg = ctk.CTkLabel(foot, text="", font=(FONT, 13), anchor="w", justify="left", wraplength=1100)
        self.lbl_msg.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 8))

    def _build_nodes_tab(self, tab):
        self.lbl_nodes_hint = ctk.CTkLabel(tab, text="", font=(FONT, 13), anchor="w")
        self.tree_nodes = make_tree(tab, [
            ("etat", "État", 140, "w", False), ("mac", "MAC ID", 95, "center", False),
            ("nom", "Nom", 200, "w", False), ("code", "Code", 75, "center", False),
            ("desc", "Description", 340, "w", True), ("cnt", "Fautes", 85, "center", False),
            ("duree", "Durée faute active", 190, "center", False)])
        self.tree_nodes.bind("<ButtonRelease-1>", self._on_node_click)
        self.tree_nodes.bind("<Return>", self._on_node_key)
        ctk.CTkLabel(tab, text="Cliquer sur un noeud pour voir la cause probable et les actions recommandées.",
                     font=(FONT, 12), text_color="gray60", anchor="w").pack(fill="x", padx=4, pady=(4, 0))

    def _build_journal_tab(self, tab):
        top = ctk.CTkFrame(tab, fg_color="transparent")
        top.pack(fill="x")
        ctk.CTkLabel(top, text="Filtrer par noeud :", font=(FONT, 13)).pack(side="left", padx=(4, 6))
        self.filter_var = tk.StringVar(value="Tous")
        self.filter_menu = ctk.CTkOptionMenu(top, variable=self.filter_var, values=["Tous"], width=240,
                                             font=(FONT, 13), command=lambda _v: self._render_journal())
        self.filter_menu.pack(side="left")
        self.lbl_journal_hint = ctk.CTkLabel(top, text="", font=(FONT, 13))
        self.lbl_journal_hint.pack(side="left", padx=14)
        self.tree_journal = make_tree(tab, [
            ("n", "#", 45, "center", False), ("mac", "Noeud", 80, "center", False),
            ("nom", "Nom", 150, "w", False), ("code", "Code", 70, "center", False),
            ("desc", "Description", 250, "w", True), ("on", "Apparition", 165, "center", False),
            ("off", "Disparition", 165, "center", False), ("dur", "Durée", 110, "center", False),
            ("etat", "État", 100, "center", False)])

    def _build_scanner_tab(self, tab):
        self.tree_scanner = make_tree(tab, [
            ("elem", "Élément", 250, "w", False), ("val", "Valeur", 340, "w", False),
            ("expl", "Explication", 560, "w", True)])

    def _build_codes_tab(self, tab):
        top = ctk.CTkFrame(tab, fg_color="transparent")
        top.pack(fill="x")
        ctk.CTkLabel(top, text="Rechercher :", font=(FONT, 13)).pack(side="left", padx=(4, 6))
        self.search_var = tk.StringVar()
        ent = ctk.CTkEntry(top, textvariable=self.search_var, width=320, font=(FONT, 14))
        ent.pack(side="left")
        ctk.CTkLabel(top, text="code ou mot-clé (ex. 78, bus-off, alimentation)", font=(FONT, 12),
                     text_color="gray60").pack(side="left", padx=10)
        self.search_var.trace_add("write", lambda *_: self._render_codes())
        self.tree_codes = make_tree(tab, [
            ("code", "Code", 80, "center", False), ("titre", "Titre", 430, "w", True),
            ("cat", "Catégorie", 120, "center", False), ("sev", "Gravité", 150, "center", False)])
        self.tree_codes.bind("<<TreeviewSelect>>", self._on_code_select)
        self.txt_code = ctk.CTkTextbox(tab, height=120, font=(FONT, 14), wrap="word")
        self.txt_code.pack(fill="x", pady=(6, 0))
        self.txt_code.configure(state="disabled")
        self._code_items = {}
        self._render_codes()

    # ------------------------------------------------------------- cible (IP ou port)
    def _target_default(self) -> str:
        return self.cfg.serial_port if self.cfg.is_serial else self.cfg.plc_ip

    def _refresh_target_label(self):
        if self.demo:
            self.lbl_target.configure(text="Automate :")
        elif self.cfg.is_serial:
            self.lbl_target.configure(text=f"Port série ({self.cfg.baud} bauds) :")
        else:
            self.lbl_target.configure(text="Automate (IP) :")

    # ---------------------------------------------------------------------- thème
    def _restyle(self):
        apply_tree_style(self, self.mode)
        for t in (self.tree_nodes, self.tree_journal, self.tree_scanner, self.tree_codes):
            configure_row_tags(t, self.mode)
        self.configure(fg_color=PALETTES[self.mode]["bg"])

    def toggle_theme(self):
        self.mode = "dark" if self.theme_switch.get() else "light"
        ctk.set_appearance_mode(self.mode)
        self._restyle()
        self._render(self.vm)

    # ---------------------------------------------------------------- connexion
    def toggle_connect(self):
        if self.poller is None:
            self.connect()
        else:
            self.disconnect()

    def connect(self):
        if self.poller is not None:
            return
        if self.demo:
            src = DemoSource(self.cfg)
        else:
            ip = self.ip_var.get().strip()
            if not ip:
                self._toast("Entrer le port série (ex. COM3)." if self.cfg.is_serial
                            else "Entrer l'adresse IP de l'automate.", "err")
                return
            src = PLCSource(self.cfg, ip)
        self.queue = queue.Queue()      # file neuve: pas de messages d'une ancienne connexion
        self.poller = Poller(src, self.cfg.poll_ms, self.queue)
        self.poller.start()
        self.btn_connect.configure(text="Déconnecter")
        self.lbl_conn.configure(text="● Connexion en cours…", text_color=PALETTES[self.mode]["warn"])

    def disconnect(self):
        if self.poller is not None:
            self.poller.stop()
            self.poller = None
        self.ever_connected = False
        self.btn_connect.configure(text="Connecter")
        self.vm = None
        self._render(None)

    def load_config_dialog(self):
        path = filedialog.askopenfilename(title="Choisir une config client",
                                          filetypes=[("Config JSON", "*.json"), ("Tous", "*.*")])
        if not path:
            return
        try:
            self.cfg = load_config(path)
        except Exception as e:
            messagebox.showerror("Config invalide", f"{type(e).__name__}: {e}")
            return
        self.ip_var.set(self._target_default())
        self._refresh_target_label()
        was_running = self.poller is not None
        self.disconnect()
        self._toast(f"Config chargée: {Path(path).name}", "ok")
        if was_running:
            self.connect()

    def _on_close(self):
        if self.poller is not None:
            self.poller.stop()
        self.destroy()

    # --------------------------------------------------------------- file de messages
    def _drain(self):
        latest = None
        try:
            while True:
                msg = self.queue.get_nowait()
                if msg[0] == "snapshot":
                    latest = msg[1]
                elif msg[0] == "write":
                    self._toast(msg[2], "ok" if msg[1] else "err", 8000)
        except queue.Empty:
            pass
        if latest is not None and self.poller is not None:
            self._on_snapshot(latest)
        self.after(150, self._drain)

    def _on_snapshot(self, snap: Snapshot):
        if snap.connected:
            self.ever_connected = True
            self.vm = build_view(snap, self.cfg, self.book)
        elif self.vm is not None:
            # Connexion perdue: on garde les dernières données (périmées) à l'écran.
            self.vm = ViewModel(snap, self.cfg, self.book, self.vm.plc_now, self.vm.events,
                                self.vm.rows, self.vm.any_fault, self.vm.scanner_key,
                                self.vm.scanner_label, [], False, stale=True)
        else:
            self.vm = build_view(snap, self.cfg, self.book)
        self._render(self.vm)

    # ---------------------------------------------------------------------- rendu
    def _render(self, vm: Optional[ViewModel]):
        p = PALETTES[self.mode]
        snap = vm.snap if vm else None
        connected = bool(snap and snap.connected)
        lost = bool(vm and vm.stale)                       # connexion perdue après avoir eu des données
        failed = bool(vm and not connected and not vm.stale)   # jamais pu se connecter

        # Barre de connexion
        if connected:
            if snap.std_version is not None:
                ver = f"standard v{snap.std_version}"
            else:
                ver = "standard sans version" if not vm.core_missing else "standard absent"
            self.lbl_conn.configure(text=f"● Connecté  ·  {snap.latency_ms:.0f} ms  ·  {ver}",
                                    text_color=p["ok"])
        elif lost:
            self.lbl_conn.configure(text="● Connexion perdue — reconnexion automatique…",
                                    text_color=p["fault"])
        elif failed:
            self.lbl_conn.configure(text="● Connexion impossible — nouvel essai automatique…",
                                    text_color=p["fault"])
        elif self.poller is None:
            self.lbl_conn.configure(text="● Non connecté", text_color=p["muted"])

        # Bandeau
        if not vm or failed:
            color, text = p["off"], "NON CONNECTÉ" if self.poller is None else "CONNEXION…"
            sc, sub = "Scanner : —", "Nouvel essai en cours…" if failed else ""
        elif lost:
            color, text = p["off"], "HORS LIGNE"
            sc, sub = f"Scanner : {vm.scanner_label} (dernier état connu)", "Données périmées — reconnexion en cours…"
        else:
            fault = bool(vm.any_fault) or bool(vm.faulted)
            if vm.any_fault is None and not vm.faulted:
                color, text = p["off"], "ÉTAT DEVICENET INCONNU"
            elif fault:
                color, text = p["fault"], "DÉFAUT DEVICENET"
            else:
                color, text = p["ok"], "DeviceNet OK"
            sc = f"Scanner : {vm.scanner_label}"
            nf = len(vm.faulted)
            sub = (f"{nf} noeud{'s' if nf > 1 else ''} en défaut  ·  " if nf else "") + \
                  (f"Heure automate : {format_dt(vm.plc_now)}" if vm.plc_now else "")
        self.banner.configure(fg_color=color)
        self.lbl_banner.configure(text=text)
        self.lbl_scanner.configure(text=sc)
        self.lbl_banner_sub.configure(text=sub)

        self._render_nodes(vm)
        self._render_journal()
        self._render_scanner(vm)
        self._update_footer(vm)
        self._refresh_detail()

    def _render_nodes(self, vm):
        items = []
        if vm:
            for r in vm.rows:
                dot = {"ok": "● ", "faute": "● ", "avert": "● ", "info": "● "}.get(r.etat, "○ ")
                items.append((f"n{r.mac}", (
                    dot + ETAT_LABELS.get(r.etat, r.etat), r.mac, r.nom,
                    "—" if r.code is None else r.code, r.info.titre,
                    "—" if r.count is None else r.count,
                    ("heure ? (horloge)" if r.active_event.clock_suspect else format_duration(r.duration))
                    if r.active_event else "—"), (r.etat,)))
        sync_tree(self.tree_nodes, items)
        hint = ""
        if vm and vm.snap.connected and not items:
            hint = "Aucun noeud à afficher (ajouter noeuds_scan_list à la config, ou aucun statut ≠ 0)."
        self.lbl_nodes_hint.configure(text=hint)
        if hint:
            self.lbl_nodes_hint.pack(fill="x", padx=4, before=self.tree_nodes.master)
        else:
            self.lbl_nodes_hint.pack_forget()

    def _render_journal(self):
        vm = self.vm
        events = vm.events if vm else []
        # Menu de filtre
        nodes = sorted({e.node for e in events})
        values = ["Tous"] + [self._node_label(n) for n in nodes]
        self.filter_menu.configure(values=values)
        if self.filter_var.get() not in values:
            self.filter_var.set("Tous")
        sel = self.filter_var.get()
        items = []
        for i, e in enumerate(events, 1):
            if sel != "Tous" and self._node_label(e.node) != sel:
                continue
            ci = self.book.lookup(e.code)
            items.append((f"j{e.slot}", (
                i, e.node, self.cfg.node_name(e.node), e.code, ci.titre,
                format_dt(e.time_on), "active" if e.active else format_dt(e.time_off),
                "heure ?" if e.clock_suspect else format_duration(e.duration),
                "ACTIVE" if e.active else "Terminée"),
                ("faute",) if e.active else ("ok",)))
        sync_tree(self.tree_journal, items)
        hint = ""
        if vm and vm.snap.connected:
            if vm.core_missing:
                hint = "Standard DNET non installé dans l'automate: pas de journal."
            elif not events:
                hint = "Journal vide (aucune faute enregistrée)."
        self.lbl_journal_hint.configure(text=hint, text_color=PALETTES[self.mode]["warn"])

    def _node_label(self, n: int) -> str:
        nm = self.cfg.node_name(n)
        return f"{n} — {nm}" if nm else str(n)

    def _render_scanner(self, vm):
        items = []
        if vm and (vm.snap.status_register or vm.snap.scanner_status is not None):
            s = vm.snap
            expl = {b["nom"]: b for b in self.book.bits_scanner}
            items.append(("st", ("État déduit du scanner", vm.scanner_label,
                                 "Déduit de StatusRegister (Run, Fault, DisableNetwork) et du code ScannerStatus."),
                          ("faute",) if vm.scanner_key in ("faulted",) else
                          ("avert",) if vm.scanner_key in ("idle", "disabled") else ("ok",)))
            for b in STATUS_BITS:
                if b in s.status_register:
                    info = expl.get(b, {})
                    v = "1" if s.status_register[b] else "0"
                    if info.get("a_valider"):
                        v += "   (à valider)"
                    flag = s.status_register[b] and b in BIT_FAULT_IF_SET
                    items.append((f"b{b}", (b, v, info.get("explication", "")),
                                  ("avert",) if flag else ("ok",)))
                else:
                    items.append((f"b{b}", (b, "illisible", "Tag introuvable dans l'automate."), ("inconnu",)))

            def code_row(key, label, val, expl_text):
                if val is None:
                    items.append((key, (label, "illisible", expl_text), ("inconnu",)))
                else:
                    ci = self.book.lookup(val)
                    items.append((key, (label, f"{val}  —  {ci.titre}", expl_text),
                                  ("ok",) if ci.severite in ("ok",) else (ci.severite,)))

            items.append(("addr", ("ScannerAddress",
                                   "illisible" if s.scanner_address is None else str(s.scanner_address),
                                   "Adresse DeviceNet (MAC ID) du scanner."), ("ok",)))
            code_row("sstat", "ScannerStatus", s.scanner_status, "Code d'état du scanner (afficheur 1769-SDN).")
            items.append(("saddr", ("ScrollingDeviceAddress",
                                    "illisible" if s.scrolling_address is None else str(s.scrolling_address),
                                    "Adresse du device présentement affiché en rotation sur l'afficheur du scanner."),
                          ("ok",)))
            code_row("sdstat", "ScrollingDeviceStatus", s.scrolling_status,
                     "Code d'état de ce device (celui qui défile sur l'afficheur).")
        sync_tree(self.tree_scanner, items)

    def _render_codes(self):
        res = self.book.search(self.search_var.get())
        items = []
        self._code_items = {}
        for ci in res:
            iid = f"c{ci.code}"
            self._code_items[iid] = ci
            label = "0-63" if ci.code == 0 else ci.code
            items.append((iid, (label, ci.titre, CATEGORIES.get(ci.categorie, ci.categorie),
                                SEVERITES.get(ci.severite, ci.severite)), ("ok",)))
        sync_tree(self.tree_codes, items)
        if not items:
            self._set_code_text("Aucun code ne correspond à la recherche.")

    def _set_code_text(self, text):
        self.txt_code.configure(state="normal")
        self.txt_code.delete("1.0", "end")
        self.txt_code.insert("1.0", text)
        self.txt_code.configure(state="disabled")

    def _on_code_select(self, _e=None):
        sel = self.tree_codes.selection()
        if not sel or sel[0] not in self._code_items:
            return
        ci = self._code_items[sel[0]]
        label = "0 à 63" if ci.code == 0 else str(ci.code)
        self._set_code_text(f"Code {label} — {ci.titre}\n\nCause probable : {ci.cause}\n\n"
                            f"Action recommandée : {ci.action}")

    # ---------------------------------------------------------------- détail noeud
    def _on_node_click(self, event):
        self._show_node(self.tree_nodes.identify_row(event.y))

    def _on_node_key(self, _event=None):
        sel = self.tree_nodes.selection()
        self._show_node(sel[0] if sel else "")

    def _show_node(self, iid: str):
        if not iid:
            return
        self.detail_mac = int(iid[1:])
        self._open_detail()

    def _open_detail(self):
        if self.detail_win is None or not self.detail_win.winfo_exists():
            w = ctk.CTkToplevel(self)
            w.geometry("620x470")
            w.title("Détail du noeud")
            self.detail_title = ctk.CTkLabel(w, text="", font=(FONT, 22, "bold"), anchor="w")
            self.detail_title.pack(fill="x", padx=18, pady=(16, 4))
            self.detail_badge = ctk.CTkLabel(w, text="", font=(FONT, 15, "bold"), corner_radius=6,
                                             text_color="white", anchor="w")
            self.detail_badge.pack(anchor="w", padx=18, pady=(0, 8))
            self.detail_txt = ctk.CTkTextbox(w, font=(FONT, 15), wrap="word")
            self.detail_txt.pack(fill="both", expand=True, padx=18, pady=(0, 10))
            ctk.CTkButton(w, text="Fermer", command=w.destroy, width=100).pack(pady=(0, 14))
            self.detail_win = w
        self._refresh_detail()
        self.detail_win.lift()
        self.detail_win.focus()

    def _refresh_detail(self):
        if self.detail_win is None or not self.detail_win.winfo_exists() or self.detail_mac is None:
            return
        row = next((r for r in (self.vm.rows if self.vm else []) if r.mac == self.detail_mac), None)
        if row is None:
            return
        p = PALETTES[self.mode]
        nm = f" — {row.nom}" if row.nom else ""
        self.detail_win.title(f"Noeud {row.mac}{nm}")
        self.detail_title.configure(text=f"Noeud {row.mac}{nm}")
        col = {"faute": p["fault"], "avert": p["warn"], "info": p["info"], "ok": p["ok"]}.get(row.etat, p["off"])
        self.detail_badge.configure(text=f"  {ETAT_LABELS.get(row.etat, row.etat)}  ", fg_color=col)
        lines = [f"Code : {row.code if row.code is not None else '—'}  —  {row.info.titre}", "",
                 f"Cause probable :\n{row.info.cause or '—'}", "",
                 f"Action recommandée :\n{row.info.action or '—'}", ""]
        if row.active_event:
            if row.active_event.clock_suspect:
                lines.append(f"Faute active depuis le {format_dt(row.active_event.time_on)}: heure non fiable "
                             "(l'horloge de l'automate n'était pas réglée à ce moment-là), durée inconnue.")
            else:
                lines.append(f"Faute active depuis le {format_dt(row.active_event.time_on)} "
                             f"({format_duration(row.duration)}).")
        lines.append(f"Fautes comptées depuis le dernier reset : {row.count if row.count is not None else '—'}")
        self.detail_txt.configure(state="normal")
        self.detail_txt.delete("1.0", "end")
        self.detail_txt.insert("1.0", "\n".join(lines))
        self.detail_txt.configure(state="disabled")

    # ------------------------------------------------------------------- pied de page
    def _update_footer(self, vm):
        can_write = bool(self.cfg.write_enabled and vm and vm.snap.connected)
        self.btn_reset.configure(state="normal" if can_write else "disabled")
        self.lbl_reset_hint.configure(
            text="" if self.cfg.write_enabled else "(désactivé: \"write_enabled\": true absent de la config)")
        if self._toast_job is None:
            # Avis permanents (standard absent, tags du scanner introuvables…)
            if vm and not vm.snap.connected and vm.snap.error:
                self._set_msg(vm.snap.error, "err")
            elif vm and vm.notices:
                lvl, txt = vm.notices[0] if len(vm.notices) == 1 else \
                    (max((n[0] for n in vm.notices), key=("info", "warn", "err").index),
                     "  ".join(n[1] for n in vm.notices))
                self._set_msg(txt, lvl)
            else:
                self._set_msg("", "info")

    def _set_msg(self, text, level):
        p = PALETTES[self.mode]
        color = {"ok": p["ok"], "err": p["fault"], "warn": p["warn"]}.get(level, p["fg"])
        self.lbl_msg.configure(text=text, text_color=color)

    def _toast(self, text, level="info", ms=5000):
        self._set_msg(text, level)
        if self._toast_job is not None:
            self.after_cancel(self._toast_job)
        self._toast_job = self.after(ms, self._toast_done)

    def _toast_done(self):
        self._toast_job = None
        self._update_footer(self.vm)

    # --------------------------------------------------------------------- actions
    def _need_data(self) -> bool:
        if self.vm is None or not (self.vm.snap.connected or self.vm.stale):
            self._toast("Aucune donnée: connecter d'abord l'automate.", "warn")
            return False
        return True

    def _default_name(self, base, ext):
        who = (self.cfg.client or "client").replace(" ", "_")
        return f"{base}_{who}_{datetime.now():%Y%m%d_%H%M}.{ext}"

    def export_journal(self):
        if not self._need_data():
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile=self._default_name("journal", "csv"),
                                            filetypes=[("CSV", "*.csv")])
        if path:
            n = journal_csv(path, self.vm)
            self._toast(f"Journal exporté ({n} événements): {path}", "ok")

    def export_counters(self):
        if not self._need_data():
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile=self._default_name("compteurs", "csv"),
                                            filetypes=[("CSV", "*.csv")])
        if path:
            n = counters_csv(path, self.vm)
            self._toast(f"Compteurs exportés ({n} noeuds): {path}", "ok")

    def export_pdf(self):
        if not self._need_data():
            return
        path = filedialog.asksaveasfilename(defaultextension=".pdf", initialfile=self._default_name("rapport_devicenet", "pdf"),
                                            filetypes=[("PDF", "*.pdf")])
        if path:
            try:
                pdf_report(path, self.vm)
                self._toast(f"Rapport PDF créé: {path}", "ok")
            except Exception as e:
                self._toast(f"Échec du PDF: {type(e).__name__}: {e}", "err")

    def copy_summary(self):
        if not self._need_data():
            return
        text = summary_text(self.vm)
        self.clipboard_clear()
        self.clipboard_append(text)
        self.update()
        self._toast("Résumé copié dans le presse-papiers.", "ok")

    def reset_counters(self):
        if not (self.cfg.write_enabled and self.poller):
            return
        if messagebox.askyesno(
                "Confirmer la remise à zéro",
                "Remettre à zéro les compteurs de fautes de tous les noeuds?\n\n"
                "Ceci écrit DNET_ResetCmd = 1 dans l'automate. Le journal n'est pas effacé.",
                icon="warning", default="no", parent=self):
            self.poller.request_write("DNET_ResetCmd", True)
            self._toast("Commande de reset envoyée…", "info")

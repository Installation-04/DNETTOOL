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
from ..analysis import SessionTracker, bar, clock_issue, diagnose, network_map, node_stats
from ..codes import CodeBook
import re

from ..config import (Config, format_scan_list, load_config, parse_node_names, parse_scan_list,
                      save_config)
from ..decoders import ETAT_LABELS, format_dt, format_duration
from ..demo import DemoSource
from ..export import counters_csv, journal_csv, pdf_report, session_csv, summary_text
from ..models import STATUS_BITS, Snapshot
from ..plc_client import PLCSource, Poller
from ..profiles import NO_NAME, ProfileStore
from ..view import ViewModel, build_view
from .theme import PALETTES, apply_tree_style, configure_row_tags

FONT = "Segoe UI"
NEW_CLIENT = "＋ Nouveau client…"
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
                 theme: str = "dark", autoconnect: bool = False, store: Optional[ProfileStore] = None):
        super().__init__()
        self.cfg = cfg
        self.book = book
        self.demo = demo
        self.store = None if demo else store
        self._profile_name: Optional[str] = (self.store.key_for(cfg) if self.store and cfg.client else None)
        self.mode = theme if theme in ("dark", "light") else "dark"
        ctk.set_appearance_mode(self.mode)
        self._update_title()
        self.geometry("1240x800")
        self.minsize(1000, 660)

        self.queue: "queue.Queue" = queue.Queue()
        self.poller: Optional[Poller] = None
        self.vm: Optional[ViewModel] = None
        self.ever_connected = False
        self.detail_win: Optional[ctk.CTkToplevel] = None
        self.detail_mac: Optional[int] = None
        self._toast_job = None
        self.tracker = SessionTracker()
        self._diag_sig = None
        self._map_rects: list = []

        self._build()
        self._refresh_profile_menu()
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
        ctk.CTkLabel(bar, text="Client :", font=(FONT, 14)).pack(side="left", padx=(12, 4), pady=10)
        self.profile_var = tk.StringVar()
        self.profile_menu = ctk.CTkOptionMenu(bar, variable=self.profile_var, values=[NO_NAME], width=190,
                                              font=(FONT, 14), dynamic_resizing=False,
                                              command=self._on_profile_select,
                                              state="disabled" if self.demo else "normal")
        self.profile_menu.pack(side="left", padx=(0, 10))
        self.lbl_target = ctk.CTkLabel(bar, text="", font=(FONT, 14))
        self.lbl_target.pack(side="left", padx=(4, 6), pady=10)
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
        self.sound_switch = ctk.CTkSwitch(bar, text="Alerte sonore", font=(FONT, 13))
        self.sound_switch.pack(side="right", padx=8)
        if self.mode == "dark":
            self.theme_switch.select()
        ctk.CTkButton(bar, text="Réglages du client…", width=170, font=(FONT, 13, "bold"),
                      command=self.open_client_dialog).pack(side="right", padx=4)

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
        self.tabs._segmented_button.configure(font=(FONT, 14, "bold"))
        for name in ("Noeuds", "Réseau", "Journal", "Session", "Statistiques", "Diagnostic", "Scanner", "Codes"):
            self.tabs.add(name)
        self._build_nodes_tab(self.tabs.tab("Noeuds"))
        self._build_map_tab(self.tabs.tab("Réseau"))
        self._build_journal_tab(self.tabs.tab("Journal"))
        self._build_session_tab(self.tabs.tab("Session"))
        self._build_stats_tab(self.tabs.tab("Statistiques"))
        self._build_diag_tab(self.tabs.tab("Diagnostic"))
        self._build_scanner_tab(self.tabs.tab("Scanner"))
        self._build_codes_tab(self.tabs.tab("Codes"))

        # 4. Barre d'actions + messages
        foot = ctk.CTkFrame(self, corner_radius=8)
        foot.grid(row=3, column=0, sticky="ew", padx=12, pady=(6, 12))
        foot.grid_columnconfigure(0, weight=1)
        btns = ctk.CTkFrame(foot, fg_color="transparent")
        btns.grid(row=0, column=0, sticky="w", padx=8, pady=8)
        for text, cmd in (("CSV journal", self.export_journal), ("CSV compteurs", self.export_counters),
                          ("CSV session", self.export_session),
                          ("Rapport PDF", self.export_pdf), ("Copier résumé", self.copy_summary)):
            ctk.CTkButton(btns, text=text, width=120, font=(FONT, 13, "bold"),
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
        top = ctk.CTkFrame(tab, fg_color="transparent")
        top.pack(fill="x")
        self.only_faults = ctk.CTkSwitch(top, text="Seulement les noeuds en défaut", font=(FONT, 13),
                                         command=lambda: self._render_nodes(self.vm))
        self.only_faults.pack(side="left", padx=4, pady=(0, 4))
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

    def _build_map_tab(self, tab):
        self.map_canvas = tk.Canvas(tab, highlightthickness=0, bd=0)
        self.map_canvas.pack(fill="both", expand=True)
        self.map_canvas.bind("<Configure>", lambda _e: self._render_map(self.vm))
        self.map_canvas.bind("<ButtonRelease-1>", self._on_map_click)
        self.lbl_map_legend = ctk.CTkLabel(
            tab, font=(FONT, 12), anchor="w", text_color="gray60",
            text="Chaque case est une adresse DeviceNet (MAC ID 0 à 63). Rouge: en défaut · Orange: avertissement · "
                 "Vert: OK · Gris: absent · Bleu: scanner. Cliquer une case pour le détail.")
        self.lbl_map_legend.pack(fill="x", padx=4, pady=(4, 0))

    def _build_session_tab(self, tab):
        top = ctk.CTkFrame(tab, fg_color="transparent")
        top.pack(fill="x")
        ctk.CTkLabel(top, text="Ce qui change pendant la connexion (utile si l'horloge de l'automate n'est pas fiable). "
                               "Les heures « PC » viennent du portable.", font=(FONT, 12), text_color="gray60",
                     anchor="w").pack(side="left", padx=4)
        ctk.CTkButton(top, text="Vider", width=80, font=(FONT, 12), fg_color="gray40", hover_color="gray30",
                      command=self._clear_session).pack(side="right", padx=4)
        self.tree_session = make_tree(tab, [
            ("t", "Heure", 175, "center", False), ("src", "Source", 90, "center", False),
            ("mac", "Noeud", 70, "center", False), ("nom", "Nom", 180, "w", False),
            ("txt", "Événement", 560, "w", True)])

    def _build_stats_tab(self, tab):
        self.tree_stats = make_tree(tab, [
            ("mac", "Noeud", 70, "center", False), ("nom", "Nom", 170, "w", False),
            ("cnt", "Fautes", 70, "center", False), ("bar", "Répartition", 200, "w", False),
            ("jr", "Au journal", 95, "center", False), ("avg", "Durée moyenne", 125, "center", False),
            ("tot", "Durée totale", 115, "center", False), ("last", "Dernière faute", 175, "center", True)])
        ctk.CTkLabel(tab, text="Fautes comptées depuis le dernier reset; durées calculées sur les fautes terminées "
                               "du journal (heures non fiables exclues).", font=(FONT, 12), text_color="gray60",
                     anchor="w").pack(fill="x", padx=4, pady=(4, 0))

    def _build_diag_tab(self, tab):
        ctk.CTkLabel(tab, text="Pistes à vérifier sur place, déduites de l'état du réseau. Ce ne sont pas des conclusions.",
                     font=(FONT, 12), text_color="gray60", anchor="w").pack(fill="x", padx=4)
        self.txt_diag = ctk.CTkTextbox(tab, font=(FONT, 14), wrap="word")
        self.txt_diag.pack(fill="both", expand=True, pady=(4, 0))
        self.txt_diag.configure(state="disabled")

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

    def _update_title(self):
        who = " — ".join(x for x in (self.cfg.client, self.cfg.site) if x)
        self.title(f"DNET Diag {__version__}" + (f" — {who}" if who else " — Diagnostic DeviceNet")
                   + ("  [MODE DÉMO]" if self.demo else ""))

    # ------------------------------------------------ clients mémorisés (aucun fichier à gérer)
    def _persist(self, replace: Optional[str] = None):
        """Mémorise automatiquement les réglages du client courant (dossier de données de l'utilisateur)."""
        if self.store is None:
            return
        try:
            self._profile_name = self.store.save(self.cfg, replace=replace or self._profile_name)
        except OSError as e:
            self._toast(f"Réglages non mémorisés: {e}", "warn", 9000)
        self._refresh_profile_menu()

    def _refresh_profile_menu(self):
        cur = (self.store.key_for(self.cfg) if self.store else (self.cfg.client or NO_NAME))
        names = self.store.names() if self.store else []
        if cur not in names:
            names = sorted(names + [cur], key=str.lower)
        self.profile_menu.configure(values=names + ([NEW_CLIENT] if self.store else []))
        self.profile_var.set(cur)

    def _on_profile_select(self, choice: str):
        if self.store is None:
            return
        if choice == NEW_CLIENT:
            self._switch_profile(Config(), new=True)
            self.open_client_dialog()
            return
        cfg = self.store.get(choice)
        if cfg is None:
            self._toast(f"Impossible de charger le client « {choice} ».", "err")
            self._refresh_profile_menu()
            return
        self._switch_profile(cfg)

    def _switch_profile(self, cfg: Config, new: bool = False):
        self.disconnect()
        self.cfg = cfg
        self._profile_name = None if new else (self.store.key_for(cfg) if self.store else None)
        self.ip_var.set("démo" if self.demo else self._target_default())
        self._refresh_target_label()
        self.tracker.reset()
        self._diag_sig = None
        self._update_title()
        if self.store is not None and not new:
            self.store.set_last(self._profile_name)
        self._refresh_profile_menu()
        self._render(None)

    def _rebuild_view(self):
        """Refait l'affichage après un changement de noms, de liste de noeuds ou de réglages."""
        if self.vm is not None and self.vm.snap.connected:
            self.vm = build_view(self.vm.snap, self.cfg, self.book)
        self._diag_sig = None
        self._update_title()
        self._render(self.vm)

    def apply_client_settings(self, client: str, site: str, names_text: str, scan_text: str, **conn):
        """Applique et mémorise les réglages saisis. Lève ValueError avec un message clair si une saisie est invalide.
        `conn` (optionnel): comm, plc_ip, cpu_slot, serial_port, baud, parity, df1_crc, scanner, program_scope,
        poll_ms, write_enabled."""
        names = parse_node_names(names_text)
        scan = parse_scan_list(scan_text)
        new = {}
        if "comm" in conn:
            comm = str(conn["comm"]).lower()
            if comm not in ("ethernet", "serial"):
                raise ValueError("Mode de connexion invalide")
            new["comm"] = comm
        if "plc_ip" in conn:
            new["plc_ip"] = str(conn["plc_ip"]).strip()
        if "cpu_slot" in conn:
            t = str(conn["cpu_slot"]).strip()
            if t and not t.isdigit():
                raise ValueError("Slot de la CPU: un nombre (ex. 0), ou vide pour un CompactLogix")
            new["cpu_slot"] = int(t) if t else None
        if "serial_port" in conn:
            new["serial_port"] = str(conn["serial_port"]).strip()
        if "baud" in conn:
            if not str(conn["baud"]).strip().isdigit():
                raise ValueError("Baud rate: un nombre (ex. 19200)")
            new["baud"] = int(conn["baud"])
        if "parity" in conn:
            par = str(conn["parity"]).strip().upper()[:1] or "N"
            if par not in "NEO":
                raise ValueError("Parité: N, E ou O")
            new["parity"] = par
        if "df1_crc" in conn:
            new["df1_crc"] = bool(conn["df1_crc"])
        if "scanner" in conn:
            sc = str(conn["scanner"]).strip() or "Local:1"
            if not re.fullmatch(r"[A-Za-z_]\w*(:\d{1,3})?", sc):
                raise ValueError("Scanner: un nom de module comme Local:1 ou SDN_Remote")
            new["scanner"] = sc
        if "program_scope" in conn:
            ps = str(conn["program_scope"]).strip()
            if ps and not re.fullmatch(r"[A-Za-z_]\w*", ps):
                raise ValueError("Programme: un nom comme MainProgram (vide = tags de contrôleur)")
            new["program_scope"] = ps or None
        if "poll_ms" in conn:
            t = str(conn["poll_ms"]).strip()
            if not t.isdigit() or int(t) < 200:
                raise ValueError("Intervalle de lecture: un nombre de millisecondes, 200 ou plus")
            new["poll_ms"] = int(t)
        if "write_enabled" in conn:
            new["write_enabled"] = bool(conn["write_enabled"])
        old_name = self._profile_name
        reconnect = self.poller is not None and any(
            getattr(self.cfg, k) != v for k, v in new.items() if k not in ("write_enabled",))
        self.cfg.client, self.cfg.site = client.strip(), site.strip()
        self.cfg.noeuds, self.cfg.noeuds_scan_list = names, scan
        for k, v in new.items():
            setattr(self.cfg, k, v)
        self.ip_var.set("démo" if self.demo else self._target_default())
        self._refresh_target_label()
        self._persist(replace=old_name)
        self._rebuild_view()
        if reconnect:                      # les réglages de connexion ont changé: on repart sur les nouveaux
            self.disconnect()
            self.connect()

    def open_client_dialog(self):
        if getattr(self, "client_win", None) is not None and self.client_win.winfo_exists():
            self.client_win.lift()
            return
        c = self.cfg
        w = ctk.CTkToplevel(self)
        self.client_win = w
        w.title("Réglages du client")
        w.geometry("640x760")
        w.grid_columnconfigure(0, weight=1)
        w.grid_rowconfigure(0, weight=1)
        sf = ctk.CTkScrollableFrame(w)
        sf.grid(row=0, column=0, sticky="nsew", padx=8, pady=(8, 0))
        sf.grid_columnconfigure(1, weight=1)
        r = [0]

        def title(text):
            ctk.CTkLabel(sf, text=text, font=(FONT, 15, "bold"), anchor="w").grid(
                row=r[0], column=0, columnspan=2, sticky="ew", padx=6, pady=(14, 2))
            r[0] += 1

        def field(label, value="", hint=""):
            ctk.CTkLabel(sf, text=label, font=(FONT, 13), anchor="w").grid(row=r[0], column=0, sticky="w", padx=6, pady=3)
            e = ctk.CTkEntry(sf, font=(FONT, 13), placeholder_text=hint)
            e.grid(row=r[0], column=1, sticky="ew", padx=6, pady=3)
            e.insert(0, value)
            r[0] += 1
            return e

        title("Client")
        e_client = field("Client", c.client, "Nom du client")
        e_site = field("Site / ligne", c.site, "Ligne / local")

        title("Connexion à l'automate")
        ctk.CTkLabel(sf, text="Type", font=(FONT, 13), anchor="w").grid(row=r[0], column=0, sticky="w", padx=6, pady=3)
        seg = ctk.CTkSegmentedButton(sf, values=["Ethernet", "Série (RS-232)"], font=(FONT, 13))
        seg.grid(row=r[0], column=1, sticky="w", padx=6, pady=3)
        seg.set("Série (RS-232)" if c.is_serial else "Ethernet")
        r[0] += 1
        e_ip = field("Adresse IP", c.plc_ip, "ex. 192.168.1.10")
        e_slot = field("Slot de la CPU", "" if c.cpu_slot is None else str(c.cpu_slot), "vide = CompactLogix; 0 = ControlLogix")
        e_port = field("Port série", c.serial_port, "ex. COM3")
        ctk.CTkLabel(sf, text="Baud rate / parité", font=(FONT, 13), anchor="w").grid(row=r[0], column=0, sticky="w", padx=6, pady=3)
        sr = ctk.CTkFrame(sf, fg_color="transparent")
        sr.grid(row=r[0], column=1, sticky="w", padx=6, pady=3)
        m_baud = ctk.CTkOptionMenu(sr, values=["1200", "2400", "4800", "9600", "19200", "38400", "57600", "115200"],
                                   width=110, font=(FONT, 13))
        m_baud.set(str(c.baud))
        m_baud.pack(side="left")
        m_par = ctk.CTkOptionMenu(sr, values=["N", "E", "O"], width=70, font=(FONT, 13))
        m_par.set(c.parity)
        m_par.pack(side="left", padx=8)
        m_crc = ctk.CTkOptionMenu(sr, values=["BCC", "CRC"], width=80, font=(FONT, 13))
        m_crc.set("CRC" if c.df1_crc else "BCC")
        m_crc.pack(side="left")
        r[0] += 1
        e_scanner = field("Scanner", c.scanner, "Local:1 ou SDN_Remote")
        e_prog = field("Programme", c.program_scope or "", "vide = tags de contrôleur; sinon ex. MainProgram")
        e_poll = field("Intervalle (ms)", str(c.poll_ms), "1000")

        title("Noeuds")
        e_scan = field("À afficher", format_scan_list(c.noeuds_scan_list), "ex. 3, 16, 20-24 (vide = automatique)")
        ctk.CTkLabel(sf, text="Noms (un par ligne)", font=(FONT, 13), anchor="nw").grid(row=r[0], column=0, sticky="nw", padx=6, pady=3)
        t_names = ctk.CTkTextbox(sf, font=(FONT, 13), height=170, wrap="none")
        t_names.grid(row=r[0], column=1, sticky="ew", padx=6, pady=3)
        t_names.insert("1.0", "\n".join(f"{k} = {v}" for k, v in sorted(c.noeuds.items(), key=lambda kv: int(kv[0]))))
        r[0] += 1
        ctk.CTkLabel(sf, text="Exemple:  16 = VFD convoyeur 2", font=(FONT, 12), text_color="gray60",
                     anchor="w").grid(row=r[0], column=1, sticky="w", padx=6)
        r[0] += 1

        title("Sécurité")
        sw_write = ctk.CTkSwitch(sf, text="Autoriser le reset des compteurs (écriture dans l'automate)", font=(FONT, 13))
        sw_write.grid(row=r[0], column=0, columnspan=2, sticky="w", padx=6, pady=3)
        if c.write_enabled:
            sw_write.select()
        r[0] += 1
        ctk.CTkLabel(sf, text="Désactivé par défaut: l'outil reste en lecture seule. Le reset demande toujours une confirmation.",
                     font=(FONT, 12), text_color="gray60", anchor="w", wraplength=560, justify="left").grid(
            row=r[0], column=0, columnspan=2, sticky="w", padx=6)
        r[0] += 1

        msg = ctk.CTkLabel(w, text="", font=(FONT, 13), anchor="w", justify="left", wraplength=600)
        msg.grid(row=1, column=0, sticky="ew", padx=18, pady=(6, 0))

        def values() -> dict:
            return dict(client=e_client.get(), site=e_site.get(), names_text=t_names.get("1.0", "end"),
                        scan_text=e_scan.get(), comm="serial" if seg.get().startswith("Série") else "ethernet",
                        plc_ip=e_ip.get(), cpu_slot=e_slot.get(), serial_port=e_port.get(), baud=m_baud.get(),
                        parity=m_par.get(), df1_crc=(m_crc.get() == "CRC"), scanner=e_scanner.get(),
                        program_scope=e_prog.get(), poll_ms=e_poll.get(), write_enabled=bool(sw_write.get()))

        def do_apply():
            try:
                v = values()
                self.apply_client_settings(v.pop("client"), v.pop("site"), v.pop("names_text"), v.pop("scan_text"), **v)
                msg.configure(text="Réglages appliqués et mémorisés pour ce client.", text_color=PALETTES[self.mode]["ok"])
            except ValueError as e:
                msg.configure(text=str(e), text_color=PALETTES[self.mode]["fault"])

        def do_import():
            path = filedialog.askopenfilename(title="Importer les réglages d'un client (fichier .json)",
                                              filetypes=[("Réglages JSON", "*.json"), ("Tous", "*.*")])
            if not path:
                return
            try:
                cfg = load_config(path)
            except Exception as e:
                msg.configure(text=f"Fichier invalide: {e}", text_color=PALETTES[self.mode]["fault"])
                return
            self._switch_profile(cfg, new=True)
            self._persist()
            w.destroy()
            self._toast(f"Client « {cfg.client or NO_NAME} » importé.", "ok")
            self.open_client_dialog()

        def do_export():
            path = filedialog.asksaveasfilename(title="Exporter les réglages de ce client", defaultextension=".json",
                                                initialfile=self._default_name("reglages", "json"),
                                                filetypes=[("Réglages JSON", "*.json")])
            if path:
                try:
                    save_config(self.cfg, path)
                    msg.configure(text=f"Exporté: {path}", text_color=PALETTES[self.mode]["ok"])
                except OSError as e:
                    msg.configure(text=str(e), text_color=PALETTES[self.mode]["fault"])

        def do_delete():
            name = self._profile_name
            if not self.store or not name:
                return
            if messagebox.askyesno("Supprimer ce client", f"Oublier les réglages du client « {name} » ?",
                                   icon="warning", default="no", parent=w):
                self.store.delete(name)
                rest = self.store.names()
                w.destroy()
                self._switch_profile(self.store.get(rest[0]) if rest else Config(), new=not rest)

        row = ctk.CTkFrame(w, fg_color="transparent")
        row.grid(row=2, column=0, sticky="ew", padx=18, pady=12)
        ctk.CTkButton(row, text="Appliquer", width=110, font=(FONT, 13, "bold"), command=do_apply).pack(side="left")
        if self.store is not None:
            ctk.CTkButton(row, text="Importer…", width=100, fg_color="gray40", hover_color="gray30",
                          command=do_import).pack(side="left", padx=(10, 0))
            ctk.CTkButton(row, text="Exporter…", width=100, fg_color="gray40", hover_color="gray30",
                          command=do_export).pack(side="left", padx=6)
            ctk.CTkButton(row, text="Supprimer ce client", width=150, fg_color="#8d3b3b", hover_color="#a84a4a",
                          command=do_delete).pack(side="left", padx=6)
        ctk.CTkButton(row, text="Fermer", width=90, fg_color="gray40", hover_color="gray30",
                      command=w.destroy).pack(side="right")
        w.lift()
        w.focus()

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
        for t in (self.tree_nodes, self.tree_journal, self.tree_scanner, self.tree_codes,
                  self.tree_session, self.tree_stats):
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
            if ip:
                if self.cfg.is_serial:
                    self.cfg.serial_port = ip
                else:
                    self.cfg.plc_ip = ip
                self._persist()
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
        self.tracker.reset()
        self._render(None)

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
        new = self.tracker.update(self.vm)
        appeared = [e for e in new if e.kind == "apparition"]
        if appeared:
            nodes = ", ".join(str(e.node) for e in appeared)
            self._toast(f"⚠ Nouvelle faute: noeud {nodes}", "err", 10000)
            if self.sound_switch.get():
                self._alert()
        self._render(self.vm)

    def _alert(self):
        try:
            import winsound                       # Windows seulement
            winsound.Beep(1100, 220)
            winsound.Beep(800, 260)
        except Exception:
            try:
                self.bell()
            except Exception:
                pass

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
            who = " / ".join(x for x in (self.cfg.client, self.cfg.site) if x)
            sub = (f"{who}  ·  " if who else "") + \
                  (f"{nf} noeud{'s' if nf > 1 else ''} en défaut  ·  " if nf else "") + \
                  (f"Heure automate : {format_dt(vm.plc_now)}" if vm.plc_now else "")
            issue = clock_issue(vm)
            if issue:
                sub += "  ·  ⚠ " + issue
        self.banner.configure(fg_color=color)
        self.lbl_banner.configure(text=text)
        self.lbl_scanner.configure(text=sc)
        self.lbl_banner_sub.configure(text=sub)

        self._render_nodes(vm)
        self._render_map(vm)
        self._render_journal()
        self._render_session()
        self._render_stats(vm)
        self._render_diag(vm)
        self._render_scanner(vm)
        self._update_footer(vm)
        self._refresh_detail()

    def _render_nodes(self, vm):
        items = []
        if vm:
            only = bool(self.only_faults.get())
            for r in vm.rows:
                if only and r.etat != "faute":
                    continue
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
            hint = ("Aucun noeud en défaut." if self.only_faults.get() and vm.rows else
                    "Aucun noeud à afficher (ajouter noeuds_scan_list à la config, ou aucun statut ≠ 0).")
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

    def _render_map(self, vm):
        c = self.map_canvas
        p = PALETTES[self.mode]
        c.configure(bg=p["tree_bg"])
        c.delete("all")
        self._map_rects = []
        if not vm or not vm.snap.connected:
            c.create_text(c.winfo_width() // 2, c.winfo_height() // 2, text="Connecter l'automate pour voir le réseau",
                          fill=p["muted"], font=(FONT, 16))
            return
        W, H = max(c.winfo_width(), 200), max(c.winfo_height(), 160)
        gap = 6
        cw, ch = (W - gap * 9) / 8, (H - gap * 9) / 8
        colors = {"faute": p["fault"], "avert": p["warn"], "info": p["info"], "ok": p["ok"],
                  "absent": p["head_bg"], "scanner": "#3a6ea5"}
        for cell in network_map(vm):
            col, row = cell.mac % 8, cell.mac // 8
            x0, y0 = gap + col * (cw + gap), gap + row * (ch + gap)
            x1, y1 = x0 + cw, y0 + ch
            fill = colors.get(cell.etat, p["head_bg"])
            c.create_rectangle(x0, y0, x1, y1, fill=fill, outline="")
            fg = p["muted"] if cell.etat == "absent" else "white"
            c.create_text((x0 + x1) / 2, y0 + ch * 0.36, text=("S" if cell.etat == "scanner" else str(cell.mac)),
                          fill=fg, font=(FONT, max(9, int(ch * 0.30)), "bold"))
            sub = cell.nom[:12] if cell.nom else (str(cell.code) if cell.code not in (None, 0) and cell.etat == "faute" else "")
            if cell.etat != "absent" and cell.etat != "scanner" and cell.code is not None and cell.etat == "faute" and cell.nom:
                sub = f"{cell.code} · {cell.nom[:9]}"
            if sub:
                c.create_text((x0 + x1) / 2, y0 + ch * 0.74, text=sub, fill=fg, font=(FONT, max(8, int(ch * 0.17))))
            if cell.etat == "scanner":
                c.create_text((x0 + x1) / 2, y0 + ch * 0.74, text=f"MAC {cell.mac}", fill=fg,
                              font=(FONT, max(8, int(ch * 0.17))))
            self._map_rects.append((x0, y0, x1, y1, cell.mac))

    def _on_map_click(self, event):
        for x0, y0, x1, y1, mac in self._map_rects:
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                if self.vm and any(r.mac == mac for r in self.vm.rows):
                    self.detail_mac = mac
                    self._open_detail()
                else:
                    code = self.vm.snap.device_status[mac] if self.vm and self.vm.snap.device_status else None
                    self._toast(f"Noeud {mac}: statut {code if code is not None else '?'} — pas dans la grille des noeuds "
                                "(absent ou hors noeuds_scan_list).", "info")
                return

    def _render_session(self):
        kind_tag = {"apparition": "faute", "retour": "ok", "code": "avert", "scanner": "avert", "connexion": "info"}
        evs = self.tracker.events
        items = []
        for i, e in enumerate(evs):
            items.append((f"e{len(evs) - i}", (
                e.when.strftime("%Y-%m-%d %H:%M:%S"), e.source, "" if e.node is None else e.node, e.name, e.text),
                (kind_tag.get(e.kind, "info"),)))
        sync_tree(self.tree_session, items)

    def _clear_session(self):
        self.tracker.events.clear()
        self._render_session()

    def _render_stats(self, vm):
        rows = node_stats(vm) if vm else []
        top = max((r.count or 0 for r in rows), default=0)
        items = [(f"t{r.mac}", (
            r.mac, r.nom, "—" if r.count is None else r.count, bar(r.count or 0, top), r.events,
            format_duration(r.avg), format_duration(r.total),
            format_dt(r.last_on) if r.last_on else "—"), ("ok",)) for r in rows]
        sync_tree(self.tree_stats, items)

    def _render_diag(self, vm):
        hints = diagnose(vm) if vm else []
        sig = tuple((h.level, h.title, h.detail) for h in hints)
        if sig == self._diag_sig:
            return
        self._diag_sig = sig
        p = PALETTES[self.mode]
        tb = self.txt_diag._textbox
        for lvl, col in (("err", p["text_fault"]), ("warn", p["warn"]), ("info", p["info"])):
            tb.tag_config(lvl, foreground=col, font=(FONT, 15, "bold"))
        self.txt_diag.configure(state="normal")
        self.txt_diag.delete("1.0", "end")
        if not hints:
            self.txt_diag.insert("end", "Connecter l'automate pour obtenir des pistes de diagnostic.")
        for h in hints:
            mark = {"err": "● ", "warn": "● ", "info": "● "}[h.level]
            self.txt_diag.insert("end", mark + h.title + "\n", h.level)
            self.txt_diag.insert("end", "   " + h.detail + "\n\n")
        self.txt_diag.configure(state="disabled")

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
            name_row = ctk.CTkFrame(w, fg_color="transparent")
            name_row.pack(fill="x", padx=18, pady=(0, 8))
            ctk.CTkLabel(name_row, text="Nom du noeud :", font=(FONT, 14)).pack(side="left")
            self.detail_name = ctk.CTkEntry(name_row, font=(FONT, 14), placeholder_text="ex. VFD convoyeur 2")
            self.detail_name.pack(side="left", fill="x", expand=True, padx=8)
            ctk.CTkButton(name_row, text="Enregistrer le nom", width=150, font=(FONT, 13, "bold"),
                          command=self._save_node_name).pack(side="left")
            self._detail_name_for = None
            self.detail_txt = ctk.CTkTextbox(w, font=(FONT, 15), wrap="word")
            self.detail_txt.pack(fill="both", expand=True, padx=18, pady=(0, 10))
            ctk.CTkButton(w, text="Fermer", command=w.destroy, width=100).pack(pady=(0, 14))
            self.detail_win = w
        self._refresh_detail()
        self.detail_win.lift()
        self.detail_win.focus()

    def _save_node_name(self):
        mac = self.detail_mac
        if mac is None:
            return
        name = self.detail_name.get().strip()
        if name:
            self.cfg.noeuds[str(mac)] = name
        else:
            self.cfg.noeuds.pop(str(mac), None)
        self._detail_name_for = None
        self._persist()
        self._toast(f"Nom du noeud {mac} enregistré." if self.store else
                    f"Nom du noeud {mac} appliqué (mode démo: non mémorisé).", "ok")
        self._rebuild_view()

    def _refresh_detail(self):
        if self.detail_win is None or not self.detail_win.winfo_exists() or self.detail_mac is None:
            return
        if getattr(self, "_detail_name_for", None) != self.detail_mac:      # ne pas écraser la saisie en cours
            self.detail_name.delete(0, "end")
            self.detail_name.insert(0, self.cfg.node_name(self.detail_mac))
            self._detail_name_for = self.detail_mac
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

    def export_session(self):
        if not self.tracker.events:
            self._toast("Aucun événement de session à exporter.", "warn")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile=self._default_name("session", "csv"),
                                            filetypes=[("CSV", "*.csv")])
        if path:
            n = session_csv(path, self.tracker.events)
            self._toast(f"Session exportée ({n} événements): {path}", "ok")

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

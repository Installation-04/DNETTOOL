"""Fenêtre principale: application Windows classique (barre de menus, barre d'outils, onglets, barre d'état)."""
from __future__ import annotations

import os
import queue
import re
import sys
import threading
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Optional

from .. import APP_NAME, REPO_URL, __version__, applog, i18n, power, serial_ports, updater
from ..i18n import tr
from ..analysis import (SessionTracker, bar, clock_issue, delta_since, describe_snapshot, detected_nodes,
                        diagnose, event_to_dict, fault_occurrences, make_snapshot, network_map, node_stats,
                        trend_by_day, trend_by_hour, worst_nodes)
from ..codes import CodeBook
from ..config import (Config, format_node_entries, format_scan_list, load_config, parse_node_entries,
                      parse_scan_list, save_config)
from ..decoders import ETAT_LABELS, format_dt, format_duration
from ..demo import DemoSource
from ..export import (counters_csv, export_all_csv, history_csv, journal_csv, pdf_report, session_csv,
                      stats_csv, summary_text)
from ..models import STATUS_BITS, Snapshot
from ..plc_client import PLCSource, Poller
from ..prefs import Preferences
from ..profiles import NO_NAME, ProfileStore, app_data_dir, site_label
from ..resources import asset_path
from ..view import ViewModel, build_view
from .dialogs import CompanyDialog, ask_string, ask_yes_no, show_info
from .theme import apply_theme, configure_row_tags
from .widgets import BarChart
from .widgets import ReadOnlyText, make_tree, sync_tree

CATEGORIES = {"noeud": "Noeud", "reseau": "Réseau", "scanner": "Scanner", "etat": "État"}
SEVERITES = {"ok": "Normal", "info": "Information", "avert": "Avertissement", "faute": "Faute"}
BIT_FAULT_IF_SET = {"Fault", "DeviceFailure", "CommFailure", "DupNodeFail", "DisableNetwork"}
TAB_NAMES = ("Noeuds", "Réseau", "Journal", "Session", "Statistiques", "Historique", "Diagnostic", "Scanner", "Codes")
MODE_ALIASES = {"dark": "sombre", "light": "clair", "sombre": "sombre", "clair": "clair"}


class App(tk.Tk):
    def __init__(self, cfg: Config, book: CodeBook, demo: bool = False, theme: Optional[str] = None,
                 autoconnect: bool = False, store: Optional[ProfileStore] = None, source_factory=None,
                 prefs: Optional[Preferences] = None, update_checker=None):
        super().__init__()
        self.withdraw()
        self.cfg = cfg
        self.book = book
        self.demo = demo
        self.store = None if demo else store
        self.prefs = prefs if prefs is not None else Preferences(persist=False)
        self.update_checker = update_checker or updater.check_for_update
        self.source_factory = source_factory          # remplace PLCSource (tests, captures d'écran)
        self.site_id: Optional[str] = self.store.last() if self.store else None
        self.current_folder: Optional[str] = (self.store.get_item(self.site_id) or {}).get("parent") if self.site_id else None
        self._last_visit: Optional[dict] = self.store.last_snapshot(self.site_id) if self.store else None
        self.mode = MODE_ALIASES.get(theme or "", self.prefs.get("theme"))
        self.pal = apply_theme(self, self.mode)

        self.queue: "queue.Queue" = queue.Queue()
        self.poller: Optional[Poller] = None
        self.vm: Optional[ViewModel] = None
        self.ever_connected = False
        self.detail_win: Optional[tk.Toplevel] = None
        self.detail_mac: Optional[int] = None
        self._toast_job = None
        self._closed = False
        self.update_result: Optional[updater.UpdateResult] = None
        self.tracker = SessionTracker()
        if self.store is not None and self.site_id:
            self.tracker.reset(previous=self.store.load_session(self.site_id))
        self._diag_sig = None
        self._map_rects: list = []
        self._history_items: dict = {}
        self._code_items: dict = {}

        # Variables liées aux menus (cases à cocher)
        self.var_sound = tk.BooleanVar(self, self.prefs.get("sound"))
        self.var_flash = tk.BooleanVar(self, self.prefs.get("flash"))
        self.var_dark = tk.BooleanVar(self, self.mode == "sombre")
        self.var_sidebar = tk.BooleanVar(self, bool(self.store is not None and self.prefs.get("sidebar")))
        self.var_check_updates = tk.BooleanVar(self, self.prefs.get("check_updates"))
        self.var_prereleases = tk.BooleanVar(self, self.prefs.get("include_prereleases"))
        self.var_keep_awake = tk.BooleanVar(self, cfg.keep_awake)
        self.var_write = tk.BooleanVar(self, cfg.write_enabled)
        self.var_only_faults = tk.BooleanVar(self, False)
        self.ip_var = tk.StringVar(self, "démo" if self.demo else self._target_default())

        if self.store is not None:
            self.store.auto_backup()                      # une copie de sécurité par jour, sans rien demander
        self._update_title()
        self._set_icon()
        want_w = 1280 if self.store else 1100
        w = min(want_w, max(900, self.winfo_screenwidth() - 40))
        h = min(780, max(560, self.winfo_screenheight() - 90))
        self.geometry(f"{w}x{h}")
        self.minsize(min(940, w), 520)

        self._build_menu()
        self._build_toolbar()
        self._build_statusbar()
        self._build_body()
        self._bind_shortcuts()
        self._refresh_site_tree()
        self._update_site_label()
        self._restyle()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(150, self._drain)
        self._render(None)
        self.deiconify()
        if autoconnect:
            self.after(300, self.connect)
        if not demo and self.prefs.update_check_due():
            self.after(2500, self._startup_update_check)

    # ------------------------------------------------------------------ fenêtre
    def _set_icon(self):
        try:
            ico, png = asset_path("dnet_tool.ico"), asset_path("dnet_tool.png")
            if sys.platform.startswith("win") and ico:
                self.iconbitmap(default=str(ico))
            elif png:
                self._icon_img = tk.PhotoImage(file=str(png))
                self.iconphoto(True, self._icon_img)
        except tk.TclError:
            pass

    def _update_title(self):
        who = " — ".join(x for x in (self.cfg.client, self.cfg.site) if x)
        self.title((f"{who} — " if who else "") + APP_NAME + ("  [MODE DÉMO]" if self.demo else ""))

    # --------------------------------------------------------------------- menus
    def _build_menu(self):
        m = tk.Menu(self, tearoff=0)
        self.config(menu=m)
        self.menubar = m

        f = self.menu_file = tk.Menu(m, tearoff=0)
        m.add_cascade(label=tr("Fichier"), menu=f, underline=0)
        f.add_command(label=tr("Nouveau site…"), accelerator="Ctrl+N", command=self.new_site)
        f.add_command(label=tr("Nouveau dossier…"), accelerator="Ctrl+Maj+N", command=self.new_folder)
        f.add_separator()
        f.add_command(label=tr("Importer les réglages d'un site…"), command=self.import_settings)
        f.add_command(label=tr("Exporter les réglages de ce site…"), command=self.export_settings)
        f.add_separator()
        ex = self.menu_export = tk.Menu(f, tearoff=0)
        f.add_cascade(label=tr("Exporter"), menu=ex)
        ex.add_command(label=tr("Journal des fautes (CSV)…"), command=self.export_journal)
        ex.add_command(label=tr("Compteurs (CSV)…"), command=self.export_counters)
        ex.add_command(label=tr("Événements de la session (CSV)…"), command=self.export_session)
        ex.add_command(label=tr("Statistiques par noeud (CSV)…"), command=self.export_stats)
        ex.add_command(label=tr("Historique du site (CSV)…"), command=self.export_history)
        ex.add_separator()
        ex.add_command(label=tr("Tout exporter en CSV dans un dossier…"), command=self.export_all)
        f.add_command(label=tr("Rapport PDF…"), accelerator="Ctrl+P", command=self.export_pdf)
        f.add_separator()
        f.add_command(label=tr("Sauvegarder tous les sites…"), command=self.backup_all)
        f.add_command(label=tr("Restaurer une sauvegarde…"), command=self.restore_all)
        f.add_command(label=tr("Ouvrir le dossier des sauvegardes automatiques"), command=self.open_backups_folder)
        f.add_separator()
        f.add_command(label=tr("Quitter"), accelerator="Alt+F4", command=self._on_close)

        e = self.menu_edit = tk.Menu(m, tearoff=0)
        m.add_cascade(label=tr("Édition"), menu=e, underline=0)
        e.add_command(label=tr("Copier le résumé"), accelerator="Ctrl+Maj+C", command=self.copy_summary)
        e.add_separator()
        e.add_command(label=tr("Ajouter une note d'intervention…"), command=self.add_note)
        e.add_command(label=tr("Enregistrer l'état actuel (visite)…"), command=self.save_visit)
        e.add_separator()
        e.add_command(label=tr("Renommer…"), accelerator="F2", command=self.rename_selected)
        e.add_command(label=tr("Déplacer vers…"), command=self.move_selected)
        e.add_command(label=tr("Supprimer…"), accelerator="Suppr", command=self.delete_selected)
        e.add_separator()
        e.add_command(label=tr("Rechercher un site"), accelerator="Ctrl+F", command=self.focus_search)
        e.add_separator()
        e.add_command(label=tr("Réglages du site…"), accelerator="Alt+Entrée", command=self.open_client_dialog)

        v = self.menu_view = tk.Menu(m, tearoff=0)
        m.add_cascade(label=tr("Affichage"), menu=v, underline=2)
        v.add_checkbutton(label=tr("Panneau des sites"), accelerator="Ctrl+B", variable=self.var_sidebar,
                          command=self.toggle_sidebar)
        v.add_checkbutton(label=tr("Thème sombre"), variable=self.var_dark, command=self.toggle_theme)
        v.add_separator()
        tabs = self.menu_tabs = tk.Menu(v, tearoff=0)
        v.add_cascade(label=tr("Onglet"), menu=tabs)
        for i, name in enumerate(TAB_NAMES, 1):
            tabs.add_command(label=name, accelerator=f"Ctrl+{i}", command=lambda n=name: self.select_tab(n))
        v.add_separator()
        v.add_command(label=tr("Vider les événements de la session"), command=self._clear_session)

        c = self.menu_conn = tk.Menu(m, tearoff=0)
        m.add_cascade(label=tr("Connexion"), menu=c, underline=0)
        c.add_command(label=tr("Connecter"), accelerator="F5", command=self.toggle_connect)
        c.add_separator()
        c.add_command(label=tr("Remettre les compteurs à zéro…"), command=self.reset_counters)
        c.add_separator()
        c.add_command(label=tr("Réglages de connexion…"), command=lambda: self.open_client_dialog(tab=1))

        o = self.menu_options = tk.Menu(m, tearoff=0)
        m.add_cascade(label=tr("Options"), menu=o, underline=0)
        o.add_checkbutton(label=tr("Alerte sonore à chaque nouvelle faute"), variable=self.var_sound,
                          command=self._on_option_sound)
        o.add_checkbutton(label=tr("Faire clignoter la barre des tâches à une nouvelle faute"), variable=self.var_flash,
                          command=self._on_option_flash)
        o.add_checkbutton(label=tr("Empêcher la mise en veille du PC pendant la connexion"), variable=self.var_keep_awake,
                          command=self._on_option_keep_awake)
        o.add_checkbutton(label=tr("Autoriser la remise à zéro des compteurs (ce site)"), variable=self.var_write,
                          command=self._on_option_write)
        o.add_separator()
        o.add_checkbutton(label=tr("Vérifier les mises à jour au démarrage"), variable=self.var_check_updates,
                          command=self._on_option_updates)
        o.add_checkbutton(label=tr("Inclure les préversions"), variable=self.var_prereleases,
                          command=self._on_option_prereleases)
        o.add_separator()
        lg = self.menu_lang = tk.Menu(o, tearoff=0)
        o.add_cascade(label=tr("Langue"), menu=lg)
        self.var_lang = tk.StringVar(self, i18n.language())
        for code, name in i18n.LANGUAGES.items():
            lg.add_radiobutton(label=name, value=code, variable=self.var_lang,
                               command=lambda c=code: self._on_language(c))
        o.add_command(label=tr("Mon entreprise (rapports PDF)…"), command=self.edit_company)
        o.add_command(label=tr("Réglages du site…"), command=self.open_client_dialog)

        a = self.menu_help = tk.Menu(m, tearoff=0)
        m.add_cascade(label=tr("Aide"), menu=a, underline=0)
        a.add_command(label=tr("Guide d'installation du standard automate"), command=self.open_guide)
        a.add_command(label=tr("Notes de version"), command=lambda: webbrowser.open(f"{REPO_URL}/releases"))
        a.add_command(label=tr("Signaler un problème"), command=lambda: webbrowser.open(f"{REPO_URL}/issues"))
        a.add_separator()
        a.add_command(label=tr("Rechercher les mises à jour…"), command=self.check_updates_dialog)
        a.add_separator()
        a.add_command(label=tr("Copier les infos de support"), command=self.copy_support_info)
        a.add_command(label=tr("Ouvrir le dossier des journaux"), command=self.open_logs_folder)
        a.add_separator()
        a.add_command(label=f"{tr('À propos de')} {APP_NAME}…", accelerator="F1", command=self.show_about)

    def _entry_state(self, menu: tk.Menu, label: str, enabled: bool):
        try:
            menu.entryconfigure(label, state="normal" if enabled else "disabled")
        except tk.TclError:
            pass

    def _update_menu_states(self):
        connected = bool(self.vm and self.vm.snap.connected)
        has_data = bool(self.vm and (self.vm.snap.connected or self.vm.stale))
        has_site = self._history_enabled()
        has_store = self.store is not None
        for label in (tr("Nouveau site…"), tr("Nouveau dossier…"), tr("Importer les réglages d'un site…"),
                      tr("Sauvegarder tous les sites…"), tr("Restaurer une sauvegarde…"),
                      tr("Ouvrir le dossier des sauvegardes automatiques")):
            self._entry_state(self.menu_file, label, has_store)
        self._entry_state(self.menu_file, tr("Rapport PDF…"), has_data)
        for label in (tr("Journal des fautes (CSV)…"), tr("Compteurs (CSV)…")):
            self._entry_state(self.menu_export, label, has_data)
        self._entry_state(self.menu_edit, tr("Copier le résumé"), has_data)
        self._entry_state(self.menu_edit, tr("Ajouter une note d'intervention…"), has_site)
        self._entry_state(self.menu_edit, tr("Enregistrer l'état actuel (visite)…"), has_site and has_data)
        for label in (tr("Renommer…"), tr("Déplacer vers…"), tr("Supprimer…"), tr("Rechercher un site")):
            self._entry_state(self.menu_edit, label, has_store)
        can_reset = bool(self.cfg.write_enabled and connected)
        self._entry_state(self.menu_conn, tr("Remettre les compteurs à zéro…"), can_reset)
        self.menu_conn.entryconfigure(0, label=tr("Déconnecter") if self.poller is not None else "Connecter")
        self.btn_reset.configure(state="normal" if can_reset else "disabled")
        self.btn_pdf.configure(state="normal" if has_data else "disabled")
        self.btn_summary.configure(state="normal" if has_data else "disabled")

    def _bind_shortcuts(self):
        b = self.bind_all
        b("<F5>", lambda e: self.toggle_connect())
        b("<F1>", lambda e: self.show_about())
        b("<Control-n>", lambda e: self.new_site())
        b("<Control-N>", lambda e: self.new_folder())
        b("<Control-p>", lambda e: self.export_pdf())
        b("<Control-C>", lambda e: self.copy_summary())
        b("<Control-b>", lambda e: (self.var_sidebar.set(not self.var_sidebar.get()), self.toggle_sidebar()))
        b("<Control-f>", lambda e: self.focus_search())
        b("<Alt-Return>", lambda e: self.open_client_dialog())
        b("<F2>", lambda e: self.rename_selected())
        for i, name in enumerate(TAB_NAMES, 1):
            b(f"<Control-Key-{i}>", lambda e, n=name: self.select_tab(n))

    # ---------------------------------------------------------------- barre d'outils
    def _build_toolbar(self):
        bar_ = ttk.Frame(self, padding=(6, 4))
        bar_.pack(side="top", fill="x")
        self.toolbar = bar_
        self.btn_connect = ttk.Button(bar_, text=tr("Connecter"), command=self.toggle_connect, width=12)
        self.btn_connect.pack(side="left")
        ttk.Separator(bar_, orient="vertical").pack(side="left", fill="y", padx=8)
        self.lbl_target = ttk.Label(bar_, text="")
        self.lbl_target.pack(side="left", padx=(0, 4))
        self.target_holder = ttk.Frame(bar_)
        self.target_holder.pack(side="left")
        self.ip_entry = ttk.Entry(self.target_holder, textvariable=self.ip_var, width=18,
                                  state="disabled" if self.demo else "normal")
        # Mode série: liste des ports COM détectés (modifiable: on peut aussi taper le nom du port)
        self.port_combo = ttk.Combobox(self.target_holder, textvariable=self.ip_var, width=24,
                                       postcommand=self._fill_port_list)
        self.port_combo.bind("<<ComboboxSelected>>", self._on_port_selected)
        self.btn_ports = ttk.Button(self.target_holder, text="↻", width=3, command=self._refresh_ports_clicked)
        self._refresh_target_label()
        ttk.Separator(bar_, orient="vertical").pack(side="left", fill="y", padx=8)
        self.btn_settings = ttk.Button(bar_, text=tr("Réglages…"), command=self.open_client_dialog)
        self.btn_settings.pack(side="left", padx=2)
        self.btn_reset = ttk.Button(bar_, text=tr("Remise à zéro"), command=self.reset_counters)
        self.btn_reset.pack(side="left", padx=2)
        ttk.Separator(bar_, orient="vertical").pack(side="left", fill="y", padx=8)
        self.btn_pdf = ttk.Button(bar_, text=tr("Rapport PDF"), command=self.export_pdf)
        self.btn_pdf.pack(side="left", padx=2)
        self.btn_summary = ttk.Button(bar_, text=tr("Copier le résumé"), command=self.copy_summary)
        self.btn_summary.pack(side="left", padx=2)
        ttk.Separator(self, orient="horizontal").pack(side="top", fill="x")

    # ------------------------------------------------------------------ barre d'état
    def _build_statusbar(self):
        sb = ttk.Frame(self, relief="sunken", borderwidth=1)
        sb.pack(side="bottom", fill="x")
        self.statusbar = sb
        self.lbl_msg = ttk.Label(sb, text="", style="Status.TLabel", anchor="w")
        self.lbl_msg.pack(side="left", fill="x", expand=True)
        ttk.Separator(sb, orient="vertical").pack(side="right", fill="y")
        ttk.Label(sb, text=f"v{__version__}", style="Status.TLabel").pack(side="right")
        ttk.Separator(sb, orient="vertical").pack(side="right", fill="y")
        self.lbl_plc = ttk.Label(sb, text="", style="Status.TLabel")
        self.lbl_plc.pack(side="right")
        ttk.Separator(sb, orient="vertical").pack(side="right", fill="y")
        self.lbl_conn = ttk.Label(sb, text=tr("● Non connecté"), style="Status.TLabel")
        self.lbl_conn.pack(side="right")
        self.lbl_site = ttk.Label(self.toolbar, text="", style="Muted.TLabel")
        self.lbl_site.pack(side="right", padx=6)

    # ----------------------------------------------------------------------- corps
    def _build_body(self):
        self.paned = ttk.PanedWindow(self, orient="horizontal")
        self.paned.pack(side="top", fill="both", expand=True)
        self.sidebar = ttk.Frame(self.paned, padding=(6, 6, 2, 6), width=260)
        self.content = ttk.Frame(self.paned, padding=(4, 6, 6, 6))
        self._build_sidebar()
        self.paned.add(self.content, weight=1)
        if self.var_sidebar.get() and self.store is not None:
            self.paned.insert(0, self.sidebar, weight=0)
        self._build_banner()
        self.tabs = ttk.Notebook(self.content)
        self.tabs.pack(side="top", fill="both", expand=True, pady=(6, 0))
        self.tab_frames = {}
        for name in TAB_NAMES:
            fr = ttk.Frame(self.tabs, padding=6)
            self.tabs.add(fr, text=tr(name))
            self.tab_frames[name] = fr
        self._build_nodes_tab(self.tab_frames["Noeuds"])
        self._build_map_tab(self.tab_frames["Réseau"])
        self._build_journal_tab(self.tab_frames["Journal"])
        self._build_session_tab(self.tab_frames["Session"])
        self._build_stats_tab(self.tab_frames["Statistiques"])
        self._build_history_tab(self.tab_frames["Historique"])
        self._build_diag_tab(self.tab_frames["Diagnostic"])
        self._build_scanner_tab(self.tab_frames["Scanner"])
        self._build_codes_tab(self.tab_frames["Codes"])

    def select_tab(self, name: str):
        if name in self.tab_frames:
            self.tabs.select(self.tab_frames[name])

    def _build_banner(self):
        self.banner = tk.Frame(self.content, height=54)
        self.banner.pack(side="top", fill="x")
        self.banner.pack_propagate(False)
        big = ("Segoe UI", 17, "bold") if sys.platform.startswith("win") else ("TkDefaultFont", 17, "bold")
        small = ("Segoe UI", 9) if sys.platform.startswith("win") else ("TkDefaultFont", 9)
        self.lbl_banner = tk.Label(self.banner, text=tr("NON CONNECTÉ"), font=big, fg="white", anchor="w")
        self.lbl_banner.pack(side="left", padx=14)
        side = tk.Frame(self.banner)
        side.pack(side="right", padx=12)
        self.banner_side = side
        self.lbl_scanner = tk.Label(side, text=tr("Scanner : —"), font=(small[0], 11, "bold"), fg="white", anchor="e")
        self.lbl_scanner.pack(anchor="e")
        self.lbl_banner_sub = tk.Label(side, text="", font=small, fg="white", anchor="e")
        self.lbl_banner_sub.pack(anchor="e")

    # ------------------------------------------------------------------ onglets
    def _build_nodes_tab(self, tab):
        top = ttk.Frame(tab)
        top.pack(fill="x")
        ttk.Checkbutton(top, text=tr("Seulement les noeuds en défaut"), variable=self.var_only_faults,
                        command=lambda: self._render_nodes(self.vm)).pack(side="left")
        self.lbl_nodes_hint = ttk.Label(tab, text="", style="Muted.TLabel")
        self.tree_nodes = make_tree(tab, [
            ("etat", "État", 120, "w", False), ("mac", "MAC ID", 70, "center", False),
            ("nom", "Nom", 160, "w", False), ("equip", "Équipement", 180, "w", False),
            ("code", "Code", 55, "center", False), ("desc", "Description du code", 260, "w", True),
            ("cnt", "Fautes", 60, "center", False), ("duree", "Durée faute active", 140, "center", False)])
        self.tree_nodes.bind("<ButtonRelease-1>", self._on_node_click)
        self.tree_nodes.bind("<Double-1>", self._on_node_click)
        self.tree_nodes.bind("<Return>", self._on_node_key)
        ttk.Label(tab, text=tr("Cliquer sur un noeud pour voir la cause probable et les actions recommandées."),
                  style="Muted.TLabel").pack(fill="x", pady=(4, 0))

    def _build_map_tab(self, tab):
        self.map_canvas = tk.Canvas(tab, highlightthickness=0, bd=0)
        self.map_canvas.pack(fill="both", expand=True)
        self.map_canvas.bind("<Configure>", lambda _e: self._render_map(self.vm))
        self.map_canvas.bind("<ButtonRelease-1>", self._on_map_click)
        ttk.Label(tab, style="Muted.TLabel", wraplength=900, justify="left",
                  text=tr("Chaque case est une adresse DeviceNet (MAC ID 0 à 63). Rouge: en défaut · Orange: avertissement · "
                       "Vert: OK · Gris: absent · Bleu: scanner. Cliquer une case pour le détail.")).pack(fill="x", pady=(4, 0))

    def _build_journal_tab(self, tab):
        top = ttk.Frame(tab)
        top.pack(fill="x", pady=(0, 4))
        ttk.Label(top, text=tr("Filtrer par noeud :")).pack(side="left")
        self.filter_var = tk.StringVar(self, "Tous")
        self.filter_menu = ttk.Combobox(top, textvariable=self.filter_var, values=["Tous"], state="readonly", width=32)
        self.filter_menu.pack(side="left", padx=6)
        self.filter_menu.bind("<<ComboboxSelected>>", lambda _e: self._render_journal())
        self.lbl_journal_hint = ttk.Label(top, text="")
        self.lbl_journal_hint.pack(side="left", padx=10)
        self.tree_journal = make_tree(tab, [
            ("n", "#", 40, "center", False), ("mac", "Noeud", 60, "center", False),
            ("nom", "Nom", 140, "w", False), ("code", "Code", 55, "center", False),
            ("desc", "Description", 240, "w", True), ("on", "Apparition", 140, "center", False),
            ("off", "Disparition", 140, "center", False), ("dur", "Durée", 90, "center", False),
            ("etat", "État", 80, "center", False)])

    def _build_session_tab(self, tab):
        top = ttk.Frame(tab)
        top.pack(fill="x", pady=(0, 4))
        ttk.Label(top, style="Muted.TLabel", wraplength=800, justify="left",
                  text=tr("Ce qui change pendant la connexion, gardé d'une fois à l'autre pour chaque site: laisse le portable "
                       "branché pour attraper une faute intermittente. Les heures « PC » viennent du portable.")
                  ).pack(side="left", fill="x", expand=True)
        ttk.Button(top, text=tr("Vider"), command=self._clear_session).pack(side="right")
        self.tree_session = make_tree(tab, [
            ("t", "Heure", 140, "center", False), ("src", "Source", 70, "center", False),
            ("mac", "Noeud", 60, "center", False), ("nom", "Nom", 150, "w", False),
            ("txt", "Événement", 460, "w", True)])

    def _build_stats_tab(self, tab):
        bar_row = ttk.Frame(tab)
        bar_row.pack(fill="x")
        ttk.Label(bar_row, text=tr("Tendance:")).pack(side="left")
        self.var_trend = tk.StringVar(self, "7")
        for value, text in (("7", "7 jours"), ("30", "30 jours"), ("heure", "Par heure du jour")):
            ttk.Radiobutton(bar_row, text=text, value=value, variable=self.var_trend,
                            command=lambda: self._render_stats(self.vm)).pack(side="left", padx=(8, 0))
        self.chart = BarChart(tab, height=130)
        self.chart.pack(fill="x", pady=(4, 2))
        self.lbl_trend = ttk.Label(tab, text="", style="Muted.TLabel", wraplength=900, justify="left")
        self.lbl_trend.pack(fill="x", pady=(0, 6))
        self.tree_stats = make_tree(tab, [
            ("mac", "Noeud", 60, "center", False), ("nom", "Nom", 150, "w", False),
            ("cnt", "Fautes", 55, "center", False), ("dv", "Depuis la visite", 105, "center", False),
            ("bar", "Répartition", 150, "w", False), ("jr", "Au journal", 80, "center", False),
            ("avg", "Durée moyenne", 105, "center", False), ("tot", "Durée totale", 100, "center", False),
            ("last", "Dernière faute", 140, "center", True)])
        ttk.Label(tab, style="Muted.TLabel", wraplength=900, justify="left",
                  text=tr("Fautes comptées depuis le dernier reset; durées calculées sur les fautes terminées du journal "
                       "(heures non fiables exclues).")).pack(fill="x", pady=(4, 0))

    def _build_history_tab(self, tab):
        top = ttk.Frame(tab)
        top.pack(fill="x")
        ttk.Button(top, text=tr("Enregistrer l'état actuel (visite)"), command=self.save_visit).pack(side="left", padx=(0, 6))
        ttk.Button(top, text=tr("Ajouter une note"), command=self.add_note).pack(side="left", padx=(0, 6))
        self.btn_attach = ttk.Button(top, text=tr("Joindre un fichier…"), command=self.attach_to_note)
        self.btn_attach.pack(side="left", padx=(0, 6))
        self.btn_open_attach = ttk.Button(top, text=tr("Pièces jointes ▾"), command=self.show_attachments_menu)
        self.btn_open_attach.pack(side="left")
        ttk.Button(top, text=tr("Supprimer"), command=self.delete_history_entry).pack(side="right")
        self.lbl_history_hint = ttk.Label(tab, text="", style="Muted.TLabel", wraplength=900, justify="left")
        self.lbl_history_hint.pack(fill="x", pady=(4, 4))
        self.tree_history = make_tree(tab, [
            ("t", "Date", 150, "center", False), ("type", "Type", 70, "center", False),
            ("txt", "Contenu", 600, "w", True)])
        self.tree_history.bind("<<TreeviewSelect>>", self._on_history_select)
        self.txt_history = ReadOnlyText(tab, height=5)
        self.txt_history.pack(fill="x", pady=(6, 0))

    def _build_diag_tab(self, tab):
        ttk.Label(tab, text=tr("Pistes à vérifier sur place, déduites de l'état du réseau. Ce ne sont pas des conclusions."),
                  style="Muted.TLabel").pack(fill="x", pady=(0, 4))
        self.txt_diag = ReadOnlyText(tab, height=10)
        self.txt_diag.pack(fill="both", expand=True)

    def _build_scanner_tab(self, tab):
        self.tree_scanner = make_tree(tab, [
            ("elem", "Élément", 190, "w", False), ("val", "Valeur", 280, "w", False),
            ("expl", "Explication", 460, "w", True)])

    def _build_codes_tab(self, tab):
        top = ttk.Frame(tab)
        top.pack(fill="x", pady=(0, 4))
        ttk.Label(top, text=tr("Rechercher :")).pack(side="left")
        self.search_var = tk.StringVar(self)
        ent = ttk.Entry(top, textvariable=self.search_var, width=34)
        ent.pack(side="left", padx=6)
        self.search_var.trace_add("write", lambda *_: self._render_codes())
        ttk.Label(top, text=tr("code ou mot-clé (ex. 78, bus-off, alimentation)"), style="Muted.TLabel").pack(side="left", padx=6)
        self.tree_codes = make_tree(tab, [
            ("code", "Code", 60, "center", False), ("titre", "Titre", 380, "w", True),
            ("cat", "Catégorie", 90, "center", False), ("sev", "Gravité", 110, "center", False)])
        self.tree_codes.bind("<<TreeviewSelect>>", self._on_code_select)
        self.txt_code = ReadOnlyText(tab, height=6)
        self.txt_code.pack(fill="x", pady=(6, 0))
        self._render_codes()

    # ---------------------------------------------------------------- thème
    def _all_trees(self) -> list:
        trees = [self.tree_nodes, self.tree_journal, self.tree_scanner, self.tree_codes, self.tree_session,
                 self.tree_stats, self.tree_history]
        if getattr(self, "tree_sites", None) is not None:
            trees.append(self.tree_sites)
        return trees

    def _restyle(self):
        self.pal = apply_theme(self, self.mode)
        for t in self._all_trees():
            configure_row_tags(t, self.pal)
        self._diag_sig = None
        self.menubar.configure(bg=self.pal["bg"], fg=self.pal["fg"])
        self._refresh_site_tree()

    def toggle_theme(self):
        self.mode = "sombre" if self.var_dark.get() else "clair"
        self.prefs.set("theme", self.mode)
        self._restyle()
        self._render(self.vm)

    # ------------------------------------------------ dossiers, clients et sites (mémorisés automatiquement)
    def _build_sidebar(self):
        sb = self.sidebar
        self.tree_sites = None
        if self.store is None:                               # mode démo: pas de base de clients
            return
        ttk.Label(sb, text=tr("Sites"), style="Title.TLabel").pack(anchor="w", pady=(0, 4))
        sr = ttk.Frame(sb)
        sr.pack(fill="x", pady=(0, 4))
        ttk.Label(sr, text=tr("Chercher :")).pack(side="left")
        self.site_search = tk.StringVar(self)
        self.site_search_entry = ttk.Entry(sr, textvariable=self.site_search)
        self.site_search_entry.pack(side="left", fill="x", expand=True, padx=(4, 0))
        self.site_search.trace_add("write", lambda *_: self._refresh_site_tree())
        holder = ttk.Frame(sb)
        holder.pack(fill="both", expand=True)
        self.tree_sites = ttk.Treeview(holder, show="tree", selectmode="browse")
        vs = ttk.Scrollbar(holder, orient="vertical", command=self.tree_sites.yview)
        self.tree_sites.configure(yscrollcommand=vs.set)
        self.tree_sites.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")
        self.tree_sites.bind("<<TreeviewSelect>>", self._on_site_select)
        self.tree_sites.bind("<Delete>", lambda e: self.delete_selected())
        self.tree_sites.bind("<Button-3>", self._site_context_menu)
        btns = ttk.Frame(sb)
        btns.pack(fill="x", pady=(6, 0))
        ttk.Button(btns, text=tr("Nouveau dossier"), command=self.new_folder).pack(side="left", expand=True, fill="x", padx=(0, 2))
        ttk.Button(btns, text=tr("Nouveau site"), command=self.new_site).pack(side="left", expand=True, fill="x", padx=(2, 0))
        self.site_menu = tk.Menu(self, tearoff=0)
        self.site_menu.add_command(label=tr("Nouveau dossier…"), command=self.new_folder)
        self.site_menu.add_command(label=tr("Nouveau site…"), command=self.new_site)
        self.site_menu.add_separator()
        self.site_menu.add_command(label=tr("Réglages du site…"), command=self.rename_selected)
        self.site_menu.add_command(label=tr("Renommer…"), command=self.rename_selected)
        self.site_menu.add_command(label=tr("Déplacer vers…"), command=self.move_selected)
        self.site_menu.add_separator()
        self.site_menu.add_command(label=tr("Supprimer…"), command=self.delete_selected)

    def _site_context_menu(self, event):
        row = self.tree_sites.identify_row(event.y)
        if row:
            self.tree_sites.selection_set(row)
        try:
            self.site_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.site_menu.grab_release()

    def toggle_sidebar(self):
        if self.store is None:
            self.var_sidebar.set(False)
            return
        shown = str(self.sidebar) in [str(p) for p in self.paned.panes()]
        want = bool(self.var_sidebar.get())
        if want and not shown:
            self.paned.insert(0, self.sidebar, weight=0)
        elif not want and shown:
            self.paned.forget(self.sidebar)
        self.prefs.set("sidebar", want)

    def focus_search(self):
        if self.store is None:
            return
        if not self.var_sidebar.get():
            self.var_sidebar.set(True)
            self.toggle_sidebar()
        self.site_search_entry.focus_set()
        self.site_search_entry.select_range(0, "end")

    def _update_site_label(self):
        if self.store is not None and self.site_id:
            txt = " / ".join(self.store.path_names(self.site_id))
        else:
            txt = " — ".join(x for x in (self.cfg.client, self.cfg.site) if x) or ("Aucun site" if self.store else "")
        if len(txt) > 34:
            txt = "…" + txt[-33:]
        self.lbl_site.configure(text=txt)

    def _refresh_site_tree(self, select: Optional[str] = None):
        tree = getattr(self, "tree_sites", None)
        if tree is None or self.store is None:
            return
        opened = {i for i in self._all_site_items() if tree.item(i, "open")} if tree.get_children() else set()
        sel = select or (tree.selection()[0] if tree.selection() else None)
        tree.delete(*tree.get_children())
        query = self.site_search.get().strip()
        if query:                                            # résultats à plat, avec le chemin complet
            for iid in self.store.search(query):
                it = self.store.get_item(iid)
                tree.insert("", "end", iid=iid, text=("" if it["type"] == "folder" else "• ") + self.store.breadcrumb(iid),
                            tags=("folder",) if it["type"] == "folder" else ())
        else:
            def add(parent_iid, parent_key):
                for it in self.store.children(parent_key):
                    folder = it["type"] == "folder"
                    tag = ("folder",) if folder else (("current",) if it["id"] == self.site_id else ())
                    tree.insert(parent_iid, "end", iid=it["id"], text=("" if folder else "• ") + it["name"],
                                open=(it["id"] in opened) or (folder and self._folder_has(it["id"], self.site_id)), tags=tag)
                    if folder:
                        add(it["id"], it["id"])
            add("", None)
        if sel and tree.exists(sel):
            tree.selection_set(sel)

    def _all_site_items(self, parent: str = "") -> list:
        out = []
        for i in self.tree_sites.get_children(parent):
            out.append(i)
            out += self._all_site_items(i)
        return out

    def _folder_has(self, folder_id: str, site_id: Optional[str]) -> bool:
        return bool(site_id) and (site_id in self.store.descendants(folder_id))

    def _selected_item(self) -> Optional[str]:
        sel = self.tree_sites.selection() if getattr(self, "tree_sites", None) else ()
        return sel[0] if sel else None

    def _on_site_select(self, _event=None):
        iid = self._selected_item()
        if not iid or self.store is None:
            return
        it = self.store.get_item(iid)
        if it is None:
            return
        if it["type"] == "folder":
            self.current_folder = iid
        else:
            self.current_folder = it.get("parent")
            if iid != self.site_id:
                self._switch_site(iid)

    def _persist(self, **_ignored):
        """Mémorise automatiquement les réglages du site courant (le crée au besoin)."""
        if self.store is None:
            return
        try:
            if self.site_id and self.store.get_item(self.site_id):
                self.store.save_site(self.site_id, self.cfg)
            else:
                self.site_id = self.store.create_site(self.cfg, self.current_folder if self.store.is_folder(self.current_folder) else None)
        except (OSError, ValueError, KeyError) as e:
            self._toast(f"Réglages non mémorisés: {e}", "warn", 9000)
            return
        self._refresh_site_tree(select=self.site_id)
        self._update_site_label()

    def _load_site_state(self):
        self._last_visit = self.store.last_snapshot(self.site_id) if self.store and self.site_id else None

    def _sync_option_vars(self):
        self.var_keep_awake.set(self.cfg.keep_awake)
        self.var_write.set(self.cfg.write_enabled)

    def _switch_site(self, iid: str):
        cfg = self.store.site_config(iid)
        if cfg is None:
            self._toast("Impossible de charger ce site (réglages illisibles).", "err")
            return
        self.disconnect()
        self.cfg = cfg
        self.site_id = iid
        self.current_folder = (self.store.get_item(iid) or {}).get("parent")
        self.ip_var.set(self._target_default())
        self._refresh_target_label()
        self._sync_option_vars()
        self._diag_sig = None
        self._load_site_state()
        self._reset_tracker()
        self._update_title()
        self.store.set_last(iid)
        self._refresh_site_tree(select=iid)
        self._update_site_label()
        self._render(None)

    def new_folder(self):
        if self.store is None:
            return
        name = ask_string(self, "Nouveau dossier", "Nom du dossier :")
        if name is None:
            return
        self.create_folder(name)

    def create_folder(self, name: str) -> Optional[str]:
        """Crée un dossier dans le dossier sélectionné (ou à la racine)."""
        try:
            parent = self.current_folder if self.store.is_folder(self.current_folder) else None
            iid = self.store.create_folder(name, parent)
        except ValueError as e:
            self._toast(str(e), "err")
            return None
        self._refresh_site_tree(select=iid)
        return iid

    def new_site(self):
        """Nouveau site dans le dossier sélectionné; le nom du dossier devient le client par défaut."""
        if self.store is None:
            return
        parent = self.current_folder if self.store.is_folder(self.current_folder) else None
        cfg = Config(client=(self.store.get_item(parent) or {}).get("name", "") if parent else "")
        self.disconnect()
        self.cfg = cfg
        self.site_id = None
        self.tracker.reset()
        self._persist()
        self._load_site_state()
        self.ip_var.set("")
        self._refresh_target_label()
        self._sync_option_vars()
        self._update_title()
        self._render(None)
        self.open_client_dialog()

    def rename_selected(self):
        if self.store is None:
            return
        iid = self._selected_item()
        if not iid:
            self._toast("Choisis un dossier ou un site dans la liste.", "info")
            return
        it = self.store.get_item(iid)
        if it["type"] == "site":
            if iid != self.site_id:
                self._switch_site(iid)
            self.open_client_dialog()
            return
        name = ask_string(self, "Renommer le dossier", "Nouveau nom :", it["name"])
        if name:
            try:
                self.store.rename_folder(iid, name)
            except ValueError as e:
                self._toast(str(e), "err")
            self._refresh_site_tree(select=iid)
            self._update_site_label()

    def move_selected(self):
        if self.store is None:
            return
        iid = self._selected_item()
        if not iid:
            self._toast("Choisis un dossier ou un site à déplacer.", "info")
            return
        dest = self._ask_folder(exclude=iid)
        if dest is not False:
            self.move_item(iid, dest)

    def move_item(self, iid: str, dest: Optional[str]):
        try:
            self.store.move(iid, dest)
        except ValueError as e:
            self._toast(str(e), "err")
            return
        self._refresh_site_tree(select=iid)
        self._update_site_label()

    def _ask_folder(self, exclude: str):
        """Fenêtre pour choisir un dossier de destination. Retourne l'id, None (racine) ou False (annulé)."""
        w = tk.Toplevel(self)
        w.title("Déplacer vers…")
        w.geometry("360x400")
        w.transient(self)
        result = {"v": False}
        ttk.Label(w, text=tr("Choisir le dossier de destination :")).pack(anchor="w", padx=12, pady=(12, 4))
        holder = ttk.Frame(w)
        holder.pack(fill="both", expand=True, padx=12)
        tree = ttk.Treeview(holder, show="tree", selectmode="browse")
        tree.pack(fill="both", expand=True)
        tree.insert("", "end", iid="__root__", text=tr("(racine)"), open=True)
        banned = {exclude} | self.store.descendants(exclude)

        def add(parent_iid, key):
            for it in self.store.children(key):
                if it["type"] == "folder" and it["id"] not in banned:
                    tree.insert(parent_iid, "end", iid=it["id"], text=it["name"], open=True)
                    add(it["id"], it["id"])
        add("__root__", None)
        tree.selection_set("__root__")

        def ok():
            sel = tree.selection()
            if sel:
                result["v"] = None if sel[0] == "__root__" else sel[0]
                w.destroy()
        row = ttk.Frame(w, padding=12)
        row.pack(fill="x")
        ttk.Button(row, text=tr("Annuler"), command=w.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(row, text=tr("Déplacer ici"), command=ok).pack(side="right")
        w.bind("<Return>", lambda _e: ok())
        w.bind("<Escape>", lambda _e: w.destroy())
        w.grab_set()
        self.wait_window(w)
        return result["v"]

    def delete_selected(self):
        if self.store is None:
            return
        iid = self._selected_item()
        if not iid:
            self._toast("Choisis un dossier ou un site à supprimer.", "info")
            return
        it = self.store.get_item(iid)
        n = 1 + len(self.store.descendants(iid))
        what = (f"le dossier « {it['name']} » et tout son contenu ({n} éléments)" if it["type"] == "folder" and n > 1
                else f"« {it['name']} »")
        if ask_yes_no(self, "Supprimer", f"Supprimer {what} ?\n\nLes réglages, notes et visites enregistrées seront perdus.",
                      yes="Supprimer", no="Annuler"):
            self.remove_item(iid)

    def remove_item(self, iid: str):
        gone = {iid} | self.store.descendants(iid)
        self.store.delete(iid)
        if self.site_id in gone:
            self.disconnect()
            self.cfg, self.site_id, self._last_visit = Config(), None, None
            self.ip_var.set("")
            self._refresh_target_label()
            self._sync_option_vars()
            self.tracker.reset()
            self._update_title()
            self._render(None)
        self.current_folder = None
        self._refresh_site_tree()
        self._update_site_label()

    def backup_all(self):
        if self.store is None:
            return
        path = filedialog.asksaveasfilename(title=tr("Sauvegarder tous les sites"), defaultextension=".zip",
                                            initialfile=f"sauvegarde_dnet_tool_{datetime.now():%Y%m%d}.zip",
                                            filetypes=[("Sauvegarde complète avec pièces jointes", "*.zip"),
                                                       ("Base seule, sans pièces jointes", "*.json")])
        if path:
            try:
                n = self.store.export_all(path)
                self._toast(f"Sauvegarde créée ({n} sites): {path}", "ok", 9000)
            except OSError as e:
                self._toast(f"Sauvegarde impossible: {e}", "err")

    def open_backups_folder(self):
        if self.store is None:
            return
        folder = self.store.backups_dir
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if hasattr(os, "startfile"):
                os.startfile(str(folder))                     # Windows
            else:
                import subprocess
                subprocess.Popen(["xdg-open", str(folder)])
        except Exception:
            pass
        self._toast(f"Une copie est faite automatiquement chaque jour (14 derniers jours): {folder}. "
                    "Pour restaurer, utilise « Restaurer une sauvegarde… » et choisis un de ces fichiers.", "info", 12000)

    def restore_all(self):
        if self.store is None:
            return
        path = filedialog.askopenfilename(title=tr("Restaurer une sauvegarde"), filetypes=[("Sauvegarde DNET Tool", "*.zip *.json")])
        if path:
            try:
                n = self.store.import_all(path)
            except (OSError, ValueError) as e:
                self._toast(f"Restauration impossible: {e}", "err")
                return
            self._refresh_site_tree()
            self._toast(f"{n} sites restaurés dans un nouveau dossier « Restauré le … ». Rien n'a été écrasé.", "ok", 9000)

    def import_settings(self):
        if self.store is None:
            return
        path = filedialog.askopenfilename(title=tr("Importer les réglages d'un site (fichier .json)"),
                                          filetypes=[("Réglages JSON", "*.json"), ("Tous", "*.*")])
        if not path:
            return
        try:
            cfg = load_config(path)
        except Exception as e:
            self._toast(f"Fichier invalide: {e}", "err")
            return
        self.disconnect()
        self.cfg, self.site_id = cfg, None
        self._persist()                                   # crée un nouveau site avec ces réglages
        self._switch_site(self.site_id)
        self._toast(f"Site « {site_label(cfg)} » importé.", "ok")

    def export_settings(self):
        path = filedialog.asksaveasfilename(title=tr("Exporter les réglages de ce site"), defaultextension=".json",
                                            initialfile=self._default_name("reglages", "json"),
                                            filetypes=[("Réglages JSON", "*.json")])
        if path:
            try:
                save_config(self.cfg, path)
                self._toast(f"Réglages exportés: {path}", "ok")
            except OSError as e:
                self._toast(str(e), "err")

    # ------------------------------------------------------ réglages du site (appliquer + mémoriser)
    def _rebuild_view(self):
        """Refait l'affichage après un changement de noms, de liste de noeuds ou de réglages."""
        if self.vm is not None and self.vm.snap.connected:
            self.vm = build_view(self.vm.snap, self.cfg, self.book)
        self._diag_sig = None
        self._update_title()
        self._render(self.vm)

    def apply_client_settings(self, client: str, site: str, names_text: str, scan_text: str,
                              notes: Optional[str] = None, **conn):
        """Applique et mémorise les réglages saisis. Lève ValueError avec un message clair si une saisie est invalide.
        `conn` (optionnel): comm, plc_ip, cpu_slot, serial_port, baud, parity, df1_crc, scanner, program_scope,
        poll_ms, write_enabled, keep_awake."""
        names, descs = parse_node_entries(names_text)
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
        if "keep_awake" in conn:
            new["keep_awake"] = bool(conn["keep_awake"])
        reconnect = self.poller is not None and any(
            getattr(self.cfg, k) != v for k, v in new.items() if k not in ("write_enabled", "keep_awake"))
        self.cfg.client, self.cfg.site = client.strip(), site.strip()
        self.cfg.noeuds, self.cfg.noeuds_desc, self.cfg.noeuds_scan_list = names, descs, scan
        if notes is not None:
            self.cfg.notes = notes.strip()
        for k, v in new.items():
            setattr(self.cfg, k, v)
        self.ip_var.set("démo" if self.demo else self._target_default())
        self._refresh_target_label()
        self._sync_option_vars()
        self._persist()
        self._rebuild_view()
        if reconnect:                      # les réglages de connexion ont changé: on repart sur les nouveaux
            self.disconnect()
            self.connect()

    def _fill_scan_list(self, entry):
        """Remplit « Noeuds à afficher » avec les noeuds que le scanner voit actuellement."""
        if not (self.vm and self.vm.snap.connected):
            self._toast("Connecte l'automate d'abord: la liste est tirée de ce que le scanner voit.", "info")
            return
        entry.delete(0, "end")
        entry.insert(0, format_scan_list(detected_nodes(self.vm)))

    def open_client_dialog(self, tab: int = 0):
        from .settings import SettingsDialog
        if getattr(self, "client_win", None) is not None and self.client_win.winfo_exists():
            self.client_win.lift()
            self.client_win.select_tab(tab)
            return
        self.client_win = SettingsDialog(self, tab=tab)

    def _target_default(self) -> str:
        return self.cfg.serial_port if self.cfg.is_serial else self.cfg.plc_ip

    def _refresh_target_label(self):
        serial_mode = self.cfg.is_serial and not self.demo
        for w in (self.ip_entry, self.port_combo, self.btn_ports):
            w.pack_forget()
        if serial_mode:
            self.port_combo.pack(side="left")
            self.btn_ports.pack(side="left", padx=(2, 0))
            self._fill_port_list()
        else:
            self.ip_entry.pack(side="left")
        if self.demo:
            self.lbl_target.configure(text=tr("Automate :"))
        elif self.cfg.is_serial:
            self.lbl_target.configure(text=tr("Port série ({baud} bauds) :").format(baud=self.cfg.baud))
        else:
            self.lbl_target.configure(text=tr("Automate (IP) :"))

    def _fill_port_list(self):
        """Ports série détectés, relus à chaque ouverture de la liste (adaptateur USB branché après le démarrage)."""
        self._detected_ports = serial_ports.list_ports()
        self.port_combo.configure(values=serial_ports.labels(self._detected_ports))

    def _on_port_selected(self, _event=None):
        """Garde seulement le nom du port (« COM3 ») dans le champ, la description reste dans la liste."""
        self.ip_var.set(serial_ports.device_from_text(self.ip_var.get()))

    def _refresh_ports_clicked(self):
        self._fill_port_list()
        n = len(self._detected_ports)
        self._toast(f"{n} port{'s' if n > 1 else ''} série détecté{'s' if n > 1 else ''}: "
                    + ", ".join(p.device for p in self._detected_ports) if n else
                    "Aucun port série détecté: brancher l'adaptateur USB-série puis réessayer.", "ok" if n else "warn")

    # ------------------------------------------------------------------ options (menu Options)
    def _on_language(self, code: str):
        """La langue s'applique au prochain démarrage (les menus et onglets sont construits une fois)."""
        self.prefs.set("language", code)
        if code == i18n.language():
            return
        self._set_msg("Langue enregistrée: redémarrer DNET Tool pour l'appliquer. / "
                        "Language saved: restart DNET Tool to apply it.", "ok")

    def _on_option_flash(self):
        self.prefs.set("flash", bool(self.var_flash.get()))

    def _on_option_sound(self):
        self.prefs.set("sound", bool(self.var_sound.get()))

    def _on_option_keep_awake(self):
        self.cfg.keep_awake = bool(self.var_keep_awake.get())
        self._persist()
        if self.poller is not None:
            power.keep_awake(self.cfg.keep_awake)

    def _on_option_write(self):
        self.cfg.write_enabled = bool(self.var_write.get())
        self._persist()
        self._update_footer(self.vm)

    def _on_option_updates(self):
        self.prefs.set("check_updates", bool(self.var_check_updates.get()))

    def edit_company(self):
        """Nom, coordonnées et logo de l'entreprise pour l'en-tête des rapports PDF (valable pour tous les sites)."""
        b = self.prefs.branding()
        dlg = CompanyDialog(self, b["name"], b["contact"], b["logo"])
        self.wait_window(dlg)
        r = dlg.result
        if not r:
            return
        self.prefs.set("company_name", r["name"])
        self.prefs.set("company_contact", r["contact"])
        if r["logo_changed"]:
            try:
                if r["logo"]:
                    self.prefs.set_logo(r["logo"])
                else:
                    self.prefs.clear_logo()
            except ValueError as e:
                self._toast(f"Logo non retenu: {e}", "err", 9000)
                return
        applog.info("Informations de l'entreprise mises à jour")
        self._toast("Informations de l'entreprise enregistrées (rapports PDF).", "ok")

    def _on_option_prereleases(self):
        self.prefs.set("include_prereleases", bool(self.var_prereleases.get()))

    # ---------------------------------------------------------------- connexion
    def toggle_connect(self):
        if self.poller is None:
            self.connect()
        else:
            self.disconnect()

    def connect(self):
        if self.poller is not None:
            return
        if self.source_factory is not None:
            src = self.source_factory(self.cfg)
        elif self.demo:
            src = DemoSource(self.cfg)
        else:
            ip = self.ip_var.get().strip()
            if ip and self.cfg.is_serial:
                ip = serial_ports.device_from_text(ip)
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
        applog.info("Connexion démarrée (%s)", "série " + self.cfg.serial_port if self.cfg.is_serial
                    else f"EtherNet/IP {self.cfg.plc_ip}")
        if self.cfg.keep_awake:
            power.keep_awake(True)                  # surveillance longue: le PC ne se met pas en veille
        self.btn_connect.configure(text=tr("Déconnecter"))
        self.lbl_conn.configure(text=tr("● Connexion en cours…"), foreground=self.pal["warn"])
        self._update_menu_states()

    def disconnect(self):
        if self.poller is not None:
            self.poller.stop()
            self.poller = None
            applog.info("Connexion fermée par l'utilisateur")
        self.ever_connected = False
        self.btn_connect.configure(text=tr("Connecter"))
        self.vm = None
        power.keep_awake(False)
        self._reset_tracker()
        self._render(None)

    def _reset_tracker(self):
        """Repart d'un suivi vide en gardant l'historique de session déjà enregistré pour ce site."""
        prev = self.store.load_session(self.site_id) if self.store is not None and self.site_id else None
        self.tracker.reset(previous=prev)

    def _on_close(self):
        if self._closed:                                    # fermeture déjà faite (double appel sans danger)
            return
        self._closed = True
        if self.poller is not None:
            self.poller.stop()
        power.keep_awake(False)
        self.destroy()

    # --------------------------------------------------------------- file de messages
    def _drain(self):
        if self._closed:
            return
        latest = None
        try:
            while True:
                msg = self.queue.get_nowait()
                if msg[0] == "snapshot":
                    latest = msg[1]
                elif msg[0] == "write":
                    applog.info("Écriture %s: %s", "réussie" if msg[1] else "ÉCHEC", msg[2])
                    self._toast(msg[2], "ok" if msg[1] else "err", 8000)
        except queue.Empty:
            pass
        if latest is not None and self.poller is not None:
            self._on_snapshot(latest)
        self._drain_updates()
        self.after(150, self._drain)

    def _log_connection_state(self, snap: Snapshot):
        key = "ok" if snap.connected else f"err:{snap.error}"
        if key == getattr(self, "_last_conn_key", None):
            return
        self._last_conn_key = key
        if snap.connected:
            applog.info("Automate joint (%s ms, standard %s)",
                        "?" if snap.latency_ms is None else f"{snap.latency_ms:.0f}", snap.std_version)
        else:
            applog.warning("Automate non joignable: %s", snap.error or "raison inconnue")

    def _on_snapshot(self, snap: Snapshot):
        self._log_connection_state(snap)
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
        if new and self.store is not None and self.site_id:
            self.store.append_session(self.site_id, [event_to_dict(e) for e in new])
        appeared = [e for e in new if e.kind == "apparition"]
        for e in new:
            if e.kind in ("apparition", "retour", "scanner"):
                applog.info("Noeud %s: %s", e.node, e.text)
        if appeared:
            nodes = ", ".join(str(e.node) for e in appeared)
            self._toast(f"⚠ Nouvelle faute: noeud {nodes}", "err", 10000)
            if self.var_sound.get():
                self._alert()
            if self.var_flash.get():
                power.flash_taskbar(self.winfo_id())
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
        p = self.pal
        snap = vm.snap if vm else None
        connected = bool(snap and snap.connected)
        lost = bool(vm and vm.stale)                       # connexion perdue après avoir eu des données
        failed = bool(vm and not connected and not vm.stale)   # jamais pu se connecter

        # Barre d'état: connexion
        if connected:
            if snap.std_version is not None:
                ver = f"standard v{snap.std_version}"
            else:
                ver = "standard sans version" if not vm.core_missing else "standard absent"
            self.lbl_conn.configure(text=tr("● Connecté  ·  {ms} ms  ·  {ver}").format(ms=f"{snap.latency_ms:.0f}", ver=ver), foreground=p["ok"])
        elif lost:
            self.lbl_conn.configure(text=tr("● Connexion perdue — reconnexion automatique…"), foreground=p["fault"])
        elif failed:
            self.lbl_conn.configure(text=tr("● Connexion impossible — nouvel essai automatique…"), foreground=p["fault"])
        elif self.poller is None:
            self.lbl_conn.configure(text=tr("● Non connecté"), foreground=p["muted"])

        # Bandeau
        issue = None
        if not vm or failed:
            color, text = p["banner_off"], "NON CONNECTÉ" if self.poller is None else "CONNEXION…"
            sc, sub = tr("Scanner : —"), tr("Nouvel essai en cours…") if failed else ""
        elif lost:
            color, text = p["banner_off"], "HORS LIGNE"
            sc, sub = tr("Scanner : {s} (dernier état connu)").format(s=vm.scanner_label), tr("Données périmées — reconnexion en cours…")
        else:
            fault = bool(vm.any_fault) or bool(vm.faulted)
            if vm.any_fault is None and not vm.faulted:
                color, text = p["banner_off"], "ÉTAT DEVICENET INCONNU"
            elif fault:
                color, text = p["banner_fault"], "DÉFAUT DEVICENET"
            else:
                color, text = p["banner_ok"], "DeviceNet OK"
            sc = tr("Scanner : {s}").format(s=vm.scanner_label)
            nf = len(vm.faulted)
            who = " / ".join(x for x in (self.cfg.client, self.cfg.site) if x)
            sub = (f"{who}  ·  " if who else "") + (f"{nf} noeud{'s' if nf > 1 else ''} en défaut" if nf else "")
            issue = clock_issue(vm)
        for w in (self.banner, self.banner_side, self.lbl_banner, self.lbl_scanner, self.lbl_banner_sub):
            w.configure(bg=color)
        self.lbl_banner.configure(text=text)
        self.lbl_scanner.configure(text=sc)
        self.lbl_banner_sub.configure(text=sub)
        plc = (f"Heure automate : {format_dt(vm.plc_now)}" if vm and vm.plc_now else "")
        self.lbl_plc.configure(text=plc + ("   ⚠ " + issue if issue else ""),
                               foreground=p["warn"] if issue else p["fg"])

        self._render_nodes(vm)
        self._render_map(vm)
        self._render_journal()
        self._render_session()
        self._render_stats(vm)
        self._render_history()
        self._render_diag(vm)
        self._render_scanner(vm)
        self._update_footer(vm)
        self._refresh_detail()

    def _render_nodes(self, vm):
        items = []
        if vm:
            only = bool(self.var_only_faults.get())
            for r in vm.rows:
                if only and r.etat != "faute":
                    continue
                dot = {"ok": "● ", "faute": "● ", "avert": "● ", "info": "● "}.get(r.etat, "○ ")
                items.append((f"n{r.mac}", (
                    dot + tr(ETAT_LABELS.get(r.etat, r.etat)), r.mac, r.nom, r.equip.replace("\n", " "),
                    "—" if r.code is None else r.code, r.info.titre,
                    "—" if r.count is None else r.count,
                    ("heure ? (horloge)" if r.active_event.clock_suspect else format_duration(r.duration))
                    if r.active_event else "—"), (r.etat,)))
        sync_tree(self.tree_nodes, items)
        hint = ""
        if vm and vm.snap.connected and not items:
            hint = ("Aucun noeud en défaut." if self.var_only_faults.get() and vm.rows else
                    "Aucun noeud à afficher (renseigner « Noeuds à afficher » dans les réglages, ou aucun statut ≠ 0).")
        self.lbl_nodes_hint.configure(text=hint)
        if hint:
            self.lbl_nodes_hint.pack(fill="x", pady=(0, 4), before=self.tree_nodes.holder)
        else:
            self.lbl_nodes_hint.pack_forget()

    def _render_journal(self):
        vm = self.vm
        events = vm.events if vm else []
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
        self.lbl_journal_hint.configure(text=hint, foreground=self.pal["warn"])

    def _node_label(self, n: int) -> str:
        nm = self.cfg.node_name(n)
        return f"{n} — {nm}" if nm else str(n)

    def _render_map(self, vm):
        c = self.map_canvas
        p = self.pal
        c.configure(bg=p["field_bg"])
        c.delete("all")
        self._map_rects = []
        if not vm or not vm.snap.connected:
            c.create_text(c.winfo_width() // 2, c.winfo_height() // 2, text=tr("Connecter l'automate pour voir le réseau"),
                          fill=p["muted"], font=("TkDefaultFont", 12))
            return
        W, H = max(c.winfo_width(), 200), max(c.winfo_height(), 160)
        gap = 5
        cw, ch = (W - gap * 9) / 8, (H - gap * 9) / 8
        colors = {"faute": p["fault"], "avert": p["warn"], "info": p["info"], "ok": p["ok"],
                  "absent": p["head_bg"], "scanner": "#3a6ea5"}
        for cell in network_map(vm):
            col, row = cell.mac % 8, cell.mac // 8
            x0, y0 = gap + col * (cw + gap), gap + row * (ch + gap)
            x1, y1 = x0 + cw, y0 + ch
            fill = colors.get(cell.etat, p["head_bg"])
            c.create_rectangle(x0, y0, x1, y1, fill=fill, outline=p["border"])
            fg = p["muted"] if cell.etat == "absent" else "white"
            c.create_text((x0 + x1) / 2, y0 + ch * 0.36, text=("S" if cell.etat == "scanner" else str(cell.mac)),
                          fill=fg, font=("TkDefaultFont", max(9, int(ch * 0.28)), "bold"))
            sub = cell.nom[:12] if cell.nom else (str(cell.code) if cell.code not in (None, 0) and cell.etat == "faute" else "")
            if cell.etat != "absent" and cell.etat != "scanner" and cell.code is not None and cell.etat == "faute" and cell.nom:
                sub = f"{cell.code} · {cell.nom[:9]}"
            if sub:
                c.create_text((x0 + x1) / 2, y0 + ch * 0.74, text=sub, fill=fg, font=("TkDefaultFont", max(8, int(ch * 0.16))))
            if cell.etat == "scanner":
                c.create_text((x0 + x1) / 2, y0 + ch * 0.74, text=f"MAC {cell.mac}", fill=fg,
                              font=("TkDefaultFont", max(8, int(ch * 0.16))))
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
                                "(absent ou hors de la liste « Noeuds à afficher »).", "info")
                return

    # ---------------------------------------------------------------- historique du site
    def _history_enabled(self) -> bool:
        return bool(self.store and self.site_id and self.store.get_item(self.site_id))

    def _render_history(self):
        if not hasattr(self, "tree_history"):
            return
        items, self._history_items = [], {}
        if self._history_enabled():
            rows = []
            for i, e in enumerate(self.store.interventions(self.site_id)):
                atts = e.get("attachments", [])
                tag = f"  [{len(atts)} pièce{'s' if len(atts) > 1 else ''} jointe{'s' if len(atts) > 1 else ''}]" if atts else ""
                detail = e["text"] + ("\n\nPièces jointes: " + ", ".join(a["name"] for a in atts) if atts else "")
                rows.append((e["when"], "Note", e["text"] + tag, f"n{i}", ("info",)))
                self._history_items[f"n{i}"] = ("Note", e["when"], detail, i)
            for i, sn in enumerate(self.store.snapshots(self.site_id)):
                desc = describe_snapshot(sn)
                rows.append((sn["when"], "Visite", desc, f"v{i}", ("ok",)))
                detail = desc
                if sn.get("faulted"):
                    detail += "\n\nNoeuds en défaut: " + ", ".join(
                        f"{f['mac']}" + (f" ({f['nom']})" if f.get("nom") else "") + f" code {f['code']}" for f in sn["faulted"])
                if sn.get("plc_time"):
                    detail += f"\nHeure de l'automate: {sn['plc_time']}"
                self._history_items[f"v{i}"] = ("Visite", sn["when"], detail, i)
            rows.sort(key=lambda r: r[0], reverse=True)
            items = [(iid, (when, typ, txt.replace("\n", " ")), tag) for when, typ, txt, iid, tag in rows]
            self.lbl_history_hint.configure(text=tr("Notes d'intervention et visites de ce site. Une « visite » garde une photo "
                                                 "de l'état et des compteurs: l'onglet Statistiques montre ensuite l'écart."))
        else:
            self.lbl_history_hint.configure(text=tr("Disponible pour un site enregistré (choisir ou créer un site dans le panneau des sites)."))
        sync_tree(self.tree_history, items)

    def _on_history_select(self, _event=None):
        sel = self.tree_history.selection()
        self.txt_history.set(self._history_items.get(sel[0], ("", "", "", 0))[2] if sel else "")

    def _selected_note(self) -> Optional[int]:
        sel = self.tree_history.selection()
        if not sel or sel[0] not in self._history_items or not self._history_enabled():
            return None
        typ, _when, _txt, idx = self._history_items[sel[0]]
        return idx if typ == "Note" else None

    def attach_to_note(self, paths=None):
        """Joint des photos ou des fichiers (schéma, PDF…) à la note sélectionnée."""
        idx = self._selected_note()
        if idx is None:
            self._toast("Sélectionne d'abord une note dans la liste.", "info")
            return
        if paths is None:
            paths = filedialog.askopenfilenames(title=tr("Joindre à la note"), filetypes=[
                ("Photos et fichiers", "*.png *.jpg *.jpeg *.pdf *.txt *.csv *.xlsx *.docx"), ("Tous les fichiers", "*.*")])
        done, errors = 0, []
        for path in paths:
            try:
                self.store.add_attachment(self.site_id, idx, path)
                done += 1
            except (ValueError, OSError) as e:
                errors.append(f"{Path(path).name}: {e}")
        applog.info("Pièces jointes ajoutées: %d, refusées: %d", done, len(errors))
        self._render_history()
        for iid, v in self._history_items.items():
            if v[0] == "Note" and v[3] == idx:
                self.tree_history.selection_set(iid)
        self._on_history_select()
        if errors:
            self._toast("Non jointe: " + " | ".join(errors), "err", 12000)
        elif done:
            self._toast(f"{done} fichier{'s' if done > 1 else ''} joint{'s' if done > 1 else ''} à la note.", "ok")

    def show_attachments_menu(self):
        idx = self._selected_note()
        atts = self.store.interventions(self.site_id)[idx].get("attachments", []) if idx is not None else []
        if not atts:
            self._toast("Cette note n'a pas de pièce jointe." if idx is not None else
                        "Sélectionne d'abord une note dans la liste.", "info")
            return
        m = tk.Menu(self, tearoff=0)
        for att in atts:
            m.add_command(label=tr("Ouvrir {name} ({size})").format(name=att['name'], size=updater.human_size(att.get('size', 0))),
                          command=lambda a=att: self.open_attachment(a))
        m.add_separator()
        for att in atts:
            m.add_command(label=tr("Retirer {name}…").format(name=att['name']), command=lambda a=att, i=idx: self.remove_attachment(i, a))
        m.tk_popup(self.btn_open_attach.winfo_rootx(), self.btn_open_attach.winfo_rooty() + self.btn_open_attach.winfo_height())

    def open_attachment(self, att: dict):
        from .updates import open_folder
        try:
            open_folder(self.store.attachment_path(att))      # ouvre avec le programme associé (Windows: startfile)
        except ValueError as e:
            self._toast(str(e), "err")

    def remove_attachment(self, idx: int, att: dict):
        if ask_yes_no(self, "Retirer la pièce jointe", f"Retirer « {att['name']} » de la note ?\nLe fichier sera supprimé.",
                      yes="Retirer", no="Annuler"):
            self.store.remove_attachment(self.site_id, idx, att["id"])
            self._render_history()

    def add_note(self, text: Optional[str] = None):
        if not self._history_enabled():
            self._toast("Choisis d'abord un site enregistré (panneau des sites).", "info")
            return
        if text is None:
            text = ask_string(self, "Note d'intervention", "Note (ce qui a été vu, mesuré ou fait) :")
        if not text or not text.strip():
            return
        self.store.add_intervention(self.site_id, text)
        self._render_history()
        self._toast("Note ajoutée à l'historique du site.", "ok")

    def save_visit(self, note: Optional[str] = None):
        """Enregistre l'état actuel du réseau (photo) dans l'historique du site."""
        if not self._history_enabled():
            self._toast("Choisis d'abord un site enregistré (panneau des sites).", "info")
            return
        if not self._need_data():
            return
        if note is None:
            note = ask_string(self, "Enregistrer la visite", "Commentaire (facultatif) :") or ""
        snap = make_snapshot(self.vm, note)
        self.store.add_snapshot(self.site_id, snap)
        self._last_visit = snap
        self._render_history()
        self._render_stats(self.vm)
        self._toast("Visite enregistrée. L'onglet Statistiques montrera l'écart depuis ce moment.", "ok", 8000)

    def delete_history_entry(self):
        sel = self.tree_history.selection()
        if not sel or sel[0] not in self._history_items or not self._history_enabled():
            return
        typ, _when, _txt, idx = self._history_items[sel[0]]
        if not ask_yes_no(self, "Supprimer", f"Supprimer cette {'note' if typ == 'Note' else 'visite'} ?",
                          yes="Supprimer", no="Annuler"):
            return
        self.remove_history(typ, idx)

    def remove_history(self, typ: str, idx: int):
        if typ == "Note":
            self.store.delete_intervention(self.site_id, idx)
        else:
            self.store.delete_snapshot(self.site_id, idx)
            self._load_site_state()
        self._render_history()
        self._render_stats(self.vm)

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
        if self.store is not None and self.site_id:
            self.store.clear_session(self.site_id)
        self._render_session()

    def _render_stats(self, vm):
        rows = node_stats(vm) if vm else []
        top = max((r.count or 0 for r in rows), default=0)
        delta = delta_since(vm, self._last_visit) if vm and self._last_visit else {}
        items = [(f"t{r.mac}", (
            r.mac, r.nom, "—" if r.count is None else r.count, (f"{delta[r.mac]:+d}" if delta.get(r.mac) else ""),
            bar(r.count or 0, top), r.events,
            format_duration(r.avg), format_duration(r.total),
            format_dt(r.last_on) if r.last_on else "—"), ("ok",)) for r in rows]
        sync_tree(self.tree_stats, items)
        self._render_trend(vm)

    def _render_trend(self, vm):
        """Histogramme des fautes (par jour ou par heure) et noeuds les plus fréquents sur la même période."""
        occ = fault_occurrences(vm, self.tracker.events)
        mode = self.var_trend.get()
        p = self.pal
        colors = {"bg": p["field_bg"], "fg": p["fg"], "bar": p["info"], "muted": p["muted"], "hot": p["fault"]}
        since = None
        if mode == "heure":
            data = [(f"{h}h", n) for h, n in enumerate(trend_by_hour(occ))]
            title = "Fautes par heure de la journée (tout l'historique disponible)"
        else:
            days = int(mode)
            series = trend_by_day(occ, days)
            jours = ("lun", "mar", "mer", "jeu", "ven", "sam", "dim")
            data = [(d.strftime("%d/%m") if days > 7 else f"{jours[d.weekday()]} {d.day}", n) for d, n in series]
            since = datetime.combine(series[0][0], datetime.min.time())
            title = f"Fautes par jour ({days} derniers jours)"
        self.chart.set(data, title, colors)
        worst = worst_nodes(occ, since)
        names = [f"noeud {m} ({self.cfg.node_name(m)}) ×{n}" for m, n in worst]
        self.lbl_trend.configure(text=("Les plus fréquents: " + ", ".join(names)) if names else
                                 "Les tendances se construisent avec le journal de l'automate et les événements enregistrés pendant "
                                 "les connexions.")

    def _render_diag(self, vm):
        hints = diagnose(vm, session_events=self.tracker.events) if vm else []
        sig = (self.mode,) + tuple((h.level, h.title, h.detail) for h in hints)
        if sig == self._diag_sig:
            return
        self._diag_sig = sig
        p = self.pal
        tb = self.txt_diag.text
        import tkinter.font as tkfont
        bold = tkfont.nametofont("TkDefaultFont").copy()
        bold.configure(weight="bold", size=bold.cget("size") + 1)
        self._diag_font = bold
        for lvl, col in (("err", p["text_fault"]), ("warn", p["warn"]), ("info", p["info"])):
            tb.tag_config(lvl, foreground=col, font=bold)
        self.txt_diag.clear()
        if not hints:
            self.txt_diag.append("Connecter l'automate pour obtenir des pistes de diagnostic.")
        for h in hints:
            self.txt_diag.append("● " + h.title + "\n", h.level)
            self.txt_diag.append("   " + h.detail + "\n\n")
        self.txt_diag.finish()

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
                                tr(SEVERITES.get(ci.severite, ci.severite))), ("ok",)))
        sync_tree(self.tree_codes, items)
        if not items:
            self.txt_code.set("Aucun code ne correspond à la recherche.")

    def _on_code_select(self, _e=None):
        sel = self.tree_codes.selection()
        if not sel or sel[0] not in self._code_items:
            return
        ci = self._code_items[sel[0]]
        label = "0 à 63" if ci.code == 0 else str(ci.code)
        self.txt_code.set(f"Code {label} — {ci.titre}\n\nCause probable : {ci.cause}\n\n"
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
            w = tk.Toplevel(self)
            w.geometry("620x600")
            w.title("Détail du noeud")
            w.transient(self)
            top = ttk.Frame(w, padding=(14, 12, 14, 4))
            top.pack(fill="x")
            self.detail_title = ttk.Label(top, text="", style="Title.TLabel")
            self.detail_title.pack(side="left")
            self.detail_badge = tk.Label(top, text="", fg="white", padx=8, pady=1)
            self.detail_badge.pack(side="left", padx=10)
            name_row = ttk.Frame(w, padding=(14, 4))
            name_row.pack(fill="x")
            ttk.Label(name_row, text=tr("Nom du noeud :")).pack(side="left")
            self.detail_name = ttk.Entry(name_row)
            self.detail_name.pack(side="left", fill="x", expand=True, padx=8)
            ttk.Button(name_row, text=tr("Enregistrer"), command=self._save_node_name).pack(side="left")
            self._detail_name_for = None
            ttk.Label(w, text=tr("Description / équipement :"), padding=(14, 4, 14, 0)).pack(fill="x")
            self.detail_desc = ReadOnlyText(w, height=4, editable=True)
            self.detail_desc.pack(fill="x", padx=14, pady=(2, 8))
            self.detail_txt = ReadOnlyText(w, height=14)
            self.detail_txt.pack(fill="both", expand=True, padx=14, pady=(0, 8))
            row = ttk.Frame(w, padding=(14, 0, 14, 12))
            row.pack(fill="x")
            ttk.Button(row, text=tr("Fermer"), command=w.destroy).pack(side="right")
            w.bind("<Escape>", lambda _e: w.destroy())
            self.detail_win = w
        self._refresh_detail()
        self.detail_win.lift()
        self.detail_win.focus_set()

    def _save_node_name(self):
        mac = self.detail_mac
        if mac is None:
            return
        name = self.detail_name.get().strip()
        desc = self.detail_desc.get().strip()
        for store_dict, val in ((self.cfg.noeuds, name), (self.cfg.noeuds_desc, desc)):
            if val:
                store_dict[str(mac)] = val
            else:
                store_dict.pop(str(mac), None)
        self._detail_name_for = None
        self._persist()
        self._toast(f"Noeud {mac} enregistré." if self.store else
                    f"Noeud {mac} appliqué (mode démo: non mémorisé).", "ok")
        self._rebuild_view()

    def _refresh_detail(self):
        if self.detail_win is None or not self.detail_win.winfo_exists() or self.detail_mac is None:
            return
        if getattr(self, "_detail_name_for", None) != self.detail_mac:      # ne pas écraser la saisie en cours
            self.detail_name.delete(0, "end")
            self.detail_name.insert(0, self.cfg.node_name(self.detail_mac))
            self.detail_desc.set(self.cfg.node_desc(self.detail_mac))
            self._detail_name_for = self.detail_mac
        row = next((r for r in (self.vm.rows if self.vm else []) if r.mac == self.detail_mac), None)
        if row is None:
            return
        p = self.pal
        nm = f" — {row.nom}" if row.nom else ""
        self.detail_win.title(tr("Noeud {mac}{nm}").format(mac=row.mac, nm=nm))
        self.detail_title.configure(text=tr("Noeud {mac}{nm}").format(mac=row.mac, nm=nm))
        col = {"faute": p["fault"], "avert": p["warn"], "info": p["info"], "ok": p["ok"]}.get(row.etat, p["off"])
        self.detail_badge.configure(text=tr(ETAT_LABELS.get(row.etat, row.etat)), bg=col)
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
        past = [e for e in (self.vm.events if self.vm else []) if e.node == row.mac][:5]
        live = [e for e in self.tracker.events if e.node == row.mac][:5]
        if past or live:
            lines += ["", "Historique de ce noeud :"]
            for e in past:
                lines.append(f"  Journal: {format_dt(e.time_on)} → " + ("toujours actif" if e.active else format_dt(e.time_off))
                             + f"  (code {e.code}, {format_duration(e.duration) if e.duration else 'durée inconnue'})")
            for e in live:
                lines.append(f"  Session: {e.when:%Y-%m-%d %H:%M:%S} ({e.source}) {e.text}")
        self.detail_txt.set("\n".join(lines))

    # ------------------------------------------------------------ barre d'état et messages
    def _update_footer(self, vm):
        self._update_menu_states()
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
        p = self.pal
        color = {"ok": p["ok"], "err": p["fault"], "warn": p["warn"]}.get(level, p["fg"])
        self.lbl_msg.configure(text=text, foreground=color)

    def report_callback_exception(self, exc, val, tb):
        """Erreur dans un rappel Tk: au journal (et sur stderr), sans fermer l'application."""
        applog.get_logger().error("Exception dans l'interface", exc_info=(exc, val, tb))
        try:
            self._toast(f"Erreur interne: {exc.__name__}: {val} (voir Aide ▸ Copier les infos de support)", "err", 12000)
        except Exception:
            pass
        super().report_callback_exception(exc, val, tb)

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

    def export_stats(self):
        if not self._need_data():
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile=self._default_name("statistiques", "csv"),
                                            filetypes=[("CSV", "*.csv")])
        if path:
            n = stats_csv(path, self.vm)
            applog.info("Export CSV statistiques (%d noeuds)", n)
            self._toast(f"Statistiques exportées ({n} noeuds): {path}", "ok")

    def export_history(self):
        if self.store is None or not self.site_id:
            self._toast("L'historique n'est disponible que pour un site enregistré.", "warn")
            return
        notes, visits = self.store.interventions(self.site_id), self.store.snapshots(self.site_id)
        if not notes and not visits:
            self._toast("L'historique de ce site est vide.", "warn")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile=self._default_name("historique", "csv"),
                                            filetypes=[("CSV", "*.csv")])
        if path:
            n = history_csv(path, notes, visits)
            applog.info("Export CSV historique (%d lignes)", n)
            self._toast(f"Historique exporté ({n} lignes): {path}", "ok")

    def export_all(self):
        """Tous les CSV disponibles dans un dossier choisi (un fichier par sujet, ouvrables dans Excel)."""
        notes = self.store.interventions(self.site_id) if self.store is not None and self.site_id else []
        visits = self.store.snapshots(self.site_id) if self.store is not None and self.site_id else []
        have_vm = self.vm is not None and (self.vm.snap.connected or self.vm.stale)
        if not (have_vm or self.tracker.events or notes or visits):
            self._toast("Rien à exporter: connecter l'automate ou ajouter de l'historique.", "warn")
            return
        folder = filedialog.askdirectory(title=tr("Dossier où créer les fichiers CSV"))
        if not folder:
            return
        try:
            made = export_all_csv(folder, self.vm if have_vm else None, self.tracker.events, notes, visits,
                                  prefix=f"{datetime.now():%Y%m%d_%H%M}_")
        except OSError as e:
            applog.error("Export CSV complet impossible: %s", e)
            self._toast(f"Export impossible: {e}", "err")
            return
        applog.info("Export CSV complet: %d fichiers", len(made))
        self._toast(f"{len(made)} fichiers CSV créés dans {folder}", "ok", 9000)

    def copy_support_info(self):
        text = applog.support_info(self._support_state())
        self.clipboard_clear()
        self.clipboard_append(text)
        applog.info("Infos de support copiées")
        self._toast("Infos de support copiées: colle-les dans un courriel ou un billet.", "ok", 7000)

    def _support_state(self) -> dict:
        """État technique pour le support: aucun nom de client, de site ni note."""
        c = self.cfg
        st = {
            "Mode": "démonstration" if self.demo else "réel",
            "Installation": "installée" if updater.is_installed_copy() else "portable ou sources",
            "Liaison": f"série {c.serial_port} {c.baud} bauds" if c.is_serial else f"EtherNet/IP {c.plc_ip}, slot {'-' if c.cpu_slot is None else c.cpu_slot}",
            "Scanner": c.scanner, "Intervalle de lecture (ms)": c.poll_ms,
            "Connexion": "ouverte" if self.poller is not None else "fermée",
        }
        snap = self.vm.snap if self.vm else None
        if snap is not None:
            st["Dernier cycle"] = "OK" if snap.connected else f"erreur: {snap.error or 'inconnue'}"
            st["Standard automate"] = snap.std_version if snap.std_version is not None else "non détecté"
        return st

    def open_logs_folder(self):
        folder = applog.log_path().parent if applog.log_path() else None
        if folder is None:
            self._toast("Aucun journal en mode démonstration.", "warn")
            return
        from .updates import open_folder
        open_folder(folder)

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
                pdf_report(path, self.vm, self.store.interventions(self.site_id) if self._history_enabled() else None,
                           branding=self.prefs.branding(), last_visit=self._last_visit,
                           attachments_root=self.store.attachments_dir if self.store is not None else None)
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
        if ask_yes_no(
                self, "Confirmer la remise à zéro",
                "Remettre à zéro les compteurs de fautes de tous les noeuds?\n\n"
                "Ceci écrit DNET_ResetCmd = 1 dans l'automate. Le journal n'est pas effacé.",
                yes="Remettre à zéro", no="Annuler"):
            self.poller.request_write("DNET_ResetCmd", True)
            self._toast("Commande de reset envoyée…", "info")

    # ------------------------------------------------------------ aide, mises à jour, à propos
    UPDATE_MENU_INDEX = 4

    GUIDE_PDF = Path("Standard automate") / "Instructions_installation_automate.pdf"

    def guide_path(self) -> Optional[Path]:
        """Le guide d'installation (PDF) installé à côté de l'exécutable, s'il existe."""
        p = Path(sys.executable).parent / self.GUIDE_PDF
        return p if getattr(sys, "frozen", False) and p.is_file() else None

    def open_guide(self):
        local = self.guide_path()
        try:
            if local is not None and hasattr(os, "startfile"):
                os.startfile(str(local))
                return
        except OSError:
            pass
        # Pas installé (version portable, mode développement): le PDF est dans le paquet « Standard automate » de la release.
        webbrowser.open(f"{REPO_URL}/releases/latest")

    def check_updates_dialog(self):
        from .updates import UpdateDialog
        UpdateDialog(self)

    def show_about(self):
        from .updates import AboutDialog
        AboutDialog(self)

    def _startup_update_check(self):
        if not self._closed:
            self._start_update_thread(silent=True)

    def _start_update_thread(self, silent: bool):
        if not hasattr(self, "update_q"):
            self.update_q: "queue.Queue" = queue.Queue()
        include = bool(self.var_prereleases.get())

        def work():
            try:
                res = self.update_checker(include_prereleases=include)
            except Exception as e:                      # ne jamais faire planter l'application pour ça
                res = updater.UpdateResult("erreur", __version__, error=str(e))
            self.update_q.put((silent, res))
        threading.Thread(target=work, daemon=True, name="dnet-update-check").start()

    def _drain_updates(self):
        q = getattr(self, "update_q", None)
        if q is None:
            return
        try:
            while True:
                silent, res = q.get_nowait()
                self._on_update_result(res, silent)
        except queue.Empty:
            pass

    def _on_update_result(self, res: "updater.UpdateResult", silent: bool):
        self.update_result = res
        applog.info("Vérification des mises à jour: %s%s", res.status,
                    f" ({res.release.tag})" if res.release is not None else "")
        if res.status != "erreur":
            self.prefs.mark_update_checked()
        if res.status == "nouvelle_version" and res.release is not None:
            self.mark_update_available(res.release)
            if silent:
                self._toast(f"Nouvelle version disponible : {res.release.tag}. "
                            "Menu Aide ▸ Rechercher les mises à jour…", "info", 20000)

    def mark_update_available(self, release):
        try:
            self.menu_help.entryconfigure(self.UPDATE_MENU_INDEX, label=tr("● Mise à jour disponible : {tag}…").format(tag=release.tag))
        except tk.TclError:
            pass

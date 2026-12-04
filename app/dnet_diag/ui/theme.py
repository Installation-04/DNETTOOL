"""Thèmes: aspect Windows natif (« vista ») en mode clair, thème sombre facultatif.

Sous Linux (tests, captures d'écran), le thème « clam » reçoit les couleurs classiques de Windows."""
from __future__ import annotations

import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

PALETTES = {
    "clair": {
        "bg": "#f0f0f0", "fg": "#000000", "field_bg": "#ffffff", "sel_bg": "#cce8ff", "sel_fg": "#000000",
        "muted": "#6d6d6d", "border": "#a0a0a0", "head_bg": "#e5e5e5",
        "ok": "#1e8e3e", "fault": "#c62828", "warn": "#c77700", "info": "#1f5fa8", "off": "#7a7a7a",
        "row_fault": "#fbd2d2", "row_warn": "#fdebc8", "row_info": "#dbe8f6", "text_fault": "#a40000",
        "banner_ok": "#2e7d32", "banner_fault": "#c62828", "banner_off": "#6d6d6d",
    },
    "sombre": {
        "bg": "#2b2b2b", "fg": "#e6e6e6", "field_bg": "#1e1e1e", "sel_bg": "#3b5b8a", "sel_fg": "#ffffff",
        "muted": "#9a9a9a", "border": "#555555", "head_bg": "#3a3a3a",
        "ok": "#4caf50", "fault": "#e53935", "warn": "#f0a030", "info": "#5fa8f0", "off": "#777777",
        "row_fault": "#5c2323", "row_warn": "#5a4311", "row_info": "#1f3a57", "text_fault": "#ff8a80",
        "banner_ok": "#2e7d32", "banner_fault": "#c62828", "banner_off": "#555555",
    },
}

IS_WINDOWS = sys.platform.startswith("win")


def _setup_fonts(root):
    if IS_WINDOWS:                                    # police et taille standard de Windows
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont"):
            try:
                tkfont.nametofont(name).configure(family="Segoe UI", size=9)
            except tk.TclError:
                pass
        try:
            tkfont.nametofont("TkFixedFont").configure(family="Consolas", size=9)
        except tk.TclError:
            pass


def apply_theme(root, mode: str = "clair") -> dict:
    """Applique le thème et retourne la palette. mode: 'clair' ou 'sombre'."""
    mode = mode if mode in PALETTES else "clair"
    p = PALETTES[mode]
    st = ttk.Style(root)
    names = st.theme_names()
    native = mode == "clair" and "vista" in names
    st.theme_use("vista" if native else ("clam" if "clam" in names else st.theme_use()))
    _setup_fonts(root)
    base = tkfont.nametofont("TkDefaultFont")
    rowh = max(20, int(base.metrics("linespace") * 1.5))
    root.configure(bg=p["bg"])
    if not native:
        st.configure(".", background=p["bg"], foreground=p["fg"], fieldbackground=p["field_bg"],
                     bordercolor=p["border"], lightcolor=p["bg"], darkcolor=p["border"], troughcolor=p["field_bg"],
                     focuscolor=p["sel_bg"], selectbackground=p["sel_bg"], selectforeground=p["sel_fg"])
        st.configure("TButton", padding=(10, 3))
        st.map("TButton", background=[("active", p["head_bg"]), ("disabled", p["bg"])],
               foreground=[("disabled", p["muted"])])
        st.configure("TEntry", fieldbackground=p["field_bg"], foreground=p["fg"], insertcolor=p["fg"])
        st.configure("TCombobox", fieldbackground=p["field_bg"], foreground=p["fg"], arrowcolor=p["fg"])
        st.map("TCombobox", fieldbackground=[("readonly", p["field_bg"])], foreground=[("readonly", p["fg"])])
        st.configure("TNotebook", background=p["bg"], bordercolor=p["border"])
        st.configure("TNotebook.Tab", padding=(12, 4), background=p["head_bg"], foreground=p["fg"])
        st.map("TNotebook.Tab", background=[("selected", p["field_bg"])], foreground=[("selected", p["fg"])])
        st.configure("TLabelframe", background=p["bg"], bordercolor=p["border"])
        st.configure("TLabelframe.Label", background=p["bg"], foreground=p["fg"])
        st.configure("TCheckbutton", background=p["bg"], foreground=p["fg"])
        st.configure("TRadiobutton", background=p["bg"], foreground=p["fg"])
        st.configure("TScrollbar", background=p["head_bg"], troughcolor=p["field_bg"], bordercolor=p["border"],
                     arrowcolor=p["fg"])
        st.configure("TProgressbar", background=p["info"], troughcolor=p["field_bg"])
        st.configure("TSeparator", background=p["border"])
        st.configure("TPanedwindow", background=p["bg"])
    st.configure("Treeview", rowheight=rowh, background=p["field_bg"], fieldbackground=p["field_bg"],
                 foreground=p["fg"])
    st.map("Treeview", background=[("selected", p["sel_bg"])], foreground=[("selected", p["sel_fg"])])
    head = {"foreground": p["fg"]}
    if not native:
        head["background"] = p["head_bg"]
    st.configure("Treeview.Heading", **head)
    st.configure("Status.TLabel", padding=(6, 2))
    st.configure("Muted.TLabel", foreground=p["muted"])
    st.configure("Title.TLabel", font=(base.cget("family"), base.cget("size") + 3, "bold"))
    root.option_add("*Menu.background", p["bg"])
    root.option_add("*Menu.foreground", p["fg"])
    root.option_add("*Menu.activeBackground", p["sel_bg"])
    root.option_add("*Menu.activeForeground", p["sel_fg"])
    root.option_add("*Text.background", p["field_bg"])
    root.option_add("*Text.foreground", p["fg"])
    root.option_add("*Text.selectBackground", p["sel_bg"])
    root.option_add("*Text.selectForeground", p["sel_fg"])
    root.option_add("*Text.font", "TkDefaultFont")
    root.option_add("*Text.relief", "solid")
    root.option_add("*Text.borderWidth", 1)
    root.option_add("*Text.highlightThickness", 0)
    return p


def configure_row_tags(tree, p: dict):
    tree.tag_configure("faute", background=p["row_fault"], foreground=p["text_fault"])
    tree.tag_configure("avert", background=p["row_warn"])
    tree.tag_configure("info", background=p["row_info"])
    tree.tag_configure("ok")
    tree.tag_configure("inconnu", foreground=p["muted"])
    tree.tag_configure("current", foreground=p["ok"])
    tree.tag_configure("folder", font=tkfont.nametofont("TkDefaultFont").copy())
    f = tkfont.nametofont("TkDefaultFont").copy()
    f.configure(weight="bold")
    tree.tag_configure("folder", font=f)

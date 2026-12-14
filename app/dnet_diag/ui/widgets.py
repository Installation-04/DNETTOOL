"""Petits widgets réutilisables (tkinter/ttk standard)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..i18n import tr
from typing import Optional


def sync_tree(tree: ttk.Treeview, items: list):
    """Met à jour un Treeview sur place (pas de scintillement, sélection conservée).
    items: [(iid, valeurs, tags)]"""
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


def make_tree(parent, columns: list, selectmode: str = "browse", height: Optional[int] = None) -> ttk.Treeview:
    """columns: [(id, titre, largeur, ancrage, stretch)] ; barre de défilement verticale incluse."""
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True)
    kw = {"height": height} if height else {}
    tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings", selectmode=selectmode, **kw)
    for cid, title, width, anchor, stretch in columns:
        tree.heading(cid, text=tr(title))
        tree.column(cid, width=width, anchor=anchor, stretch=stretch, minwidth=40)
    sb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    tree.holder = frame
    return tree


class ReadOnlyText(ttk.Frame):
    """Zone de texte avec défilement. set(texte) remplace le contenu; get() le lit."""

    def __init__(self, parent, height: int = 6, wrap: str = "word", editable: bool = False):
        super().__init__(parent)
        self.text = tk.Text(self, height=height, wrap=wrap, undo=editable)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        self.text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.editable = editable
        if not editable:
            self.text.configure(state="disabled")

    def set(self, content: str):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", content)
        if not self.editable:
            self.text.configure(state="disabled")

    def get(self) -> str:
        return self.text.get("1.0", "end").rstrip("\n")

    def clear(self):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")

    def append(self, content: str, tag: Optional[str] = None):
        """Ajoute du texte (après clear()); appeler finish() ensuite."""
        self.text.insert("end", content, tag) if tag else self.text.insert("end", content)

    def finish(self):
        if not self.editable:
            self.text.configure(state="disabled")


class ScrollFrame(ttk.Frame):
    """Cadre défilant (pour les longues fiches de réglages)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.inner.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")


class BarChart(tk.Canvas):
    """Petit histogramme (barres + étiquettes) qui s'adapte à la largeur. data: [(étiquette, valeur)]."""

    def __init__(self, master, height: int = 130, **kw):
        super().__init__(master, height=height, highlightthickness=0, **kw)
        self.data: list = []
        self.title = ""
        self.colors = {"bg": "#ffffff", "fg": "#000000", "bar": "#1f5fa8", "muted": "#777777", "hot": "#c62828"}
        self.bind("<Configure>", lambda _e: self.redraw())

    def set(self, data, title: str = "", colors: Optional[dict] = None):
        self.data, self.title = list(data), title
        if colors:
            self.colors.update(colors)
        self.redraw()

    def redraw(self):
        self.delete("all")
        c = self.colors
        self.configure(bg=c["bg"])
        w, h = max(self.winfo_width(), 200), max(self.winfo_height(), 60)
        self.create_text(8, 8, text=self.title, anchor="nw", fill=c["fg"])
        if not self.data:
            return
        top, bottom, left = 28, h - 18, 30
        peak = max((v for _l, v in self.data), default=0)
        self.create_line(left, bottom, w - 8, bottom, fill=c["muted"])
        if peak <= 0:
            self.create_text(w // 2, (top + bottom) // 2, text=tr("Aucune faute sur cette période."), fill=c["muted"])
            return
        slot = (w - 8 - left) / len(self.data)
        bw = max(3, slot * 0.7)
        for i, (label, value) in enumerate(self.data):
            x0 = left + i * slot + (slot - bw) / 2
            bh = (bottom - top) * value / peak
            if value:
                self.create_rectangle(x0, bottom - bh, x0 + bw, bottom, fill=c["hot"] if value == peak else c["bar"], width=0)
                self.create_text(x0 + bw / 2, bottom - bh - 2, text=str(value), anchor="s", fill=c["fg"],
                                 font=("TkDefaultFont", 8))
            if len(self.data) <= 12 or i % 3 == 0 or i == len(self.data) - 1:
                self.create_text(x0 + bw / 2, bottom + 2, text=str(label), anchor="n", fill=c["muted"],
                                 font=("TkDefaultFont", 8))
        self.create_text(left - 4, top, text=str(peak), anchor="e", fill=c["muted"], font=("TkDefaultFont", 8))
        self.create_text(left - 4, bottom, text="0", anchor="e", fill=c["muted"], font=("TkDefaultFont", 8))


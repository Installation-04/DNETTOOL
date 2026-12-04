"""Petits widgets réutilisables (tkinter/ttk standard)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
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
        tree.heading(cid, text=title)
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

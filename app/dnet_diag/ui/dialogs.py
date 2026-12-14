"""Boîtes de dialogue en français (celles de Windows/Tk suivent la langue du système: « Yes/No », « Cancel »).
Modales, au clavier: Entrée valide, Échap annule."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..i18n import tr
from typing import Optional


class _Base(tk.Toplevel):
    _cancel_value = None

    def __init__(self, parent, title: str, width: int = 440):
        super().__init__(parent)
        self.withdraw()
        self.title(title)
        self.result = self._cancel_value
        self.resizable(False, False)
        self._width = width
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda _e: self._cancel())
        self.body = ttk.Frame(self, padding=(16, 14, 16, 8))
        self.body.pack(fill="both", expand=True)
        self.buttons = ttk.Frame(self, padding=(12, 4, 12, 12))
        self.buttons.pack(fill="x")

    def _finish(self, parent, focus=None):
        """Centre sur la fenêtre principale et rend modale."""
        self.update_idletasks()
        h = self.winfo_reqheight()
        try:
            x = parent.winfo_rootx() + (parent.winfo_width() - self._width) // 2
            y = parent.winfo_rooty() + (parent.winfo_height() - h) // 3
            self.geometry(f"{self._width}x{h}+{max(x, 0)}+{max(y, 0)}")
        except tk.TclError:
            self.geometry(f"{self._width}x{h}")
        self.transient(parent)
        self.deiconify()
        try:
            self.grab_set()
        except tk.TclError:
            pass
        self.lift()
        (focus or self).focus_force()

    def _cancel(self):
        self.result = self._cancel_value
        self.destroy()


class YesNoDialog(_Base):
    _cancel_value = False

    def __init__(self, parent, title: str, message: str, yes: str = "Oui", no: str = "Non",
                 default_no: bool = True):
        super().__init__(parent, title)
        ttk.Label(self.body, text=message, justify="left", wraplength=self._width - 40).pack(anchor="w")
        self.btn_no = ttk.Button(self.buttons, text=no, command=self._cancel)
        self.btn_yes = ttk.Button(self.buttons, text=yes, command=self._yes)
        self.btn_no.pack(side="right", padx=(6, 0))
        self.btn_yes.pack(side="right")
        default = self.btn_no if default_no else self.btn_yes
        self.bind("<Return>", lambda _e: default.invoke())
        self._finish(parent, focus=default)

    def _yes(self):
        self.result = True
        self.destroy()


class StringDialog(_Base):
    _cancel_value = None

    def __init__(self, parent, title: str, prompt: str, initial: str = "", ok: str = "OK", cancel: str = "Annuler"):
        super().__init__(parent, title, width=500)
        ttk.Label(self.body, text=prompt, justify="left", wraplength=self._width - 40).pack(anchor="w")
        self.entry = ttk.Entry(self.body)
        self.entry.pack(fill="x", pady=(8, 0))
        self.entry.insert(0, initial)
        self.btn_cancel = ttk.Button(self.buttons, text=cancel, command=self._cancel)
        self.btn_ok = ttk.Button(self.buttons, text=ok, command=self._ok)
        self.btn_cancel.pack(side="right", padx=(6, 0))
        self.btn_ok.pack(side="right")
        self.bind("<Return>", lambda _e: self._ok())
        self._finish(parent, focus=self.entry)
        self.entry.select_range(0, "end")

    def _ok(self):
        self.result = self.entry.get()
        self.destroy()


class InfoDialog(_Base):
    """Message d'information avec un seul bouton."""
    _cancel_value = None

    def __init__(self, parent, title: str, message: str, button: str = "OK"):
        super().__init__(parent, title, width=480)
        ttk.Label(self.body, text=message, justify="left", wraplength=self._width - 40).pack(anchor="w")
        self.btn_ok = ttk.Button(self.buttons, text=button, command=self.destroy)
        self.btn_ok.pack(side="right")
        self.bind("<Return>", lambda _e: self.destroy())
        self._finish(parent, focus=self.btn_ok)


def ask_yes_no(parent, title: str, message: str, default_no: bool = True, danger: bool = False,
               yes: str = "Oui", no: str = "Non") -> bool:
    dlg = YesNoDialog(parent, title, message, yes=yes, no=no, default_no=default_no)
    parent.wait_window(dlg)
    return bool(dlg.result)


def ask_string(parent, title: str, prompt: str, initial: str = "") -> Optional[str]:
    """Retourne le texte saisi, ou None si annulé."""
    dlg = StringDialog(parent, title, prompt, initial)
    parent.wait_window(dlg)
    return dlg.result


def show_info(parent, title: str, message: str):
    parent.wait_window(InfoDialog(parent, title, message))


class CompanyDialog(_Base):
    """« Mon entreprise »: nom, coordonnées et logo imprimés sur les rapports PDF. result = dict ou None."""
    _cancel_value = None

    def __init__(self, parent, name: str = "", contact: str = "", logo: str = ""):
        super().__init__(parent, "Mon entreprise (rapports PDF)", width=520)
        self.logo = logo
        self.logo_changed = False
        ttk.Label(self.body, text=tr("Ces informations apparaissent en haut et en bas des rapports PDF."),
                  wraplength=self._width - 40).pack(anchor="w")
        ttk.Label(self.body, text=tr("Nom de l'entreprise")).pack(anchor="w", pady=(10, 0))
        self.name = ttk.Entry(self.body)
        self.name.pack(fill="x")
        self.name.insert(0, name)
        ttk.Label(self.body, text=tr("Coordonnées (adresse, téléphone, courriel)")).pack(anchor="w", pady=(8, 0))
        self.contact = tk.Text(self.body, height=4, width=40, wrap="word", relief="solid", borderwidth=1)
        self.contact.pack(fill="x")
        self.contact.insert("1.0", contact)
        row = ttk.Frame(self.body)
        row.pack(fill="x", pady=(8, 0))
        ttk.Label(row, text=tr("Logo")).pack(side="left")
        self.lbl_logo = ttk.Label(row, text=self._logo_text(), foreground="#666666")
        self.lbl_logo.pack(side="left", padx=8)
        self.btn_clear = ttk.Button(row, text=tr("Retirer"), command=self._clear_logo)
        self.btn_clear.pack(side="right")
        self.btn_pick = ttk.Button(row, text=tr("Choisir…"), command=self._pick)
        self.btn_pick.pack(side="right", padx=(0, 6))
        self.error = ttk.Label(self.body, text="", foreground="#b00020", wraplength=self._width - 40)
        self.error.pack(anchor="w", pady=(6, 0))
        ttk.Button(self.buttons, text=tr("Annuler"), command=self._cancel).pack(side="right", padx=(6, 0))
        self.btn_ok = ttk.Button(self.buttons, text=tr("OK"), command=self._ok)
        self.btn_ok.pack(side="right")
        self._finish(parent, focus=self.name)

    def _logo_text(self):
        from pathlib import Path
        return Path(self.logo).name if self.logo else "(aucun)"

    def _pick(self):
        from tkinter import filedialog
        path = filedialog.askopenfilename(parent=self, title=tr("Choisir le logo"),
                                          filetypes=[("Images PNG ou JPEG", "*.png *.jpg *.jpeg")])
        if path:
            self.set_picked_logo(path)

    def set_picked_logo(self, path: str):
        self.logo, self.logo_changed = path, True
        self.lbl_logo.configure(text=self._logo_text())

    def _clear_logo(self):
        self.logo, self.logo_changed = "", True
        self.lbl_logo.configure(text=self._logo_text())

    def _ok(self):
        self.result = {"name": self.name.get().strip(), "contact": self.contact.get("1.0", "end").strip(),
                       "logo": self.logo, "logo_changed": self.logo_changed}
        self.destroy()


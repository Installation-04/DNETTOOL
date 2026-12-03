"""Boîtes de dialogue en français (les boîtes standard de Windows/Tk suivent la langue du système:
« Yes/No », « Cancel »…). Modales, au clavier: Entrée valide, Échap annule."""
from __future__ import annotations

from typing import Optional

import customtkinter as ctk

FONT = "Segoe UI"


class _Base(ctk.CTkToplevel):
    def __init__(self, parent, title: str, width: int = 460):
        super().__init__(parent)
        self.title(title)
        self.result = None
        self.resizable(False, False)
        self.columnconfigure(0, weight=1)
        self._width = width
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda _e: self._cancel())

    def _finish(self, parent):
        """Centre la fenêtre sur la fenêtre principale et la rend modale."""
        self.update_idletasks()
        h = self.winfo_reqheight()
        try:
            x = parent.winfo_rootx() + (parent.winfo_width() - self._width) // 2
            y = parent.winfo_rooty() + (parent.winfo_height() - h) // 3
            self.geometry(f"{self._width}x{h}+{max(x, 0)}+{max(y, 0)}")
        except Exception:
            self.geometry(f"{self._width}x{h}")
        self.transient(parent)
        try:
            self.grab_set()
        except Exception:
            pass
        self.lift()
        self.focus_force()

    def _cancel(self):
        self.result = self._cancel_value
        self.destroy()


class YesNoDialog(_Base):
    _cancel_value = False

    def __init__(self, parent, title: str, message: str, yes: str = "Oui", no: str = "Non",
                 default_no: bool = True, danger: bool = False):
        super().__init__(parent, title)
        ctk.CTkLabel(self, text=message, font=(FONT, 14), justify="left", anchor="w",
                     wraplength=self._width - 50).grid(row=0, column=0, sticky="ew", padx=24, pady=(22, 12))
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.grid(row=1, column=0, sticky="e", padx=20, pady=(0, 18))
        self.btn_no = ctk.CTkButton(row, text=no, width=100, font=(FONT, 13, "bold"), fg_color="gray40",
                                    hover_color="gray30", command=self._cancel)
        self.btn_yes = ctk.CTkButton(row, text=yes, width=100, font=(FONT, 13, "bold"),
                                     fg_color="#8d3b3b" if danger else None,
                                     hover_color="#a84a4a" if danger else None, command=self._yes)
        self.btn_no.pack(side="left", padx=6)
        self.btn_yes.pack(side="left", padx=6)
        (self.btn_no if default_no else self.btn_yes).focus_set()
        self.bind("<Return>", lambda _e: (self._cancel() if default_no else self._yes()))
        self._finish(parent)

    def _yes(self):
        self.result = True
        self.destroy()


class StringDialog(_Base):
    _cancel_value = None

    def __init__(self, parent, title: str, prompt: str, initial: str = "", ok: str = "OK", cancel: str = "Annuler"):
        super().__init__(parent, title, width=520)
        ctk.CTkLabel(self, text=prompt, font=(FONT, 14), justify="left", anchor="w",
                     wraplength=self._width - 50).grid(row=0, column=0, sticky="ew", padx=24, pady=(22, 8))
        self.entry = ctk.CTkEntry(self, font=(FONT, 14))
        self.entry.grid(row=1, column=0, sticky="ew", padx=24)
        self.entry.insert(0, initial)
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.grid(row=2, column=0, sticky="e", padx=20, pady=(14, 18))
        self.btn_cancel = ctk.CTkButton(row, text=cancel, width=100, font=(FONT, 13), fg_color="gray40",
                                        hover_color="gray30", command=self._cancel)
        self.btn_ok = ctk.CTkButton(row, text=ok, width=100, font=(FONT, 13, "bold"), command=self._ok)
        self.btn_cancel.pack(side="left", padx=6)
        self.btn_ok.pack(side="left", padx=6)
        self.bind("<Return>", lambda _e: self._ok())
        self._finish(parent)
        self.after(50, self.entry.focus_set)

    def _ok(self):
        self.result = self.entry.get()
        self.destroy()


def ask_yes_no(parent, title: str, message: str, default_no: bool = True, danger: bool = False,
               yes: str = "Oui", no: str = "Non") -> bool:
    dlg = YesNoDialog(parent, title, message, yes=yes, no=no, default_no=default_no, danger=danger)
    parent.wait_window(dlg)
    return bool(dlg.result)


def ask_string(parent, title: str, prompt: str, initial: str = "") -> Optional[str]:
    """Retourne le texte saisi, ou None si annulé."""
    dlg = StringDialog(parent, title, prompt, initial)
    parent.wait_window(dlg)
    return dlg.result

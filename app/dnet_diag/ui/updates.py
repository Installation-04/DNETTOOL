"""Fenêtres « Rechercher les mises à jour » et « À propos »."""
from __future__ import annotations

import os
import platform
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import ttk

from .. import APP_NAME, REPO_URL, __version__, updater
from ..i18n import tr
from ..profiles import app_data_dir
from ..resources import asset_path
from .dialogs import ask_yes_no
from .widgets import ReadOnlyText


def open_folder(path):
    try:
        if hasattr(os, "startfile"):
            os.startfile(str(path))                                  # Windows
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception:
        pass


class UpdateDialog(tk.Toplevel):
    """Vérifie la dernière version sur GitHub; télécharge, vérifie (SHA-256) et lance l'installateur."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Mises à jour")
        self.geometry("560x470")
        self.minsize(520, 420)
        self.transient(app)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", lambda _e: self._close())
        self.q: "queue.Queue" = queue.Queue()
        self.cancel = threading.Event()
        self.release = None
        self.downloaded = None
        self._closed = False
        self._busy = False

        top = ttk.Frame(self, padding=(14, 12, 14, 4))
        top.pack(fill="x")
        ttk.Label(top, text=tr("{app} — version installée : {v}").format(app=APP_NAME, v=__version__), style="Title.TLabel").pack(anchor="w")
        self.lbl_status = ttk.Label(top, text=tr("Vérification en cours…"), wraplength=520, justify="left")
        self.lbl_status.pack(anchor="w", pady=(8, 4))
        self.pb = ttk.Progressbar(top, mode="indeterminate")
        self.pb.pack(fill="x")
        self.pb.start(12)
        self.lbl_notes = ttk.Label(self, text="", padding=(14, 6, 14, 0))
        self.notes = ReadOnlyText(self, height=10)
        self.btns = ttk.Frame(self, padding=(14, 8, 14, 12))
        self.btns.pack(side="bottom", fill="x")
        self.btn_close = ttk.Button(self.btns, text=tr("Fermer"), command=self._close)
        self.btn_close.pack(side="right")
        self.btn_github = ttk.Button(self.btns, text=tr("Voir sur GitHub"),
                                     command=lambda: webbrowser.open(self.release.url if self.release else f"{REPO_URL}/releases"))
        self.btn_retry = ttk.Button(self.btns, text=tr("Réessayer"), command=self.start_check)
        self.btn_download = ttk.Button(self.btns, text=tr("Télécharger"), command=self.start_download)
        self.btn_install = ttk.Button(self.btns, text=tr("Installer maintenant"), command=self.install_now)
        self.btn_folder = ttk.Button(self.btns, text=tr("Ouvrir le dossier"), command=self.open_download_folder)
        self.btn_cancel_dl = ttk.Button(self.btns, text=tr("Annuler le téléchargement"), command=self.cancel.set)
        self.lift()
        self.start_check()
        self.after(100, self._poll)

    # --------------------------------------------------------------------- helpers
    def _show_buttons(self, *buttons):
        for b in (self.btn_github, self.btn_retry, self.btn_download, self.btn_install, self.btn_folder, self.btn_cancel_dl):
            b.pack_forget()
        for b in buttons:
            b.pack(side="left", padx=(0, 6))

    def _close(self):
        self._closed = True
        self.cancel.set()
        self.destroy()

    # ------------------------------------------------------------------ vérification
    def start_check(self):
        self.lbl_status.configure(text=tr("Vérification en cours…"))
        self.pb.configure(mode="indeterminate")
        self.pb.start(12)
        self._show_buttons()
        include = bool(self.app.var_prereleases.get())

        def work():
            try:
                res = self.app.update_checker(include_prereleases=include)
            except Exception as e:
                res = updater.UpdateResult("erreur", __version__, error=str(e))
            self.q.put(("check", res))
        threading.Thread(target=work, daemon=True, name="dnet-update-dialog").start()

    def _on_check(self, res):
        self.pb.stop()
        self.pb.configure(mode="determinate", value=0)
        self.app.update_result = res
        if res.status == "erreur":
            self.lbl_status.configure(text=tr("Impossible de vérifier les mises à jour.\n{err}").format(err=res.error))
            self._show_buttons(self.btn_retry, self.btn_github)
            return
        self.app.prefs.mark_update_checked()
        rel = res.release
        self.release = rel
        if res.status == "a_jour":
            last = tr(" (dernière version publiée : {tag})").format(tag=rel.tag) if rel else ""
            self.lbl_status.configure(text=tr("Vous utilisez la dernière version de {app}.{last}").format(app=APP_NAME, last=last))
            self._show_buttons(self.btn_github) if rel else self._show_buttons()
            return
        self.app.mark_update_available(rel)
        asset = rel.exe_asset()
        size = f", {updater.human_size(asset.size)}" if asset and asset.size else ""
        date = tr(" — publiée le {d}").format(d=rel.published[:10]) if rel.published else ""
        kind = tr(" (préversion)") if rel.prerelease else ""
        self.lbl_status.configure(text=tr("Une nouvelle version est disponible : {tag}{kind}{date}{size}.").format(tag=rel.tag, kind=kind, date=date, size=size))
        self.lbl_notes.configure(text=tr("Nouveautés de cette version :"))
        self.lbl_notes.pack(fill="x", before=self.btns)
        self.notes.pack(fill="both", expand=True, padx=14, pady=(2, 0), before=self.btns)
        self.notes.set(rel.body.strip() or "(pas de notes de version)")
        if asset is None:
            self.lbl_status.configure(text=self.lbl_status.cget("text") + "\nAucun fichier Windows à télécharger dans cette release.")
            self._show_buttons(self.btn_github)
        else:
            self._show_buttons(self.btn_download, self.btn_github)

    # ----------------------------------------------------------------- téléchargement
    def start_download(self):
        if self._busy or self.release is None:
            return
        asset = self.release.exe_asset()
        sums = self.release.sums_asset()
        if asset is None:
            return
        self._busy = True
        self.cancel.clear()
        self.pb.configure(mode="determinate", value=0, maximum=100)
        self.lbl_status.configure(text=tr("Téléchargement de {name}…").format(name=asset.name))
        self._show_buttons(self.btn_cancel_dl)
        dest = updater.downloads_dir() / asset.name

        def work():
            try:
                last = [0.0]

                def prog(done, total):
                    now = time.monotonic()
                    if now - last[0] > 0.1 or done == total:
                        last[0] = now
                        self.q.put(("progress", done, total))
                updater.download_file(asset.url, dest, progress=prog, cancel=self.cancel)
                if sums is None:
                    raise updater.UpdateError("Fichier de contrôle SHA256SUMS.txt absent de la release: "
                                              "le téléchargement ne peut pas être vérifié.")
                ok = updater.verify_download(dest, asset.name, updater.fetch_text(sums.url))
                if not ok:
                    dest.unlink(missing_ok=True)
                    raise updater.UpdateError("La somme de contrôle SHA-256 ne correspond pas: le fichier a été supprimé. "
                                              "Réessaie, ou télécharge-le depuis GitHub.")
                self.q.put(("downloaded", dest))
            except updater.UpdateCancelled:
                self.q.put(("cancelled",))
            except updater.UpdateError as e:
                self.q.put(("error", str(e)))
            except Exception as e:
                self.q.put(("error", f"{type(e).__name__}: {e}"))
        threading.Thread(target=work, daemon=True, name="dnet-download").start()

    def _poll(self):
        if self._closed:
            return
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "check":
                    self._on_check(msg[1])
                elif kind == "progress":
                    done, total = msg[1], msg[2]
                    if total:
                        self.pb.configure(value=100 * done / total)
                        self.lbl_status.configure(
                            text=tr("Téléchargement… {done} sur {total}").format(done=updater.human_size(done), total=updater.human_size(total)))
                elif kind == "downloaded":
                    self._busy = False
                    self.downloaded = msg[1]
                    self.pb.configure(value=100)
                    self.lbl_status.configure(
                        text=tr("Téléchargé et vérifié (somme SHA-256 correcte) :\n{path}").format(path=self.downloaded))
                    is_setup = "setup" in self.downloaded.name.lower()
                    self._show_buttons(*( (self.btn_install,) if is_setup else () ), self.btn_folder)
                elif kind == "cancelled":
                    self._busy = False
                    self.pb.configure(value=0)
                    self.lbl_status.configure(text=tr("Téléchargement annulé."))
                    self._show_buttons(self.btn_download, self.btn_github)
                elif kind == "error":
                    self._busy = False
                    self.pb.configure(value=0)
                    self.lbl_status.configure(text=tr("Échec : {err}").format(err=msg[1]))
                    self._show_buttons(self.btn_download, self.btn_github)
        except queue.Empty:
            pass
        self.after(100, self._poll)

    # ----------------------------------------------------------------------- installation
    def open_download_folder(self):
        if self.downloaded:
            open_folder(self.downloaded.parent)

    def install_now(self):
        if not self.downloaded:
            return
        installed = updater.is_installed_copy()
        msg = ("L'installateur va fermer " + APP_NAME + ", installer la nouvelle version, puis la relancer.\n\n"
               "Les sites, réglages et historiques sont conservés." if installed else
               "L'assistant d'installation va s'ouvrir et " + APP_NAME + " va se fermer.\n\n"
               "Les sites, réglages et historiques sont conservés.")
        if not ask_yes_no(self, "Installer la mise à jour", msg, yes="Installer", no="Annuler", default_no=False):
            return
        try:
            updater.run_installer(self.downloaded, silent=installed)
        except OSError as e:
            self.lbl_status.configure(text=tr("Impossible de lancer l'installateur : {e}").format(e=e))
            return
        self._closed = True
        self.destroy()
        self.app._on_close()


class AboutDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title(tr("À propos de {app}").format(app=APP_NAME))
        self.geometry("520x380")
        self.resizable(False, False)
        self.transient(app)
        self.bind("<Escape>", lambda _e: self.destroy())
        body = ttk.Frame(self, padding=16)
        body.pack(fill="both", expand=True)
        png = asset_path("dnet_tool.png")
        if png:
            try:
                self._img = tk.PhotoImage(file=str(png)).subsample(3, 3)
                ttk.Label(body, image=self._img).grid(row=0, column=0, rowspan=4, sticky="n", padx=(0, 14))
            except tk.TclError:
                pass
        ttk.Label(body, text=APP_NAME, style="Title.TLabel").grid(row=0, column=1, sticky="w")
        ttk.Label(body, text=tr("Version {v}").format(v=__version__)).grid(row=1, column=1, sticky="w")
        ttk.Label(body, text=tr("Diagnostic DeviceNet pour automates Logix\n(scanner 1769-SDN/B), par EtherNet/IP ou série DF1."),
                  justify="left").grid(row=2, column=1, sticky="w", pady=(6, 0))
        link = ttk.Label(body, text=REPO_URL, foreground="#1f5fa8", cursor="hand2")
        link.grid(row=3, column=1, sticky="w", pady=(6, 0))
        link.bind("<Button-1>", lambda _e: webbrowser.open(REPO_URL))
        ttk.Label(body, text=tr("Licence MIT — © Les contributeurs de DNET Tool"), style="Muted.TLabel").grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(12, 4))
        self.info = ReadOnlyText(body, height=6)
        self.info.grid(row=5, column=0, columnspan=2, sticky="nsew")
        body.rowconfigure(5, weight=1)
        body.columnconfigure(1, weight=1)
        self.info.set(self.system_info())
        btns = ttk.Frame(self, padding=(16, 0, 16, 14))
        btns.pack(fill="x")
        ttk.Button(btns, text=tr("Fermer"), command=self.destroy).pack(side="right")
        ttk.Button(btns, text=tr("Copier les informations"), command=self.copy_info).pack(side="right", padx=6)
        ttk.Button(btns, text=tr("Dossier des données"), command=lambda: open_folder(app_data_dir())).pack(side="right")
        self.lift()

    def system_info(self) -> str:
        kind = ("version installée" if updater.is_installed_copy() else
                "version portable" if getattr(sys, "frozen", False) else "exécution depuis les sources")
        return "\n".join([
            f"{APP_NAME} {__version__} ({kind})",
            f"Python {platform.python_version()} · Tk {self.tk.call('info', 'patchlevel')}",
            f"Système : {platform.system()} {platform.release()} ({platform.machine()})",
            f"Données : {app_data_dir()}",
        ])

    def copy_info(self):
        self.clipboard_clear()
        self.clipboard_append(self.system_info())

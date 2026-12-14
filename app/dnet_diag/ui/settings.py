"""Fenêtre « Réglages du site » (feuille de propriétés à onglets, comme les outils Windows classiques)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .. import serial_ports
from ..i18n import tr
from ..config import format_node_entries, format_scan_list
from .widgets import ReadOnlyText

BAUDS = ["1200", "2400", "4800", "9600", "19200", "38400", "57600", "115200"]


class SettingsDialog(tk.Toplevel):
    def __init__(self, app, tab: int = 0):
        super().__init__(app)
        self.app = app
        c = app.cfg
        self.title("Réglages du site")
        self.geometry("660x600")
        self.minsize(600, 520)
        self.transient(app)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda _e: self.destroy())

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=10, pady=(10, 4))

        # ---- Général
        g = ttk.Frame(self.nb, padding=14)
        self.nb.add(g, text=tr("Général"))
        g.columnconfigure(1, weight=1)
        ttk.Label(g, text=tr("Client :")).grid(row=0, column=0, sticky="w", pady=4)
        self.e_client = ttk.Entry(g)
        self.e_client.grid(row=0, column=1, sticky="ew", pady=4)
        self.e_client.insert(0, c.client)
        ttk.Label(g, text=tr("Site / ligne :")).grid(row=1, column=0, sticky="w", pady=4)
        self.e_site = ttk.Entry(g)
        self.e_site.grid(row=1, column=1, sticky="ew", pady=4)
        self.e_site.insert(0, c.site)
        ttk.Label(g, text=tr("Notes du site :")).grid(row=2, column=0, sticky="nw", pady=(10, 4))
        self.t_notes = ReadOnlyText(g, height=10, editable=True)
        self.t_notes.grid(row=2, column=1, sticky="nsew", pady=(10, 4))
        self.t_notes.set(c.notes)
        g.rowconfigure(2, weight=1)
        ttk.Label(g, text=tr("Local, contacts, particularités du réseau… Ces notes sont imprimées dans le rapport PDF."),
                  style="Muted.TLabel", wraplength=480).grid(row=3, column=1, sticky="w")

        # ---- Connexion
        k = ttk.Frame(self.nb, padding=14)
        self.nb.add(k, text=tr("Connexion"))
        k.columnconfigure(1, weight=1)
        ttk.Label(k, text=tr("Type :")).grid(row=0, column=0, sticky="w", pady=4)
        self.var_comm = tk.StringVar(self, "serial" if c.is_serial else "ethernet")
        trow = ttk.Frame(k)
        trow.grid(row=0, column=1, sticky="w")
        ttk.Radiobutton(trow, text=tr("Ethernet (EtherNet/IP)"), variable=self.var_comm, value="ethernet").pack(side="left")
        ttk.Radiobutton(trow, text=tr("Série (RS-232, DF1)"), variable=self.var_comm, value="serial").pack(side="left", padx=16)
        eth = ttk.LabelFrame(k, text=tr("Ethernet"), padding=8)
        eth.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 4))
        eth.columnconfigure(1, weight=1)
        ttk.Label(eth, text=tr("Adresse IP :")).grid(row=0, column=0, sticky="w", pady=3)
        self.e_ip = ttk.Entry(eth)
        self.e_ip.grid(row=0, column=1, sticky="ew", pady=3)
        self.e_ip.insert(0, c.plc_ip)
        ttk.Label(eth, text=tr("Slot de la CPU :")).grid(row=1, column=0, sticky="w", pady=3)
        self.e_slot = ttk.Entry(eth, width=8)
        self.e_slot.grid(row=1, column=1, sticky="w", pady=3)
        self.e_slot.insert(0, "" if c.cpu_slot is None else str(c.cpu_slot))
        ttk.Label(eth, text=tr("vide = CompactLogix (adresse seule); un nombre = ControlLogix (ex. 0)"),
                  style="Muted.TLabel").grid(row=2, column=1, sticky="w")
        ser = ttk.LabelFrame(k, text=tr("Série"), padding=8)
        ser.grid(row=2, column=0, columnspan=2, sticky="ew", pady=4)
        ser.columnconfigure(1, weight=1)
        ttk.Label(ser, text=tr("Port :")).grid(row=0, column=0, sticky="w", pady=3)
        prow = ttk.Frame(ser)
        prow.grid(row=0, column=1, sticky="w", pady=3)
        self.e_port = ttk.Combobox(prow, width=34, postcommand=self._fill_ports)     # modifiable: on peut taper un port
        self.e_port.pack(side="left")
        self.e_port.set(c.serial_port)
        self.btn_ports = ttk.Button(prow, text=tr("Actualiser"), command=self.refresh_ports)
        self.btn_ports.pack(side="left", padx=6)
        self.lbl_ports = ttk.Label(ser, text="", style="Muted.TLabel")
        self.lbl_ports.grid(row=2, column=1, sticky="w")
        ttk.Label(ser, text=tr("Baud rate / parité :")).grid(row=1, column=0, sticky="w", pady=3)
        row = ttk.Frame(ser)
        row.grid(row=1, column=1, sticky="w")
        self.cb_baud = ttk.Combobox(row, values=BAUDS, width=8, state="readonly")
        self.cb_baud.set(str(c.baud))
        self.cb_baud.pack(side="left")
        self.cb_par = ttk.Combobox(row, values=["N", "E", "O"], width=4, state="readonly")
        self.cb_par.set(c.parity)
        self.cb_par.pack(side="left", padx=6)
        self.cb_crc = ttk.Combobox(row, values=["BCC", "CRC"], width=6, state="readonly")
        self.cb_crc.set("CRC" if c.df1_crc else "BCC")
        self.cb_crc.pack(side="left")
        self._serial_widgets = (self.e_port, self.btn_ports, self.cb_baud, self.cb_par, self.cb_crc)
        self.refresh_ports()
        self._eth_widgets = (self.e_ip, self.e_slot)
        misc = ttk.LabelFrame(k, text=tr("Automate"), padding=8)
        misc.grid(row=3, column=0, columnspan=2, sticky="ew", pady=4)
        misc.columnconfigure(1, weight=1)
        ttk.Label(misc, text=tr("Scanner :")).grid(row=0, column=0, sticky="w", pady=3)
        self.e_scanner = ttk.Entry(misc, width=24)
        self.e_scanner.grid(row=0, column=1, sticky="w", pady=3)
        self.e_scanner.insert(0, c.scanner)
        ttk.Label(misc, text=tr("Local:1 ou le nom d'un module distant (ex. SDN_Remote)"), style="Muted.TLabel").grid(
            row=0, column=2, sticky="w", padx=8)
        ttk.Label(misc, text=tr("Programme :")).grid(row=1, column=0, sticky="w", pady=3)
        self.e_prog = ttk.Entry(misc, width=24)
        self.e_prog.grid(row=1, column=1, sticky="w", pady=3)
        self.e_prog.insert(0, c.program_scope or "")
        ttk.Label(misc, text=tr("vide = tags de contrôleur; sinon ex. MainProgram"), style="Muted.TLabel").grid(
            row=1, column=2, sticky="w", padx=8)
        ttk.Label(misc, text=tr("Intervalle (ms) :")).grid(row=2, column=0, sticky="w", pady=3)
        self.e_poll = ttk.Entry(misc, width=10)
        self.e_poll.grid(row=2, column=1, sticky="w", pady=3)
        self.e_poll.insert(0, str(c.poll_ms))
        self.var_comm.trace_add("write", lambda *_: self._toggle_comm())
        self._toggle_comm()

        # ---- Noeuds
        n = ttk.Frame(self.nb, padding=14)
        self.nb.add(n, text=tr("Noeuds"))
        n.columnconfigure(0, weight=1)
        ttk.Label(n, text=tr("Noeuds à afficher :")).grid(row=0, column=0, sticky="w")
        sr = ttk.Frame(n)
        sr.grid(row=1, column=0, sticky="ew", pady=(2, 0))
        sr.columnconfigure(0, weight=1)
        self.e_scan = ttk.Entry(sr)
        self.e_scan.grid(row=0, column=0, sticky="ew")
        self.e_scan.insert(0, format_scan_list(c.noeuds_scan_list))
        ttk.Button(sr, text=tr("Remplir depuis le réseau"), command=lambda: app._fill_scan_list(self.e_scan)).grid(
            row=0, column=1, padx=(8, 0))
        ttk.Label(n, text=tr("ex. 3, 16, 20-24 (vide = automatique: tous les noeuds que le scanner voit)"),
                  style="Muted.TLabel").grid(row=2, column=0, sticky="w")
        ttk.Label(n, text=tr("Noms et descriptions (un noeud par ligne) :")).grid(row=3, column=0, sticky="w", pady=(12, 0))
        self.t_names = ReadOnlyText(n, height=12, wrap="none", editable=True)
        self.t_names.grid(row=4, column=0, sticky="nsew", pady=(2, 0))
        self.t_names.set(format_node_entries(c.noeuds, c.noeuds_desc))
        n.rowconfigure(4, weight=1)
        ttk.Label(n, text=tr("Format :  16 = VFD convoyeur 2 | PowerFlex 525, moteur 5 HP, local B"),
                  style="Muted.TLabel").grid(row=5, column=0, sticky="w")
        self.btn_eds = ttk.Button(n, text=tr("Importer un fichier EDS…"), command=self.import_eds)
        self.btn_eds.grid(row=6, column=0, sticky="w", pady=(8, 0))

        # ---- Options
        o = ttk.Frame(self.nb, padding=14)
        self.nb.add(o, text=tr("Options"))
        self.var_write = tk.BooleanVar(self, c.write_enabled)
        self.var_awake = tk.BooleanVar(self, c.keep_awake)
        ttk.Checkbutton(o, text=tr("Autoriser la remise à zéro des compteurs (écriture dans l'automate)"),
                        variable=self.var_write).pack(anchor="w", pady=(0, 2))
        ttk.Label(o, text=tr("Disponible par défaut; la remise à zéro demande toujours une confirmation. "
                          "Décocher pour garder l'outil en lecture seule chez ce client."),
                  style="Muted.TLabel", wraplength=540, justify="left").pack(anchor="w", padx=22, pady=(0, 12))
        ttk.Checkbutton(o, text=tr("Empêcher la mise en veille du PC pendant la connexion"),
                        variable=self.var_awake).pack(anchor="w", pady=(0, 2))
        ttk.Label(o, text=tr("Pour laisser le portable branché la nuit et attraper une faute intermittente "
                          "(Windows; l'écran peut s'éteindre)."),
                  style="Muted.TLabel", wraplength=540, justify="left").pack(anchor="w", padx=22)

        # ---- Boutons
        self.msg = ttk.Label(self, text="", wraplength=620, justify="left")
        self.msg.pack(fill="x", padx=12)
        btns = ttk.Frame(self, padding=(10, 6, 10, 10))
        btns.pack(fill="x")
        self.btn_apply = ttk.Button(btns, text=tr("Appliquer"), command=self.apply)
        self.btn_cancel = ttk.Button(btns, text=tr("Annuler"), command=self.destroy)
        self.btn_ok = ttk.Button(btns, text=tr("OK"), command=self.ok)
        self.btn_apply.pack(side="right")
        self.btn_cancel.pack(side="right", padx=6)
        self.btn_ok.pack(side="right")
        self.select_tab(tab)
        self.lift()

    def import_eds(self, path: str = "", mac: int = -1):
        """Lit un .eds et complète le nom/la description du noeud choisi (sans écraser ce qui est saisi)."""
        from tkinter import filedialog
        from .. import eds
        from .dialogs import StringDialog
        if not path:
            path = filedialog.askopenfilename(
                parent=self, title=tr("Importer un fichier EDS"),
                filetypes=[("Fichier EDS", "*.eds"), ("Tous les fichiers", "*.*")])
        if not path:
            return
        try:
            dev = eds.parse_eds(path)
        except ValueError as e:
            self.msg.configure(text=tr("EDS: {e}").format(e=e))
            return
        if mac < 0:
            dlg = StringDialog(self, tr("Importer un EDS"), tr("{name}\nPour quelle adresse (0 à 63) ?").format(name=dev.name or dev.vendor))
            self.wait_window(dlg)
            try:
                mac = int((dlg.result or "").strip())
            except ValueError:
                self.msg.configure(text=tr("Adresse invalide: entrer un nombre de 0 à 63."))
                return
            if not 0 <= mac <= 63:
                self.msg.configure(text=tr("Adresse {mac} hors de 0 à 63.").format(mac=mac))
                return
        self.t_names.set(eds.merge_into_entries(self.t_names.get(), mac, dev))
        self.msg.configure(text=tr("Noeud {mac}: « {name} » importé depuis l'EDS. Vérifier puis OK.").format(mac=mac, name=dev.name))

    def _toggle_comm(self):
        serial = self.var_comm.get() == "serial"
        for w in self._eth_widgets:
            w.configure(state="disabled" if serial else "normal")
        for w in self._serial_widgets:
            if w is self.e_port:                         # liste modifiable (on peut aussi taper le port)
                w.configure(state="normal" if serial else "disabled")
            elif isinstance(w, ttk.Combobox):
                w.configure(state="readonly" if serial else "disabled")
            else:
                w.configure(state="normal" if serial else "disabled")

    def _fill_ports(self):
        """Remplit la liste au moment de l'ouvrir: un adaptateur USB branché depuis l'ouverture apparaît."""
        self._ports = serial_ports.list_ports()
        self.e_port.configure(values=serial_ports.labels(self._ports))

    def refresh_ports(self):
        """Relit les ports du poste et l'indique sous la liste; garde ce qui est déjà saisi."""
        self._fill_ports()
        n = len(self._ports)
        self.lbl_ports.configure(text=((tr("{n} port détecté. Tu peux aussi taper le nom du port.") if n == 1 else
                                        tr("{n} ports détectés. Tu peux aussi taper le nom du port.")).format(n=n) if n else
                                       tr("Aucun port série détecté: brancher l'adaptateur USB-série puis « Actualiser ».")))

    def select_tab(self, index: int):
        try:
            self.nb.select(index)
        except tk.TclError:
            pass

    def values(self) -> dict:
        return dict(client=self.e_client.get(), site=self.e_site.get(), names_text=self.t_names.get(),
                    scan_text=self.e_scan.get(), notes=self.t_notes.get(), comm=self.var_comm.get(),
                    plc_ip=self.e_ip.get(), cpu_slot=self.e_slot.get(), serial_port=serial_ports.device_from_text(self.e_port.get()),
                    baud=self.cb_baud.get(), parity=self.cb_par.get(), df1_crc=(self.cb_crc.get() == "CRC"),
                    scanner=self.e_scanner.get(), program_scope=self.e_prog.get(), poll_ms=self.e_poll.get(),
                    write_enabled=bool(self.var_write.get()), keep_awake=bool(self.var_awake.get()))

    def apply(self) -> bool:
        """Applique et mémorise. Retourne False (avec un message) si une saisie est invalide."""
        p = self.app.pal
        try:
            v = self.values()
            self.app.apply_client_settings(v.pop("client"), v.pop("site"), v.pop("names_text"), v.pop("scan_text"), **v)
        except ValueError as e:
            self.msg.configure(text=str(e), foreground=p["fault"])
            return False
        self.msg.configure(text=tr("Réglages appliqués et mémorisés pour ce site."), foreground=p["ok"])
        return True

    def ok(self):
        if self.apply():
            self.destroy()

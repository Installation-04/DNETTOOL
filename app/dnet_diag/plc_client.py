"""Lecture de l'automate par EtherNet/IP (pycomm3) et thread d'interrogation."""
from __future__ import annotations

import queue
import threading
import time
from typing import Optional

from .config import Config
from .decoders import parse_log_value
from .models import LOG_SIZE, NODE_COUNT, STATUS_BITS, RawEvent, Snapshot

LOG_MEMBERS = ("Node", "Code", "Active", "TimeOn", "TimeOff")


def _val(tag):
    """Valeur d'un Tag pycomm3, ou None s'il y a une erreur."""
    if tag is None or getattr(tag, "error", None):
        return None
    return tag.value


def _int(v) -> Optional[int]:
    try:
        return None if v is None else int(v)
    except (TypeError, ValueError):
        return None


def _int_list(v, n) -> Optional[list]:
    if v is None:
        return None
    try:
        out = [int(x) for x in v]
    except (TypeError, ValueError):
        return None
    return out if len(out) >= n else None


class PLCSource:
    """Source de données réelle. N'écrit jamais, sauf write() appelé explicitement."""

    is_demo = False

    LOG_REFRESH_S = 30.0      # série: relecture forcée du journal même sans changement détecté

    def __init__(self, cfg: Config, ip: Optional[str] = None):
        self.cfg = cfg
        # En série, "ip" désigne le port (COM3, /dev/ttyUSB0).
        self.ip = ip or (cfg.serial_port if cfg.is_serial else cfg.plc_ip)
        self.plc = None
        self.connected = False
        self._log_cache = None        # (signature, horodatage, journal brut) -- liaison série seulement

    # -- connexion -------------------------------------------------------------
    def connect(self):
        if self.cfg.is_serial:
            return self._connect_serial()
        from pycomm3 import LogixDriver   # import tardif: l'UI démarre même sans pycomm3 en --demo
        if not self.ip:
            raise ConnectionError("Adresse IP de l'automate non définie")
        path = self.cfg.comm_path(self.ip)
        # init_tags doit rester actif: pycomm3 n'accepte que les tags de sa liste (y compris
        # les tags de module comme Local:1:I). Les tags de programme ne sont chargés que si
        # un program_scope est configuré.
        plc = LogixDriver(path, init_tags=True,
                          init_program_tags=bool(self.cfg.program_scope))
        plc.open()
        if not plc.connected:
            raise ConnectionError(f"Connexion refusée par {path}")
        self.plc = plc
        self.connected = True

    def _connect_serial(self):
        from .df1 import Df1Driver
        if not self.ip:
            raise ConnectionError("Port série non défini (ex. COM3)")
        c = self.cfg
        plc = Df1Driver(self.ip, c.baud, c.parity, c.stop_bits, c.df1_crc, c.df1_dst, c.df1_src)
        plc.open()                    # ouvre le port et vérifie que la CPU répond (Identity)
        self.plc = plc
        self.connected = True
        self._log_cache = None

    def close(self):
        try:
            if self.plc is not None:
                self.plc.close()
        except Exception:
            pass
        self.plc = None
        self.connected = False

    # -- lecture ---------------------------------------------------------------
    def _tag_lists(self):
        c = self.cfg
        std = {
            "any_fault": c.tag("DNET_AnyFault"),
            "counts": c.tag(f"DNET_Count{{{NODE_COUNT}}}"),
            "log_idx": c.tag("DNET_LogIdx"),
            "now": c.tag("DNET_Now{7}"),
            "version": c.tag("DNET_StdVersion"),
            "log": c.tag(f"DNET_Log{{{LOG_SIZE}}}"),
        }
        sc = {
            "dev_status": c.scanner_tag(f"{c.scanner_path('dev_status')}{{{NODE_COUNT}}}"),
            "scanner_address": c.scanner_tag(c.scanner_path("scanner_address")),
            "scanner_status": c.scanner_tag(c.scanner_path("scanner_status")),
            "scrolling_address": c.scanner_tag(c.scanner_path("scrolling_address")),
            "scrolling_status": c.scanner_tag(c.scanner_path("scrolling_status")),
        }
        for b in STATUS_BITS:
            sc["bit_" + b] = c.scanner_tag(f"{c.scanner_path('status_register')}.{b}")
        return std, sc

    def read(self) -> Snapshot:
        """Un cycle de lecture, en une seule requête read() multiple (plus le fallback
        membre par membre si la structure DNET_Log n'est pas retournée)."""
        if self.plc is None:
            raise ConnectionError("Non connecté")
        std, sc = self._tag_lists()
        serial = self.cfg.is_serial
        # En série, la structure DNET_Log n'est pas lisible d'un bloc: lecture membre par membre (avec cache).
        names = [n for k, n in std.items() if not (serial and k == "log")] + list(sc.values())
        t0 = time.monotonic()
        res = self.plc.read(*names)
        if not isinstance(res, list):
            res = [res]
        if serial:
            from .df1 import Tag as _Tag
            res.insert(list(std).index("log"), _Tag(std["log"], None, None, "structure non lue en série"))
        # pycomm3 retourne les résultats dans l'ordre des tags demandés.
        by_key = {k: res[i] for i, k in enumerate(list(std) + list(sc))}
        latency = (time.monotonic() - t0) * 1000

        snap = Snapshot(connected=True, latency_ms=latency)
        missing = []

        def get(key, name):
            t = by_key[key]
            v = _val(t)
            if v is None:
                missing.append(name.split("{")[0])
            return v

        snap.std_version = _int(get("version", std["version"]))
        af = get("any_fault", std["any_fault"])
        snap.any_fault = None if af is None else bool(af)
        snap.counts = _int_list(get("counts", std["counts"]), NODE_COUNT)
        snap.log_idx = _int(get("log_idx", std["log_idx"]))
        snap.now = _int_list(get("now", std["now"]), 7)
        snap.device_status = _int_list(get("dev_status", sc["dev_status"]), NODE_COUNT)
        snap.scanner_address = _int(get("scanner_address", sc["scanner_address"]))
        snap.scanner_status = _int(get("scanner_status", sc["scanner_status"]))
        snap.scrolling_address = _int(get("scrolling_address", sc["scrolling_address"]))
        snap.scrolling_status = _int(get("scrolling_status", sc["scrolling_status"]))
        for b in STATUS_BITS:
            v = _val(by_key["bit_" + b])
            if v is None:
                missing.append(sc["bit_" + b])
            else:
                snap.status_register[b] = bool(v)
        if len(snap.status_register) < len(STATUS_BITS):
            self._read_status_register_fallback(snap, sc)

        # Journal: structure complète d'abord, sinon membre par membre.
        lv = _val(by_key["log"])
        raw = None
        if isinstance(lv, list) and lv and isinstance(lv[0], dict):
            try:
                raw = parse_log_value(lv)
            except Exception:
                raw = None
        if raw is None:
            raw = self._read_log_cached(snap) if serial else self._read_log_members()
        if raw is None:
            missing.append(self.cfg.tag("DNET_Log"))
        snap.log = raw
        snap.missing = missing
        return snap

    def _read_log_cached(self, snap: Snapshot) -> Optional[list]:
        """Liaison série: 100 lectures pour le journal seraient trop lentes à chaque cycle. On ne le
        relit que si quelque chose a changé (index, compteurs, état des noeuds) ou toutes les 30 s."""
        sig = (snap.log_idx, tuple(snap.counts or ()), snap.any_fault, tuple(snap.device_status or ()))
        now = time.monotonic()
        c = self._log_cache
        if c is not None and c[0] == sig and now - c[1] < self.LOG_REFRESH_S:
            return c[2]
        raw = self._read_log_members()
        if raw is not None:
            self._log_cache = (sig, now, raw)
        return raw

    def _read_status_register_fallback(self, snap: Snapshot, sc: dict):
        """Si la lecture bit par bit échoue, tente de lire StatusRegister comme structure."""
        try:
            r = self.plc.read(self.cfg.scanner_tag(self.cfg.scanner_path("status_register")))
            v = _val(r)
            if isinstance(v, dict):
                for b in STATUS_BITS:
                    if b in v:
                        snap.status_register[b] = bool(v[b])
                        name = sc["bit_" + b]
                        if name in snap.missing:
                            snap.missing.remove(name)
        except Exception:
            pass

    def _read_log_members(self) -> Optional[list]:
        names = []
        for i in range(LOG_SIZE):
            for m in LOG_MEMBERS:
                suffix = "{7}" if m in ("TimeOn", "TimeOff") else ""
                names.append(self.cfg.tag(f"DNET_Log[{i}].{m}{suffix}"))
        res = self.plc.read(*names)
        if not isinstance(res, list):
            res = [res]
        if any(t.error for t in res):
            return None
        out = []
        for i in range(LOG_SIZE):
            n, c, a, on, off = (t.value for t in res[i * 5:(i + 1) * 5])
            out.append(RawEvent(int(n), int(c), bool(a), [int(x) for x in on],
                                [int(x) for x in off]))
        return out

    # -- écriture (Reset compteurs uniquement) ------------------------------------
    def write(self, tag_name: str, value) -> str:
        if not self.cfg.write_enabled:
            raise PermissionError("Écriture désactivée (write_enabled absent de la config)")
        if tag_name != "DNET_ResetCmd":
            raise PermissionError(f"Écriture refusée: {tag_name}")
        r = self.plc.write((self.cfg.tag(tag_name), value))
        if getattr(r, "error", None):
            raise IOError(r.error)
        return "Commande de remise à zéro envoyée"


def describe_error(e: Exception) -> str:
    """Message d'erreur lisible pour l'UI."""
    raw = f"{type(e).__name__}: {e}"
    if isinstance(e, PermissionError) or any(k in str(e) for k in ("Impossible d'ouvrir", "Pas de réponse",
                                                                       "Port série", "pyserial")):
        return raw          # message série déjà explicite
    if isinstance(e, (ConnectionError, OSError, TimeoutError)) or "failed to open" in str(e) \
            or type(e).__name__ == "CommError":
        return ("Connexion à l'automate impossible (vérifier l'adresse IP, le slot de la CPU, le câble ou la "
                "switch, et le pare-feu). Détail technique : " + raw)
    return "Erreur de communication. Détail technique : " + raw


# ---------------------------------------------------------------------------- thread


class Poller(threading.Thread):
    """Lit la source dans un thread séparé; reconnexion automatique.

    Messages vers l'UI (queue): ("snapshot", Snapshot) | ("write", ok, message)
    """

    def __init__(self, source, poll_ms: int, out: "queue.Queue"):
        super().__init__(daemon=True, name="dnet-poller")
        self.source = source
        self.poll_s = max(0.2, poll_ms / 1000.0)
        self.out = out
        self._halt = threading.Event()
        self._cmds: "queue.Queue" = queue.Queue()

    def request_write(self, tag_name: str, value):
        self._cmds.put((tag_name, value))

    def stop(self):
        self._halt.set()

    def run(self):
        while not self._halt.is_set():
            ok = False
            try:
                if not self.source.connected:
                    self.source.connect()
                self._do_commands()
                snap = self.source.read()
                ok = True
            except Exception as e:   # réseau coupé, tag absent, etc. -> on retente
                self.source.close()
                snap = Snapshot(connected=False, error=describe_error(e))
            self.out.put(("snapshot", snap))
            # Après un échec, on attend un peu plus avant de reconnecter.
            self._halt.wait(self.poll_s if ok else max(self.poll_s, 3.0))
        self.source.close()

    def _do_commands(self):
        while True:
            try:
                tag, value = self._cmds.get_nowait()
            except queue.Empty:
                return
            try:
                msg = self.source.write(tag, value)
                self.out.put(("write", True, msg))
            except Exception as e:
                self.out.put(("write", False, f"{type(e).__name__}: {e}"))

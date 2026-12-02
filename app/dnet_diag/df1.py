"""Transport série DF1 (RS-232) pour Logix: lecture/écriture de tags par CIP encapsulé dans PCCC.

Référence: Rockwell, « Delivery of CIP Over RA Serial DF1 Links » (Rev. 1.1), commande PCCC 0Bh
(CIP non connecté, attaché directement au Message Router de la CPU).

Trame DF1 full-duplex:  DLE STX | DST SRC CMD STS TNSW(2, LSB d'abord) FNC EXTRA SERVICE SIZE_IOI IOI PARAMS | DLE ETX | BCC ou CRC
 - tout DLE (0x10) dans les données est doublé (et compté une seule fois dans BCC/CRC);
 - réponse: CMD = 0x4B; données: FNC EXTRA SERVICE|0x80 0x00 STATUT_CIP TAILLE_STATUT_ETENDU(mots) ...

Les réponses fragmentées (FNC 04h, > 244 octets) ne sont pas supportées: les lectures sont
découpées en blocs assez petits pour tenir dans une seule réponse.
"""
from __future__ import annotations

import re
import struct
import time
from collections import namedtuple
from typing import Optional

DLE, STX, ETX, ENQ, ACK, NAK = 0x10, 0x02, 0x03, 0x05, 0x06, 0x15
CMD_CIP_UCMM = 0x0B
CMD_REPLY_BIT = 0x40

SVC_GET_ATTR_ALL = 0x01
SVC_READ_TAG = 0x4C
SVC_WRITE_TAG = 0x4D

# type CIP -> (taille, struct, nom)
CIP_TYPES = {
    0xC1: (1, "B", "BOOL"), 0xC2: (1, "b", "SINT"), 0xC3: (2, "<h", "INT"),
    0xC4: (4, "<i", "DINT"), 0xC5: (8, "<q", "LINT"), 0xCA: (4, "<f", "REAL"),
}
STRUCT_TYPE = 0x02A0
MAX_ELEMENTS_PER_READ = 32      # 32 DINT = 128 octets: reste sous la limite PCCC de 244 octets

Tag = namedtuple("Tag", "tag value type error")     # mêmes champs que pycomm3


class Df1Error(IOError):
    """Erreur de protocole / CIP (le lien fonctionne)."""


class Df1TimeoutError(ConnectionError):
    """Pas de réponse: câble, baud rate, parité, BCC/CRC ou configuration du canal série."""


# --------------------------------------------------------------------------- couche lien
def bcc(data: bytes) -> int:
    return (-sum(data)) & 0xFF


def crc16(data: bytes) -> int:
    """CRC-16 de DF1 (polynôme 0xA001 réfléchi, init 0). Calculé sur les données + ETX."""
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def build_frame(msg: bytes, use_crc: bool = False) -> bytes:
    stuffed = msg.replace(bytes([DLE]), bytes([DLE, DLE]))
    chk = struct.pack("<H", crc16(msg + bytes([ETX]))) if use_crc else bytes([bcc(msg)])
    return bytes([DLE, STX]) + stuffed + bytes([DLE, ETX]) + chk


class Df1Parser:
    """Machine à états: feed(octets) -> événements ('ack',) ('nak',) ('enq',) ('frame', data, ok)."""

    def __init__(self, use_crc: bool = False):
        self.use_crc = use_crc
        self.state = "idle"
        self.buf = bytearray()
        self.chk = bytearray()

    def feed(self, data: bytes) -> list:
        ev = []
        for b in data:
            s = self.state
            if s == "idle":
                if b == DLE:
                    self.state = "dle0"
            elif s == "dle0":
                if b == STX:
                    self.state, self.buf = "frame", bytearray()
                elif b == ACK:
                    ev.append(("ack",)); self.state = "idle"
                elif b == NAK:
                    ev.append(("nak",)); self.state = "idle"
                elif b == ENQ:
                    ev.append(("enq",)); self.state = "idle"
                elif b != DLE:
                    self.state = "idle"
            elif s == "frame":
                if b == DLE:
                    self.state = "frame_dle"
                else:
                    self.buf.append(b)
            elif s == "frame_dle":
                if b == DLE:
                    self.buf.append(DLE); self.state = "frame"
                elif b == ETX:
                    self.state, self.chk = "chk", bytearray()
                elif b == STX:                      # début d'une nouvelle trame: on resynchronise
                    self.buf = bytearray(); self.state = "frame"
                else:
                    self.state = "idle"
            elif s == "chk":
                self.chk.append(b)
                if len(self.chk) == (2 if self.use_crc else 1):
                    msg = bytes(self.buf)
                    if self.use_crc:
                        ok = struct.unpack("<H", bytes(self.chk))[0] == crc16(msg + bytes([ETX]))
                    else:
                        ok = self.chk[0] == bcc(msg)
                    ev.append(("frame", msg, ok))
                    self.state = "idle"
        return ev


# ------------------------------------------------------------------------------- CIP
_SEG = re.compile(r"^([^\[\]]+)((?:\[\d+\])*)$")


def encode_ioi(name: str) -> bytes:
    """Nom symbolique ('Program:Main.Tab[3].Membre') -> chemin CIP (segments symboliques + indices)."""
    out = bytearray()
    for part in name.split("."):
        m = _SEG.match(part)
        if not m:
            raise Df1Error(f"Nom de tag non supporté: {name!r}")
        sym = m.group(1).encode("ascii")
        if not 0 < len(sym) <= 40:
            raise Df1Error(f"Nom de tag invalide: {name!r}")
        out += bytes([0x91, len(sym)]) + sym + (b"\x00" if len(sym) % 2 else b"")
        for idx in re.findall(r"\[(\d+)\]", m.group(2)):
            i = int(idx)
            if i < 0x100:
                out += bytes([0x28, i])
            elif i < 0x10000:
                out += bytes([0x29, 0]) + struct.pack("<H", i)
            else:
                out += bytes([0x2A, 0]) + struct.pack("<I", i)
    return bytes(out)


def split_count(name: str):
    """'Tab{64}' -> ('Tab', 64); sans accolade -> (nom, None)."""
    m = re.match(r"^(.*)\{(\d+)\}$", name)
    return (m.group(1), int(m.group(2))) if m else (name, None)


def _offset_index(name: str, offset: int) -> str:
    """Décale l'indice du dernier segment ('Tab' -> 'Tab[32]', 'Tab[4]' -> 'Tab[36]')."""
    head, dot, last = name.rpartition(".")
    m = re.match(r"^(.*?)\[(\d+)\]$", last)
    last = f"{m.group(1)}[{int(m.group(2)) + offset}]" if m else f"{last}[{offset}]"
    return head + dot + last


def cip_status_text(code: int) -> str:
    return {0x04: "tag introuvable (segment de chemin invalide)", 0x05: "tag introuvable (destination inconnue)",
            0x06: "transfert partiel", 0x08: "service non supporté", 0x13: "données insuffisantes",
            0x14: "attribut inexistant", 0x15: "trop de données", 0x1E: "erreur de bloc",
            0x26: "taille de chemin invalide", 0xFF: "erreur générale"}.get(code, f"statut CIP 0x{code:02X}")


# ------------------------------------------------------------------------------ pilote
class Df1Driver:
    """Imite la partie de pycomm3.LogixDriver utilisée par PLCSource: open/close/connected/read/write."""

    def __init__(self, port_name: str, baud: int = 19200, parity: str = "N", stop_bits: int = 1,
                 use_crc: bool = False, dst: int = 1, src: int = 0, timeout: float = 3.0,
                 serial_port=None):
        self.port_name, self.baud, self.parity, self.stop_bits = port_name, baud, parity, stop_bits
        self.use_crc, self.dst, self.src, self.timeout = use_crc, dst, src, timeout
        self._port = serial_port          # injectable (tests)
        self._tns = int(time.time()) & 0xFFFF
        self.parser = Df1Parser(use_crc)
        self.connected = False
        self.device_name = ""

    # -- connexion -------------------------------------------------------------------
    def open(self):
        if self._port is None:
            try:
                import serial
            except ImportError as e:                       # pragma: no cover
                raise ConnectionError("pyserial n'est pas installé (pip install pyserial)") from e
            try:
                self._port = serial.Serial(self.port_name, self.baud, bytesize=8, parity=self.parity,
                                           stopbits=self.stop_bits, timeout=0.05, write_timeout=2)
            except (serial.SerialException, OSError, ValueError) as e:
                raise ConnectionError(f"Impossible d'ouvrir le port {self.port_name}: {e}") from e
        self.parser = Df1Parser(self.use_crc)
        self._flush_input()
        self._probe()
        self.connected = True

    def close(self):
        self.connected = False
        try:
            if self._port is not None:
                self._port.close()
        except Exception:
            pass
        self._port = None

    def _probe(self):
        """Identity.Get_Attributes_All (classe 1, instance 1): vérifie que la CPU répond."""
        status, _, data = self._cip(SVC_GET_ATTR_ALL, bytes([0x20, 0x01, 0x24, 0x01]), b"")
        if status != 0:
            raise Df1Error(f"Identification de la CPU refusée: {cip_status_text(status)}")
        if len(data) > 15:
            n = data[14]
            self.device_name = data[15:15 + n].decode("ascii", "replace")

    # -- échange DF1 ---------------------------------------------------------------------
    def _flush_input(self):
        try:
            self._port.reset_input_buffer()
        except Exception:
            pass

    def _next_tns(self) -> int:
        self._tns = (self._tns + 1) & 0xFFFF
        return self._tns

    def _recv(self, deadline: float) -> list:
        while time.monotonic() < deadline:
            data = self._port.read(256)
            if data:
                return self.parser.feed(data)
            time.sleep(0.002)
        return []

    def _transact(self, body: bytes) -> bytes:
        """Envoie CMD 0Bh + corps; retourne le contenu de la réponse après TNSW."""
        tns = self._next_tns()
        msg = bytes([self.dst, self.src, CMD_CIP_UCMM, 0x00]) + struct.pack("<H", tns) + body
        frame = build_frame(msg, self.use_crc)
        for _attempt in range(3):
            self._port.write(frame)
            deadline = time.monotonic() + self.timeout
            acked = False
            while time.monotonic() < deadline:
                for ev in self._recv(deadline):
                    if ev[0] == "nak":
                        deadline = 0                 # on renvoie
                    elif ev[0] == "ack":
                        acked = True
                    elif ev[0] == "frame":
                        _, data, ok = ev
                        if not ok:
                            self._port.write(bytes([DLE, NAK]))
                            continue
                        self._port.write(bytes([DLE, ACK]))
                        if len(data) >= 6 and data[2] == (CMD_CIP_UCMM | CMD_REPLY_BIT) \
                                and struct.unpack("<H", data[4:6])[0] == tns:
                            if data[3] != 0:
                                raise Df1Error(f"Erreur PCCC STS=0x{data[3]:02X}")
                            return data[6:]
                if deadline == 0:
                    break
            if acked:        # ACK reçu mais pas de réponse: inutile de renvoyer la requête
                break
        raise Df1TimeoutError(
            f"Pas de réponse de la CPU sur {self.port_name} ({self.baud} bauds). Vérifier le câble, le baud "
            f"rate, la parité, BCC/CRC et que le canal série de la CPU est en DF1 point à point.")

    def _cip(self, service: int, ioi: bytes, params: bytes):
        """Requête CIP -> (statut, statut étendu, données)."""
        body = bytes([0x00, 0x00, service, len(ioi) // 2]) + ioi + params       # FNC=Only, Extra=0
        r = self._transact(body)
        if len(r) < 6:
            raise Df1Error("Réponse DF1 trop courte")
        fnc, _extra, svc, _pad, status, ext_words = r[:6]
        if fnc == 0x08:
            raise Df1Error("La CPU a refusé le message (NAK de fragmentation)")
        if fnc != 0x00:
            raise Df1Error("Réponse fragmentée non supportée (réduire la taille des lectures)")
        if svc != (service | 0x80):
            raise Df1Error(f"Service de réponse inattendu: 0x{svc:02X}")
        ext = r[6:6 + ext_words * 2]
        return status, ext, r[6 + ext_words * 2:]

    # -- lecture / écriture de tags ------------------------------------------------------
    def _read_one(self, name: str, count: int):
        ioi = encode_ioi(name)
        status, _, data = self._cip(SVC_READ_TAG, ioi, struct.pack("<H", count))
        if status != 0:
            return None, None, cip_status_text(status)
        if len(data) < 2:
            return None, None, "réponse vide"
        typ = struct.unpack("<H", data[:2])[0]
        if typ == STRUCT_TYPE:
            return None, typ, "lecture de structure non supportée en série"
        if typ not in CIP_TYPES:
            return None, typ, f"type CIP non supporté 0x{typ:04X}"
        size, fmt, _ = CIP_TYPES[typ]
        raw = data[2:]
        if len(raw) < size * count:
            return None, typ, "données incomplètes"
        vals = [struct.unpack(fmt, raw[i * size:(i + 1) * size])[0] for i in range(count)]
        if typ == 0xC1:
            vals = [bool(v) for v in vals]
        return vals, typ, None

    def read(self, *names):
        """Retourne une liste de Tag (valeur scalaire, ou liste si 'nom{n}'). Lève Df1TimeoutError si
        la CPU ne répond plus; les erreurs propres à un tag restent dans Tag.error."""
        out = []
        for name in names:
            base, count = split_count(name)
            try:
                n = count or 1
                vals, typ, err = [], None, None
                done = 0
                while done < n and err is None:
                    chunk = min(MAX_ELEMENTS_PER_READ, n - done)
                    nm = base if done == 0 else _offset_index(base, done)
                    v, typ, err = self._read_one(nm, chunk)
                    if err is None:
                        vals += v
                        done += chunk
                if err:
                    out.append(Tag(name, None, None, f"{err} - {name}"))
                else:
                    out.append(Tag(name, vals if count else vals[0], CIP_TYPES[typ][2], None))
            except Df1TimeoutError:
                raise
            except (Df1Error, ValueError) as e:
                out.append(Tag(name, None, None, str(e)))
        return out[0] if len(out) == 1 else out

    def write(self, *items):
        """write((nom, valeur)) pour un scalaire existant de type BOOL/SINT/INT/DINT/REAL."""
        results = []
        for name, value in items:
            try:
                _vals, typ, err = self._read_one(name, 1)      # type réel du tag
                if err or typ not in CIP_TYPES:
                    results.append(Tag(name, value, None, err or "type non supporté"))
                    continue
                size, fmt, tname = CIP_TYPES[typ]
                data = (b"\xff" if value else b"\x00") if typ == 0xC1 else struct.pack(fmt, value)
                status, _, _ = self._cip(SVC_WRITE_TAG, encode_ioi(name),
                                         struct.pack("<HH", typ, 1) + data)
                results.append(Tag(name, value, tname, None if status == 0 else cip_status_text(status)))
            except Df1TimeoutError:
                raise
            except (Df1Error, ValueError, struct.error) as e:
                results.append(Tag(name, value, None, str(e)))
        return results[0] if len(results) == 1 else results

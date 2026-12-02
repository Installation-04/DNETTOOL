"""Simulateur de CPU Logix sur DF1 full-duplex (CMD 0Bh), écrit d'après la spec Rockwell
« Delivery of CIP Over RA Serial DF1 Links ». Il se branche à la place d'un port série."""
import re
import struct

from dnet_diag.df1 import (ACK, CMD_CIP_UCMM, CMD_REPLY_BIT, DLE, NAK, STRUCT_TYPE, Df1Parser,
                           build_frame)


class Df1Sim:
    def __init__(self, tags, use_crc=False, corrupt_first_reply=False, silent=False, fragment=False):
        self.tags = tags              # nom -> (type_cip, valeur | [valeurs])
        self.use_crc = use_crc
        self.corrupt_first_reply = corrupt_first_reply
        self.silent = silent
        self.fragment = fragment
        self.parser = Df1Parser(use_crc)
        self.out = bytearray()
        self.requests = []            # (service, nom, nb d'éléments)
        self.last_reply = b""
        self.closed = False

    # -- interface "port série" ---------------------------------------------------
    def write(self, data):
        for ev in self.parser.feed(bytes(data)):
            if ev[0] == "nak" and self.last_reply:
                self.out += self.last_reply                  # le client a rejeté: on renvoie
            elif ev[0] == "frame":
                _, msg, ok = ev
                if not ok:
                    self.out += bytes([DLE, NAK])
                    continue
                self.out += bytes([DLE, ACK])
                if not self.silent:
                    self._handle(msg)
        return len(data)

    def read(self, n=1):
        data, self.out = bytes(self.out[:n]), self.out[n:]
        return data

    def reset_input_buffer(self):
        self.out.clear()

    def close(self):
        self.closed = True

    # -- CPU --------------------------------------------------------------------------
    @staticmethod
    def _decode_ioi(ioi):
        name, i = "", 0
        while i < len(ioi):
            seg = ioi[i]
            if seg == 0x91:
                ln = ioi[i + 1]
                name += ("." if name else "") + ioi[i + 2:i + 2 + ln].decode()
                i += 2 + ln + (ln % 2)
            elif seg == 0x28:
                name += f"[{ioi[i + 1]}]"; i += 2
            elif seg == 0x29:
                name += f"[{struct.unpack('<H', ioi[i + 2:i + 4])[0]}]"; i += 4
            else:
                return None
        return name

    def _lookup(self, name):
        if name in self.tags:
            return name, 0
        m = re.match(r"^(.*)\[(\d+)\]$", name)
        if m and m.group(1) in self.tags:
            return m.group(1), int(m.group(2))
        return None, 0

    def _handle(self, msg):
        dst, src, cmd, _sts = msg[:4]
        tns = msg[4:6]
        assert cmd == CMD_CIP_UCMM
        fnc, extra, svc, size = msg[6], msg[7], msg[8], msg[9]
        assert fnc == 0 and extra == 0
        ioi, params = msg[10:10 + size * 2], msg[10 + size * 2:]
        status, payload = 0, b""
        if svc == 0x01 and ioi == bytes([0x20, 0x01, 0x24, 0x01]):          # Identity
            name = b"1769-L32E"
            payload = struct.pack("<HHHBBHI", 1, 14, 90, 20, 11, 0x30, 0x1234) + bytes([len(name)]) + name
        else:
            name = self._decode_ioi(ioi)
            base, off = self._lookup(name or "")
            if base is None:
                status = 0x04
            elif svc == 0x4C:
                typ, val = self.tags[base]
                count = struct.unpack("<H", params)[0]
                self.requests.append((svc, name, count))
                vals = val if isinstance(val, list) else [val]
                vals = vals[off:off + count]
                fmt = {0xC1: "B", 0xC2: "b", 0xC3: "<h", 0xC4: "<i"}[typ]
                payload = struct.pack("<H", typ) + b"".join(struct.pack(fmt, int(v)) for v in vals)
                if typ == STRUCT_TYPE:
                    status = 0xFF
            elif svc == 0x4D:
                typ, count = struct.unpack("<HH", params[:4])
                data = params[4:]
                v = (data[0] != 0) if typ == 0xC1 else struct.unpack("<i", data[:4])[0]
                self.requests.append((svc, name, v))
                self.tags[base] = (typ, v)
            else:
                status = 0x08
        body = bytes([0x00, 0x00, svc | 0x80, 0x00, status, 0x00]) + payload
        if self.fragment:
            body = bytes([0x04, 0x01]) + body[2:]
        reply = bytes([src, dst, cmd | CMD_REPLY_BIT, 0x00]) + tns + body
        frame = build_frame(reply, self.use_crc)
        self.last_reply = frame
        if self.corrupt_first_reply:
            self.corrupt_first_reply = False
            bad = bytearray(frame)
            bad[-1] ^= 0xFF                                  # mauvais BCC / CRC
            self.out += bytes(bad)
        else:
            self.out += frame

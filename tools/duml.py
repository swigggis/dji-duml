"""DUML-Rahmen und USB-Huelle des RC-N1: zerlegen und (fuer Tests) bauen. Sendet selbst nichts."""
import struct

GERAET = {0: "alle", 1: "Kamera", 2: "App", 3: "Flugregler", 4: "Gimbal", 5: "Zentrale", 6: "Controller",
          7: "WLAN", 8: "Video-Luft", 9: "Funk-Luft", 10: "PC", 11: "Akku", 12: "ESC", 13: "Video-Boden",
          14: "Funk-Boden", 17: "Vision-MC", 18: "Vision-FPGA"}
# (Kanal, viertes Byte) der bekannten USB-Bloecke "55 cc .. .."
KANAELE = {(0x49, 0x57): "duml", (0x4A, 0x57): "video", (0x30, 0x75): "datei"}
MAX_BLOCK = 8 << 20


def _crc(data, c, poly):
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ poly if c & 1 else c >> 1
    return c


_T16 = [_crc([i], 0, 0x8408) for i in range(256)]


def crc8(d):
    return _crc(d, 0x77, 0x8C)


def crc16(d):
    c = 0x3692
    for b in d:
        c = (c >> 8) ^ _T16[(c ^ b) & 0xFF]
    return c


def bauen(src, dst, seq, typ, cset, cid, daten=b""):
    kopf = struct.pack("<BH", 0x55, (13 + len(daten)) | 0x400)
    k = kopf + bytes([crc8(kopf)]) + struct.pack("<BBHBBB", src, dst, seq, typ, cset, cid) + daten
    return k + struct.pack("<H", crc16(k))


def pakete(block):
    """Alle gueltigen DUML-Pakete eines Blocks: (src, dst, seq, typ, set, id, daten). Defekte -> None."""
    i = 0
    while i + 13 <= len(block):
        if block[i] != 0x55 or crc8(block[i:i + 3]) != block[i + 3]:
            i += 1
            continue
        n = struct.unpack_from("<H", block, i + 1)[0] & 0x3FF
        p = block[i:i + n]
        if n < 13 or len(p) < n or crc16(p[:-2]) != struct.unpack_from("<H", p, n - 2)[0]:
            yield None
            i += 1
            continue
        yield (*struct.unpack_from("<BBHBBB", p, 4), p[11:-2])
        i += n


class Strom:
    """Setzt den USB-Bytestrom wieder zu Bloecken zusammen, egal wie er zerstueckelt ankommt."""

    def __init__(self):
        self.buf, self.verworfen = bytearray(), 0

    def rein(self, daten):
        self.buf += daten
        aus, i, b = [], 0, self.buf
        while True:
            k = b.find(b"\x55\xcc", i)
            if k < 0:
                k = len(b) - 1 if b[-1:] == b"\x55" else len(b)
                self._weg(b[i:k])
                i = k
                break
            self._weg(b[i:k])
            i = k
            if len(b) < k + 8:
                break
            art = KANAELE.get((b[k + 2], b[k + 3]))
            n = struct.unpack_from("<I", b, k + 4)[0]
            if art is None or n > MAX_BLOCK:
                self.verworfen += 2
                i = k + 2
                continue
            if len(b) < k + 8 + n:
                break
            aus.append((art, bytes(b[k + 8:k + 8 + n])))
            i = k + 8 + n
        del b[:i]
        return aus

    def _weg(self, d):
        self.verworfen += len(d) - d.count(0)  # Nullen sind normales Auffuellen auf 512

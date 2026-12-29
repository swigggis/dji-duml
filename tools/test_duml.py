import os, random, struct, tempfile, threading, time, unittest
from pathlib import Path
import auswerten, mitschnitt
from duml import Strom, bauen, pakete


def huelle(kanal, d, art=0x57):
    b = bytes([0x55, 0xCC, kanal, art]) + struct.pack("<I", len(d)) + d
    return b + bytes(-len(b) % 512)


def osd(modus):
    d = bytearray(50); d[30] = modus
    return bauen(3, 2, 1, 0, 3, 0x43, bytes(d))


class T(unittest.TestCase):
    def test_hin_und_zurueck(self):
        p = bauen(2, 3, 77, 0x40, 3, 0x43, b"abc")
        self.assertEqual(list(pakete(p + p)), [(2, 3, 77, 0x40, 3, 0x43, b"abc")] * 2)

    def test_kaputt_wird_erkannt(self):
        p = bytearray(bauen(2, 3, 1, 0, 3, 1, b"xyz")); p[12] ^= 1
        self.assertEqual([x for x in pakete(bytes(p)) if x], [])
        self.assertIn(None, list(pakete(bytes(p))))

    def test_zerstueckelt(self):
        r = random.Random(1)
        bl = [("duml", bauen(3, 2, i, 0, 3, 0x43, r.randbytes(r.randrange(90)))) if i % 3 else
              ("video", r.randbytes(r.randrange(5000)).replace(b"\x55\xcc", b"\0\0")) for i in range(200)]
        roh = b"".join(huelle(0x49 if a == "duml" else 0x4A, d) for a, d in bl)
        s, aus, i = Strom(), [], 0
        while i < len(roh):
            n = r.choice([1, 7, 512, 3000]); aus += s.rein(roh[i:i + n]); i += n
        self.assertEqual(aus, bl)
        self.assertEqual(s.verworfen, 0)

    def test_muell_dazwischen(self):
        p = bauen(3, 2, 1, 0, 3, 1)
        s = Strom()
        self.assertEqual(s.rein(b"\x01\x02\x55\xcc\x99\x99" + huelle(0x49, p) + b"\x07" + huelle(0x49, p)), [("duml", p)] * 2)
        self.assertGreater(s.verworfen, 0)

    def test_weiterleitung_bytegleich(self):
        r = random.Random(2)
        teile = [r.randbytes(r.choice([512, 512, 512, 40])) for _ in range(500)]
        ziel = []
        w = mitschnitt.Weiter("t"); w.ziel = ziel.append
        for t in teile:
            w.rein(t)
        ende = time.time() + 5
        while sum(map(len, ziel)) < sum(map(len, teile)) and time.time() < ende:
            time.sleep(.01)
        self.assertEqual(b"".join(ziel), b"".join(teile))
        # USB-Pakete auf der Leitung muessen identisch bleiben
        usb = [z[i:i + 512] for z in ziel for i in range(0, len(z), 512)]
        self.assertEqual(usb, teile)

    def test_aufnahme_bis_ablauf(self):
        pf = Path(tempfile.mkdtemp()) / "a.duml"
        a = mitschnitt.Aufnahme(pf)
        a.daten(0, huelle(0x49, osd(6))); a.daten(0, huelle(0x4A, bytes(3000)))
        time.sleep(.3)
        a.marke("Circle an")
        a.daten(1, huelle(0x49, bauen(2, 3, 9, 0x40, 3, 0x8A, b"\x01\x02"))); time.sleep(.3)
        a.daten(0, huelle(0x49, osd(9))); time.sleep(3.5)
        e = [(x[1], x[2]) for x in auswerten.ereignisse(pf)]
        self.assertEqual([x[0] for x in e], ["MODUS", "MARKE", "APP", "MODUS"])
        self.assertIn("HotPoint", e[2][1]); self.assertIn("[0102]", e[2][1]); self.assertEqual(e[3][1], "HOTPOINT")
        with open(pf, "ab") as f: f.write(b"\0\0\0")          # Akku leer mitten im Satz
        self.assertEqual(len(list(auswerten.ereignisse(pf))), 4)

    def test_tastatur_ist_kein_handy(self):
        from types import SimpleNamespace as N
        g = lambda *k: type("D", (list,), {"bDeviceClass": 0, "idVendor": 0x1234})([[N(bInterfaceClass=x) for x in k]])
        self.assertFalse(mitschnitt.ist_handy(g(3, 3)))
        self.assertTrue(mitschnitt.ist_handy(g(6)))      # MTP
        self.assertTrue(mitschnitt.ist_handy(g(255)))    # Zubehoermodus

    def test_strace_zeilen(self):
        import strace2duml
        o = Path(tempfile.mkdtemp()); x = lambda b: "".join(f"\\x{i:02x}" for i in b)
        (o / "t.1").write_text(f'10.5 read(85, "{x(b"abc")}", 16384) = 3 <0.250000>\n11.0 read(85, 0x7, 16384) = -1 EIO (I/O error) <0.1>\n')
        (o / "t.2").write_text(f'10.6 write(85, "{x(b"hi")}", 2) = 2 <0.000100>\n+++ exited with 0 +++\n')
        d, k = strace2duml.lesen(o)
        self.assertEqual([(r, b) for _, r, b in d], [(1, b"hi"), (0, b"abc")])  # nach Abschlusszeit sortiert
        self.assertEqual(k, 0)

    def test_deskriptoren(self):
        d, s = mitschnitt.deskriptoren()
        for x in (d, s):
            self.assertEqual(struct.unpack_from("<I", x, 4)[0], len(x))
        self.assertEqual(len(d), 8 + 12 + 2 * (9 + 7 + 7))


if __name__ == "__main__":
    unittest.main()

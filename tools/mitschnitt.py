#!/usr/bin/env python3
"""Horcht zwischen RC-N1 und Handy (DJI Fly) mit. REIN PASSIV: reicht Bytes unveraendert weiter,
erzeugt keine eigenen Befehle.   RC-N1 --USB-C(Gadget)--> Pi --USB-A--> Handy
Start: sudo python3 mitschnitt.py        Marke setzen: Text tippen + Enter"""
import json, os, queue, struct, subprocess, sys, threading, time
from pathlib import Path
from duml import Strom

G, FFS = Path("/sys/kernel/config/usb_gadget/dumltap"), "/dev/ffs-dumltap"
ORDNER = Path(__file__).resolve().parent / "aufnahmen"
VOM_RC, VOM_HANDY, MARKE = 0, 1, 2
PAKET = 512


class Aufnahme:
    """Datei: Kennung, dann je Satz Zeit(f64) Richtung(u8) Laenge(u32) Daten. Video wird nur gezaehlt."""

    def __init__(self, pfad):
        self.f = open(pfad, "xb")
        self.f.write(b"DUMLTAP1")
        self.lock, self.strom = threading.Lock(), {VOM_RC: Strom(), VOM_HANDY: Strom()}
        self.n = {"duml": [0, 0], "video": [0, 0], "datei": [0, 0]}
        self.q = queue.Queue()
        threading.Thread(target=self._lauf, daemon=True).start()

    def satz(self, t, ri, d):
        with self.lock:
            self.f.write(struct.pack("<dBI", t, ri, len(d)) + d)

    def daten(self, ri, d):
        self.q.put((time.time(), ri, d))

    def marke(self, text):
        self.satz(time.time(), MARKE, text.encode())

    def _lauf(self):
        letzte = time.time()
        while True:
            try:
                t, ri, d = self.q.get(timeout=1)
                for art, block in self.strom[ri].rein(d):
                    self.n[art][ri] += 1
                    if art == "duml":
                        self.satz(t, ri, block)
            except queue.Empty:
                pass
            if time.time() - letzte > 2:
                letzte = time.time()
                with self.lock:
                    self.f.flush()
                    os.fsync(self.f.fileno())  # Akku weg = hoechstens 2 s verloren
                print(f"DUML RC {self.n['duml'][0]} / Handy {self.n['duml'][1]}, Video {self.n['video'][0]}, "
                      f"unbekannte Bytes {self.strom[0].verworfen + self.strom[1].verworfen}", flush=True)


class Weiter:
    """Warteschlange + Schreibthread; behaelt USB-Paketgrenzen (kurzes Paket beendet einen Transfer)."""

    def __init__(self, name, tiefe=4096):
        self.name, self.q, self.ziel, self.weg = name, queue.Queue(tiefe), None, 0
        threading.Thread(target=self._lauf, daemon=True).start()

    def rein(self, d):
        if self.ziel is None:
            return
        try:
            self.q.put_nowait(d)
        except queue.Full:
            self.weg += 1
            if self.weg % 1000 == 1:
                print(f"WARNUNG {self.name}: Stau, {self.weg} Stuecke verworfen", flush=True)

    def _lauf(self):
        while True:
            d = self.q.get()
            while len(d) % PAKET == 0 and len(d) < 16384:
                try:
                    d += self.q.get_nowait()
                except queue.Empty:
                    break
            z = self.ziel
            if z:
                try:
                    z(d)
                except Exception as e:
                    print(f"{self.name}: {e}", flush=True)
                    if self.ziel is z:
                        self.ziel = None


def schreib(p, v):
    Path(p).write_text(v)


def udc():
    u = os.listdir("/sys/class/udc")
    if not u:
        sys.exit("Kein USB-Gadget-Anschluss: in config.txt dtoverlay=dwc2,dr_mode=peripheral setzen, neu starten.")
    return os.environ.get("UDC", u[0])


def abbau():
    subprocess.run(f"echo '' > {G}/UDC; umount {FFS}; rm -f {G}/configs/c.1/ffs.tap; "
                   f"rmdir {G}/configs/c.1/strings/0x409 {G}/configs/c.1 {G}/functions/ffs.tap "
                   f"{G}/strings/0x409 {G}", shell=True, stderr=subprocess.DEVNULL)


def aufbau():
    subprocess.run(["modprobe", "libcomposite"], check=True)
    if G.exists():
        abbau()
    (G / "strings/0x409").mkdir(parents=True)
    # Als normales Handy anfangen, damit der RC-N1 seine Kennung schickt
    for k, v in {"idVendor": "0x18d1", "idProduct": "0x4ee1", "bcdUSB": "0x0200", "strings/0x409/manufacturer": "Google",
                 "strings/0x409/product": "Android", "strings/0x409/serialnumber": "DUMLTAP0001"}.items():
        schreib(G / k, v)
    (G / "configs/c.1/strings/0x409").mkdir(parents=True)
    schreib(G / "configs/c.1/strings/0x409/configuration", "accessory")
    schreib(G / "configs/c.1/MaxPower", "100")
    (G / "functions/ffs.tap").mkdir(parents=True)
    os.symlink(G / "functions/ffs.tap", G / "configs/c.1/ffs.tap")
    os.makedirs(FFS, exist_ok=True)
    subprocess.run(["mount", "-t", "functionfs", "tap", FFS], check=True)


def deskriptoren():
    def satz(mps):
        ep = lambda a: struct.pack("<BBBBHB", 7, 5, a, 2, mps, 0)
        return bytes([9, 4, 0, 0, 2, 0xFF, 0xFF, 0, 1]) + ep(0x81) + ep(0x02)
    k = struct.pack("<III", 1 | 2 | 64 | 128, 3, 3) + satz(64) + satz(512)  # FS, HS, alle Control-Anfragen
    s = b"Accessory\0"
    return (struct.pack("<II", 3, 8 + len(k)) + k, struct.pack("<IIIIH", 2, 18 + len(s), 1, 1, 0x409) + s)


class RC:
    """Seite zum RC-N1: spielt das Handy im Android-Zubehoermodus (AOA)."""

    def __init__(self):
        self.kennung, self.udc = {}, udc()
        self.cache = ORDNER / "rc-kennung.json"
        if self.cache.exists():
            self.kennung = {int(k): bytes.fromhex(v) for k, v in json.loads(self.cache.read_text()).items()}
        aufbau()
        self.ep0 = os.open(FFS + "/ep0", os.O_RDWR)
        for d in deskriptoren():
            os.write(self.ep0, d)
        self.rein_fd = os.open(FFS + "/ep1", os.O_WRONLY)   # zum RC
        self.raus_fd = os.open(FFS + "/ep2", os.O_RDONLY)   # vom RC
        schreib(G / "UDC", self.udc)
        threading.Thread(target=self._ep0, daemon=True).start()

    def schreiben(self, d):
        os.write(self.rein_fd, d)

    def _zubehoer(self):
        time.sleep(0.2)
        schreib(G / "UDC", "\n")
        schreib(G / "idProduct", "0x2d00")
        time.sleep(0.5)
        schreib(G / "UDC", self.udc)
        print("RC-N1: Zubehoermodus aktiv", flush=True)

    def _ep0(self):
        while True:
            try:
                ev = os.read(self.ep0, 48)
                for i in range(0, len(ev), 12):
                    rt, req, _, idx, n, typ = struct.unpack("<BBHHHB3x", ev[i:i + 12])
                    if typ != 4:
                        continue
                    if rt & 0x80:
                        if req == 51:
                            os.write(self.ep0, struct.pack("<H", 2)[:n])
                        else:
                            os.read(self.ep0, 0)
                        continue
                    d = os.read(self.ep0, n)
                    if req == 52:
                        self.kennung[idx] = d
                        self.cache.write_text(json.dumps({k: v.hex() for k, v in self.kennung.items()}))
                    elif req == 53:
                        threading.Thread(target=self._zubehoer, daemon=True).start()
            except OSError as e:
                print("RC ep0:", e, flush=True)
                time.sleep(0.3)


def ist_handy(d):
    """Hubs, Tastaturen, Sticks und Funkadapter auslassen."""
    if d.bDeviceClass == 9 or d.idVendor == 0x1D6B:
        return False
    try:
        return not {i.bInterfaceClass for c in d for i in c} & {3, 8, 9, 0xE0}
    except Exception:
        return False


def handy_lauf(rc, zum_handy, vom_handy):
    """Seite zum Handy: spielt den RC-N1 mit dessen echter Kennung."""
    import usb.core, usb.util
    while True:
        dev = None
        try:
            dev = usb.core.find(custom_match=ist_handy)
            if dev is None or not rc.kennung:
                time.sleep(1)
                continue
            if not (dev.idVendor == 0x18D1 and 0x2D00 <= dev.idProduct <= 0x2D05):
                if dev.ctrl_transfer(0xC0, 51, 0, 0, 2)[0] < 1:
                    raise RuntimeError("Geraet kann kein AOA")
                for i, s in sorted(rc.kennung.items()):
                    dev.ctrl_transfer(0x40, 52, 0, i, s)
                dev.ctrl_transfer(0x40, 53, 0, 0, None)
                time.sleep(3)
                continue
            dev.set_configuration()
            intf = dev.get_active_configuration()[(0, 0)]
            usb.util.claim_interface(dev, intf)
            ri = lambda e: usb.util.endpoint_direction(e.bEndpointAddress)
            aus = usb.util.find_descriptor(intf, custom_match=lambda e: ri(e) == usb.util.ENDPOINT_OUT)
            ein = usb.util.find_descriptor(intf, custom_match=lambda e: ri(e) == usb.util.ENDPOINT_IN)
            zum_handy.ziel = lambda d: aus.write(d, timeout=3000)
            print("Handy verbunden, DJI Fly kann starten", flush=True)
            while zum_handy.ziel:
                try:
                    vom_handy(bytes(ein.read(16384, timeout=1000)))
                except usb.core.USBTimeoutError:
                    pass
        except Exception as e:
            print("Handy:", e, flush=True)
            time.sleep(2)
        zum_handy.ziel = None
        if dev is not None:
            usb.util.dispose_resources(dev)


def main():
    if os.geteuid():
        sys.exit("Bitte mit sudo starten.")
    ORDNER.mkdir(exist_ok=True)
    pfad = ORDNER / time.strftime("%Y%m%d-%H%M%S.duml")
    auf, rc = Aufnahme(pfad), RC()
    print("Aufnahme:", pfad, flush=True)
    zum_handy, zum_rc = Weiter("zum Handy"), Weiter("zum RC")
    zum_rc.ziel = rc.schreiben

    def vom_handy(d):
        if zum_rc.ziel is None:
            zum_rc.ziel = rc.schreiben
        zum_rc.rein(d)
        auf.daten(VOM_HANDY, d)

    def rc_lesen():
        while True:
            try:
                d = os.read(rc.raus_fd, PAKET)  # groesser wuerde bei 512er-Paketen haengen bleiben
            except OSError as e:
                print("RC:", e, flush=True)
                time.sleep(0.5)
                continue
            zum_handy.rein(d)
            auf.daten(VOM_RC, d)

    threading.Thread(target=rc_lesen, daemon=True).start()
    threading.Thread(target=handy_lauf, args=(rc, zum_handy, vom_handy), daemon=True).start()
    try:
        for zeile in sys.stdin:
            if zeile.strip():
                auf.marke(zeile.strip())
        threading.Event().wait()  # ohne Tastatur (systemd) einfach weiterlaufen
    except KeyboardInterrupt:
        pass
    finally:
        abbau()


if __name__ == "__main__":
    main()

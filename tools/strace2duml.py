#!/usr/bin/env python3
"""python3 strace2duml.py ORDNER ziel.duml   wandelt eine Tablet-Aufnahme (strace) fuer auswerten.py um."""
import re, struct, sys
from pathlib import Path
from duml import Strom

# strace filtert mit -P schon auf /dev/usb_accessory
ZEILE = re.compile(r'^(\d+\.\d+) (read|write|readv|writev)\(\d+(?:<[^>]*>)?, (.*) = (\d+) <([\d.]+)>$')
TEXT = re.compile(r'"((?:\\x[0-9a-f]{2})*)"(\.\.\.)?')


def lesen(ordner):
    """(Zeit bei Abschluss, Richtung 0=vom Controller 1=von der App, Daten), zeitlich sortiert."""
    aus, gekuerzt = [], 0
    for f in sorted(Path(ordner).glob("t.*")):
        for z in f.open(errors="replace"):
            m = ZEILE.match(z.rstrip("\n"))
            if not m:
                continue
            teile = TEXT.findall(m[3])
            gekuerzt += any(k for _, k in teile)
            d = bytes.fromhex("".join(h for h, _ in teile).replace("\\x", ""))[:int(m[4])]
            if d:
                aus.append((float(m[1]) + float(m[5]), int(m[2].startswith("w")), d))
    aus.sort(key=lambda e: e[0])
    return aus, gekuerzt


def main():
    daten, gekuerzt = lesen(sys.argv[1])
    st, n = (Strom(), Strom()), {"duml": 0, "video": 0, "datei": 0}
    with open(sys.argv[2], "xb") as f:
        f.write(b"DUMLTAP1")
        for t, ri, d in daten:
            for art, b in st[ri].rein(d):
                n[art] += 1
                if art == "duml":
                    f.write(struct.pack("<dBI", t, ri, len(b)) + b)
    print(f"{len(daten)} Zugriffe, {n}, unbekannte Bytes {st[0].verworfen + st[1].verworfen}, gekuerzt {gekuerzt}")


if __name__ == "__main__":
    main()

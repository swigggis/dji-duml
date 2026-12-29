#!/usr/bin/env python3
"""python3 video.py STRACE-ORDNER ziel.h26x   zieht den rohen Videostrom (Kanal 4a) aus einer Tablet-Aufnahme."""
import collections, sys
from duml import Strom
from strace2duml import lesen


def bloecke(ordner):
    s = Strom()
    for t, ri, d in lesen(ordner)[0]:
        if ri == 0:
            for art, b in s.rein(d):
                if art == "video":
                    yield t, b


def nals(es):
    i = es.find(b"\0\0\1")
    while i >= 0:
        j = es.find(b"\0\0\1", i + 3)
        yield i, es[i + 3:j if j >= 0 else len(es)]
        i = j


if __name__ == "__main__":
    b = list(bloecke(sys.argv[1]))
    es = b"".join(d for _, d in b)
    open(sys.argv[2], "xb").write(es)
    dauer = b[-1][0] - b[0][0]
    print(f"{len(b)} Bloecke, {len(es)} Bytes, {dauer:.1f} s, {len(es) * 8 / dauer / 1e6:.2f} Mbit/s")
    print("Blockgroessen", collections.Counter(len(d) for _, d in b).most_common(5))
    print("erste Bloecke", [d[:12].hex() for _, d in b[:4]])
    n = list(nals(es))
    print("NAL-Typen (H.265)", collections.Counter((x[0] >> 1) & 63 for _, x in n if x).most_common(8))
    alt = None
    teile = bild = 0
    for _, x in n:
        t = (x[0] >> 1) & 63
        teile += t < 32
        if t == 19 and x[2] & 128:  # first_slice_segment_in_pic_flag
            print(f"  Bild {bild}: Schluesselbild")
        if t == 40:  # DJI-SEI am Bildende: u16 Zaehler, ..., u32 Uhr in ms (nach je 2 Bytes ein ff)
            nr, ms = int.from_bytes(x[4:6], "little"), int.from_bytes(x[19:21] + x[22:24], "little")
            if teile != 3:
                print(f"  Bild {bild}: {teile} statt 3 Teile (Verlust)")
            if alt and (nr != alt[0] + 1 or ms - alt[1] > 100):
                print(f"  Bild {bild}: Zaehler {alt[0]} -> {nr}, Uhr +{ms - alt[1]} ms")
            alt, teile, bild = (nr, ms), 0, bild + 1
    print(bild, "Bilder")

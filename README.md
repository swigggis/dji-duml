# DJI Mini 4K — DUML notes & tooling

Reverse-engineering **notes** and **passive tooling** for talking to a DJI Mini 4K
over the RC‑N1C controller's USB cable, without DJI's Mobile SDK.

The Mini 4K (like the Mini 2 SE, Flip and Neo) was never added to DJI's Mobile
SDK, so no third‑party app (Litchi, Dronelink, Maven, …) can fly it. This repo
documents what the controller link actually speaks — the **DUML** protocol — and
ships small, read‑only tools to capture and decode it, so the aircraft can be
understood (and, in a separate project of my own, driven) without the SDK and
without a DJI account.

## What this is — and what it is NOT

**This repo contains:** the protocol findings ([`FINDINGS.md`](FINDINGS.md)), a
DUML frame codec, a passive USB recorder, and decoders for the recordings. These
are *building blocks and learnings*.

**This repo does NOT contain:** a ready‑to‑fly app, the flight‑control code
(virtual‑stick / arming sender), signed firmware, or any binary. None of the
tools here send flight commands — the codec file literally sends nothing, and the
recorder only relays bytes unchanged while logging them.

It also does **not** modify or bypass any flight limit, geofence or safety
behaviour, and it does **not** forge any identity, account or firmware signature.
Where it describes DJI's own height/distance behaviour, that is an *observation*
of how the aircraft behaves, not a circumvention of it.

## Legal / safety

For interoperability research on hardware **you own**. Reverse engineering for
interoperability is broadly permitted (e.g. EU Directive 2009/24/EC Art. 6), but
your local rules differ — check them. Fly only where it is legal, keep within the
rules for your weight class and region, and remember you are responsible for the
aircraft. DJI replaced its old hard geo‑fencing with an advisory warning‑zone
acknowledgement in 2024–2025; this project neither relies on nor defeats that.

## Hardware

Two ways to tap the controller↔phone USB link were used:

* **Raspberry Pi in the middle (preferred).** A Pi with USB‑gadget support
  (`dtoverlay=dwc2,dr_mode=peripheral`) pretends to be the phone towards the
  RC‑N1C (Android Accessory / AOA), and is USB host towards the real phone
  running DJI Fly. It passes every byte through unchanged and logs it. See
  [`tools/mitschnitt.py`](tools/mitschnitt.py) and the cable in
  [`docs/wiring.md`](docs/wiring.md).
* **`strace` on a rooted phone/tablet.** Trace DJI Fly's reads/writes on
  `/dev/usb_accessory` and convert the log with
  [`tools/strace2duml.py`](tools/strace2duml.py).

## Tools (`tools/`)

Small Python, no framework. Comments are in German (this started as a personal
project); the protocol is documented in English in `FINDINGS.md`.

| File | What it does |
|------|--------------|
| `duml.py` | DUML frame + USB‑block codec: CRC‑8/CRC‑16, parse and (for tests) build frames, reassemble the 512‑byte USB stream. **Sends nothing.** |
| `mitschnitt.py` | Passive man‑in‑the‑middle **recorder** (Pi/AOA). Relays bytes unchanged, writes a `.duml` capture. Creates no commands of its own. |
| `auswerten.py` | **Analyse** a `.duml` capture: timeline of markers, flight modes and app commands, or `--liste` for a histogram of command types. |
| `strace2duml.py` | Convert an `strace` capture from the phone side into a `.duml` file for `auswerten.py`. |
| `video.py` | Pull the raw H.265 live‑view stream out of a capture and parse the DJI SEI frame counter/clock. |
| `test_duml.py` | Unit tests for the codec, reassembly and the analyser. |
| `namen.json` | A small, hand‑picked command‑id → name table for the opcodes documented here. For the full table, see **dji‑firmware‑tools** (credits below). |

```bash
cd tools
python3 -m unittest test_duml        # run the tests (no hardware needed)
sudo python3 mitschnitt.py           # record (Pi set up as USB gadget)
python3 auswerten.py capture.duml    # decode a capture
python3 auswerten.py capture.duml --liste
```

> Captures (`.duml`) contain GPS position and serial numbers — don't share them.
> None are included in this repo for that reason.

## Findings

See **[FINDINGS.md](FINDINGS.md)** for the frame format, the device‑address map,
the CRC constants, the opcodes that were decoded (telemetry, GPS, gimbal,
joystick, keep‑alive), the live‑view/SEI timing, and notes on the aircraft's own
height/distance behaviour when it hasn't been released for flight.

## Credits & prior art

* **[dji‑firmware‑tools](https://github.com/o-gs/dji-firmware-tools)** (GPL) and
  its DUML dissector — the broad command‑set / command‑id naming comes from that
  community work; this repo only uses a small subset and credits it here.
* The AOA (Android Open Accessory) mechanism is Google's; DUML framing (the
  `0x55` header, CRC‑8/CRC‑16) is widely documented by the above.

Everything original here (the tools, the notes) is MIT‑licensed — see
[`LICENSE`](LICENSE). Not affiliated with or endorsed by DJI. "DJI", "Mini 4K"
and "DJI Fly" are trademarks of their owner, used here only to say what the code
talks to.

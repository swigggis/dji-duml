# Tap cable: RC‑N1C ↔ Raspberry Pi ↔ phone

> Status: paper design, **not yet verified on hardware**. Wire colours are not
> standardised — go by the meter, not the colour. The Pi's header pins are not
> reverse‑polarity protected; measure before the first power‑up. Remove the
> drone's propellers for early tests.

The Raspberry Pi 4/5 sits in the middle: it is a USB **gadget** towards the
controller and a USB **host** towards the phone, so it can relay and log the link
(see [`../tools/mitschnitt.py`](../tools/mitschnitt.py)).

```
 DJI RC‑N1C                    Raspberry Pi 4/5                 Phone (DJI Fly)
 upper port  ──Cable 1──▶  USB‑C (gadget)   USB‑A ──Cable 3──▶  USB‑C
 (USB host)   USB‑C↔C                                            (normal cable)
                              ▲ header (GPIO)
                              │ Cable 2
                        Powerbank / PSU  (USB‑A, 5 V, ≥ 3 A)
```

## Cable 1 — data tap (cut only, no soldering)

A short **USB‑C ↔ USB‑C, USB 2.0** cable between the RC‑N1C's upper port and the
Pi's USB‑C port. Open ~3 cm of the jacket in the middle; push the shield aside,
don't cut it.

* **Cut every VBUS (5 V) wire** and isolate both ends separately (this is "X1").
  Reason: otherwise the controller's 5 V and the powerbank's 5 V fight each other.
* Leave **D+ / D− / CC / GND intact**. **CC must pass through**, or the controller
  won't recognise anything.
* Probe: plug a phone through this cable into a USB‑C charger — it must **not**
  charge. If it charges, a 5 V wire is still intact.

## Cable 2 — power the Pi (four solder joints + a fuse)

Cut a USB‑A cable, keep the USB‑A end (≤ 30 cm, thick conductors). Shorten and
isolate white and green (D+/D−, unused).

* Red (+5 V) through a **3 A fuse (F1)** to **header pins 2 and 4** (5 V).
* Black (GND) to **header pins 6 and 9** (GND).
* Isolate every joint; label the leads.

The Pi is powered **only** through the header — never also from a supply on its
USB‑C port.

Measure before connecting the Pi:
* Cable 2 unpowered: no continuity between red and black.
* Cable 2 on the powerbank: pin 2 vs pin 6 reads **+4.9 … +5.2 V**. A minus sign
  means reversed polarity.

## Cable 3 — to the phone

A normal USB‑A → USB‑C charging cable, unchanged, from the Pi's USB‑A port to the
phone.

## Bring‑up

1. Power the Pi through Cable 2. `vcgencmd get_throttled` must report `0x0` — if
   not, make Cable 2 shorter or thicker.
2. Plug Cable 1 (RC‑N1C upper port ↔ Pi USB‑C), then Cable 3 (Pi USB‑A ↔ phone).
3. Enable the USB gadget on the Pi: `dtoverlay=dwc2,dr_mode=peripheral` in
   `config.txt`, reboot. Then run `mitschnitt.py`.

## Example parts

USB‑C 2.0 cable (e.g. a short 100 W USB 2.0 type), a spare USB‑A cable, four
female jumper leads, a 3 A fuse + holder, heat‑shrink, a multimeter.

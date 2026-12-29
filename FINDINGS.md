# Findings — DUML on the DJI Mini 4K (RC‑N1C, USB)

What the controller↔phone USB link carries, as observed on a Mini 4K with an
RC‑N1C controller. These are observations from captured traffic; byte offsets are
zero‑based into a command's payload unless noted. Command‑set naming follows
dji‑firmware‑tools (see README credits).

Nothing here modifies or bypasses a flight limit, geofence or signature; the
control opcodes are named, not scripted.

## 1. Transport: USB blocks

Over USB the bytes arrive in 512‑byte packets. Logical blocks are framed as:

```
55 CC <chan> <art>  <len:u32-le>  <payload …>            padded with 0x00 to 512
```

Channels seen (`chan`,`art`):

| bytes        | channel |
|--------------|---------|
| `0x49 0x57`  | `duml`  — control/telemetry frames (below) |
| `0x4A 0x57`  | `video` — raw H.265 live view |
| `0x30 0x75`  | `datei` — file transfer |

A short packet (length not a multiple of 512) ends a transfer — this matters when
relaying, so packet boundaries must be preserved (see `mitschnitt.py`).

## 2. DUML frame

Inside a `duml` block, each frame is:

```
off  size  field
0    1     0x55                      magic
1    2     length | 0x0400 (LE)      low 10 bits = total frame length n
3    1     CRC‑8 of bytes 0..2
4    1     src   (low 5 bits = device address)
5    1     dst   (low 5 bits = device address)
6    2     seq (LE)
8    1     type  (bit 0x80 = response/ack)
9    1     cmd‑set  (cs)
10   1     cmd‑id   (ci)
11   …     payload
n-2  2     CRC‑16 (LE) over bytes 0 .. n-3
```

Opcodes are written `cs/ci` in hex throughout.

### CRC constants

* **CRC‑8** (header): reflected, poly `0x8C`, init `0x77`.
* **CRC‑16** (whole frame): reflected, poly `0x8408`, init `0x3692`.

See `duml.py` for the exact reference implementation.

### Device addresses (low 5 bits of src/dst)

`0` all · `1` camera · `2` **app** · `3` **flight controller (FlyC)** ·
`4` **gimbal** · `5` center · `6` **controller (RC)** · `7` Wi‑Fi ·
`8` video‑air · `9` radio‑air · `10` PC · `11` battery · `12` ESC ·
`13` video‑ground · `14` radio‑ground · `17` vision‑MC · `18` vision‑FPGA.

## 3. Telemetry opcodes (drone → app)

### `03/43` OSD General Data
High‑rate flight state. Byte **30** (`& 0x7F`) is the **flight mode**:

| val | mode | val | mode |
|----|------|----|------|
| 1  | ATTI | 15 | RTH |
| 6  | GPS  | 17 | JOYSTICK (virtual stick) |
| 9  | HOTPOINT | 31 | SPORT |
| 11 | AUTO‑TAKEOFF | 41 | MOTOR START |
| 12 | LANDING | 43 | CINE |
| 14 | WAYPOINT | | |

Horizontal velocities (north/east) are also in this packet — cross‑checked
against commanded values in flight to confirm the control sign/axes.

### `03/44` OSD Home Point  (~1 Hz) — the release state
* Byte **36** `& 0x1F` = **HeightLimitStatus** (call it *reason*):
  `1` no GPS · `5` **normal (released)** · `6` NFZ · `7` novice ·
  **`10` = REALNAME → not released for flight.**
* `float32` at byte **37** = the current **height limit** in metres.

This is the key finding behind "the drone won't take app control": see §6.

### `03/53` FlyC Vis Avoidance Param  (~10 Hz)
Bit **`0x200`** set = a border / warning‑zone has been reached.

### `04/05` Gimbal Params  (gimbal → app, ~10 Hz)
`i16/10` degrees: **pitch @0** (negative = down), **roll @2**, **yaw @4**.
Verified on the device: `−90°` = straight down, upper stop `+20°`. While the
motors are stopped (e.g. battery swap) this reads garbage up to ±175°, so values
beyond ±95° should be discarded.

### Variable type `0x07`
Date (`ea 07 0c 1c` = 2026‑12‑28) + time + an ASCII serial/ID string.

## 4. Live view (H.265) and timing — `video.py`

The `video` channel carries raw H.265. The DJI **SEI** NAL (type `40`) at the end
of each picture carries a `u16` frame counter and a `u32` clock in ms. Using that
clock, the **camera→app latency measured ~100 ms** (an earlier guess of 250 ms was
too high). Caveat: once DJI Fly has run, the drone keeps streaming H.265 without
regular keyframes until power‑off, so a freshly started decoder can show black
until the drone is power‑cycled.

## 5. App → drone opcodes (named, not scripted)

For completeness, the opcodes the app emits. This repo ships **no** sender for
them.

* `03/20` **Send GPS To Flyc** — the app feeds position to the FlyC. The scale is
  degrees × **1e6** (not 1e7).
* `03/80` **Navigation Mode Set** — switches who has control: payload `01` hands
  control to the app ("ground station"), `02` returns it to the RC.
* `03/8e` **App Joystick Data** — the virtual‑stick channel (app stick input).
* `03/da` **FlyC Detection** — an advancing keep‑alive the app emits while it has
  control.
* `04/0c` **Gimbal Ext Ctrl** — gimbal tilt command, observed rate‑limited to
  ≤20°/s over roughly −20°..+88° down.
* `03/0e` Emergency Stop · `03/1c` Set Date/Time · `00/0e` Heartbeat/Log.

## 6. Release state & self‑imposed limits (observation)

Until the aircraft is **released** for flight, `03/44` reports *reason* `10`
(REALNAME) and a reduced height limit. In that state the Mini 4K **accepts app
control only close to home** — measured roughly **19–21 m** horizontally and about
**30 m** vertically — and `03/53` raises the border bit at the edge. Once released,
`03/44` reports *reason* `5` and a height limit of **120 m**.

Release was granted through DJI Fly (sign‑in + acknowledging the warning zone).
It was lost after a battery swap early on, but later appeared to **persist across
power cycles**, suggesting it is stored on the aircraft rather than re‑pushed by
the app each boot.

This project **observes** that behaviour; it does not change the limits. A sane
client simply reads `03/44`, and if the drone is not released, stays within the
drone's own envelope and tells the user to release it in DJI Fly first.

## 7. Capture setup

* **Pi in the middle** (`mitschnitt.py`): the Pi first enumerates as Google/Android
  (`idVendor 0x18D1`, `idProduct 0x4EE1`), waits for the RC‑N1C to push its
  identity via AOA control requests (`51` get‑protocol, `52` send‑string,
  `53` start), then switches to accessory mode (`idProduct 0x2D00`). From then it
  relays bytes both ways, unchanged, and logs them.
* **strace on a rooted phone** (`strace2duml.py`): trace DJI Fly's reads/writes on
  `/dev/usb_accessory` and convert the log.

Captures contain GPS and serial numbers — keep them private.

## 8. Status of the wider project

The control side (image‑recognition tracking that flies via the virtual‑stick
channel, and point‑by‑point "missions" since the 4K accepts no native waypoint
upload) lives in a separate app that is **not** part of this repo. As of writing,
the "follow" mode has flown for real; everything else was simulation‑ and
ground‑tested. This repo is the protocol groundwork only.

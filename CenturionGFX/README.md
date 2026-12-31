# CenturionGFX v0.1

Python 3.9+ serial graphics terminal, designed for Raspberry Pi 4 Model B.
The host (e.g. Centurion CPU6) computes the game state, ray intersections,
projection and visibility. The Pi receives commands and draws pixels,
primitives, text and host-projected wall columns. The synthetic demo is
only a test of the terminal, not a CPU6 game engine.

## Installation on Raspberry Pi OS

Connect a true USB-to-RS-232 adapter to the Pi and use the correct Centurion
serial cable. Check DTE/DCE, signal ground and any RTS/CTS or DTR/DSR
requirements; never connect RS-232 voltage directly to the Pi GPIO.

From this extracted directory:

```sh
sudo apt update
sudo apt install python3-pygame python3-serial
sudo usermod -aG dialout "$USER"
# Log out and back in for dialout group membership.
ls -l /dev/serial/by-id/ /dev/ttyUSB*
python3 centurion_gfx.py --help
```

Alternatively use a virtual environment and pip:

```sh
sudo apt install python3-venv
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

The program uses SDL via Pygame and needs an active graphical session unless
`--headless` is given. No root privileges are needed for normal operation.

## Quick start

No Centurion needed:
```sh
python3 centurion_gfx.py --demo --window 960x720 --resolution 320x240 --stats
python3 centurion_gfx.py --input-file example.gfx --window 960x720
python3 centurion_gfx.py --headless --input-file example.gfx --capture test.png
```

Default Centurion serial settings, ASCII graphics protocol:
```sh
python3 centurion_gfx.py --port /dev/ttyUSB0 --baud 9600 \
  --data-bits 7 --parity E --stop-bits 1 --flow-control none \
  --window 960x720 --resolution 320x240 --stats
```

Fullscreen, using 800x600 logical coordinates:
```sh
python3 centurion_gfx.py --port /dev/ttyUSB0 --resolution 800x600 --fullscreen
```

Compact binary protocol (host MUST be configured to match; 19,200 baud on
the documented Centurion four-port MUX requires appropriate hardware):
```sh
python3 centurion_gfx.py --port /dev/ttyUSB0 --protocol binary \
  --baud 19200 --data-bits 8 --parity N --stop-bits 1 \
  --flow-control none --resolution 320x240 --fullscreen --stats
```

Add `--splash` to show the cpu6Doom title screen with the message
`Awaiting cpu6 connection`. The first game `PRESENT` replaces the title.
Deploy the `CenturionGFX` directory to the Pi so `window_controls.py` and
`assets/` stay beside `centurion_gfx.py`.

Window close button or F12 exits. F12 is reserved locally. Ctrl-C works
in the shell. Start with the existing host baud rate before trying faster
rates. Change the flow control to match the actual MUX cabling.

## Startup arguments

| Argument | Default | Meaning |
|---|---|---|
| --window WIDTHxHEIGHT / --screen-size | 960x720 | Physical window dimensions, resizable |
| --resolution WIDTHxHEIGHT | 320x240 | Logical drawing dimensions |
| --fullscreen | off | Use current native display mode; window size ignored |
| --display INDEX | 0 | SDL monitor index |
| --port / --com-port DEVICE | /dev/ttyUSB0 | Serial device, COM name on Windows, or pySerial URL |
| --baud N | 9600 | Baud rate |
| --data-bits N | 7 | 7 or 8 for this application |
| --parity N/E/O/M/S | E | None/even/odd/mark/space |
| --stop-bits 1/1.5/2 | 1 | Stop bits (driver/hardware dependent) |
| --flow-control MODE | none | none, xonxoff, rtscts, dsrdtr |
| --protocol ascii/binary | ascii | Wire protocol |
| --keyboard-mode auto/raw/events/off | auto | auto = raw for ASCII, events for binary |
| --font-size N | 12 | Font size in logical pixels |
| --fps N | 60 | Maximum display/event loop rate, not host frame rate |
| --splash | off | Show the cpu6Doom title screen and loop its music until the first frame |
| --stats | off | Host update rate, RX/TX and error counts in title/log |
| --auto-present | off | Draw immediately after each primitive; otherwise PRESENT required |
| --text-mode | off | Start in basic line-oriented text display (ASCII only) |
| --sprite-dir PATH | none | Load numbered PNGs (0.png through 255.png) |
| --demo | off | Generate synthetic commands; no serial port is opened |
| --input-file PATH | none | Replay a protocol file; no serial port is opened |
| --headless | off | SDL dummy display |
| --capture PATH | none | Save final logical front buffer as PNG on normal exit |
| --duration SECONDS | 0 | Exit after specified duration (0 = keep running) |

Window scaling preserves aspect ratio with nearest-neighbor scaling and
letterboxing. Test capture is the logical framebuffer, not the scaled
window. Replay plus capture exits at EOF. Replay without capture stays open
until closed; a replay processes as quickly as possible, not at wire speed.
The built-in demo can be run in either wire protocol. Binary mode requires
8 data bits and disallows XON/XOFF to protect raw data.

The default graphics mode expects commands. `GFX OFF` enables a limited
line-by-line scrolling text display, and `GFX ON` returns to graphics mode.
This is **not** full ANSI, VT100 or Centurion-specific terminal emulation.
It does not display partially transmitted prompts or interpret cursor
control sequences. Use a conventional serial terminal for the host OS until
a real terminal emulator is added.

## ASCII protocol v1

Commands are case-insensitive; terminate each with CR, LF or CRLF.
Whitespace separates arguments. Quote text with double quotes to preserve
spaces or apostrophes; numbers are decimal or 0x-prefixed hexadecimal.
Coordinates are signed 16-bit integers, with (0,0) at upper-left.
Rectangle sizes are nonnegative and limited to 32767. Offscreen primitives
are clipped. Colors are palette indices 0..255 or inline #RRGGBB.
Indices 0..15 start with the standard 16-color EGA palette, indices 16..255
with an RGB332 mapping. PALETTE affects subsequent drawing, not pixels
already stored in the framebuffer.

| Command | Arguments | Function |
|---|---|---|
| GFX | ON or OFF | Clear display and switch graphics/basic text mode |
| CLEAR | color | Clear logical back buffer |
| PIXEL | x y color | Draw a pixel |
| LINE | x1 y1 x2 y2 color | Draw a line |
| RECT | x y width height color | Draw outline |
| FILL_RECT | x y width height color | Draw filled rectangle |
| VLINE | x y1 y2 color | Vertical line |
| TEXT | x y color "string" | Draw text |
| SPRITE | id x y | Blit an optional locally loaded numbered PNG |
| PALETTE | index r g b | Set palette entry, bytes 0..255 |
| WALL_FRAME | base64 [ceiling floor] | Draw host-projected columns |
| SPRITE_SPAN | id x y width height first end | Draw a clipped world sprite in the back buffer |
| PULSE | Optional `MISS` or `AGAIN` | Flash the arm, play the pulse, and show the result if supplied (ASCII only) |
| SOUND | `PICKUP`, `STUN`, or `EXIT` | Play the effect and show the matching notice (ASCII only) |
| NOTICE | `UNPOWERED` or `BLOCKED` | Show the matching gameplay notice (ASCII only) |
| PRESENT | none | Atomically copy the back buffer to the displayed logical front buffer |

The back buffer is retained after PRESENT, enabling incremental updates.
Unrecognized or invalid frames are logged and discarded. Input lines are
bounded at 16384 bytes; the decoder discards an oversize line through its
next terminator. There are no ACKs or retransmissions. The host should
send complete frames periodically and pace writes to the receiver.

Example:
```text
GFX ON
CLEAR 0
PALETTE 42 30 140 180
FILL_RECT 20 20 100 80 42
LINE 0 0 319 239 15
TEXT 10 110 15 "CPU6 says hello"
PRESENT
```

### Compact wall frames

The host sends pairs of bytes, one pair per projected screen column:

- Byte 0: projected wall height normalized to 0..255, where 255 fills the
  logical display height. A zero-height column displays only background.
- Byte 1: upper nibble = palette material (0..15), lower nibble = shade
  (0=black, 15=full palette brightness).
- The columns span the logical width uniformly; ceiling and floor are
  screen-aligned halves; walls are centered vertically at the horizon.
- ASCII uses Base64 (7-bit safe). Binary mode carries the pairs directly.
- `SPRITE_SPAN` uses a projected rectangle in 320?240 coordinates and an
  exclusive slice interval in the same 80-slice viewport as XGAME2.
  Slice `0` starts at the left edge. Sprite `0` is the creature, `1` the
  power cell, and `2` the stunned creature. Send world spans far to near
  after `WALL_FRAME`. Send the first-person arm (`3` idle, `4` powered)
  once with slice interval `0 80` after the world spans, then `PRESENT`.
  The text decoder also accepts `SPRITSPAN` from earlier native builds
  and the fixed-width CPL output where a negative coordinate's sign can
  touch the previous field.
- Send `PULSE` only after presenting a powered arm. The flash starts
  when the cue arrives and expires locally. The sound can still play
  when the current frame has no powered arm. `PULSE`, `SOUND`, and
  `NOTICE` draw their feedback over the current view.
- WALL_FRAME draws to the back buffer; usually follow with HUD or sprites
  then PRESENT.

This simplified format cannot describe multiple vertically separated wall
segments, sloping floors, texture coordinates or sprite depth. It is a
first-stage renderer for a grid/raycasting experiment, not a full Doom
sector renderer.

Example producer on a development computer:
```python
import base64
columns = bytes([200, 0x6f, 150, 0x6c, 80, 0x69, 50, 0x67])
print("WALL_FRAME " + base64.b64encode(columns).decode("ascii") + " 8 0")
print("PRESENT")
```

## Native compact SYS002 records

`XDRAWB` emits packed data through printable, CR/LF-delimited records.
The default ASCII stream decoder recognizes them automatically, including
in `--text-mode`. Use this with CRT2/MUX2 and `mux3_bridge.py --log-packets`.
For physical 7E1 links, use the usual ASCII serial options. See the
[native setup](../docs/BUILD_AND_RUN.md#compact-native-graphics-packets).

Tags are two uppercase ASCII characters. When present, the payload
immediately follows the tag and uses standard Base64. All lengths below
exclude record terminators.

| Tag | Record bytes | Contents |
| --- | ---: | --- |
| `BG` | 2 | Start graphics |
| `BW` | 130, 146, 162 or 194 | 80 exact height bytes, then `(exclusive end, style)` byte pairs and zero padding |
| `BR` | 218 | 80 interleaved `(height, style)` pairs for high run counts |
| `BS` | 18 | Skin and first slice as bytes, then signed X/Y and unsigned width/height/end as big-endian words |
| `B0`, `B1` | 2 | Draw the fixed idle or powered arm and present the frame |
| `BP`, `BC`, `BT`, `BX` | 2 | Pulse, pickup, stun and exit respectively |
| `BM`, `BA` | 2 | Pulse missed or creature already stunned |
| `BU`, `BL` | 2 | Arm unpowered or wall blocked |

`BW` selects the smallest supported width that fits. Its style runs
cover slices 0 through 79, and the final run ends at 80. The wall tags
use ceiling 8 and floor 0. Sprite spans follow a wall record and retain
CPU6 order and visibility. A commit displays the complete scene using
the corresponding arm overlay. The receiver checks record lengths,
Base64, run coverage, zero padding and sprite bounds. The printable
records use structural checks and UART parity where configured. The
separate COBS binary protocol below uses its own CRC and 8-bit transport.

## Window controls and sound effects

Click **About** for the project and audio credits. Click **Close About** or
press Esc to dismiss it. **Sound on** / **Sound off** controls both music and
effects for the current session and stops playback when switched off.
`--splash` loops the original `assets/cpu6doom-title.wav` while the title
is visible. The first displayed guest frame ends the loop. Turning sound
back on while the title is visible starts the loop again. The track was
created with OpenAI Sound for this project.

Gameplay notices appear near the top of the window, including with
sound off. A notice stays up for five seconds or until the next notice.
The level-complete message stays until a new graphics session starts.
The sender can update a notice without transmitting a new frame.

If SDL cannot initialize audio or load an effect, the window shows
**Sound unavailable** and still processes graphics. Run with `--stats`
to see counts of game sound cues received and effects started on the
mixer. Headless runs parse sound commands silently. Captures contain the
logical game frame.

CenturionGFX's original code, documentation, and assets are covered by the
project's [BSD-2-Clause license](../LICENSE).

The four WAV effects come from Freedoom 0.13.0. Keep the bundled
[license](assets/freedoom/COPYING.adoc) and [credits](assets/freedoom/CREDITS)
with these files when redistributing them. The
[asset notes](assets/freedoom/README.md) record the source and cue mapping.

## Binary protocol v1

Packets are COBS-encoded, with a zero-byte delimiter. COBS guarantees that
no zero byte occurs inside an encoded packet. The unencoded header/body is
big-endian, independent of host CPU byte order:

| Field | Bytes |
|---|---:|
| Protocol version (1) | 1 |
| Sequence number (wraps 0..255) | 1 |
| Opcode | 1 |
| Payload length | 2 |
| Payload | variable |
| CRC16 | 2 |

CRC-16/CCITT-FALSE: polynomial 0x1021, initial value 0xFFFF, no reflection,
no final XOR. Calculate over the entire unencoded header and payload
(exclude the CRC itself). Append CRC big-endian, COBS-encode, append 0x00.
The decoder validates the version, length, CRC, opcodes and argument sizes.
Sequence is exposed in the decoder for debugging; gaps are not tracked and
there is no retransmission/ACK. Maximum unencoded packet size is 16384
bytes. Malformed packets are discarded independently.

Notation: i16 = signed 16-bit, u16 = unsigned 16-bit, u8 = unsigned 8-bit.
All multibyte fields are big-endian. All binary colors are palette indices.

| Opcode | Command | Payload |
|---|---|---|
| 0x01 | CLEAR | u8 color |
| 0x02 | PIXEL | i16 x, i16 y, u8 color |
| 0x03 | LINE | i16 x1, y1, x2, y2; u8 color |
| 0x04 | RECT | i16 x,y; u16 width,height; u8 color |
| 0x05 | FILL_RECT | Same as RECT |
| 0x06 | VLINE | i16 x,y1,y2; u8 color |
| 0x07 | TEXT | i16 x,y; u8 color; rest UTF-8 text |
| 0x08 | SPRITE | u8 id; i16 x,y |
| 0x09 | PALETTE | u8 index,r,g,b |
| 0x10 | WALL_FRAME | u8 ceiling, floor; remaining bytes = column pairs |
| 0x11 | PRESENT | empty |
| 0x20 | KEY_EVENT | terminal-to-host event payload (see below) |
| 0x21 | GFX | u8 0 or 1; clears display in binary, no text mode |

The Python implementation includes `packet()`, `cobs_encode()`, and
`cobs_decode()`. A CPU6 implementation can follow the same algorithm.

Example generating a binary replay file:
```python
from centurion_gfx import packet
import struct
with open("example.bin", "wb") as out:
    out.write(packet(0x01, bytes([0]), 0))
    out.write(packet(0x05, struct.pack(">hhHHB", 20, 20, 100, 80, 12), 1))
    out.write(packet(0x11, b"", 2))
```

Then:
```sh
python3 centurion_gfx.py --protocol binary --data-bits 8 --parity N \
  --input-file example.bin
```

Each 80-column wall-only frame uses 160 column bytes, two background
bytes, a seven-byte header/CRC, ~2 COBS framing bytes and an additional
~9-byte PRESENT packet. The theoretical wire-rate ceiling is about
5.3 FPS at 9600 baud, 8N1, before any HUD commands, CPU6 rendering or
flow-control delays. The Pi itself is not the bandwidth bottleneck.

### Keyboard return channel

The default ASCII protocol uses raw ASCII keystrokes (Enter=CR,
Backspace=BS, arrows=ANSI escape sequences). It ignores non-ASCII Unicode.
The event mode supports both presses and releases and sends:

```text
KEY DOWN 26 0 119 w
KEY UP 26 0 0 w
```

Fields are event, SDL scancode (decimal), SDL modifier bitmask (decimal),
Unicode code point (decimal, zero if absent), SDL key name (rest of line).
ASCII event records end in CRLF. Binary KEY_EVENT packets (0x20) carry the
same record encoded as ASCII without CRLF. They have their own outgoing
sequence. Raw keyboard mode is disabled in binary mode.

## Validation

```sh
python3 -m unittest -v
```

Test coverage includes ASCII validation, CR/LF handling, malformed and
oversize commands, binary COBS framing, CRC error recovery, randomized COBS
round trips, keyboard encoding, drawing pixels/rectangles/wall columns,
front/back buffer separation, CLI settings, and a real Linux virtual
serial-port (PTY) integration test with fragmented writes. The PTY test uses
8N1 because virtual terminals may not support real 7E1 framing.

During development, the test suite passed 13 tests on Linux with Python
3.12, Pygame 2.6.1 and pySerial 3.5. The ASCII and binary headless demos
also completed successfully. Actual Raspberry Pi 4 HDMI behavior,
hardware serial framing/handshaking, Centurion driver compatibility and
physical end-to-end throughput have not yet been tested.

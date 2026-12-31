![Splash](/CenturionGFX/assets/cpu6doom-splash.png)

# cpu6Doom

cpu6Doom is an original first-person 2.5D game experiment for the Centurion
CPU6 running its native operating system. The playable level, *The Green
Exit*, has three connected bays, a power cell, a creature, and a green exit.
Pick up the cell to power the player's arm and pulse the creature.

The CPU6 runs the game and computes the view. CenturionGFX draws that view on
a PC or Raspberry Pi, displays gameplay notices, and plays audio locally.

This project is intended as a starting point for a hopefully much more complete
playing experience.

## Quick start on Meisaka's WebCenREE emulator

### 1. Prepare the Centurion guest

Open [Meisaka's WebCenREE emulator](https://eciv.net/meisaka/cen/cen.html) and
boot Centurion OS from an authorized working copy of your disk image. You'll
need the native `P.CPL` compile/link jobstream, `APLIB` with `CLREC`, and JCL
consoles open on CRT0 and CRT1. A bootable OS image and compiler are separate
prerequisites.

Import [ZGAME.CPL](wallserial/ZGAME.CPL) and [ZDRAWB.CPL](wallserial/ZDRAWB.CPL)
into the guest as ASCII source files named `ZGAME` and `ZDRAWB`. Use your
existing file-transfer workflow or a Centurion editor such as `S.KOMPOZ`.
These commands assume the sources and executables live on guest drive 1.

```text
P.CPL GAME 1 LST XREF X
P.CPL DRAWB 1 LST XREF X
```

Use the two sources from the same checkout so their mailbox versions match.

Prepare one **disposable, shareable random-access file** for the mailbox.
```text
.NEW IPC400 on 1 'C' 1T
```

The programs open it as class 1 with 400-byte records and need keys 1 through
4. **Both jobs overwrite records 3 and 4.** The examples below use `IPC400`
on drive 1. Substitute your scratch file name and drive in both places.

### 2. Start the bridge and graphics window

From the project directory in PowerShell, install the dependencies and
start the bridge. The examples use Python 3.12. On Linux or a Pi, use
`python3` from an environment with the same dependencies installed.

```powershell
py -3.12 -m pip install -r CenturionGFX/requirements.txt
py -3.12 wallserial/mux3_bridge.py --log-packets
```

In a second PowerShell window, from the same directory, start CenturionGFX.
Wait for `CenturionGFX connected.` in the bridge window.

```powershell
py -3.12 CenturionGFX/centurion_gfx.py --port socket://127.0.0.1:42647 --text-mode --splash
```

### 3. Route the emulator's CRT2 output

In WebCenREE, open **Remote**, set **Control Mode** to **Local**, and connect
to `ws://127.0.0.1:42646/`. If the address field already displays `ws://`,
enter just `127.0.0.1:42646` and click **Connection**. Allow browser access to
the local bridge if prompted.

Under **Settings → Serial Config**, set **MUX2** to **Extern (or CRT)**,
**CRT2** to **Extern (or MUX)**, and **Ext2** to **tcp / CenturionGFX**.
Leave **Force RTS** off for MUX2 and keep CRT0 and CRT1 as local consoles.
The tested setup uses **Cycle Locked** for **Timer Interrupt**. If **Ext2**
is grayed out, check the WebSocket connection first.

**NOTE! Currently the performance is hindered by the effective speed of the emulators serial port.
It seems to have an effective measured throughput of about 600 baud. On real hardware at 9600 baud,
the game should become playable.**

### 4. Run both tasks and play

On **CRT1**, confirm `.IOA` shows the shared file on `SYS001` and `CRT2` on
`SYS002`. Run the renderer and wait for `RENDERER READY`.

```text
.USE IPC400 ON 1 FOR SYS1 SHAR
.USE CRT2 FOR SYS2
.IOA
.RUN XDRAWB ON 1
```

On **CRT0**, confirm that the same scratch file is assigned to `SYS001`, then
run the game. Either task can start first. Starting the renderer first gives
you a visible preflight check before the game starts.

```text
.USE IPC400 ON 1 FOR SYS1 SHAR
.IOA
.RUN XGAME ON 1
```

The first scene appears in CenturionGFX. Press keys in **CRT0** without Enter
and wait for the emulator to deliver each view.

| Key | Action |
| --- | --- |
| `4` / `6` | Turn left / right |
| `8` / `2` | Move forward / backward |
| `5` | Pulse |
| `0` | Quit |

Press `5` at the start to see **ARM UNPOWERED. FIND THE POWER CELL.** on
CRT0 and in CenturionGFX. The [full keystroke table](docs/BUILD_AND_RUN.md#crt0-keystrokes-for-all-gameplay-notices)
walks through all seven notices. It expects 30 accepted snapshots and 30
frames sent. For a blank display or stalled write, follow the
[CRT2 text and frame smoke test](docs/BUILD_AND_RUN.md#native-serial-frame-smoke-test).

![Play](/docs/screenshots/centuriongfx-power-cell-and-creature.png)

## How the pieces fit

| Component | Role |
| --- | --- |
| [`XGAME`](wallserial/ZGAME.CPL) | Runs on CRT0. Reads keys and owns movement, collision, pickup, stun, and exit state. |
| [`XDRAWB`](wallserial/ZDRAWB.CPL) | Runs on CRT1. Reads snapshots, computes wall and sprite visibility, and sends compact graphics records via `SYS002`. |
| [WebCenREE bridge](wallserial/mux3_bridge.py) | Relays the emulator's external serial channel over local TCP. It can log human-readable packet summaries. |
| [CenturionGFX](CenturionGFX/README.md) | Draws to a 320×240 logical viewport, scales the display, and handles notices and sound. |

See the [architecture](docs/ARCHITECTURE.md) for the mailbox and graphics
protocol. [Build and run](docs/BUILD_AND_RUN.md) covers the native jobs and
benchmarks, and [benchmark results](docs/BENCHMARKS.md) record local and
native measurements separately.

## Verify locally

```powershell
py -3.12 wallserial/check_split.py
py -3.12 CenturionGFX/test_centurion_gfx.py
```

The source model checks the mailbox exchange, wall and sprite calculations,
and compact packet output. The receiver suite checks decoding and drawing.
Native compilation, emulator timing, and physical serial performance are
verified separately. To regenerate `ZGAME`, `ZDRAW`, and `ZDRAWB`, run
`py -3.12 wallserial/build_split.py`.

## Credits and licensing

- **Eric Lundquist** created cpu6Doom, with development assistance from OpenAI Codex.
- **Meisaka Yukara** created WebCenREE and the bundled [`imxu.py`](wallserial/imxu.py) serial proxy code, which includes its license notice.
- The [Freedoom 0.13.0 sound effects](CenturionGFX/assets/freedoom/README.md) retain their [license](CenturionGFX/assets/freedoom/COPYING.adoc) and [credits](CenturionGFX/assets/freedoom/CREDITS). The title music was created for this project with OpenAI Sound.

The project's original code, documentation, and assets are available under
[BSD-2-Clause](LICENSE), the two-clause BSD license used by FreeBSD. The bundled
serial proxy and Freedoom effects retain the separate licenses listed above.

See [provenance](docs/PROVENANCE.md) for the source archive and keep local OS
images, manuals, and raw captures outside the public repository.

# Build, run, and collect test results

## Native Centurion

The project convention is Z-prefixed CPL source and X-prefixed executable.
Upload each text file to the appropriate Centurion source file (e.g.
ZGEOINT), keeping ASCII line boundaries and column layout. Compile with
the native CPU6 P.CPL jobstream. Example used in testing:

```text
.USE CRT0 FOR SYSRDR
P.CPL GEOINT 1 LST XREF X
```

Respond to the storage-library prompt as appropriate for the target
installation (newline when no library is required). Check the assembly
listing and compiler job log; do not proceed using a stale executable.
After the job returns to the terminal:

```text
.RUN XGEOINT
```

Running GEOINT without the X prefix can produce JX13-FILE NOT FOUND.
Use the actual compiled filename. Equivalent targets: XMATHTST, XMATH16,
XMATH32, XGEOTST, XGEOOPT, XPROJ, XSEMTST, XSEMOWN, XDSKTST, XDSKBUF,
XDSKSPN, XIPCTST and XIPCECH. Compile/link as required on the user's
installation; not every older target has a captured successful build.

### Arithmetic programs

| Source | Batch menu | Operations | Purpose |
| --- | --- | --- | --- |
| ZMATHTST | 1/2/3 = 200/1000/4000 batches | 3200/16000/64000 | Native CPL 4-byte integer copy/add/sub/M/D/Q8.8 |
| ZMATH16 | same | same | 16-bit assembly copy/add |
| ZMATH32 | same | same | Variable-width native ZAD, registers, M/D, Q8.8 and Q16.16 byte extraction |

16 operations and one SVC 7 per batch. Each has empty-loop baseline.
MATH32 additionally verifies negative rounding; status and final results
must match before accepting timing. Prefer 4000 batches for resolution.
Subtract same-run baseline from each elapsed value for incremental operation
cost, rather than treating raw timings as raw instruction cycles.

### Geometry programs

| Source | Vertices | Frames | Angle/menu |
| --- | --- | --- | --- |
| ZGEOTST | 1/2/3=32/64/128 | 1=20, 2=100, 3=2-frame trace | Fixed 45-degree test |
| ZGEOOPT | same | 1=20, 2=100 | 1=45°, 2=22.5° |
| ZPROJ | same | 1=20, 2=100, 3=400 | same |
| ZGEOINT | same | 1=20, 2=100, 3=400 | same |

Select zero to exit and enter 1 at capture prompts to continue. Record a
screenshot for each pass, including initial menu selections and terminal
messages. Report failed checks, not just the times.

First run XGEOINT with 1,1,1. If every pass verifies, run 3,2,1,
3,2,2 and eventually 3,3,1/3,3,2 for precise times. Do not assume
integrated speedups from isolated benchmarks. Geometry FPS includes only
geometry and yield overhead, not actual rendering or wire time.

### Near-plane segment clip test

Upload `geoclip/ZGEOCLP.CPL` as `ZGEOCLP`. Compile with the native jobstream:

```text
.USE CRT0 FOR SYSRDR
P.CPL GEOCLP 1 LST XREF X
```

After a successful compile, run `.RUN XGEOCLP`. No menu selections are
needed. Expect `CASES VERIFIED` with value `16`, then
`NEAR CLIP TEST COMPLETE.` A mismatch stops on the first failed case and
prints its number and actual result. The test checks all output values,
the table cursor and its guard; it does not write test data to disk or
measure timing. Capture the compiler and run output for target validation.

### Wall geometry integration test

Upload `walltst/ZWALLT.CPL` as `ZWALLT`. Compile and link with:

```text
.USE CRT0 FOR SYSRDR
P.CPL WALLT 1 LST XREF X
```

After a successful build, run `.RUN XWALLT`. The test takes no inputs.
Expect `CASES VERIFIED` with value `18`, followed by
`WALL INTEGRATION TEST COMPLETE.` The captured native run verified all
18 cases. See [Benchmark results](BENCHMARKS.md#8-zwallt--wall-geometry-integration).
The test yields after each segment and prints no timing data.

A mismatch prints the case number, output word number and signed
decimal values for the actual and expected words. The 15 output words
are numbered from 1.

| Words | Output |
| --- | --- |
| 1–8 | Rotated AX, AZ, BX, BZ, each high word then low word |
| 9 | Status (0 for rejected geometry, 1 for kept, 2 for range failure) |
| 10–13 | Clipped AX, AZ, BX, BZ |
| 14–15 | Projected X of A and B |

Cases 1–8 use 45° and cases 9–16 use 22.5°. Case 17 uses 45° and
crosses the near plane with a depth span greater than 32,767. Case 18
uses 22.5° and projects both signed X word limits. Cases 3/4 and 10/11
repeat each crossing with the endpoint order reversed. Cases 6/7 and
15/16 expect range failures.

### Crossing-wall batch benchmark

Upload `wallbench/ZWALLB.CPL` as `ZWALLB`, then compile and link with
the native jobstream:

```text
.USE CRT0 FOR SYSRDR
P.CPL WALLB 1 LST XREF X
```

Run `.RUN XWALLB` after a successful build. Select `1` for the first
native run, then repeat separately at larger sizes. The menu goes
from `1` through `5` for 1, 4, 8, 16 and 32 segments per batch, with
`0` to exit. Each selection runs one preflight and two timed passes.

| Menu | Segments per batch | Timed SVC 7 calls in throughput pass | Batches in sampling pass |
| ---: | ---: | ---: | ---: |
| 1 | 1 | 3,200 | 640 |
| 2 | 4 | 800 | 160 |
| 3 | 8 | 400 | 80 |
| 4 | 16 | 200 | 40 |
| 5 | 32 | 100 | 20 |

Expect `PREFLIGHT: ALL OUTPUT WORDS AND GUARDS VERIFIED.`,
`THROUGHPUT PASS VERIFIED.`, `BATCH SAMPLE PASS VERIFIED.` and
`WALL BATCH BENCHMARK COMPLETE.` Capture both timing reports. A
word mismatch reports phase, segment, word and expected and actual
values. Use the same [output word map](#wall-geometry-integration-test)
as XWALLT.

### Wall viewport and Pi reference replay

Upload `wallview/ZWALLV.CPL` as `ZWALLV`. Compile and link with the
native jobstream:

```text
.USE CRT0 FOR SYSRDR
P.CPL WALLV 1 LST XREF X
```

After a successful build, run `.RUN XWALLV`. The test takes no
inputs. Expect `WALL SLICES VERIFIED` with value `80`, then
`WALL VIEWPORT TEST COMPLETE.` A mismatch reports a one-based slice
number, field (1 for reciprocal depth or 2 for the height/material word)
and the signed actual and expected words. The first native run verified
all 80 slices. See [Benchmark results](BENCHMARKS.md#10-zwallv--wall-viewport-verification).

The checked-in `wallview/preview.gfx` contains the reference frame
formatted as `WALL_FRAME` and `PRESENT`. Replay it through
CenturionGFX on a development machine or the Pi.

```sh
python CenturionGFX/centurion_gfx.py --input-file wallview/preview.gfx
```

Run `python wallview/check_wallv.py --preview wallview/preview.gfx` to
regenerate it. The verified native test prepares its own frame in
`WWIRE` for serial transmission.

### Native serial frame smoke test

Upload `wallserial/ZWALLS.CPL` as `ZWALLS`. Build it with
`P.CPL WALLS 1 LST XREF X` and run `.RUN XWALLS`. After the viewport
checks pass, select `1` for a frame on the active console, `2` for a
short text probe on SYS002, or `3` for a frame on SYS002. Select `0` to
exit. Start CenturionGFX in `--text-mode` for the text probe.

The WebCenREE serial probe passed on CRT2. At the CRT0 command prompt,
issue `.USE CRT2 FOR SYS2`, then use `.IOA` to check that it lists
`SYS002 CRT2`. Leave CRT1 on its local terminal. In **Serial Config**,
set **MUX2** to **Extern (or CRT)**, **CRT2** to **Extern (or MUX)**
and **Ext2** to **tcp / CenturionGFX**. MUX2 Force RTS was off with the
working route. See the [Centurion JCL notes](https://github.com/Nakazoto/CenturionComputer/wiki/JCL-(Job-Control-Language)#ioa).

Run option `2` and look for `MUX3 TEXT PROBE.` in CenturionGFX. The
probe text is fixed and the tested route is MUX2. CenturionGFX received
18 bytes and decoded one command with zero errors. The browser CRT2
panel still showed its character pattern with the external route selected.

Once the probe arrives, rerun with option `3`. XWALLS sends `GFX ON`,
a 231-character `WALL_FRAME` record and `PRESENT` to SYS002 while
diagnostics stay on CRT0. The frame remains visible once the program
stops. For option `1`, enter `0` followed by Enter to return the display
to console mode.

The SYS002 output uses `FILE TX:SYS002,SEQ,CLASS=1`. The CPL manual
(chapter X.1) describes class 1 as device-independent and unbuffered.
The earlier declaration used the default console-only class 0 and
aborted with `AB 17-ILLEGAL ASGN-LIOCS` when opened with PRT0 assigned.
The class 1 declaration passed on Centurion with PRT0 assigned. The
first CRT2 attempt waited after selecting `2`. The current probe
announces each I/O call on CRT0 before attempting it:

| Last message on CRT0 | SYS002 operation in progress |
| --- | --- |
| `SYS002 OPENING.` | Open the assigned device for output |
| `SYS002 OPEN OK. WRITING PROBE.` | Write the text record |
| `SYS002 WRITE OK. CLOSING.` | Close the device |
| `SYS002 PROBE SENT.` | All three operations returned successfully |

The CPL manual (chapters III, VI and XI) documents the enlarged
formatted line buffer (`LL=240`), strings and formatted `WRITE` used
here. The first console capture showed `WALFRAME` in the command
field. The current version builds `WALL_FRAME` from explicit ASCII
words. If the receiver rejects a frame, capture the raw bytes to check
the header and whether the device driver splits the long record.

Run `python wallserial/build_walls.py` to regenerate the standalone
source from ZWALLV. Run `python wallserial/check_walls.py` to verify the
source-model encoder, both output routes and the CenturionGFX decode
path. The native SYS002 probe and full reference-matching frame reached
CenturionGFX through CRT2. Check `.IOA` before selecting `3`. The native
frame attempt with SYS2 unassigned aborted with `AB 33` and succeeded
after `.USE CRT2 FOR SYS2`. See the [native run record](BENCHMARKS.md#11-zwalls--native-console-frame-output).

### Native frame-loop benchmark

Start your WebCenREE bridge and one PC CenturionGFX receiver on the
working CRT2/MUX2 route. Run CenturionGFX with `--stats` to monitor
received bytes, decoded commands and errors. Upload
`wallserial/ZWALLF.CPL` as `ZWALLF`, then compile and link it.

```text
P.CPL WALLF 1 LST XREF X
```

From CRT0, assign and confirm the output device before each run.

```text
.USE CRT2 FOR SYS2
.IOA
.RUN XWALLF
```

Confirm `.IOA` shows `SYS002 CRT2`. Choose `1` for a one-frame smoke
run, then repeat the commands and choose `2` for one 20-frame batch.
Choose `3` to repeat 20-frame batches until you press **Ctrl+C** on
CRT0. Option `3` reports fresh totals after each batch and keeps SYS002
open between batches. `0` exits before the preflight. Each timed frame
redraws the same scene.

If `FRAMES SENT` rises on CRT0 while CenturionGFX stays at `RX 0`,
check **Remote → Connection** in WebCenREE and confirm **Ext2** lists
the graphics receiver. A gray **Ext2** selector with no advertised port
indicates WebCenREE is waiting for its bridge connection. Reconnect
WebCenREE after restarting the bridge.
The guest can complete writes to the browser's CRT2 when the external
connection is missing.

The CRT0 report gives frame count and elapsed tenths for geometry,
verification and payload packing, Base64 encoding, and serial writes.
Loop elapsed time includes the bookkeeping between frames. The untimed
preflight, device open, `GFX ON` and close are outside the timing window.
The last frame remains on screen when the program ends.

For a clean 20-frame run, expect `FRAMES SENT` = 20 and
`WALL FRAME LOOP COMPLETE.`. On the verified emulator route the receiver
should gain 4,848 bytes and 41 decoded commands with zero new errors.
The CenturionGFX exit summary should show 21 additional presentations,
including the initial screen clear from `GFX ON`. Use the count deltas
if CenturionGFX was already running for the smoke test. In repeat mode,
each subsequent batch adds 40 commands and 4,840 bytes on the same
route. CPL timing ends after the last write returns. CenturionGFX counts
show what reached the PC.

Regenerate the source with `py -3.12 wallserial/build_wallf.py` and run
`py -3.12 wallserial/check_wallf.py` to verify the modeled loop and
command stream. The one-frame smoke test and the 20-frame benchmark
completed on the live PC route. Repeat mode still needs a native run.

### Native camera sweep

Use the working CRT2/MUX2 route and one CenturionGFX receiver with
`--stats`. Upload `wallserial/ZWALLM.CPL` as `ZWALLM`, then compile and link.

```text
P.CPL WALLM 1 LST XREF X
```

On CRT0, assign SYS002, check that `.IOA` lists `SYS002 CRT2`, then run
XWALLM and choose `1`.

```text
.USE CRT2 FOR SYS2
.IOA
.RUN XWALLM
```

The camera turns at a fixed position. The five views are 22.5, 11.25,
22.5, 33.75 and 22.5 degrees. CenturionGFX shows each frame as it
arrives and leaves the original view on screen at the end. The previous
XWALLF run suggests roughly 4 to 5 seconds per frame on this emulator.

Expect `PREFLIGHT SLICES VERIFIED` = 80, `FRAMES SENT` = 5 and
`WALL CAMERA SWEEP COMPLETE.`. With CR LF endings, CenturionGFX should
receive 1,218 bytes and 11 commands with zero new decode errors. The
exit summary should show six additional presentations, including the
initial clear. `0` exits before preflight.

Regenerate with `py -3.12 wallserial/build_wallm.py` and check with
`py -3.12 wallserial/check_wallm.py`. The local checker verifies frame
contents, failure handling and the decoded stream. The emulator run
sent five frames in 23.8 guest seconds and the user confirmed the live
sweep on the PC. See the [run record](BENCHMARKS.md#native-emulator-run).

### Native interactive camera test

Keep the CRT2/MUX2 bridge connected to CenturionGFX. Upload
`wallserial/ZWALLP.CPL` as `ZWALLP` and compile from CRT0.

```text
P.CPL WALLP 1 LST XREF X
```

Assign SYS002 and confirm `.IOA` lists `SYS002 CRT2` before running.

```text
.USE CRT2 FOR SYS2
.IOA
.RUN XWALLP
```

The program verifies the 80 starting slices and displays the initial
view. At each CRT0 prompt, enter one digit and press Enter.

| Key | Action |
| --- | --- |
| `4` | Turn left |
| `6` | Turn right |
| `8` | Move forward along the current heading |
| `2` | Move backward along the current heading |
| `0` | Close SYS002 and leave the last frame displayed |

Turning uses the three verified headings of 11.25, 22.5 and 33.75 degrees.
Translation uses a quarter-unit step in Q8.8 at the current heading.
The camera can move up to 96 raw Q8.8 units from the start on each
world axis. A command that would cross a limit prints a message and
keeps the current view. At the measured XWALLM pace, allow around five
seconds per update. Wait for the next prompt before issuing a command.

For a smoke run, enter `4, 6, 8, 2, 6, 4, 2, 8, 0`, one digit per prompt.
Each pair of opposite commands should restore the initial view. CRT0
should report `FRAMES SENT` = 9, including the initial frame, and
`WALL CAMERA TEST COMPLETE.`. If CenturionGFX is running with `--stats`,
expect a gain of 2,186 bytes and 19 commands with zero new decode errors
on the CR LF route. The exit summary should gain 10 presentations,
including the screen clear.

Regenerate with `py -3.12 wallserial/build_wallp.py` and verify the source
with `py -3.12 wallserial/check_wallp.py`. The user confirmed that the
line-input version worked as expected on the emulator. The one-byte
input method is covered in the [CPU6 notes](CPU6_NOTES.md#console-input-without-newline).

### First playable level

For the cpu6Doom title screen on the PC, add `--splash` to the receiver
command. With the existing WebCenREE bridge running, use:

```powershell
py -3.12 CenturionGFX/centurion_gfx.py --port socket://127.0.0.1:42647 --text-mode --splash
```

The title stays up through `GFX ON` and is replaced by the first complete
game frame. A previously compiled `XGAME1` can run directly with the
same CRT2 assignment.

Keep the working CRT2/MUX2 bridge and CenturionGFX connected. Upload
`wallserial/ZGAME1.CPL` as `ZGAME1` and compile from CRT0.

```text
P.CPL GAME1 1 LST XREF X
.USE CRT2 FOR SYS2
.IOA
.RUN XGAME1
```

Check that `.IOA` lists `SYS002 CRT2`. `XGAME1` should verify 80 starting
slices and draw the first view. Tap `4` or `6` to turn left or right by
45 degrees, `8` or `2` to move forward or backward, and `0` to quit. Each
key is read immediately without Enter. Wait for the display after each
accepted command. A blocked move prints `WALL BLOCKED.` on CRT0 and keeps
the view in place. The final view stays on screen when the level ends.

For a short control check, tap `4`, `6`, then `0`. The heading should wrap
left from the starting direction, return to it, and report three frames.

For a complete run from spawn, tap `6`, five `8`s, `4`, then seven `8`s.
This should pass through the opening and reach the green wall. Expect
`EXIT REACHED. LEVEL COMPLETE.`, `FRAMES SENT` = 15 including the initial
view, and a return to the CRT0 console. The modeled stream contains one
`GFX ON` and 15 frame/present pairs, or 3,638 bytes with CR LF. Around five
seconds per view is an estimate from XWALLM on the same setup. XGAME1 has
no native timing result yet.

The native playthrough used six diagonal steps instead of five and reached
the exit in 16 frames. Both routes start from spawn and use seven final
forward steps. See the [benchmark record](BENCHMARKS.md#16-zgame1---first-playable-map).

Regenerate with `py -3.12 wallserial/build_game1.py` and check with
`py -3.12 wallserial/check_game1.py`. The source model checks the route
and frame data.

### Three-bay Green Exit

Restart the PC or Pi receiver with the updated `CenturionGFX/centurion_gfx.py`
and use the working CRT2/MUX2 graphics route. The creature and pickup art
are built in. Upload `wallserial/ZGAME2.CPL` as `ZGAME2` and enter on CRT0:

```text
P.CPL GAME2 1 LST XREF X
.USE CRT2 FOR SYS2
.IOA
.RUN XGAME2
```

Check that `.IOA` lists `SYS002 CRT2` and that startup verifies 80 slices.
Tap the keys individually. After `6`, tap `8` six times. Tap `4`, then `8`
five times. To enter the third bay, tap `6`, `8` four times, then `4`.
Continue with `8` seven times. The fourth of those final seven steps
collects the cell and prints `PICKUP COLLECTED.`. The final step presents
the exit view and prints `EXIT REACHED. LEVEL COMPLETE.`. The source
model expects 27 frames including spawn on this route.

Run `py -3.12 wallserial/check_game2.py --preview tmp/game2-route.gfx` to
produce a host replay. Open it with
`py -3.12 CenturionGFX/centurion_gfx.py --input-file tmp/game2-route.gfx`.
The replay route adds two steps around the pickup to verify it can only
be collected once. Native compilation, wire timing and the load footprint
remain to be measured.

### Two-task Green Exit

Generate the two sources with `py -3.12 wallserial/build_split.py`.
Upload `wallserial/ZGAME.CPL` as `ZGAME` and `wallserial/ZDRAW.CPL` as
`ZDRAW`. Compile these with the native `P.CPL` jobstream. `ZGAME`
declares the APLIB routine `CLREC` with `EXTERNAL CLREC` and uses it
to clear the mailbox record at startup.

```text
P.CPL GAME 1 LST XREF X
P.CPL DRAW 1 LST XREF X
```

On each terminal, assign **SYS001** to the same shared, disposable
400-byte random-record file used for the IPC benchmark. Records 1 and 2
are semaphore keys. Both programs overwrite records 3 and 4, so check
both assignments with `.IOA` before launching the programs. Run one game
and one renderer per mailbox. Restart CenturionGFX on the PC or Pi with
the updated script so it recognizes the gameplay notices. Compile both
tasks as a matching version 6 pair. Use the working CRT2/MUX2 route.

Start either task first. Each allows 10 minutes for the peer at startup.

- On CRT1, issue `.USE CRT2 FOR SYS2`. Verify `SYS002 CRT2` with `.IOA`
  and run `.RUN XDRAW`. It reports `RENDERER READY` after preflight.
- On CRT0, run `.RUN XGAME`. The first frame is sent automatically once
  the renderer is ready. Use `4` and `6` to turn, `8` and `2` to move,
  `5` to pulse and `0` to quit. Each key works without Enter.

On exit or quit, `XGAME` reports `SNAPSHOTS ACCEPTED` and `XDRAW` reports
`FRAMES SENT`. Compare both counts once both tasks have returned. The
stop request follows the final snapshot so the renderer can finish
presenting it.

#### CRT0 keystrokes for all gameplay notices

Start a fresh `XGAME` with the matching version 6 `XDRAWB` renderer
and CenturionGFX running. Wait for the first view, then press these
keys on CRT0 without Enter. Spaces group the keys. Pause after each row
until the expected message or view arrives. The emulator can take
several seconds to deliver a frame.

| Step | CRT0 keys | Expected CRT0 and CenturionGFX result |
| --- | --- | --- |
| 1 | `5` | `ARM UNPOWERED. FIND THE POWER CELL.` appears over the starting view. |
| 2 | `6 888888` | Turn right and take six diagonal steps. Wait for the view at the first corner. |
| 3 | `8` | `WALL BLOCKED.` The seventh diagonal move hits the wall and the view stays put. |
| 4 | `4 88888 6 8888 4 8` | Enter the third bay. The cyan power cell is ahead on the left and the red creature is farther ahead on the right. |
| 5 | `8 8 8` | The cell stays visible after each of the first two steps. On the third, `PICKUP COLLECTED.` appears, the cell disappears, and the arm shows a cyan lens. |
| 6 | `5` | `PULSE MISSED.` The arm flashes over the same view. |
| 7 | `8 6` | Step forward and turn right to face the creature. |
| 8 | `5` | `CREATURE STUNNED.` The arm flashes and the next frame shows the shorter blue-gray pose. |
| 9 | `5` | `CREATURE ALREADY STUNNED.` The arm flashes again over the same view. |
| 10 | `4 88` | `EXIT REACHED. LEVEL COMPLETE.` The notice appears after the final frame and stays up until the next game starts. |

All seven notices should appear on both CRT0 and CenturionGFX. Each
CenturionGFX notice stays visible for five seconds or until a new
notice arrives. The level-complete notice stays up. Notices also work
with **Sound off**. With sound on, expect three pulse sounds and one
each for pickup, stun, and exit. CRT0 should report `SNAPSHOTS ACCEPTED`
30 and CRT1 should report `FRAMES SENT` 30.

The native CRT0 playthrough produced all seven notices and reported 30
accepted snapshots. The close-cell fix was checked in the local model and
by replaying the compact output in CenturionGFX. To check it on the guest,
rebuild `XDRAWB` with `P.CPL DRAWB 1 LST XREF X` and pause after each
keypress in step 5. Run `py -3.12 wallserial/check_split.py` for the
automated encounter and blocked-move checks.

If CenturionGFX reports `unknown command SPRITSPAN`, restart it with
its updated script and run the two jobs again from the start of the
level. The updated receiver accepts the spelling seen in that native
output and the standard `SPRITE_SPAN` spelling. To update the native
sender, upload the new `ZDRAW.CPL` and rerun `P.CPL DRAW 1 LST XREF X`.
The renderer builds the sprite command prefix from raw bytes, matching
the way it builds the wall-frame prefix. For the corrected encounter,
build `XGAME` as well so pulse aiming uses the corrected arithmetic.

If CenturionGFX reports `invalid number '0-'` or a similar token,
restart the updated receiver and run a fresh session. The receiver
can read fixed-width sprite records where the minus for an offscreen
coordinate touches the preceding numeric field. The updated receiver also accepts version 3 graphics streams.

`XDRAW` error 8 in phase 16 means it rejected the request on record 3.
`XGAME` error 7 in phase 5 means it rejected the reply on record 4.
Both tasks print the fields they read in a rejected record after the
mailbox closes. The renderer also prints the camera and object fields.
The first request should show stun 0, sequence 1, version 3, type 1,
map 2 and tail 1001. Its accepted reply should show type 3 and tail 2001,
with the other tags repeated. A rejection reply uses type 4.
Rebuild both executables together for protocol version 3. In the
native listing, `MTAIL` should start 396 bytes (`018C` hex) after the
start of the `DREC` data. Run each executable from its intended volume.

### Connecting the WebCenREE emulator to CenturionGFX

The live emulator's **Remote → Connection** control opens a WebSocket
to the address in its `ws://` field. The default is
`ws://127.0.0.1:42646/`. The external port selectors under **Settings →
Serial Config** become available once the server handshake advertises
at least one serial port.
The author's [imxu proxy](https://github.com/Meisaka/imxu/blob/main/imxu.py)
implements that handshake.

For a PC with no COM ports, use the loopback bridge, which imports the
[bundled proxy](../wallserial/imxu.py) from `wallserial/`. From the
project directory, start the bridge and then open CenturionGFX from a
second PowerShell window.

```powershell
py -3.12 wallserial/mux3_bridge.py
```

```powershell
py -3.12 CenturionGFX/centurion_gfx.py --port socket://127.0.0.1:42647 --text-mode
```

The bridge serves one receiver at a time. Close any earlier live test
receiver and look for `CenturionGFX connected.` in the bridge log before
sending a frame to a new window. If an earlier receiver took the frame,
run XWALLS option `3` again once the new receiver is connected.

In the emulator, keep **Control Mode** on **Local**, leave the address
at `127.0.0.1` and click **Connection**. Chrome may ask whether
`eciv.net` can access apps and services on this device. If you approve
the connection, use the MUX2 and Ext2 settings above for the verified
CRT2 route. The bridge listens only on the PC's loopback address.
The Windows TCP connection transfers bytes directly. Baud and parity
settings apply to a physical serial connection.

To use physical serial hardware or a Windows COM pair, run the
author's proxy directly. The example assumes `COM5` is available and
the Centurion channel uses 9600 7E1.

```powershell
py -3.12 -m pip install pyserial
py -3.12 wallserial/imxu.py --serial-list
py -3.12 wallserial/imxu.py --serial "COM5,9600e71"
```

Use the same Python for installing pySerial and running imxu. If
`--serial-list` returns an empty list, create the virtual COM pair or
connect your serial hardware before running `--serial`. Use the port
names from the list.

Leave imxu running. In the emulator keep **Control Mode** on **Local**,
use the loopback address and click **Connection**. In **Serial Config**
set **MUX3** to **Extern** and select the advertised `COM5` endpoint in
**Ext3**. Open the matching `COM6` endpoint in CenturionGFX.

MUX3 is commonly configured as a printer port at 300 baud. On the
current WebCenREE guest, PRT0 sent its probe to the parallel printer
transcript. The guest device that targets serial MUX3 remains to be
identified. Send a short text record to the selected guest device to
verify routing before running graphics. Keep the current CRT0
session for control. See the
[Centurion MUX board notes](https://github.com/Nakazoto/CenturionComputer/wiki/MUX-Board).

`mux3_bridge.py` supplies a TCP endpoint for the author's proxy
protocol. The local test passed the emulator protocol handshake,
bidirectional byte transfer and a pixel-for-pixel comparison against
the CenturionGFX replay. The live WebCenREE guest delivered the full
native frame through CRT2/MUX2 and the loopback bridge to CenturionGFX.

### Compact native graphics packets

Upload `wallserial/ZGAME.CPL` as `ZGAME` and `wallserial/ZDRAWB.CPL`
as `ZDRAWB`. Compile the matching version 6 tasks with
`P.CPL GAME 1 LST XREF X` and `P.CPL DRAWB 1 LST XREF X`. On CRT1,
assign the same shared scratch file to SYS001 and CRT2
to SYS002, then run `XDRAWB` in place of `XDRAW`. Start `XGAME` on CRT0
with its usual shared SYS001 assignment. The CRT2/MUX2 configuration
stays at the existing settings. Start the bridge and display in separate
PowerShell windows before the guest jobs.

```powershell
py -3.12 wallserial/mux3_bridge.py --log-packets --trace tmp/mux-compact.json
py -3.12 CenturionGFX/centurion_gfx.py --port socket://127.0.0.1:42647 --text-mode --stats
```

Use a fresh trace filename each time. The bridge prints decoded packet
sizes, wall and sprite summaries, frame commits, and gameplay cues. The
trace contains the original bytes and arrival times. A log byte count
excludes the record terminator. The existing `--text-mode` automatically
recognizes these packets. Use the arm and creature route above, compare
both guest frame counts, and check the bridge for rejected records.

The compact sender uses packed binary fields carried in printable
records for the established CRT2 path. The raw 8-bit transport needs
its own validation. `wallserial/ZBINP.CPL` supplies a small `WRITEB`
probe for that check. Start the bridge with a fresh trace filename.
Reconnect the emulator and select `tcp / CenturionGFX` on Ext2. Start
CenturionGFX and wait for `CenturionGFX connected.` in the bridge log.
The bridge signals CTS to the emulator while this TCP client is connected.
On CRT0, assign SYS002 with `.USE CRT2 FOR SYS2` and run `XWALLS` option
`2`. Wait for `MUX3 TEXT PROBE.` in CenturionGFX to verify the established
text route before testing raw data.

Upload the diagnostic `ZBINP` and compile with `P.CPL BINP 1 LST XREF X`.
Run `.USE CRT2 FOR SYS2` and `.RUN XBINP` with the same connections. CRT0
prints each stage before opening SYS002, writing the start marker, writing
32 raw bytes, writing the end marker, and closing SYS002. If it waits, note
the last CRT0 line and stop the bridge with Ctrl+C to preserve the capture.
Use the
intended serial framing on both ends of a physical link. The full
32-byte comparison includes bit 7, so select eight data bits for that
check. Compare the bytes between `BINPBEGIN` and `BINPENDED`, excluding
any leading or trailing record terminators surrounding the block.
Keep the CR and LF inside the block.

```text
00 01 07 10 11 13 1B 1F 20 7E 7F 0A 0D 40 55 41
80 81 87 90 91 93 9B 9F A0 FE FF 8A 8D C0 D5 C1
```

This PowerShell command extracts that block from a bridge capture saved
with `--trace tmp/binprobe.json` after stopping the bridge with Ctrl+C.

```powershell
py -3.12 -c "import json, pathlib; d=json.loads(pathlib.Path('tmp/binprobe.json').read_text()); b=b''.join(bytes.fromhex(x) for _,x in d['events']); print(b.split(b'BINPBEGIN',1)[1].split(b'BINPENDED',1)[0].strip(bytes([13,10])).hex(' '))"
```

An exact match establishes byte transparency for that device route and
configuration. The native `XBINP` build linked and reached
`SYS002 BINARY PROBE SENT` with SYS002 assigned to CRT2. A later run
stalled and its bridge trace contained zero received bytes. The 32-byte
comparison still requires a capture from a working connection. The added
CRT0 diagnostics and `XDRAWB` still need a native build and target run.

### Capturing one XWALLF frame for serial pacing

In your bridge PowerShell window, stop the current bridge with Ctrl+C and
start it with a fresh trace filename. Reconnect WebCenREE and CenturionGFX
using the CRT2/MUX2 setup above.

```powershell
py -3.12 wallserial/mux3_bridge.py --trace evidence/private/bridge-mux2.json
```

1. Keep the emulator in **Local** control mode with **Timer Interrupt**
   set to **Cycle Locked**. In the emulator tab, open Chrome DevTools and
   choose **Sources > Snippets > New snippet**. Paste the contents of
   `wallserial/mux_trace.js` into the snippet editor and run the snippet.
   The console should show `Capturing MUX2`.
2. On CRT0, issue `.USE CRT2 FOR SYS2` and `.RUN XWALLF`, then select
   option `1`. Wait for `WALL FRAME LOOP COMPLETE`.
3. In that tab's DevTools **Console**, type and run
   `copy(JSON.stringify(cpu6MuxTrace.stop()))`. This removes both browser
   hooks and copies the capture JSON to the clipboard. In PowerShell,
   save it using a fresh filename.

   ```powershell
   Get-Clipboard | Out-File -Encoding utf8 -NoClobber evidence/private/browser-mux2.json
   ```

4. Stop the trace bridge with Ctrl+C so it saves the buffered arrivals.
   Compare the two traces from the repository root.

   ```powershell
   py -3.12 wallserial/compare_mux_trace.py evidence/private/browser-mux2.json evidence/private/bridge-mux2.json
   ```

The comparison uses the exact reference `WALL_FRAME` and `PRESENT` bytes
and includes their record endings in the timing. The browser hook counts
scheduled CPU microcycles in hardware step batches and divides by 83,333
for an estimate in nominal guest clock ticks. At normal fast emulator
settings it samples in 100-cycle steps. It also records the browser's
monotonic host clock. The bridge timestamps each decoded IMXP serial
packet before queuing it for CenturionGFX. Bytes in a packet share its
arrival timestamp. Compare gaps and durations within each clock domain.
The two host clocks have separate origins, so their absolute values do
not give per-byte latency. Both captures are bounded and the comparison
rejects a truncated trace.

For a local CRT trace, edit `portIndex` in the snippet and omit the bridge
file when tracing a reference frame. XWALLS option `1` emits that frame on
CRT0. Release its final prompt with `0`. Run each capture separately.

### Semaphore, disk and IPC programs (use only a disposable file)

**Write-test warning:** allocate/assign an appropriate, disposable SYS001
(SYS1) scratch file matching the FILE declarations before running. Disk
write/read mode overwrites records 1–128 and demands confirmation 7.
IPC writes keys 3 and 4 in disk mode. Make a backup and ensure the
assignment isn't the system or a valuable user file. Use a COPY of disk
images; never run destructive tests against an original image.

- ZSEMTST: measures 1000 HOLD attempts, success/free and busy counts,
  followed by 1000 SVC 7 calls. First run uncontended then use ZSEMOWN
  on a second terminal, same shared record/file, to hold record 1.
  After timing, release via the owner's prompt.
- ZDSKTST (unbuffered 400), ZDSKBUF (buffered 400), ZDSKSPN
  (spanned 2000): 128 operations per phase; option 1 reads only, option 2
  writes tagged records then verifies reads; sequential, dispersed stride 37
  and repeated record 64; write timing includes close.
- ZIPCECH: start responder first; choose mode and backoff.
- ZIPCTST: start requester on other terminal, same shared file/mode/backoff.
  100 handshakes. Mode 1 disk payload, mode 2 semaphore-only; backoff choices
  0,1,2,3 correspond to 0,4,8,16 yields per retry. Verify both endpoints and
  record elapsed tenths plus wait retries. Source's external CLREC dependency
  is provided by the native environment when linked correctly.
- Geometry/math file names use no data disk write tests. The benchmark
  loaders, disk definitions and actual jobstreams are not included in
  this snapshot beyond these original programs and notes.

## Local source model

At repository root:

```sh
python geoint/check_geoint.py
```

The Python checker verifies program structure, branches, balanced direct
X/Y/Z save/restore, tables, guards' buffer sizes and source instruction
behavior for all four integrated kernel paths. It tests counts 8/32/64/128
at both angles, matches the independent rotation/projection model, and
validates expected checksums and reciprocal errors. It does not simulate
the entire CPL compiler, CPU6 instruction encoding, OS or SVCs.

Run `python geoclip/check_geoclip.py` to check the clipping kernel against
an independent rational-arithmetic model. It checks the 16 target cases
and 5,000 generated segments in both endpoint orders. It does not execute
the CPL harness or establish native timing.

Run `python walltst/check_wallt.py` to verify the 18 XWALLT fixture records
against an independent geometry model, then check the DIRECT blocks for
output words, cursor updates, guards and the word-mismatch path.

Run `python wallbench/check_wallb.py` to verify the independent wall
references and the batched DIRECT code, including exact division
widths, cursors and guards. GTIME and SVC 7 require a native run.

Run `python wallview/check_wallv.py` to compare the viewport source
model's 80 slices to the independent reference, exercise mismatch
diagnostics, and validate the packed frame with the CenturionGFX parser.

If modifying the generator, regenerate and compare the CPL output against
the intended change before native compilation:
```sh
python geoint/build_geoint.py
python geoint/check_geoint.py
```

## Raspberry Pi

See [CenturionGFX/README.md](../CenturionGFX/README.md) for complete
Pi setup, serial CLI commands, sample replay, protocol, and unit tests.
The original Linux test suite passed 13 tests; this archive preserves
the source and test assets. Physical serial behavior remains unverified.

On a development computer or Pi from CenturionGFX:
```sh
python -m venv .venv
# On Linux / Pi: source .venv/bin/activate
# On Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest -v
python centurion_gfx.py --headless --input-file example.gfx --capture test.png
```

The replay and synthetic demo do not need a serial adapter. When moving
to physical hardware, begin at the existing 9600 baud 7E1 setting, use
a true RS-232 adapter, and verify transmit/receive/flow control.

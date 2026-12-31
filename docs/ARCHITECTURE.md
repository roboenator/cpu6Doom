# cpu6Doom architecture

*The Green Exit* runs as two native CPL tasks on the Centurion CPU6. `XGAME`
updates the world in response to CRT0 keys. `XDRAWB` computes the corresponding
view and sends it through the Centurion serial device. On the PC, the bridge
relays bytes and CenturionGFX draws the view. The same display application can
run on a Raspberry Pi.

```mermaid
flowchart LR
    Input[CRT0 keys] --> GAME[XGAME on CRT0]
    GAME -->|Snapshot or event| IPC[(SYS001 shared scratch file)]
    IPC -->|Request| DRAWB[XDRAWB on CRT1]
    DRAWB -->|Acceptance| IPC
    IPC -->|Reply| GAME
    DRAWB -->|SYS002 graphics records| CRT2[CRT2 / MUX2]
    CRT2 -->|Ext2 WebSocket| Bridge[Local Python bridge]
    Bridge -->|TCP byte stream| GFX[CenturionGFX]
    GFX --> Display[Game window and sound]
```

| Component | Main source | State it owns |
| --- | --- | --- |
| `XGAME` | [ZGAME.CPL](../wallserial/ZGAME.CPL) | Player position and heading, collision bounds, carried cell, creature stun, level exit |
| `XDRAWB` | [ZDRAWB.CPL](../wallserial/ZDRAWB.CPL) | Immutable wall map, copied snapshot, wall depth buffer, projected sprite spans, packet buffers |
| Bridge | [mux3_bridge.py](../wallserial/mux3_bridge.py), [imxu.py](../wallserial/imxu.py) | WebSocket session, one TCP display client, outbound byte queue, optional log and trace |
| CenturionGFX | [centurion_gfx.py](../CenturionGFX/centurion_gfx.py), [native_packets.py](../CenturionGFX/native_packets.py), [window_controls.py](../CenturionGFX/window_controls.py) | Drawing buffers, sprite art, splash, notices, pulse flash, sound, and window controls |

## XGAME and the mailbox

`XGAME` reads one byte at a time from CRT0 via `SYSIPT`. Movement uses eight
headings and signed Q8.8 coordinates. The game checks the full step against
the three bay boundaries and their connecting openings before changing the
player position. It decides when the power cell is picked up, whether a pulse
stuns the creature, and when the player reaches the exit. The creature stays
in one place. The simulation advances on accepted keys.

Both tasks open the same disposable 400-byte random-record file through their
own `SYS001` assignments. This contract is version 6.

| Record key | Role |
| --- | --- |
| 1 | `XGAME` holds this key to signal that a request is ready. |
| 2 | `XDRAWB` holds this key to signal that its reply is ready. |
| 3 | The game writes a snapshot, event, or stop request. |
| 4 | The renderer writes an acceptance or rejection. |

The game writes the request before acquiring key 1. The renderer copies and
validates the request, writes the reply, and acquires key 2. The game reads
that reply and frees key 1. The renderer observes the release and frees key 2
before it starts drawing. Acknowledgment means the renderer accepted the
request into private memory. The pixels arrive later. The renderer finishes its
current frame before accepting another request, which limits work in flight on
the cooperative CPU6 and slow serial path.

Either task can start first. Each detects new work through the lock exchange,
with sequence and version fields and tail values checked in both directions.
One game and one renderer use each mailbox. A blocked move, unpowered pulse,
miss, or repeated pulse at the stunned creature sends a cue over the existing
view. Movement, turns, picking up the cell, and stunning the creature can
produce new snapshots. A win follows the final snapshot, so the renderer can
present the final view before sending the exit cue. See the
[IPC contract](IPC_DESIGN.md) for the exact record layout and timeouts.

## XDRAWB and native graphics records

`XDRAWB` transforms wall segments into camera space, clips them to the near
plane, projects them, and picks the nearest wall at each of 80 slice centers.
The CPU6 keeps reciprocal depth for sprite occlusion and a height and style for
each output slice. Projected objects are drawn from far to near and sent as
runs of visible slices. The cell can render inside the wall near plane, using
its true bearing and depth with a cap on projected size. Cooperative `SVC 7`
yields keep the projection and packing loops bounded. See the
[CPU6 notes](CPU6_NOTES.md) and [geometry experiments](GEOMETRY_NOTES.md).

The native transport sends compact binary fields in printable Base64 records
through formatted `SYS002` writes. Two-character ASCII tags identify records.
A session starts with `BG`. Each scene starts with one wall record, can have
several sprite-span records, and ends with a frame commit.

| Records | Meaning |
| --- | --- |
| `BW` or `BR` | `BW` sends exact height bytes and runs of equal style. `BR` sends raw interleaved height/style pairs when runs cost more. |
| `BS` | Skin, projected rectangle, and the exclusive slice interval for a visible world sprite span. |
| `B0` or `B1` | Draw the idle or powered arm and present the completed frame. |
| `BP`, `BM`, `BA` | Pulse flash and sound, with a miss or already-stunned notice where applicable. |
| `BU`, `BL` | Unpowered or wall-blocked notice. |
| `BC`, `BT`, `BX` | Pickup, stun, and exit notices and audio cues. |

The compact path uses the established text-safe CRT2 route. Raw `WRITEB`
testing is deferred. The display also has a separate binary protocol for
other producers. See [native compact records](../CenturionGFX/README.md#native-compact-sys002-records)
for the byte layout, bounds, and record sizes. `ZDRAW.CPL` is the verbose ASCII
reference renderer. `build_split.py` generates both renderers and `ZGAME`.

## Local bridge

Within WebCenREE, native `SYS002` output reaches CRT2 and goes through MUX2 to
the endpoint selected on Ext2. On the PC, `mux3_bridge.py` uses the vendored
`imxu` proxy code for the emulator's WebSocket connection. The default
WebSocket port is `42646`. CenturionGFX connects to TCP port `42647`. Both
listeners bind to `127.0.0.1`, and the WebSocket upgrade checks the emulator
site's origin. The bridge advertises CTS while the TCP display is attached.

With `--log-packets`, the bridge decodes a copy for human-readable summaries.
The TCP client receives the original bytes. `--trace` collects arrival times
and hex byte chunks in a bounded local capture written when the bridge exits.
With `--text-mode`, CenturionGFX can also show a plain SYS002 probe before the
native graphics session starts. A physical serial setup can connect the
graphics receiver to a serial device directly. Physical link validation is
separate from the WebCenREE setup.

## CenturionGFX

CenturionGFX decodes records into drawing commands. Walls and sprite runs go
into a 320×240 logical back buffer. A frame commit draws the arm and presents
the complete view. Pygame scales the front buffer to the window. The CPU6 owns
world coordinates, visibility, and perspective. Pygame handles only the drawing
operations needed to display those results.

Gameplay cues can add a notice or pulse flash to the current display without
requesting another native frame. The window times those effects locally and
plays the bundled sounds. Muting leaves the notices visible. With `--splash`,
CenturionGFX owns the title screen and music until the first guest frame.
Gameplay controls in the documented setup come through CRT0.

## Verification and limits

The local source model checks the native mailbox exchange, compares wall words
and sprite spans against references, and checks that compact and verbose
streams produce the same drawing commands. The 30-frame encounter with the
close-cell fix uses 5,052 compact wire bytes against 10,615 verbose ASCII bytes
in that model, including CR/LF. The
[benchmark notes](BENCHMARKS.md#17-xdrawb-packet-size) record the exact scope.

The native CRT0 encounter reached the exit with 30 accepted snapshots and all
seven console notices. Native validation of the close-cell visual fix and
physical Centurion-to-Pi timings remain pending. The current map uses single
centered wall columns and untextured surfaces. Earlier native tests and
renderer experiments are preserved in [geometry notes](GEOMETRY_NOTES.md),
[benchmarks](BENCHMARKS.md), and the [roadmap](ROADMAP.md).

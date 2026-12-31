# Game and renderer on the Centurion

`wallserial/ZGAME.CPL` and `wallserial/ZDRAW.CPL` split the three-bay
Green Exit into two native Centurion tasks using the four-record mailbox
from the native IPC benchmarks. `XGAME2` is the single-task reference.
The local checker runs both sources together. Both tasks have reached
mailbox exchange under the native OS. The first captured run used version
1 and was rejected before the renderer presented a frame. A version 2
capture showed the same rejection, with reply tail 233 instead of 2001.
The earlier declaration put the tail at offset 398 by omitting the two
CPL string terminators from its size calculation. After correcting that
layout, a native version 2 playthrough reached the exit with 36 accepted
snapshots. Version 3 adds the arm and creature encounter. The first
native run reached the exit with 30 accepted snapshots but hit the
creature too early and displayed misplaced sprites. The corrected
sources use explicit arithmetic steps and the local checker applies CPL
evaluation order. A corrected native run confirmed the miss, stun and
exit. Version 4 carries a visual cue for each powered pulse. Version 5
adds explicit pickup and level-complete events. Version 6 also carries
gameplay notices so the graphics view can show the same feedback as CRT0.

## Process ownership

| Process | Owns | I/O |
| --- | --- | --- |
| `XGAME` | Input, player position, movement and collision, world objects, simulation and exit state | CRT0 and its own `SYS001` assignment to the IPC scratch file |
| `XDRAW` or `XDRAWB` | Map geometry, camera transform, clipping, projection, depth buffer, sprite visibility and frame encoding | CRT1 for diagnostics, `SYS001` to the same IPC file, `SYS002` assigned to CRT2 for graphics |
| CenturionGFX on PC or Pi | Title and numbered sprite artwork, drawing, gameplay notices and presentation | Existing CRT2/MUX2 route |

Start with the current command-driven game loop. The game publishes an
initial snapshot and another after each accepted turn, move or pulse hit.
Rejected movement and unsuccessful pulses leave the scene unchanged.
A blocked move or unsuccessful pulse sends a short gameplay cue
without generating a frame. When the scene changes, the renderer
receives a complete snapshot of camera and object state and can render
from that copy. A later change to independent simulation ticks should be driven by measured input
and render timing. The two tasks still share one CPU.

The earlier guest snapshot showed allocations of 10K for CRT0 and 6K for
CRT1. The OS allocates RAM dynamically, and the user confirms that CRT1
can use up to 30K. XGAME1's assembly span was 8,521 bytes. Measure the
loaded size and peak stack of each task and check that both allocations
fit concurrently.

## First IPC transport

Reuse the four-record layout from `XIPCTST` and `XIPCECH`. Both tasks open
the same disposable, shared random file using class 1 and 400-byte
records. Check the logical unit assignments on both terminals before
starting. A mailbox serves one game and one renderer at a time.

| Record key | Role |
| --- | --- |
| 1 | Game task holds it to advertise a request |
| 2 | Renderer holds it to acknowledge a response |
| 3 | Game writes one complete snapshot, then advertises it |
| 4 | Renderer writes a tagged response, then advertises it |

The game waits for key 2 to be free before its first request. It writes key
3 and holds key 1. The renderer sees key 1 busy, copies and validates key
3 in private memory, writes its response to key 4, then holds key 2. The
game sees key 2 busy and verifies the response before freeing key 1. The
renderer observes that release and frees key 2, completing the exchange.
The game waits for that release before publishing again. When checking for
a release, a task that acquires the other key frees it immediately. This
preserves the ordering already expressed by the benchmark pair.

The renderer starts geometry and serial writes after releasing key 2. An
acknowledgment means the snapshot has been accepted into private memory.
The renderer processes it before accepting another request, so a delayed
frame applies backpressure to the next exchange. The game can wait for its
next CRT0 input independently of the already accepted frame. Both tasks
use bounded waits and free only keys they acquired. Capture I/O status
before another CPL call can overwrite it. On timeout or invalid data,
report the phase and sequence, release owned keys and close the file. Start
a fresh session after failure. A successful disk write is still subject to
cross-task visibility on the native system. Verify that under the same
file class and assignments before relying on the protocol.

Both tasks start at sequence 1. Each writer replaces its payload before
holding its signal key. Leftover records on disk do not trigger an
exchange on their own. The run ID in version 1 provided an additional
check for a different session at the same sequence. The current protocol relies on
one game and one renderer per mailbox and on the OS making the completed
write visible before the signal is observed. Finish or stop both tasks
before restarting a pair.

Either task can start first. `XGAME` allows 10 minutes for the first
acknowledgment, including renderer startup and preflight. `XDRAW` allows
10 minutes for a request, including at startup and while the player is
at the prompt. Other waits inside an exchange have a 60-second limit.
`XGAME` sends a snapshot after each accepted action and sends an
acknowledged stop after quit or the final view. Each failed lock probe
backs off with four SVC 7 calls before retrying.

Versions 4 through 6 keep the version 3 record layout shown here. The
creature stun flag uses the previously reserved four-byte field. Both
programs use the same CPL record declaration. `XGAME` uses APLIB `CLREC`
to clear the record before sending its first snapshot. Check the native
assembler listing for `MPAD1` at offset 52, `MPAD2` at 224, and `MTAIL`
at 396 from the start of `DREC`. Each declared `STRING(171)` occupies
172 bytes because CPL reserves a terminator byte. The source checker
counts both terminators.

| Offset | Contents |
| --- | --- |
| 0?19 | Five four-byte integers for version, creature stunned (0 or 1), sequence, message type and map ID |
| 20?35 | Camera X and Z in signed Q8.8, heading index and pickup-carried flag |
| 36?51 | Creature X and Z, then pickup X and Z, in signed Q8.8 |
| 52?395 | Two 171-byte strings, each with a terminator |
| 396?399 | Four-byte tail tag |

The message types are snapshot (`1`), stop (`2`), accepted (`3`),
rejected (`4`), pulse miss (`5`), pulse hit with a changed scene (`6`),
pickup snapshot (`7`), successful exit (`8`), unpowered pulse (`9`),
pulse on an already stunned creature (`10`), and blocked move (`11`).
Type `2` covers quit and console read failure. Types `5`, `6`, `7`, and
`10` require a carried power cell. Types `6` and `10` require the stunned
creature flag, and type `9` requires an unpowered arm. The request tail
is sequence plus
1000. Replies echo
the request's sequence and use a tail bias of 2000. If the sequence is
out of range, `XDRAW` uses its expected sequence in the rejection reply.
`XDRAW` validates tags, heading, map and coordinate ranges before copying
state for rendering. Geometry and artwork are resident on their
respective endpoints. The mailbox carries camera and object state.

## Map and objects

Doom64KB is a reference for compact level and object data. Its documented
scope is 64 KB of RAM with room for ROM and selected Doom 1 maps. Use the
port as a design reference for a CPU6-specific layout. Freedoom is a
separate source of original Doom-compatible content under the BSD license.
Record version, asset provenance and applicable notices if a specific
Freedoom asset is selected. The first cpu6Doom extension uses an original
map and test objects.

The current map has a connected third bay, one stationary creature and
one power cell. `XGAME` handles pickup and the `5` action. Once powered,
a pulse stuns the creature if the player is in the third bay, within
range and aimed at it. The stun lasts for the rest of the run. The game
publishes a snapshot when the creature's state changes.

`XDRAW` chooses the world sprite from the creature's state and sends
visible spans clipped by the wall depth buffer. The creature is anchored
to the floor and lowers when stunned. The cell hovers above the floor.
The renderer chooses the arm pose
from the pickup flag and sends one screen-space `SPRITE_SPAN` after the
world sprites and before `PRESENT`. `XDRAW` sends `PULSE` for a hit,
`PULSE MISS` for a miss, and `PULSE AGAIN` for an already stunned
creature. `NOTICE UNPOWERED` and `NOTICE BLOCKED` carry the remaining
event-only feedback. CenturionGFX positions and scales each span using
the CPU6 coordinates and times the pulse flash on the current view.
`XDRAW` sends `SOUND STUN` after a hit pulse and `SOUND PICKUP` after
presenting the pickup snapshot. `SOUND EXIT` follows the final view.
These cues also show the matching notices. `XDRAWB` sends the same cues
using compact tags. CenturionGFX draws the text and plays sound locally.

## Native milestones

1. Compile and link both version 6 tasks on the native OS, check the
   record field offsets, and start both with a common scratch file.
2. Play the arm and creature route, compare the snapshot and frame counts,
   and exercise clean stop and restart on the same file. The local
   checker compares the 30-frame route's wall words with `XGAME2` and
   corrected world spans with an independent sprite calculation.
3. Measure IPC, rendering, serial time, input-to-`PRESENT` latency and
   both native load and stack footprints.

See [native run instructions](BUILD_AND_RUN.md#two-task-green-exit)
and [historical timing evidence](BENCHMARKS.md#1-early-native-os--disk-and-ipc-work).

## Upstream references

- [Doom64KB project and build notes](https://github.com/FrenkelS/Doom64KB)
- [Freedoom project and licensing overview](https://freedoom.github.io/about.html)

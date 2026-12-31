# Geometry experiments and earlier prototypes

These notes record the development of the CPU6 geometry and the earlier
single-task programs. See the [current architecture](ARCHITECTURE.md)
for the two-task game and [benchmark results](BENCHMARKS.md) for timings.

## Geometry format and math (as implemented in the CPL benchmarks)

A signed 16-bit raw fixed-point coordinate represents a horizontal X/Z
vertex (two big-endian words, 4 bytes). Camera translation uses raw
CAMX=256 and CAMZ=512, corresponding to Q8.8 values 1 and 2. A 16-entry
sine/cosine table represents angles in 22.5-degree steps, pairs of
signed Q8.8 words, 4 bytes per angle. The fixed benchmark uses 45 degrees
(offset 8, cos=181 sin=181) and 22.5 degrees (offset 4, cos=237 sin=98).
Integer approximations to trig are intentional.

Let dx = x - CAMX and dz = z - CAMZ. With C and S the Q8.8 sine/cosine
coefficients (C=cos, S=sin):

- Four-M rotation: RX = floor((dx*C - dz*S)/256),
  RZ = floor((dx*S + dz*C)/256).
- Three-M exact algebra: P=(dx+dz)*C, Q=dz*(C+S), R=dx*(S-C).
  RX = floor((P-Q)/256), RZ = floor((P+R)/256).
  Perform additions before extracting the scaled product. Do not scale
  each product prematurely; this changes rounding. Precompute C+S and
  S-C for the frame. Check arithmetic ranges for any expanded scenes.
- Byte extraction via `ZAD /P1(3),/RX(4)` from a signed 4-byte product
  gives a sign-extended 24-bit high field, equivalent to arithmetic right
  shift by 8. Negative values floor rather than truncate toward zero.
- Near plane: RZ must be strictly greater than NEARP=256 (raw).
  Rejected vertex: set projected X to zero and visibility flag to 0.
  Accepted vertex: projected X = CENTER + trunc(RX*FOCAL/RZ);
  CENTER=160, FOCAL=160. No line clipping/rendering is in these tests.
- With signed 16-bit RX and focal 160, |RX*160| <= 5,242,880, in signed
  24-bit range. This bound is conditional on RX and the denominator
  fitting the tested operand widths; check coordinate range and divisor
  before generalizing.
- Output record is big-endian RX, RZ, PX and VIS, 4 words / 8 bytes.
  The 128-vertex output and baseline buffers are each 1024 bytes with
  adjacent 4-byte guards set to 12345678.

### Reciprocal-table experiment

512 words (1 KiB), index floor(RZ/8). Near-rejected vertices never index
the table; for RZ > 4095 use exact 32/16-bit division. Coefficients
approximate FOCAL*65536/depth with depth bucketing; multiply RX by the
coefficient, add 65535 to negative products, sign-extend the high word,
then add CENTER. This bias implements truncation toward zero.
The table is tested for both data sets. It gives up to two pixels of
observed error at 45 degrees, one at 22.5; not a universal pixel bound
outside these data sets. Native 24/16 D is the preferred exact path.

### Geometry optimization results

Use three native M operations for rotation (not counting projection
multiplication), keep Y=input and Z=output live over a batch, and yield
using SVC 7 after 64 vertices (cap batch to frame size). X is reserved
for return-address safety and saved/restored when used as LUT pointer.
The integrated exact combination matched the baseline at 128 vertices,
400 frames at both 45° and 22.5°; see BENCHMARKS.md for timings and limits.

### Near-plane segment clipping

`geoclip/ZGEOCLP.CPL` tests clipping on the CPU6 after rotation and before
projection. It takes signed 16-bit camera-space X/Z endpoints. The original
point projector only accepts raw depth `Z > 256`, so the segment clipper
uses its first representable visible depth, `Z = 257`. Endpoints on that
plane are inside; a segment with two hidden endpoints is rejected. A
segment that reduces to a single point is also rejected.

For a crossing, choose the visible endpoint `(FX,FZ)` and the hidden
endpoint `(HX,HZ)` regardless of input order. Replace only the hidden
endpoint with `(FX + trunc((HX-FX)*(FZ-257)/(FZ-HZ)), 257)`. The offset
truncates toward zero (the intersection rounds toward `FX`), so reversing
the input only reverses the output; it cannot change the intersection.
The divisor is positive and at most 65,535. The scale is at most 32,510,
and the product magnitude is bounded by `65535 * 32510`, which fits a
signed 32-bit integer. Keep the divisor 32 bits: a 16-bit signed divisor
cannot represent the full depth span.

The standalone test yields after each case and verified all 16 cases on
the native target.

### Wall geometry integration test

`walltst/ZWALLT.CPL` takes world-space word endpoints and rotates them
using the three-M kernel at 45° and 22.5°. It keeps translated coordinates
in signed 32-bit fields because subtracting the camera position can exceed
a signed word. It checks the rotated coordinates against signed-word
limits before clipping. A range failure produces status 2. Near-plane
and zero-length rejections produce status 0. A surviving segment produces
status 1 and projects both clipped endpoints using exact 24/16-bit D.

Each case compares the full rotated coordinates, status, clipped
endpoints and projected X values. It checks the raw buffer cursor each
case and verifies the table cursor and three guards before reporting
completion. The test saves the case pointer and restores X/Y/Z before
one SVC 7 per segment. All 18 cases passed on the native target. The
correctness run was untimed.

### Crossing-wall batch benchmark

`wallbench/ZWALLB.CPL` processes a 32-segment frame at 22.5°, with
the camera position and exact math from XWALLT. Each of 16 crossing
walls appears in both endpoint orders. It precomputes the rotation
coefficients, keeps Y and Z live for input and output over a batch,
and checkpoints both cursors before restoring X/Y/Z and yielding.
Selectable batches contain 1, 4, 8, 16 or 32 segments. The raw input,
output and reference tables, guards and range constants occupy 2,200
bytes. The full native program footprint awaits the link map.

Every frame checks both end cursors and counts 32 crossings. An
untimed preflight and the final frame of each timing pass compare all
480 output words and check the guards. See
[Benchmark results](BENCHMARKS.md#9-zwallb--crossing-wall-batch-benchmark)
for the timing method.

### Wall slices in the graphics viewport

`wallview/ZWALLV.CPL` runs the exact rotation, near clipping and
projection path on eight original flat walls. It samples the 320×240
logical viewport at 80 slice centers, starting at pixel X=2 with a
four-pixel step. A segment covers slice centers from its left projected
endpoint inclusive to its right endpoint exclusive. Viewport clipping
limits the sample range while depth interpolation still uses the
original projected endpoints.

The renderer interpolates reciprocal depth across each span. It uses
`Q = floor(8388607/Z)` for the clipped endpoints and retains the larger
interpolated Q at each slice. Equal values keep the earlier wall. All
test walls have the same raw height (512), centered at the horizon.
The normalized height byte is `min(255, round_half_up(Q*85/8192))`.
The frame holds a reciprocal-depth word and a height/material word per
slice. After exact comparison of both words, the verifier packs the
height/material words into the contiguous 160-byte `WWIRE` buffer.

The native test yields after the eight-segment geometry batch and
after each group of up to eight slices during clearing, rasterization
and verification. It checks cursor endpoints and buffer guards. The
included CenturionGFX replay uses the host reference frame. The untimed
native run verified all 80 slices. Frame timing and delivery of
`WWIRE` over serial are pending.

### Interactive camera test

XWALLP reads one command from CRT0 after each `PRESENT` and generates
one new frame per accepted move. It stores camera position in signed
Q8.8 and uses the three headings from XWALLM. A forward step follows
world-space `(sin, cos)`, the inverse transform of the camera's positive
depth axis. The step is rounded to raw Q8.8 coordinates once per heading.
Backing up subtracts that same vector. The movement window keeps the
camera behind the nearest wall in world Z.

At the starting position, the native test compares both words per slice
against the reference for the chosen heading. At translated positions,
it packs freshly rasterized slices, checking buffer guards and cursor
ends. The independent local model compares all 160 rendered words for
each tested translated pose. CPU6 maintains the camera and computes the
slices. CenturionGFX draws each received frame.

### First playable level

`XGAME1` uses the XWALLP geometry and serial pipeline with an original
perimeter of eight walls. The map is two offset rectangular bays joined
by an opening, with a green wall at the end of the upper bay. CPU6 holds
position and heading and reads one CRT0 byte per command. It draws the
initial view and a view after each successful move or turn through
CenturionGFX on SYS002. The startup view also checks all 160 words against
a reference table. Failed collision checks leave the camera unchanged.

The eight headings use a table of signed Q8.8 cosine, sine and move
components. The map uses the same raw Q8.8 coordinates for both drawing
and collision. Movement sweeps an X leg followed by a Z leg and commits
both together. A 64-raw-unit clearance around solid walls shrinks the
opening by that amount on each side. Each leg is at most 128 raw units,
which is also the length of the closed interval across the opening where
that narrower X range applies. At Z = 1728 or higher, the game sends the
final view and closes both devices. Collision is specific to these two
bays. General map collision and map loading are later work.

### Three-bay Green Exit

`XGAME2` derives its twelve wall segments and collision bounds from the
same three rectangular bays. The green exit is at the far end of the
third bay. An original creature and a power cell are placed in that bay.
A successful move within 80 raw units of the cell on each axis sets
the carried flag and removes the cell from later frames. The creature is stationary in this
version.

The CPU6 projects world sprites onto a 320?240 viewport. It compares
sprite reciprocal depth with each covered slice of the wall buffer and
sends visible runs from far to near. CenturionGFX scales the sprite art
and clips the blit to those runs. `PRESENT` follows both the walls and
all sprite runs. Geometry and sprite scans yield in batches of up to
eight. The single-task source model is the reference for the IPC split.

## Doom64KB as a porting reference

Doom64KB provides a compact reference for fixed-point game ticks, sector
maps, object state and platform-specific I/O. Its Neo Geo memory budget
assumes program and read-only data can reside in ROM. A Centurion build
would have to budget for native executable code, a stack, mutable state
and disk buffers in the space the OS actually makes available. Verify the
CPU6 C toolchain and native OS calling convention with an isolated engine
module before committing to a full build. Disk-backed level data can use
an explicit cache. Consider MMU overlays only after identifying a mapping
mechanism supported by the native OS and measuring the resident footprint.

The CPU6 renderer would emit projected vertical spans and sprite runs.
Doom-style sectors can expose upper and lower wall surfaces in the same
column, which calls for a span protocol that carries explicit bounds and
material. CenturionGFX would rasterize those spans using host-side art.
The existing arithmetic, serial and IPC benchmarks give baselines for
profiling this design. See the [Doom64KB source](https://github.com/FrenkelS/Doom64KB).


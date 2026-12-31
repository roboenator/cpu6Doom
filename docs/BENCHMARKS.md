# Benchmark notebook — December 29, 2026

For further analysis, [benchmark-runs.csv](benchmark-runs.csv) contains the raw measured rows below, with gross rates and screenshot suffixes. Arithmetic rows include baseline overhead; use the incremental estimates in the table for comparisons.

## Method and provenance

Numbers below are from the user's native Centurion terminal captures
during the project. The test environment was the user's Centurion OS
system/emulator; no attempt is made to equate these with physical CPU6
cycle timings. Times are GTIME tenths (100 ms units) converted to seconds.
Geometry workloads repeat identical vertex arrays for a fixed number of
frames; verification scans the final frame; smoke test and checksums
are outside the timed loop. These are geometry-only rates, not rendered,
transmitted or playable frame rates. Source revisions in this archive are
the latest recovered copies.

Raw screenshots are under evidence/private; they include
compiler listings, earlier failures, and successful tests. For precise
benchmark transcriptions, evidence file time suffixes are listed below
and correspond to original filenames image(20261229-HHMMSS).png.
The screenshot filename timestamps and Centurion console clock need not
match. Do not run OCR-only numbers into benchmark calculations without
checking the screenshot (0/8/9 are particularly easy to confuse).

## 1. Early native OS / disk and IPC work

Original sources preserved in osbench/ and ipc_backoff_edit/. Two prior
conversation summaries report measured estimates of approximately
1.00 ms per SVC 7 and 4.30 ms per failed/busy HOLD. Raw timed output for
these tests was not recovered; treat them as historical summary values,
not independently confirmed results. Do not use these as universal
hardware instruction latencies. The successful HOLD/FREE, disk read/write,
IPC round-trip rates and optimal retry backoff need to be recovered from
original logs or rerun. No missing values are invented.

Programs cover unbuffered vs buffered 400-byte discrete records and 2000-byte
spanned records, sequential/dispersed/repeated reads, write+read validation
and 100-round-trip disk/semaphore-only IPC with 0/4/8/16-yield retry backoff.
The original code and protocol are preserved; see BUILD_AND_RUN.md.
Disk I/O blocks the current task; shared disk files are the available IPC,
and there is an approximately one-second no-SVC scheduling constraint
(user-reported).

## 2. Arithmetic benchmarks

### Historical earlier CPL / 16-bit summary

These were recovered from an earlier conversation analysis rather than a
raw result screenshot. The raw elapsed values/selected runs are not
available here; preserve the prior reported per-operation estimates as
such (microseconds). They appear to be incremental costs; remeasure with
the actual empty-loop baseline before relying on them.

| Operation | Earlier reported estimate (µs) |
| --- | ---: |
| CPL copy | 81.25 |
| CPL add / subtract | 125 |
| CPL multiply | 331.25 |
| CPL divide | 1112.5 |
| CPL Q8.8 multiply and scale | 1368.75 |
| Assembly 16-bit copy | 6.25 |
| Assembly 16-bit add | 12.5 |

The compiler listing screenshots (image.png, image(1).png–image(10).png,
image.webp, suffixes 171049/171207/171246) show the CPL compiler's 8-byte
scratch arithmetic and DRM/remainder handling. This supports the decision
to write explicit native-width operations for geometry hot paths.

### ZMATH32 verified run

16 operations plus one SVC 7 per batch. Raw elapsed in tenths of a
second. Input 123456 and 123 for 32-bit tests; 1234,23 for 16×16; fixed
point test values are as defined in source. Incremental cost is
(long elapsed - 44 baseline tenths)*100000/64000 in microseconds.
Not a pure instruction cycle time because the measured operation can be
a multi-instruction sequence.

| Operation | 3,200 ops (tenths) | 64,000 ops (tenths) | Incremental µs/op (long) | Final result |
| --- | ---: | ---: | ---: | ---: |
| Empty loop baseline | 2 | 44 | 0 | 0 |
| 32-bit ZAD copy | 3 | 61 | 26.56 | 123456 |
| 32-bit register copy | 3 | 53 | 14.06 | 123456 |
| 32-bit add | 4 | 79 | 54.69 | 123579 |
| 32-bit subtract | 4 | 79 | 54.69 | 123333 |
| 32-bit multiply | 8 | 154 | 171.88 | 15185088 |
| 32-bit divide (D) | 20 | 389 | 539.06 | 1003 |
| 16×16 to 32-bit multiply | 6 | 118 | 115.63 | 28382 |
| Q8.8 multiply with D | 24 | 481 | 682.81 | 864 |
| Q8.8 multiply with byte extraction | 9 | 171 | 198.44 | 864 |
| Q16.16 multiply with byte extraction | 12 | 250 | 321.88 | 221184 |

Both runs verified all timed results. The untimed negative Q8.8 check
returned D quotient -867 and byte extraction -868. Byte extraction is
much cheaper than division by scale but is not the same negative rounding.
Choose the required behavior deliberately. Evidence: 180539, 180608,
180626, 180751, 181034, 181052.

## 3. ZGEOTST — raw word buffer and loop trace

The early revisions failed with AB23 and AB33; the current raw-word buffer
version completed all tests after pointer, guard, clock and initial-batch
validation. The two-frame trace (32 vertices, 2 frames) completed with
X=8364, Z=37376, projected sum=0, near accepted=32. Trace is NOT valid
timing. Evidence 193222–193321.

Fixed 45-degree data, 8 vertices per yield.

| Pass | 32×20 (640 ops), s | 128×100 (12800 ops), s |
| --- | ---: | ---: |
| 1 Array walk / output | 0.2 | 4.5 |
| 2 Translation / rotation | 0.7 | 13.8 |
| 3 Full horizontal projection | 0.9 | 19.6 |

Final frame checksums:

| Vertices | Pass | Sum X | Sum Z | Sum projected X | Near accepted |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 32 | 1 | 8364 | 37376 | 0 | 32 |
| 32 | 2 | -14734 | 14949 | 0 | 32 |
| 32 | 3 | -14734 | 14949 | 1061 | 19 |
| 128 | 1 | 33456 | 161792 | 0 | 128 |
| 128 | 2 | -67626 | 68486 | 0 | 128 |
| 128 | 3 | -67626 | 68486 | 4438 | 79 |

All checksums verified. Evidence 193356–193439 and 193629–193755.
Full projection long test ~653 vertices/sec, ~5.10 geometry FPS at 128
vertices. No real rendering or serial overhead included.

## 4. ZGEOOPT — exact geometry optimization

The four-M variants refer to rotation M count; accepted-vertex
projection also multiplies. All modes validate exact baseline words and
four checksums. Large tests use 128×100 = 12,800 vertex operations.

| Pass | Rotation / traversal | Vertices per yield | 32×20 (45°) s | 128×100 (45°) s | 128×100 (22.5°) s |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | Four M, reload pointers | 8 | 1.0 | 19.0 | 19.0 |
| 2 | Four M, live Y/Z | 8 | 1.0 | 18.9 | 18.7 |
| 3 | Three M, live Y/Z | 8 | 0.8 | 17.9 | 17.9 |
| 4 | Three M, live Y/Z | 32 | 0.8 | 16.6 | 16.6 |
| 5 | Three M, live Y/Z | 64 | not run | 16.3 | 16.3 |

Long tests: 19.0 -> 16.3 sec, 14.2% less elapsed time, 16.6% more
throughput (~785 vertices/sec; ~6.13 geometry FPS for 128 vertices).
Reducing yields from 16 to 2 per 128-vertex frame clearly helps.
Register liveness alone gives a small benefit; three M and larger batches
are the bigger measured gains. Do not use unlimited batches; maintain
OS yielding.

| Data / vertex count | Sum X | Sum Z | Sum projected X | Near accepted |
| --- | ---: | ---: | ---: | ---: |
| 45° / 32 | -14734 | 14949 | 1061 | 19 |
| 45° / 128 | -67626 | 68486 | 4438 | 79 |
| 22.5° / 128 | -36268 | 89324 | 13443 | 78 |

Evidence: 202204–202324 (short); 202507–202802 (128×100 45°; menu
actually selects 1, not 2); 202923–203213 (22.5°). 200804 shows the
earlier CPL error on SETUP (renamed GINIT).

## 5. ZPROJ — isolated division width and reciprocal table

Pre-rotated data exclude translation/rotation; near-plane test is timed.
32 vertices per yield for all passes. Native division modes produced
identical output words. The option with a reciprocal table preserves
visibility and verifies expected pixel error statistics.

| Pass | Method | 32×20 (45°) s | 128×400 (45°) s | 128×400 (22.5°) s |
| --- | --- | ---: | ---: | ---: |
| 1 | 32/32 D | 0.4 | 32.7 | 32.3 |
| 2 | 32/16 D | 0.3 | 26.2 | 25.9 |
| 3 | 24/16 D | 0.3 | 24.0 | 23.6 |
| 4 | Q16 reciprocal LUT | 0.3 | 21.4 | 21.2 |

Long-run average over both angles (51,200 operations per pass per run):

| Method | Mean seconds | Vertices/sec (work/mean seconds) | Elapsed reduction |
| --- | ---: | ---: | ---: |
| 32/32 D | 32.50 | 1575 | baseline |
| 32/16 D | 26.05 | 1965 | 19.8% |
| 24/16 D | 23.80 | 2151 | 26.8% |
| Q16 LUT | 21.30 | 2404 | 34.5% |

24/16 D improves throughput ~36.6% vs baseline while remaining exact.
LUT is ~11.7% faster in throughput than 24/16 D; requires 1 KiB and
introduces pixel errors. For the full geometry pipeline, the benefit
will likely be smaller and is unmeasured.

Final-frame error statistics:

| Data | Accepted | Exact projected X sum | LUT projected sum | Max abs error | Total abs error | Error vertices |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 45° / 32 | 19 | 1061 | 1062 | 2 | 5 | 4 |
| 45° / 128 | 79 | 4438 | 4447 | 2 | 21 | 15 |
| 22.5° / 128 | 78 | 13443 | 13447 | 1 | 20 | 20 |

For 45°/128, accepted vertices include 64 exact, 9 off by one pixel,
6 off by two; for 22.5°/128, 58 exact, 20 off by one. These are
last-frame values, not errors accumulated over 400 frames.

Evidence 211519–211631 (short); 211813–212107 (45° long);
212257–212546 (22.5° long); 205718 earlier ZERO compiler diagnostic.
After renaming the conflict to ZPRZ0, all tests completed.

## 6. ZGEOINT — integrated benchmark

| Pass | Rotation / Y/Z | Projection | Yield batch |
| --- | --- | --- | ---: |
| 1 | Four M / reload | 32/32 D | 8 |
| 2 | Three M / live | 32/32 D | 64 |
| 3 | Three M / live | 24/16 D | 64 |
| 4 | Three M / live | Q16 LUT | 64 |

Cap batch at frame size. First eight vertices smoke-check each pass.
Record exact transformed words, flags and projection comparisons against
baseline, checksums, pointer and sentinel checks, maximum/sum/count of
pixel errors, elapsed tenths/vertices per second/FPS x100/speedup x100/
mean ms per timed yield. The local source model has passed the four
kernels for 8,32,64,128 vertices and both angles. This is a host model,
not target compilation or performance measurement.

### Native target captures — December 29, 2026

The `1,1,1` 45° smoke run (32 vertices × 20 frames) verified all four
passes in 9, 8, 7 and 7 tenths respectively. The earlier partial capture
showed 10 tenths for pass 1 with the same checksums. Passes 2 and 3
matched every baseline word. Pass 4 kept X/Z/near exact; projected X sum
was 1,062 versus 1,061 exact, with four differing vertices (maximum two
pixels, five pixels total absolute error). The 0.1 s timer resolution
makes the long runs a better guide to relative speed.
All four passes completed at both 45° (`3,3,1`) and 22.5° (`3,3,2`):
128 vertices × 400 frames, or 51,200 vertices per pass. The user's pasted
terminal captures are the source of these numbers. The executable build
and exact target configuration were not independently verified.

| Angle | Pass | Elapsed (tenths) | Vertices/s | Geometry FPS | Mean ms per yield | Verification |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 45° | 1 | 762 | 671 | 5.24 | 11 | Baseline buffer verified |
| 45° | 2 | 653 | 784 | 6.12 | 81 | All words match baseline |
| 45° | 3 | 574 | 891 | 6.96 | 71 | All words match baseline |
| 45° | 4 | 549 | 932 | 7.28 | 68 | X/Z/near exact; LUT errors verified |
| 22.5° | 1 | 760 | 673 | 5.26 | 11 | Baseline buffer verified |
| 22.5° | 2 | 652 | 785 | 6.13 | 81 | All words match baseline |
| 22.5° | 3 | 573 | 893 | 6.98 | 71 | All words match baseline |
| 22.5° | 4 | 549 | 932 | 7.28 | 68 | X/Z/near exact; LUT errors verified |

Startup table, guards and clock verified. Each pass verified the first
eight vertices and SVC 7 before timing; pass 4 also verified the LUT index.
The checksums and error counts below describe the final frame only.

| Angle | Sum X | Sum Z | Near accepted | Exact projected X sum | LUT projected X sum | Max abs error | Total abs error | Error vertices |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 45° | −67,626 | 68,486 | 79 | 4,438 | 4,447 | 2 | 21 | 15 |
| 22.5° | −36,268 | 89,324 | 78 | 13,443 | 13,447 | 1 | 20 | 20 |

Pass 3 was the fastest exact path at both angles: 57.4 s at 45° and
57.3 s at 22.5°, 24.7% and 24.6% less elapsed time than their baselines.
Pass 4 saved another 2.5 s and 2.4 s respectively, with a 512-word table
and nonzero pixel error. Keep pass 3 as the default exact path. Yield
times are reported means, not worst-case intervals; geometry FPS does
not include rendering or serial I/O. Still needed: worst-case batch
timing and reproducible build provenance.

## 7. ZGEOCLP — near-plane segment clipping

The user-provided Centurion capture from December 29, 2026 shows the
linker reporting `0 UNRESOLVED XTRNS` and `END LINK`. The console logged
`.RUN XGEOCLP` at 17:29:13 and printed:

```text
GEOCLP: CAMERA-SPACE NEAR SEGMENT CLIP TEST.
CASES VERIFIED                          16
NEAR CLIP TEST COMPLETE.
```

The harness prints completion after comparing the keep flag and both
output endpoints for every case and checking the table cursor and guard.
The standalone run was untimed. The capture is preserved locally in
`evidence/private/xgeoclp-20261229-172913.png`. The exact executable build
and target configuration remain unverified.

## 8. ZWALLT — wall geometry integration

The user-provided Centurion capture from December 29, 2026 shows
`0 UNRESOLVED XTRNS` and `END LINK`. The console logged `.RUN XWALLT`
at 17:53:21 and printed:

```text
WALLT: ROTATE, NEAR CLIP AND PROJECT TEST.
CASES VERIFIED                          18
WALL INTEGRATION TEST COMPLETE.
```

Completion confirms the harness matched all expected rotated, clipped
and projected words and passed its final cursor and guard checks. The
run was untimed. The capture is preserved locally in
`evidence/private/xwallt-20261229-175321.png`.

The local `walltst/ZWALLT.CPL` source has SHA-256
`f393fd23f13998309783153356a9e95e2f639669ddf24f375cd8c882655ddd74`.
The executable build hash and exact target configuration remain unrecorded.

## 9. ZWALLB — crossing-wall batch benchmark

XWALLB uses 32 crossing segments per frame at 22.5°. It starts with a
one-segment-per-yield preflight. It then runs two passes at the selected
batch size, checking the crossing count and cursors every frame and
comparing all 480 output words after each pass.

| Pass | Frames | Metric |
| --- | ---: | --- |
| Throughput | 100 | 3,200 processed segments, elapsed tenths, segments/s and mean ms per timed yield |
| Batch sampling | 20 | Sample count, samples spanning at least one clock tick and maximum observed batch tenths |

The throughput timer includes frame bookkeeping and explicit SVC 7
yields. The batch sampling pass reads GTIME immediately before the
batch and again after both pointers are saved and X/Y/Z are restored,
before SVC 7. The 100 ms clock resolution and clock-call overhead
limit the observed maximum to a coarse measurement of this workload.
A zero-tick sample can contain up to one tick of work. Establishing
a tighter watchdog margin needs a finer clock or an external trace.

The host model verified all 480 words for batches of 1, 4, 8, 16 and
32 segments.

### Native target captures — December 29, 2026

Menu options `1` through `5` verified the preflight, throughput and
sampling passes and printed `WALL BATCH BENCHMARK COMPLETE.`

| Segments per batch | Segments processed | Timed SVC 7 calls | Elapsed tenths | Reported segments/s | Reported mean ms per timed yield | Batches sampled | Nonzero samples | Max observed batch tenths |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 3,200 | 3,200 | 166 | 192 | 5 | 640 | 29 | 1 |
| 4 | 3,200 | 800 | 137 | 233 | 17 | 160 | 28 | 1 |
| 8 | 3,200 | 400 | 133 | 240 | 33 | 80 | 25 | 1 |
| 16 | 3,200 | 200 | 131 | 244 | 65 | 40 | 27 | 1 |
| 32 | 3,200 | 100 | 129 | 248 | 129 | 20 | 20 | 2 |

Four segments per batch saved 2.9 s over one segment. Increasing to
eight saved a further 0.4 s. The increases to 16 and 32 each saved
another 0.2 s. The 32-segment batch reached 248.062 segments/s, with a
reported mean of 129 ms per yield and a peak sample of two clock ticks.

Use eight segments per batch as the provisional renderer setting.
It delivered 240.602 segments/s (97% of the best measured throughput)
with a reported mean of 33 ms per yield. Measure again with viewport
clipping, wall height projection and occlusion in the frame loop to
assess watchdog margin.

The captures are preserved under `evidence/private/` as
`xwallb-20261229-181257.png`, `xwallb-20261229-batch04.png`,
`xwallb-20261229-batch08.png`, `xwallb-20261229-batch16.png` and
`xwallb-20261229-batch32.png`.
The local `wallbench/ZWALLB.CPL` source has SHA-256
`9310a3a5e07517fc8a5ec616808d22db57bd8f600e869cfada9cc003f8dc435e`.
The executable build hash and exact target configuration remain unrecorded.

## 10. ZWALLV — wall viewport verification

The Centurion capture from December 29, 2026 shows `0 UNRESOLVED XTRNS`
and `END LINK`. The console logged `.RUN XWALLV` at 18:46:20 and printed:

```text
WALLV: 80-SLICE GRAPHICS VIEWPORT TEST.
WALL SLICES VERIFIED                    80
WALL VIEWPORT TEST COMPLETE.
```

Completion confirms the native program matched all 160 expected
reciprocal-depth and height/material words, packed the 160-byte
`WWIRE` payload, and passed the cursor and guard checks. This was an
untimed correctness run. The capture is preserved in
`evidence/private/xwallv-20261229-184620.png`.

The local `wallview/ZWALLV.CPL` source has SHA-256
`dcccf4c7d2b36145c1f0946d739123a581d3fba4fcf522594c7ed5d408ee5c74`.
The executable build hash and exact target configuration remain unrecorded.

## 11. ZWALLS — native console frame output

The December 29, 2026 capture shows `END LINK` followed by
`.RUN XWALLS` at 19:12:21. XWALLS reported all 80 viewport slices
verified and printed `GFX ON`, the encoded frame, and `PRESENT` on
CRT0. The printed command field read `WALFRAME`. All 216 encoded
characters were visible across three CRT display lines. The local
CenturionGFX receiver on MUX3 stayed at zero received bytes during
this run.

The revised sender builds the correct `WALL_FRAME` header from raw
ASCII words. It adds a text probe and a graphics output path on
SYS002. The source model passed the corrected header and both output
paths. The first console capture is preserved in
`evidence/private/xwalls-20261229-191221.png`.

The next native run verified all 80 slices again. Options 2 and 3
both aborted with `AB 17-ILLEGAL ASGN-LIOCS`. The second abort followed
`.USE PRT0 FOR SYS2`. The sender had omitted `CLASS` on its SYS002
declaration, which selects the console-only class 0. The generator
now declares `SEQ,CLASS=1` for unbuffered, device-independent output.
The abort capture is `evidence/private/xwalls-20261229-sys002-ab17.png`.

On December 29 the class 1 build verified all 80 slices again and
reported `SYS002 PROBE SENT.` after the 19:39:09 run. After
`.USE PRT0 FOR SYS2`, the 19:40:01 run reported `SYS002 FRAME SENT.`
CenturionGFX recorded zero received bytes. WebCenREE showed
`MUX3 TEXT PROBE.` appended to its printer transcript with MUX3 set
to Extern. The emulator source gives the parallel printer its own
device mapping and attaches Ext3 to the serial MUX port. The evidence
confirms the native write through PRT0 to the emulated printer. A
guest assignment to the serial MUX is still needed for live frame
delivery. The successful SYS002 write capture is in
`evidence/private/xwalls-20261229-194001.png`.

With CRT1 in use, the user issued `.USE CRT2 FOR SYS2` at 19:49:38
and started XWALLS at 19:49:42. All 80 slices verified. After selecting
the text probe, CRT0 showed no completion message or OS abort, and
CenturionGFX received zero bytes. Enabling Force RTS for MUX2 and
temporarily routing MUX2 to the browser's CRT2 did not release the
pending probe. The emulator settings were restored. The capture is
`evidence/private/xwalls-20261229-crt2-194942.png`.

The updated probe prints progress on CRT0 around SYS002 `OPEN`,
`WRITE` and `CLOSE`. The source checker verified the order of those
messages and the existing graphics frame bytes.

At 20:13:23 `.IOA` reported `SYS002 CRT2`. The 20:13:30 XWALLS
run verified all 80 slices, completed all three SYS002 operations
and printed `SYS002 PROBE SENT.`. The loopback bridge logged
`MUX3 TEXT PROBE.` and CenturionGFX reported 18 received bytes,
one decoded command and zero errors. The observed emulator settings
were MUX2 Extern, CRT2 Extern and Ext2 `tcp / CenturionGFX`, with
Force RTS off on MUX2. The browser CRT2 panel retained its character
pattern. The native and panel captures are
`evidence/private/xwalls-20261229-crt2-201330.png` and
`evidence/private/xwalls-20261229-crt2-display.png`.

The first option 3 attempt verified all 80 slices, then reported
`CD:03, LVL:00, MAP:00, IAD:171C, EAD:006A40` and
`ABORT 33 @ 2EE9, FFFF, FFFF`. The user confirmed SYS2 was unassigned.
After `.USE CRT2 FOR SYS2` at 20:20:56, the 20:21:00 run again
verified all 80 slices and reported `SYS002 FRAME SENT.`.

CenturionGFX received 250 additional bytes and decoded three commands
with zero errors. The bridge trace contained `GFX ON`, the full
`WALL_FRAME` record and `PRESENT`. After removing the capture terminal's
cursor redraw, the 231-character `WALL_FRAME` record matched
`wallview/preview.gfx` exactly, including its 160-byte wall payload.
The native screenshot and line-ending-normalized bridge records are
`evidence/private/xwalls-20261229-crt2-202100.png` and
`evidence/private/xwalls-20261229-crt2-202100.gfx`. No frame-loop timing
or physical serial timing was measured on this run.

The user later confirmed that the live frame appeared in their
CenturionGFX window. The bridge accepts one receiver at a time. The
initial sends went to an earlier test receiver. After it closed, the
bridge accepted the user's receiver and forwarded a fresh `GFX ON`,
`WALL_FRAME` and `PRESENT` sequence.

## 12. Raspberry Pi terminal

CenturionGFX v0.1 originally passed 13 Linux tests (Python 3.12,
pygame 2.6.1/pySerial 3.5), and both ASCII and binary headless demos.
These results are from the original terminal README; dependencies are
not installed in the archive environment and tests were not rerun here.
Pi HDMI, hardware framing, host compatibility and end-to-end throughput
have not been measured. Preserve the terminal README for further detail.

## 13. ZWALLF — serial frame-loop benchmark

ZWALLF uses the verified ZWALLS viewport and Base64 encoder on the same
eight-wall scene. It runs the full preflight once, then recomputes and
verifies all 80 slices for each frame. Select one frame, one batch of
20 frames, or repeating 20-frame batches with independent reports.
SYS002 is opened once, `GFX ON` is sent once, and every timed frame sends
a 231-character `WALL_FRAME` followed by a `PRESENT` record. A
verification failure aborts the run before writing that frame.

Five `GTIME` samples per frame bracket geometry, exact word and guard
checks with wire-payload packing, Base64 encoding, and both serial
writes. The stage totals are sums of tenths of a second with midnight
rollover correction. Loop elapsed time spans the start of the first
timed frame through the final `PRESENT` write return. It also includes
inter-frame bookkeeping. The clock resolution is 100 ms.

The local source model verified exact reference command pairs across two
20-frame batches in repeat mode, along with independent timing totals,
bounded work batches, synthetic rollover, the zero-tick report and error
handling. The first 20-frame batch is expected to add 4,848 received bytes
and 41 commands on the known CRLF route. Each subsequent 20-frame batch
adds 4,840 bytes and 40 commands. Repeat mode still needs target validation.
The local `wallserial/ZWALLF.CPL` source has SHA-256
`5a90f617efeabdbd466eb22e4edbddcaa6967bb50278ebd53e638d5474df358f`.

The December 29 native smoke run at 21:00:43 selected option `1`,
verified 80 preflight slices and reported one frame sent. It reported
3 tenths for geometry, 1 for verification and packing, 3 for Base64,
41 for serial writes, and 48 total. The displayed FPS ×100 was 20.
The user reported no frame in CenturionGFX. The browser CRT2 panel
showed `GFX ON`, and the PC receiver showed zero received bytes. The
bridge had a receiver connection on port 42647 and no WebCenREE
connection on port 42646 when checked. Treat these timing figures
as a native smoke run with the output routed to the browser terminal.
The console capture is `evidence/private/xwallf-20261229-smoke.png`.

At 22:04:13, after reconnecting WebCenREE, option `1` again verified all
80 preflight slices and sent one frame. CenturionGFX reported 250 received
bytes, three commands and zero errors. The live run reported 3 tenths
for geometry, 0 for verification and packing, 4 for Base64, 41 for serial
writes and 48 total. The verification and packing interval fell within
one clock tick.

At 22:06:29, option `2` verified 80 preflight slices and sent all 20
frames through CRT2/MUX2. CenturionGFX advanced from 250 to 5,098 received
bytes and from 3 to 44 commands, with zero errors. The differences match
the expected 4,848 bytes and 41 commands. The receiver displayed the same
scene throughout because each frame used the same camera pose.

| Timed stage | Tenths | Total seconds | Mean seconds per frame |
| --- | ---: | ---: | ---: |
| Geometry | 60 | 6.0 | 0.300 |
| Verify and pack | 7 | 0.7 | 0.035 |
| Base64 encode | 75 | 7.5 | 0.375 |
| Serial writes | 810 | 81.0 | 4.050 |
| Full loop | 952 | 95.2 | 4.760 |

XWALLF reported 21 for FPS ×100, or about 0.21 frames per second.
Serial writes took about 85% of the measured loop time. This result is
for WebCenREE with the Windows loopback bridge and PC receiver.
The capture is `evidence/private/xwallf-20261229-220629.png`.


### CRT2/MUX2 pacing investigation

On December 30, 2026, two native XWALLF option `1` runs used the
same external MUX2 route, at `200k` with the timer set to `Cycle Locked`.
The only test setting changed was browser CRT2 visibility, which was
restored after the runs.

| Browser CRT2 | Serial write tenths | Full loop tenths | PC RX delta | PC command delta | Errors |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hidden (08:35:43) | 40 | 47 | 250 | 3 | 0 |
| Visible (08:36:35) | 40 | 48 | 250 | 3 | 0 |

Browser DevTools confirmed that live `mux_hw[2]` reported `_baud=9600`,
`_bit_len=2`, `_parity=3`, and `_frame_cost=500`. The `MUXPort` code
decodes these as 9600 baud, 7 data bits, even parity and one stop bit.
`_cts` was true, `_force_cts` was false, and `line` was a `NetSerial`
endpoint. This was an idle snapshot taken after the timing runs.

The deployed WebCenREE `js/cen.js` sets up the nominal UART baud and
framing fields in `MUXPort.write_control`. Its `check_send` bypasses
the baud-divider test and calls `write_complete` immediately after
passing the byte to the bound endpoint. `NetSerial.receive` can flush
WebSocket traffic immediately, and `run_core` also flushes pending
traffic on its scheduler tick. `VTerm` uses bitmap glyphs, but an
external MUX2 byte goes to `NetSerial` instead of the browser CRT2
renderer. The visibility A/B showed no change in the serial timing at
0.1-second resolution. The public Discord archive did not yield the
original comment about bitmapped fonts.

The verified 20-frame run averaged about 60 bytes per second during
native writes. A physical 9600 7E1 link continuously transmitting
10 bits per character would have a nominal ceiling of 960 bytes per
second. The loopback bridge does not configure a baud rate or wait for
CenturionGFX to acknowledge frames. The benchmark measures the two
native CPL `WRITE` calls, so the next diagnostic is to timestamp byte
arrivals at the bridge and compare host elapsed time with the guest
clock. A geometry-free native test using the same `SYS002` path can
vary record size and record count independently to distinguish a
per-character cost from a per-record wait or padding. The pacing
mechanism within that path remains unverified.

The user also reported slow apparent output on browser CRT0 and CRT1.
Those local terminals use `VTerm` and bypass both the WebSocket bridge
and CenturionGFX. Their apparent speed has no timed measurement yet.
All three routes use the emulated MUX under OPSYS, which puts the
shared transmit path ahead of the external receiver for investigation.

The timed portion of the 20-frame run accounts for 4,840 bytes in
81.0 guest seconds, about 16.7 ms per byte on average. That is close to
the nominal 60 Hz guest clock period in `Cycle Locked` mode. At one
byte per tick the same transfer would take about 80.7 guest seconds.
This is a timing hypothesis. The aggregate cannot distinguish regular
byte spacing from bursts with gaps. A trace at MUX data writes, measured
against guest ticks and host arrival times, would distinguish these
patterns and show whether the spacing is present before the endpoint.

### Live MUX2 transmit trace

On December 30, 2026, at 09:02:27 guest time, XWALLF option `1` ran
through external MUX2 at `200k` and `Cycle Locked`. The browser trace
collected 250 bytes, including the initial `GFX ON`. The 242 bytes of
`WALL_FRAME` and `PRESENT` matched the reference with CR LF endings.
XWALLF reported 4.0 guest seconds in its writes and 4.7 guest seconds
for the loop. The frame's first-to-last MUX write took 4.064 host seconds.

The median gap was 83,300 scheduled CPU microcycles. The trace samples
in 100-cycle steps and one nominal guest tick is 83,333 cycles. Of the
241 gaps, 238 were within 5% of one nominal tick. The two LF bytes
followed their CR bytes within 400 and 500 cycles. The gap from the
first record's LF to the `P` in `PRESENT` was 166,100 cycles. The raw
capture is `evidence/private/mux2-20261230-090227.json`.

The roughly one-tick spacing is present at the MUX data writes, before
the browser queues bytes to WebSocket. The trace does not identify the
specific guest routine responsible or measure local CRT0 or CRT1
throughput. The existing bridge stayed connected during this run. The
[trace procedure](BUILD_AND_RUN.md#capturing-one-xwallf-frame-for-serial-pacing)
also supports bridge-side capture. A separate loopback test verified
arrival capture and forwarding. Paired live bridge timing remains to be
measured.

## 14. ZWALLM — native camera sweep

XWALLM uses the XWALLF geometry, viewport and SYS002 sender with three
Q8.8 pairs for cosine and sine. The camera stays at the original scene
position. Each frame compares all 160 output words to its heading's
reference and checks the cursor ends and buffer guards before writing.
The two additional reference tables and their guards use 648 bytes.

| Frame | Heading | Q8.8 cosine, sine | Slices changed since previous frame (modeled) |
| --- | ---: | --- | ---: |
| 1 | 22.5° | 237, 98 | — |
| 2 | 11.25° | 251, 50 | 70 |
| 3 | 22.5° | 237, 98 | 70 |
| 4 | 33.75° | 213, 142 | 74 |
| 5 | 22.5° | 237, 98 | 74 |

The local source model verifies the exact SYS002 payload, a return to the
baseline image, bounded work batches, and suppression of a frame with a
corrupt reference. The modeled 1,218-byte stream includes the graphics
enable and five frame/present pairs. A headless CenturionGFX run rendered
three distinct images and reproduced the first image on frames 3 and 5.
The local `wallserial/ZWALLM.CPL` source has SHA-256
`f857b3f5c88657872a0fde063f8e92b893bea2f40bcc68a647a2e6ec1cc13b09`.

### Native emulator run

On December 30, 2026, the guest console shows `.RUN XWALLM` at 09:55:13
with SYS002 assigned to CRT2. Option `1` verified 80 preflight slices,
sent five frames and printed `WALL CAMERA SWEEP COMPLETE.`. The user
confirmed that the display showed the expected camera sweep.

| Timed stage | Tenths | Total seconds | Mean seconds per frame |
| --- | ---: | ---: | ---: |
| Geometry | 15 | 1.5 | 0.300 |
| Verify and pack | 2 | 0.2 | 0.040 |
| Base64 encode | 19 | 1.9 | 0.380 |
| Serial writes | 202 | 20.2 | 4.040 |
| Full loop | 238 | 23.8 | 4.760 |

The console reported 21 for FPS x100. Serial writes accounted for about
85% of the guest-measured loop time. The mean of 4.76 seconds per frame
matches the earlier 20-frame XWALLF emulator run. The console capture is
`evidence/private/xwallm-20261230-095513.png`. Receiver byte and command
counts were modeled above. Physical Centurion throughput remains unmeasured.

## 15. ZWALLP -- interactive camera test

The native source is `wallserial/ZWALLP.CPL` (SHA-256
`5440f8eccd98f0a1d2abffd5db1ee48ee4fdd4ff5c1f48ebd0dc5e51eddb6e4f`). XWALLP retains the 80-slice viewport and calls SVC 7
between the same batches. The initial preflight also supplies the first
frame. The program waits on CRT0 between frames with SYS002 open.

The local checker compared all 160 viewport words and the exact packed
serial data for 15 frames, including translation at different headings,
turns from a translated position and returns to the original view. Two
rejected turns, three rejected translations and an invalid digit left
the prior frame on screen. The checker also exercised native-style
buffer guard failures, a mismatched origin reference and modeled I/O
errors. Headless CenturionGFX rendered eight distinct images from the
modeled stream and reproduced the original pixels on return.

The user confirmed that the native line-input test worked as expected.
The run has no reported timing or receiver counters. The previous
XWALLM run gives an estimate of about five seconds per accepted command.
Time spent waiting for CRT0 input belongs outside graphics timings.


## 16. ZGAME1 - first playable map

The local source checker compared all 160 viewport words and each complete
serial payload for 50 frames across six paths. These checks include turning
through both heading wraps, backward movement, wall and corner collision,
quit, and the 15-frame route to the exit. It also checked buffer guards and
modeled device failure and cleanup. Headless CenturionGFX rendered all 15
route frames as distinct 320x240 images. The green wall covered 72 pixels
on the center row at spawn and 256 on arrival. Geometry processes eight
walls per batch. Clear, raster and packing batches cover at most eight slices each,
with an SVC 7 between batches. The encoder yields after each six input bytes
and after the final partial group.

### Native emulator playthrough

On December 30, 2026, `.RUN XGAME1` on WebCenREE verified all 80 startup
slices with SYS002 assigned to CRT2. The player turned right, took six
diagonal steps, turned left, then took seven forward steps. CRT0 printed
`EXIT REACHED. LEVEL COMPLETE.` and `FRAMES SENT` = 16, including the
initial view, then returned to the OS console. The same sequence yielded
16 frames in the source model. The console capture is
`evidence/private/xgame1-20261230-114036.png`.

The status display shows a 10K allocation for CRT0 partition 0, where
XGAME1 ran. The capture is `evidence/private/xgame1-20261230-partitions.png`.

### Native build footprint

The local `wallserial/game1.lst` capture shows zero errors on
all 35 ASSM 6.05 pages and zero unresolved externals in LINK 7.01. The
module starts at relative address `0x0000`. The assembler END location
counter is `0x2149`, giving an 8,521-byte (8.32 KiB) assembly span. The
difference from the 10K partition is 1,719 bytes before accounting for
any additional loader and runtime requirements. The listing does not
report the linked load length or peak stack usage.

The explicit DIRECT data block occupies 1,224 bytes of that span. The
eight wall records use 80 bytes in `WSCENE` and their transformed
records use 96 bytes in `WGEOM`. Adding eight walls with the same
layout would add 176 bytes for these two tables. Code, collision data
and runtime storage changes are outside that estimate.

The playthrough includes time waiting for input. XWALLM measured 4.76
guest seconds per frame on the same emulator route. XGAME1 active
frame time and the longest compute batch remain unmeasured.

### Title screen handoff

A local CenturionGFX loopback TCP test exercised `--text-mode --splash`
at 320x240. After `GFX ON` alone, the captured front buffer matched the
bundled title image pixel for pixel. After `WALL_FRAME` and `PRESENT`,
the capture matched the same input replayed with the title disabled.
The native emitter and CRT2 stream are unchanged. Live emulator and Pi
display validation for the title handoff remain pending.


## 17. XDRAWB packet size

The version 5 local CPL/DIRECT replay of the 30-frame encounter produced these
counts. The comparison assumes CR/LF on each SYS002 record. It checks
all 80 height/style pairs, signed sprite rectangles and intervals,
arm selection, frame commits and sound cues against XDRAW.

| Record group | XDRAW bytes | XDRAWB bytes |
| --- | ---: | ---: |
| 30 wall records | 6,990 | 3,960 |
| 45 world sprite spans | 2,115 | 900 |
| Arm overlay and commit for 30 frames | 1,320 | 120 |
| Graphics startup and six cues | 67 | 28 |
| Total | 10,492 | 5,008 |

The total decreased by 5,484 bytes (52.3%). All encounter wall packets
fit the smallest width. Synthetic 80-slice fixtures exercise the other
three widths and the exact raw-pair fallback. The bridge test feeds
fragmented records and checks that the TCP queue and trace preserve
identical wire bytes. Native record lengths, pack and transmit timing,
and the XDRAWB load footprint still need measurement on the emulator
or hardware.

The version 6 local replay checks matching notices and sound cues over
the same 30 frames. It sends 5,012 compact bytes versus 10,521 ASCII
bytes, including CR/LF. The compact total grew by four bytes for the
unpowered-arm notice. Miss and repeat results use the existing pulse
record budget. Pickup, stun, and exit reuse the existing sound cues.

The close-cell fix adds two sprite spans before collection. The local
replay now sends 5,052 compact bytes and 10,615 ASCII bytes, including
CR/LF. It still sends 30 frames. A CenturionGFX replay confirms the
cell is visible in frames 22 and 23 and disappears in frame 24 when
collected. Native validation of the visual fix is pending.

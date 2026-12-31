# CPU6 / Centurion OS programming notes

These are working conventions derived from the user's corrections, current
source, prior conversation findings and supplied CPU-6 CPL/APLIB reference
material. Details of services and instruction encodings should be checked
against the manuals and on target; this is not a substitute for a complete
instruction set reference.

## Registers, stack and returns

The user emphasized that JSR puts the return address in X and RSR returns
using X. Preserve incoming X in every subroutine that modifies it or makes
a nested JSR; restore it before RSR. JSR itself overwrites any previous X.
When preserving X, Y, Z together use:

```asm
        STK     X,6
        ... body ...
        POP     X,6
        RSR
```

A DIRECT/CPL inline block uses the same save/restore without RSR. Keep a
balanced stack on every exit. The verified geometry programs favor inline
blocks and preserve X/Y/Z at batch boundaries.

- Y and Z can remain live input/output pointers across the tested native
  math operations. Preserve them across other paths/services unless verified.
- LDA+ Y+ loads a raw word and advances Y; STA+ Z+ stores a word and advances
  Z. XFR Y,A (or Z,A) obtains the pointer to checkpoint before a yield.
- A/B are working registers; tested register copies and XAY/XAZ appear in
  the source. Consult target instructions before changing the sequence.
- The reciprocal lookup uses X as a table pointer only within the saved
  register scope.

## Storage and CPL

- CPL INTEGERs are 4-byte signed values; +2 addresses their low 16-bit word.
  Explicitly sign-extend raw signed words using e.g. `ZAD /WX+2(2),/RX(4)`.
- DB 0,100 reserves/emits 100 zero bytes. DS 100 reserves 100 uninitialized
  bytes. The final geometry sources use DB repeats for raw output buffers.
- DW X'...' emits raw 16-bit patterns. Data tables and buffer guards are
  assembly EQU * labels; the final tested raw buffers avoid earlier CPL
  record-buffer issues. Retain tested alignment/layout.
- CPL labels may not start with a CPL command (SETUP parses as SET);
  GINIT is a working replacement. ZERO triggered an M diagnostic on a
  generated definition; ZPRZ0 resolved it. Prefer distinctive labels.
- Start full-line CPL comments with `;`. Start full-line assembler comments
  with `*` in column one inside a `DIRECT` block. The `CPL` directive
  switches back to `;` comments.
- Keep statement formatting ASCII and short, especially inline IF/WRITE.
  Current integrated source stays within 72 columns.
- `SYSTEM NAME (EXP=D)`, `FILE CRT:SYSIPT`, `ENTRY`, `DIRECT`, `CPL`,
  `STOP`, `END` are used in tested code. Use existing examples.
- A CPL compiler listing showed four-byte integer math promoted through
  8-byte scratch areas (e.g. @W64A), including DRM and saved remainder
  handling for division. Use explicit native operand widths in hot paths
  rather than assuming CPL emits the smallest possible instruction.
- CPL integer arithmetic truncates on division and evaluates operators
  left to right within parentheses. Compute the products of a dot
  product separately before adding. The split-task checker exercises
  CPL evaluation order for the encounter and sprite projection.
- Variable-length native arithmetic: ZAD, A, S, M, D, C. The operand
  order in the tested snippets is source then destination. `C /NEARP(4),/RZ(4)`
  followed by BGZ is the verified strict depth test.
- 24/16 D is written `D /RZ+2(2),/PROD+1(3)`, then
  `ZAD /PROD+1(3),/PX(4)`. Preserve the signed 3-byte numerator.
- Q8.8 scale via high 3 bytes of a 4-byte product is faster than D by 256
  but rounds negative results downward (measured -868 versus D=-867).
  Q16.16 tested with byte extraction from a wider product. Choose rounding
  deliberately; do not substitute shift when truncation is required.

## Cooperative scheduling / system services

User reported approximately one-second no-SVC watchdog, with pending
I/O exempt. SVC 7 is a cooperative no-op/yield. Insert yields well under
the watchdog limit rather than assume preemptive multitasking. Do not
assume a system call preserves arbitrary scratch registers.

Maintain pointers in CPL variables at batch exit, restore saved registers,
then call SVC 7. Call CRT I/O, GTIME and other CPL routines outside hot
assembly regions. The geometry tests have verified 8, 32 and 64 vertex
batches (64 is fastest tested in GEOOPT and verified in the integrated
runs at both angles). Maximum timed batch duration remains unmeasured.

GTIME(INTEGER,T0/T1) returns time of day in tenths. Elapsed=T1-T0;
if negative, add 864000 tenths (one day). Benchmark clock calls surround
the full repeated work loop, without prompts, reports or verification
scans. Trace mode includes terminal pauses and is not a valid timing run.

Rate formulas for test workload N=vertices*frames and elapsed tenths E:
vertices/sec = N*10/E; geometry FPS x100 = frames*1000/E;
speedup x100 = baseline_tenths*100/E;
mean ms per timed yield = E*100/(frames*batches_per_frame).
These are integer ratios; skip division when E=0. Mean yield interval
includes computation/scheduling, not maximum interval and not isolated
SVC latency. Projection-only FPS is not end-to-end game FPS.

## Disk and IPC

User indicated disk I/O blocks the current task, indexed files allow
HOLD/FREE, and shared disk files are the available IPC. No system sector
cache was recalled; a driver may buffer sectors and copy records.
SPANNED record files likely cross sectors. Treat cache/spanning details
as recollections pending measurements, not guarantees.

- Unbuffered discrete test: RND, CLASS=1, RECSIZ=400.
- Buffered discrete test: RND, CLASS=2, RECSIZ=400, BUFFER=400.
- Spanned test: SPN, CLASS=2, RECSIZ=2000.
- Semaphores: HOLD status 0 = acquired; 1 = busy, other status = error
  in the tests. FREE only an owned record. Don't poll without bounds.
- IPC: keys 1 and 2 handshake through HOLD/FREE, keys 3 and 4 carry the
  400-byte request/response records. Verify sequence, type and tail;
  semaphore-only mode avoids payload reads/writes. Retry backoff selectable
  0, 4, 8, 16 SVC 7 calls; startup/wait phases have timeouts. See source
  for the exact protocol.
- Single-task logic is preferable until measured IPC costs justify another
  task. Never run write tests against an OS or real data file.

## Console input without Newline

- APLIB `YNGET` accepts the terminal's dedicated plus and minus bars
  without a separate Newline. It returns yes as `STATUS=1` and no as
  `STATUS=0`. Ordinary `Y`, `N`, `+` and `-` are documented with Newline.
  See APLIB pages VI-35 and VI-36 for the calling convention.
- Ren14500's [KEYCODES utility](https://github.com/Nakazoto/CenturionComputer/blob/main/Software/New%20Software/keycodes.cepl)
  uses `SYSIPT` opened as `CLASS=1,SEQ` and `READB` into a one-byte
  record, then displays the byte with the high bit cleared. On
  December 30, 2026, `.RUN USAGI.XKEYC ON 0` verified single-key input
  on WebCenREE CRT0. The user confirmed the keys returned without
  Newline. The console reported `4` = 52, `6` = 54, `8` = 56 and
  `2` = 50. See `evidence/private/xkeyc-20261230-103603.png`.
- XGAME1 uses the same one-byte `READB` with the XWALLP frame sender.
  Its local checker covers bytes with either high-bit value. The native
  playthrough used CRT0 keys, sent 16 frames to CRT2, and returned to CRT0
  after reaching the exit.

## Local reference manuals (private)

The supplied scans are:
- CPU-5/CPU-6 Centurion Programming Language, Dec 1981 with 6/15/83 revisions,
  02_CPL_ocr.pdf. Naming conventions (front matter XI) and integer assignment
  chapters are especially useful for assembler/CPL interaction.
- CPU-6 APLIB Application, July 31 1977 with 9/15/83 revisions,
  03_APLIB_ocr.pdf.
Both are copyrighted by Centurion Computer Corporation (1983). Retained
as private user-provided references; not licensed here for redistribution.

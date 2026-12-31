# Project-specific working instructions

This repository is an original 2.5D graphics engine experiment for the
Centurion CPU6, native Centurion OS and a Raspberry Pi serial graphics
terminal. Preserve the original project name and user-authored designs.
Do not reproduce a commercial game's assets, maps, characters, music or code.

## CPU6 and CPL rules (important)

- Native Centurion OS is a hard constraint; do not replace the project with a
  bare-metal SDCC program or move the game/geometry calculation to the Pi.
  Budget about 30 KiB of user program/data at 0x8000 (user-reported).
- **JSR stores the return address in X; RSR uses X.** A routine that changes X
  or calls another routine must save its incoming return address before doing
  so, then restore X before RSR. A caller with live X must save it before JSR
  because JSR itself overwrites X.
- When saving X, Y and Z together, use `STK X,6` and `POP X,6`. Restore
  the same byte count on all paths; do not branch out with the stack unbalanced.
  Existing hot loops are inline DIRECT/CPL blocks, with register saves at
  batch boundaries, not once per vertex.
- `DB 0,100` emits 100 bytes of zero; `DS 100` reserves uninitialized bytes.
  Initialize work storage explicitly. Preserve raw word buffers and guard
  sentinels; do not casually replace them with CPL records or unverified
  operand syntax.
- Variable-width signed arithmetic is deliberate. Preserve exact operand
  widths, sign extension, offset +2 for low words of CPL 4-byte INTEGERs,
  and use the 24-bit field at +1 where tested.
- CPL labels cannot begin with a command keyword (SETUP is invalid); do not
  reuse reserved assembler names such as ZERO. ZPRZ0 is the tested constant
  name. Use short ASCII source lines (prefer <=72 columns).
- CPU6 timing is cooperative, with an approximately one-second no-SVC
  watchdog as reported by the user. SVC 7 yields; maintain bounded batches.
  Put SVC 7 after saving pointers and restoring X/Y/Z. Disk I/O blocks the
  task; shared disk files with HOLD/FREE are the available IPC mechanism.
- Read existing source and docs/CPU6_NOTES.md before inventing instructions.
  Do not assume a generic CPU, modern assembly syntax or reentrant library.
- Test exact algorithms against baseline output words; approximate modes must
  match X/Z/near flags and expected bounded projection errors. Never tune
  just to pass a checksum. Keep smoke tests, buffer guards and exact comparisons.
- Latest tested optimized combination: three rotation M operations, live
  Y/Z, 64 vertices per yield (cap to frame size), 24/16 D. Integrated timing
  and target compilation are still pending at this snapshot.
- When adjusting code, keep the original verified benchmark as a reference,
  run the source checker, document all changes and explicitly identify
  target validation still needed. Do not claim a local model is a real
  Centurion emulator run or measured hardware result.
- Disk/IPC tests may overwrite scratch records; never point them at a live
  system or user data file. Do not touch supplied disk images directly.
- Do not commit files in references/private, evidence/private, disk-images,
  private configuration or credentials without explicit authorization and
  a redistribution/privacy review.

## Workflow

Read README.md, docs/ARCHITECTURE.md, docs/BENCHMARKS.md and docs/ROADMAP.md.
Start from the current source files, not obsolete earlier snippets. Report
measured values separately from estimates. Where data is missing, say so.
When work is complete, preserve the updated source, new benchmarks, docs,
and tests in the local project repository.

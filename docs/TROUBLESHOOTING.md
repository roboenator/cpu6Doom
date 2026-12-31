# Troubleshooting history

The screenshots in evidence/private are original run/listing captures.
Record diagnostics exactly; do not claim an unconfirmed root cause.

| Symptom | Investigation / resolution |
| --- | --- |
| JX13-FILE NOT FOUND | Executable names start with X; e.g. .RUN XGEOOPT, not .RUN GEOOPT. Also verify successful compile and target assignment. |
| AB 23, illegal address parameter in SVC or RCB, at 0DC4 (85FF FFFF) | Early geometry array/output loop failed after preflight. Inline loops, stack preservation, initialized variables and raw buffers/pointer guards were adopted. Final ZGEOTST passed. Exact low-level cause was not conclusively isolated. |
| AB 33, program malfunction at 2EE9 (FFFF FFFF) | Intermediate buffer-check version failed. Replaced work/output representation with raw-word buffers and explicit initialization; final trace and full tests passed. Don't claim a proven isolated cause. |
| XWALLS option 3 reports AB 33 at 2EE9 (FFFF FFFF) | The user confirmed SYS2 was unassigned. From CRT0, issue `.USE CRT2 FOR SYS2` and verify `SYS002 CRT2` with `.IOA` before selecting option 3. The retry delivered the full frame. |
| CPL error on SETUP: following A2N128: | CPL label names cannot start with command prefix (SET). Renamed to GINIT. Subsequent compilation/run succeeded. |
| M diagnostic on ZERO DW X'0000' in ZPROJ | Likely multiply defined/reserved assembler symbol. Replaced only constant and reference with ZPRZ0. All four passes on the corrected source succeeded. |
| Negative Q8.8 different from division | Expected: D truncates toward zero (-867); high-byte extraction floors (-868). Preserve intended rounding rather than treating difference as malfunction. |
| Timing unreliable in 2-frame trace | Expected: console I/O and capture prompts invalidate timing. Trace verifies state and pointers only. Run 20/100/400 frames without trace to measure. |

## Debugging pattern that worked

1. Initialize all CPL work variables, including upper pointer words.
2. Verify input table values, sign extension, raw output word stores and
   known 4-byte guards.
3. Verify GTIME before timing.
4. Run only the first 8 vertices, checkpoint the pointers, restore X/Y/Z,
   then yield using SVC 7.
5. Verify the batch outputs and guards; if necessary trace frame and batch
   counters and show before/after yield markers.
6. Run a two-frame trace where offered, then untimed checksum scan.
7. Run a short complete test, longer tests only after success.
8. Compare final-frame checksums and every output word to the baseline;
   for the LUT path independently verify X/Z and flags, projected pixel
   error aggregates and expected checksums.
9. Preserve known-good source and the exact terminal evidence before
   making a further optimization.

Use the archived ZGEOTST, ZGEOOPT, and ZPROJ revisions as tested reference
kernels. Do not revert to earlier failed source simply because a listing
looks shorter. XGEOINT completed all four passes in both long runs;
see BENCHMARKS.md for results and remaining validation.

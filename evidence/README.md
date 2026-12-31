# Evidence

`private/` contains the 71 original, user-provided Centurion development
captures and later native test captures:

- `xgeoclp-20261229-172913.png` shows all 16 near-plane clipping cases.
- `xwallt-20261229-175321.png` shows all 18 wall geometry integration cases.
- `xwallb-20261229-181257.png` shows the one-segment batch timing run.
- `xwallb-20261229-batch04.png` shows the four-segment batch timing run.
- `xwallb-20261229-batch08.png` shows the eight-segment batch timing run.
- `xwallb-20261229-batch16.png` shows the 16-segment batch timing run.
- `xwallb-20261229-batch32.png` shows the 32-segment batch timing run.
- `xwallv-20261229-184620.png` shows all 80 viewport slices verified.
- `xwalls-20261229-191221.png` shows the first native console frame output.
- `xwalls-20261229-sys002-ab17.png` shows the SYS002 printer open aborts.
- `xwalls-20261229-194001.png` shows the successful native SYS002 writes.
- `xwalls-20261229-crt2-194942.png` shows the probe waiting on CRT2.
- `xwalls-20261229-crt2-201330.png` shows the CRT2 assignment and completed probe.
- `xwalls-20261229-crt2-display.png` shows the browser CRT2 panel on the external route.
- `xwalls-20261229-crt2-202100.png` shows the unassigned SYS2 abort and successful frame retry. The matching `.gfx` file preserves the three printable command records from the bridge log with normalized line endings.
- `xwalls-20261229-crt2-202100-replay.png` was rendered by CenturionGFX from those captured command records.
- `xwallf-20261229-smoke.png` shows the one-frame native benchmark completing with all 80 preflight slices verified.
- `xwallf-20261229-220629.png` shows the native 20-frame timing baseline on the PC route.
- `xwallm-20261230-095513.png` shows the five-frame native camera sweep and 23.8-second timing on the PC route.
- `xkeyc-20261230-103603.png` shows the CRT0 single-key test returning codes 52, 54, 56 and 50.

The original archive filenames are preserved. Raw images are kept local
and git-ignored pending user review. Results are transcribed in
[BENCHMARKS.md](../docs/BENCHMARKS.md).

When recording new benchmarks, preserve the source/revision, native
OS/compiler/emulator information, command, menu inputs, all output checks,
elapsed tenths and screenshot. Never confuse final-frame checksums with
totals over all timed frames.

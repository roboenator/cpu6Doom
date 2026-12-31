# Development and repository roadmap

## 1. Complete native geometry verification

- XGEOINT completed all four passes at 128×400 at both angles and the
  short 32×20 smoke test at 45°. Preserve it as the regression benchmark.
- Use pass 3 as the default exact path. Revisit pass 4 only if scene
  workloads justify the extra memory and projection error.
- Measure and bound per-batch processing time, not merely mean time per
  yield. Keep all native OS yield constraints.
- Record compiler/OS/emulator versions and host configuration. Keep
  raw capture and source hash with any benchmark results.

## 2. Build a small original scene renderer

- XGEOCLP verified all 16 standalone cases on the native target.
- XWALLT verified all 18 rotation, clipping and projection cases on
  the native target.
- XWALLB verified and timed all five crossing-segment batch sizes on
  Centurion. Start the renderer at eight segments per batch and measure
  its yield intervals with the added rendering work.
- XWALLV verified viewport clipping, wall height and depth ordering
  for all 80 slices of the original eight-wall scene on Centurion.
- XWALLS verified all 80 slices and delivered a reference-matching
  frame to CenturionGFX over CRT2/MUX2. XWALLF delivered 20 fixed-camera
  frames on the same route in 95.2 seconds. Use that time as the baseline
  for future throughput measurements.
- XWALLM sent five frames through three camera headings in 23.8 seconds
  on the emulator. The user confirmed visible motion in CenturionGFX.
- The user confirmed XWALLP's single-step turns and forward/backward
  movement from CRT0 on the emulator. KEYCODES also verified ordinary
  single-key input over CRT0 using a one-byte `CLASS=1` `READB`.

### First playable build

- XGAME1 combines CRT0 single-key input and CRT2/MUX2 graphics. The user
  completed the original level in 16 frames on the native OS in WebCenREE
  and returned to the console. Local checks cover both heading wraps,
  collision, the exit, and error cleanup.
- The native GAME1 listing gives an 8,521-byte assembly span in the
  10K CRT0 partition. Verify the loaded footprint and stack usage
  before treating the difference as available RAM.
- Measure active XGAME1 frame time with a fixed camera route. Record
  geometry, packing, encoding and serial write time separately, and
  check the longest compute batch between yields. Keep the verified
  renderers as reference benchmarks.
- CenturionGFX can show the original cpu6Doom title on the PC or Pi before
  the first XGAME1 frame.
- XGAME2 adds a third bay, an original creature and a collectible power
  cell. The source model verifies wall occlusion, pickup and exit. Compile
  it on the native OS, play the route and record the load footprint.
- The native [two-task build](BUILD_AND_RUN.md#two-task-green-exit)
  reached the exit with 36 accepted snapshots on version 2. The local
  model matches XGAME2 walls across 29 frames and checks sprite spans
  against an independent projection. Measure native cleanup, timing and
  partition footprints.
- Version 3 adds the screen-space arm, the power cell pose change and a
  creature stun on `5`. The corrected native run reached the exit with 30
  accepted snapshots. Version 4 adds a brighter powered lens and a
  short flash for each powered shot. Version 5 adds local pulse, pickup,
  stun, and exit audio. Verify cue delivery and 30 frames with the
  encounter route on the native system.
- Measure physical serial throughput and Pi input once the hardware is
  available. Use measured load sizes and both guest partition allocations
  when setting larger map limits.

## 3. Wire the Pi terminal

- Use the verified WebCenREE CRT2/MUX2 frame as the reference for the
  physical Raspberry Pi link test.
- Verify true RS-232 adapter/cables, port and MUX settings (not GPIO RS-232).
- Replay known ASCII sample, then send simple CPU6 commands to the Pi and
  compare capture to expected frame. Add keyboard return input.
- Measure XDRAWB's compact native records through CRT2/MUX2.
- Confirm byte transparency with XBINP before switching the native
  renderer to a raw 8-bit packet transport.
- Test sequence rollover, corrupted packet recovery, partial writes,
  pacing/flow control and reconnect/reset.
- Measure real frame throughput and bytes/frame. Keep CPU geometry on
  Centurion, only pixel expansion/drawing and input on Pi.
- Implement an original interactive camera/player prototype, not a copy of
  a commercial game's assets, levels or code.

## 4. Make reproducible environments

- Record exact Centurion emulator/hardware version, OS and CPL build
  tools, jobstream setup, drive layout, input files and boot sequence.
- Place authorized master Centurion disk images in disk-images/centurion
  and create working copies for tests. Hash each master; annotate geometry
  and user-space sizes. Export original CPL source separately into Git.
- Capture Raspberry Pi OS version, Python dependencies, terminal command
  line and optional systemd/autostart setup. Preserve code independently of
  the SD card. Confirm shutdown before imaging the card.
- Keep boot/OS images private until checked for rights and credentials.
  Preserve hashes, sanitized release image(s) or reproducible instructions,
  and metadata such as date/size/build requirements.

## 5. Prepare GitHub repository

For a first local commit, run the following from the project root in
PowerShell. Skip `git init` if Git is already initialized. The project
uses BSD-2-Clause for its original work; keep the bundled `imxu.py`
notice and the Freedoom license and credits with their respective files.

```powershell
git init -b main
git status --short --ignored
$releasePaths = @(
    '.gitignore', 'AGENTS.md', 'LICENSE', 'README.md'
    ':(glob)docs/*.md', 'docs/benchmark-runs.csv'
    'docs/screenshots/centuriongfx-power-cell-and-creature.png'
    'docs/screenshots/centuriongfx-splash.png'
    ':(glob)CenturionGFX/*.py', 'CenturionGFX/README.md'
    'CenturionGFX/requirements.txt', 'CenturionGFX/example.bin'
    'CenturionGFX/example.gfx', 'CenturionGFX/example_render.png'
    'CenturionGFX/assets/cpu6doom-splash.png'
    'CenturionGFX/assets/cpu6doom-title.wav', 'CenturionGFX/assets/freedoom'
    'geoclip', 'geoint', 'geoopt', 'geotst', 'ipc_backoff_edit', 'mathtst'
    'osbench', 'projtst', 'wallbench', 'wallserial', 'walltst', 'wallview'
    'disk-images/README.md', 'disk-images/centurion/README.md'
    'disk-images/raspberry-pi/README.md', 'references/README.md'
    'evidence/README.md'
)
git add --dry-run -- @releasePaths
```

Keep `Fullscreen.png`, `imsc_config`, manuals, raw evidence, disk images,
and `SHA256SUMS.txt` out of the commit. The starter list includes the
logo-free splash and its screenshot, not the earlier logo variants.
Review any new files in the listed directories before staging. Do not use
`git add -f` to bypass the ignore rules.

If the dry run looks right, stage the files and inspect the staged paths,
text changes, and any binary assets before committing:

```powershell
git add -- @releasePaths
git diff --cached --name-status
git diff --cached
```

Once that review is complete, run `git commit -m "Initial cpu6Doom release"`.

After creating a repository under your own GitHub account, set its remote
URL, review the commit again, then push if desired. Consider Git LFS or
release artifacts for large, authorized disk/SD images rather than normal
Git history. Check applicable GitHub limits, licensing and bandwidth at
that time. Never put private data or proprietary content into even a
private hosted repo without authorization. Do not assume deleting a file
in a later commit removes it from prior Git history.

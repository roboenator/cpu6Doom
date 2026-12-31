"""Check the GAME2 route, native buffers, and projected sprite records."""

import argparse
from fractions import Fraction
from pathlib import Path
import re
import struct

from build_game2 import OUTPUT, build
from check_game1 import BLOCK, CLOSE_CRT, CLOSE_TX, HEADING, OPEN_CRT, OPEN_TX, PRESENT, WIN
from check_walls import Command, DirectModel, StreamDecoder, format_record, run_harness
from wallview.check_wallv import read_scene, scene_reference

START = (384, 384, 0)
PICKUP = b'PICKUP COLLECTED.'
TO_SECOND = b'6' + b'8' * 6 + b'4' + b'8' * 5
TO_THIRD = TO_SECOND + b'6' + b'8' * 4 + b'4'


def sprite_reference(pose, walls, collected, *, floor_bases=(81920, 40960),
                     stunned=False, cell_near=None):
    x, z, heading = pose
    cosine, sine = HEADING[heading]
    visible = []
    coverage = []
    objects = [(2 if stunned else 0, 1510, 2800, 384, floor_bases[0])]
    if not collected:
        objects.append((1, 1284, 2436, 144, floor_bases[1]))

    def depth(obj):
        _, world_x, world_z, *_ = obj
        return (world_x - x) * sine + (world_z - z) * cosine
    for obj in sorted(objects, key=depth, reverse=True):
        sprite, world_x, world_z, size, base = obj
        camera_z = depth(obj) // 256
        projection_z = camera_z
        if camera_z < 257:
            if sprite != 1 or cell_near is None or camera_z <= 0:
                continue
            projection_z = max(camera_z, cell_near)
        camera_x = ((world_x - x) * cosine - (world_z - z) * sine) // 256
        height = size * 160 // projection_z
        width = height * 3 // 4
        if sprite == 2:
            height = height * 2 // 3
        screen_x = 160 + int(Fraction(camera_x * 160, camera_z)) - width // 2
        top = 120 + base // projection_z - height
        if not width or top >= 240:
            continue
        sprite_q = 8388607 // camera_z
        slices = {i for i in range(80) if screen_x < 4 * (i + 1) and 4 * i < screen_x + width}
        drawn = {i for i in slices if sprite_q > walls[2 * i]}
        if slices:
            coverage.append((sprite, len(drawn), len(slices)))
        for first in sorted(i for i in drawn if i - 1 not in drawn):
            end = next(i for i in range(first + 1, 81) if i not in drawn)
            visible.append(Command('SPRITE_SPAN', (sprite, screen_x, top, width, height, first, end)))
    return visible, coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview', type=Path, help='write the exit route as a CenturionGFX replay')
    args = parser.parse_args()
    native_source = OUTPUT.read_text(encoding='ascii')
    assert native_source == build()
    statements = []
    in_assembly = False
    for line in native_source.splitlines(keepends=True):
        assert len(line.rstrip('\n')) <= 72, line
        if line.startswith((';', '*')):
            assert line.startswith('*' if in_assembly else ';'), line
        else:
            statements.append(line)
        if line == 'DIRECT\n':
            in_assembly = True
        elif line == 'CPL\n':
            in_assembly = False
    source = ''.join(statements)
    labels = re.findall(r'^(\w+)(?::| EQU \*)$', source, re.M)
    assert len(labels) == len(set(labels))
    data = source.rsplit('\nDIRECT\n', 1)[1].split('\nCPL\n', 1)[0].strip()
    formats = dict(re.findall(r'^FORMAT (\w+):([CN0-9,]+)$', source, re.M))
    walls = read_scene(DirectModel(source, data))
    assert len(walls) == 12
    assert all(wall[2:4] == following[:2]
               for wall, following in zip(walls, walls[1:] + walls[:1]))
    assert (2304, 3072, 1152, 3072, 0xAF) in walls

    def run(keys, *, fail_at=None):
        model = DirectModel(source, data)
        records = {'CRT': [], 'TX': []}
        calls, snapshots = [], []
        model_wall_batches = []
        original_run = model.run

        def track(block, *args, **kwargs):
            if 'WSEG EQU *' in block:
                model_wall_batches.append(model.read(model.address('GWBATCH'), 4))
            return original_run(block, *args, **kwargs)

        model.run = track

        def capture(line, current):
            device, record = format_record(line, current, formats)
            records[device].append(record.rstrip())
            if line == PRESENT:
                x, z, heading, collected = [current.read(current.address(name), 4)
                                             for name in ('CAMX', 'CAMZ', 'HDG', 'PCARRY')]
                frame = current.address('WFRAME')
                snapshots.append(((x, z, heading), collected,
                                  bytes(current.memory[frame:frame + 320])))

        def io_status(line):
            if line in (OPEN_CRT, OPEN_TX, CLOSE_TX, CLOSE_CRT):
                calls.append(line)
            return int(bool(fail_at and line.startswith(fail_at)))

        status, _, _, chunks = run_harness(source, model, input_values=keys,
                                           write_record=capture, io_status=io_status,
                                           step_limit=180000)
        assert all(1 <= chunk <= 8 for chunk in chunks)
        assert model_wall_batches == [8, 4] * (len(snapshots) + (status != 0))
        assert calls == [OPEN_CRT, OPEN_TX, CLOSE_TX, CLOSE_CRT]
        if fail_at:
            assert status == 1 and not any(record == b'PRESENT' for record in records['TX'])
            return
        assert status == 0, records['CRT']
        wire = b'\r\n'.join(records['TX']) + b'\r\n'
        decoder = StreamDecoder('ascii', graphics=False)
        commands = [command for i in range(0, len(wire), 17)
                    for command in decoder.feed(wire[i:i + 17])]
        assert decoder.errors == 0
        expected = [Command('GFX', (True,))]
        frames, visibility = [], []
        for pose, collected, frame in snapshots:
            x, z, heading = pose
            expected_frame, pairs = scene_reference(walls, *HEADING[heading], camera=(x, z))
            assert frame == expected_frame, pose
            sprite_commands, coverage = sprite_reference(pose, struct.unpack('>160H', frame), collected)
            expected.extend((Command('WALL_FRAME', (bytes(pairs), 8, 0)),
                             *sprite_commands, Command('PRESENT')))
            frames.append((pose, collected, sprite_commands))
            visibility.extend(coverage)
        assert commands == expected
        return records['CRT'], frames, visibility, wire

    # Approach the second opening straight on at a blocked X, then turn aside.
    crt, frames, _, _ = run(TO_SECOND + b'888880')
    assert crt.count(BLOCK) >= 1 and WIN not in crt
    assert frames[-1][0] == (924, 1948, 0)

    crt, short_route, _, _ = run(TO_THIRD + b'8' * 7)
    assert len(short_route) == 27 and crt.count(PICKUP) == 1 and WIN in crt

    crt, bypass, _, _ = run(TO_THIRD + b'8688488888')
    assert WIN in crt and PICKUP not in crt and bypass[-1][0] == (1464, 2872, 0)

    # Touch the pickup, step back, and cross its position again before the exit.
    crt, frames, coverage, wire = run(TO_THIRD + b'888828' + b'8' * 3)
    assert frames[0][0] == START and frames[-1][0] == (1284, 2820, 0)
    assert WIN in crt and BLOCK not in crt and crt.count(PICKUP) == 1
    collection = next(i for i, (_, carried, _) in enumerate(frames) if carried)
    assert frames[collection][0] == (1284, 2436, 0)
    assert any(cmd.args[0] == 1 for _, _, cmds in frames[:collection] for cmd in cmds)
    assert all(carried and all(cmd.args[0] != 1 for cmd in cmds)
               for _, carried, cmds in frames[collection:])
    assert any(cmd.args[0] == 0 for _, _, cmds in frames for cmd in cmds)
    _, occlusion_frames, occlusion, _ = run(b'880')
    assert occlusion_frames[-1][0] == (384, 640, 0) and not occlusion_frames[-1][2]
    assert any(not drawn for _, drawn, _ in occlusion)
    assert any(0 < drawn < slices for _, drawn, slices in coverage)

    # Fail the first sprite write and verify it cannot present a partial frame.
    run(b'0', fail_at='WRITE(TX,FSPR)')
    if args.preview:
        args.preview.write_bytes(wire)
    print(f'Verified {len(frames)} route frames, both bay joins, pickup and exit.')
    print('All wall words and sprite spans match the host reference.')
    print('Verified full and partial wall occlusion, bounded wall batches and TX cleanup.')


if __name__ == '__main__':
    main()

"""Verify the native level, including one-byte input and the graphics stream."""

import base64
import re

from build_game1 import OUTPUT, build
from check_walls import Command, DirectModel, StreamDecoder, format_record, run_harness
from wallview.check_wallv import read_scene, scene_reference

START = (384, 384, 0)
HEADING = [(256, 0), (181, 181), (0, 256), (-181, 181),
           (-256, 0), (-181, -181), (0, -256), (181, -181)]
OPEN_CRT = 'OPEN IO(CRT)'
CLOSE_CRT = 'CLOSE CRT'
OPEN_TX = 'OPEN OUTPUT TX'
CLOSE_TX = 'CLOSE TX'
READ = 'READB(CRT,KREC)'
PRESENT = "WRITE(TX,FGFX) 'PRESENT'"
WIN = b'EXIT REACHED. LEVEL COMPLETE.'
BLOCK = b'WALL BLOCKED.'


def main():
    source = OUTPUT.read_text(encoding='ascii')
    assert source == build()
    # Validate the active language before ignoring comments in the model.
    statements = []
    in_assembly = False
    for line in source.splitlines(keepends=True):
        if line.startswith((';', '*')):
            assert line.startswith('*' if in_assembly else ';'), line
            continue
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
    assert len(walls) == 8
    assert all(wall[2:4] == next_wall[:2]
               for wall, next_wall in zip(walls, walls[1:] + walls[:1]))

    def run(keys, *, fail_at=None, corrupt=None):
        model = DirectModel(source, data)
        if corrupt:
            model.write(model.address(corrupt), 2, 0)
        records = {'CRT': [], 'TX': []}
        calls, snapshots = [], []

        def capture(line, current):
            device, record = format_record(line, current, formats)
            records[device].append(record.rstrip())
            if line == PRESENT:
                pose = tuple(current.read(current.address(name), 4)
                             for name in ('CAMX', 'CAMZ', 'HDG'))
                compare = current.read(current.address('VCMP'), 4)
                frame = current.address('WFRAME')
                snapshots.append((pose, compare, current.memory[frame:frame + 320]))

        def io_status(line):
            if line in (OPEN_CRT, OPEN_TX, CLOSE_TX, CLOSE_CRT):
                calls.append(line)
            return int(line == fail_at)

        status, _, yields, chunks = run_harness(
            source, model, input_values=keys, write_record=capture,
            io_status=io_status, step_limit=160000)
        return status, records, calls, snapshots, yields, chunks

    def verify_frames(result, poses):
        status, records, calls, snapshots, yields, chunks = result
        assert status == 0, records['CRT']
        assert calls == [OPEN_CRT, OPEN_TX, CLOSE_TX, CLOSE_CRT]
        assert [pose for pose, _, _ in snapshots] == poses
        assert all(1 <= chunk <= 8 for chunk in chunks)
        assert yields == len(snapshots) * (1 + 10 + 10 + 27) + len(chunks)
        assert f'FRAMES SENT{len(poses):>31}'.encode('ascii') in records['CRT']
        expected_records = [b'GFX ON']
        expected_commands = [Command('GFX', (True,))]
        payloads = []
        for (x, z, heading), compare, actual in snapshots:
            assert compare == int((x, z, heading) == START)
            frame, pairs = scene_reference(walls, *HEADING[heading], camera=(x, z))
            assert frame == actual, (x, z, heading)
            payload = bytes(pairs)
            payloads.append(payload)
            expected_records.extend((b'WALL_FRAME ' + base64.b64encode(payload) + b' 8 0',
                                     b'PRESENT'))
            expected_commands.extend((Command('WALL_FRAME', (payload, 8, 0)),
                                      Command('PRESENT', ())))
        assert records['TX'] == expected_records
        wire = b'\r\n'.join(records['TX']) + b'\r\n'
        assert len(wire) == 8 + 242 * len(poses)
        decoder = StreamDecoder('ascii', graphics=False)
        commands = [command for i in range(0, len(wire), 17)
                    for command in decoder.feed(wire[i:i + 17])]
        assert decoder.errors == 0 and commands == expected_commands
        return payloads

    # Wrap both ways, ignore a spare digit and CR, and use parity-set keys.
    turns = run(b'4666666664\r9' + bytes((ord('8') | 128,)) + b'20')
    poses = [(384, 384, h) for h in [0, 7, *range(8), 6]]
    poses += [(256, 384, 6), (384, 384, 6)]
    payloads = verify_frames(turns, poses)
    assert payloads[0] == payloads[2] and payloads[1] != payloads[2]
    assert WIN not in turns[1]['CRT']
    parity = run(bytes((ord('4') | 128, ord('0') | 128)))
    verify_frames(parity, [START, (384, 384, 7)])

    # Collision on the rear wall and the lower room's closed shoulder.
    blocked = run(b'222888888880')
    poses = [(384, z, 0) for z in (384, 256, 128, 256, 384, 512, 640, 768, 896)]
    verify_frames(blocked, poses)
    assert blocked[1]['CRT'].count(BLOCK) == 3

    # A camera center can be inside the opening but its clearance can
    # still overlap a shoulder. The diagonal step clears that corner.
    corner = run(b'68884888680')
    poses = [START] + [(384 + 90 * n, 384 + 90 * n, 1) for n in range(4)]
    poses += [(654, z, 0) for z in (654, 782, 910)]
    poses += [(654, 910, 1), (744, 1000, 1)]
    verify_frames(corner, poses)
    assert corner[1]['CRT'].count(BLOCK) == 1

    # Exit from the spawn by turning northeast and crossing the opening.
    route = run(b'68888848888888')
    poses = [START] + [(384 + 90 * n, 384 + 90 * n, 1) for n in range(6)]
    poses += [(834, 834 + 128 * n, 0) for n in range(8)]
    payloads = verify_frames(route, poses)
    assert route[1]['CRT'][-2] == WIN and BLOCK not in route[1]['CRT']
    assert 0 < payloads[0][1::2].count(0xAF) < payloads[-1][1::2].count(0xAF)

    quit_game = run(b'0')
    verify_frames(quit_game, [START])
    for failure, keys, expected_calls in (
        (OPEN_CRT, b'', [OPEN_CRT]),
        (OPEN_TX, b'', [OPEN_CRT, OPEN_TX, CLOSE_CRT]),
        (PRESENT, b'', [OPEN_CRT, OPEN_TX, CLOSE_TX, CLOSE_CRT]),
        (READ, b'', [OPEN_CRT, OPEN_TX, CLOSE_TX, CLOSE_CRT]),
        (CLOSE_TX, b'0', [OPEN_CRT, OPEN_TX, CLOSE_TX, CLOSE_CRT]),
    ):
        status, _, calls, *_ = run(keys, fail_at=failure)
        assert status == 1 and calls == expected_calls, failure
    for damage, message in (('WREF', b'FAILED SLICE'),
                            ('WAGUAR', b'WALL VIEWPORT BUFFER OR TABLE GUARD BAD.'),
                            ('WWGUAR', b'WALL VIEWPORT BUFFER OR TABLE GUARD BAD.')):
        status, records, calls, *_ = run(b'', corrupt=damage)
        assert status == 1 and calls == [OPEN_CRT, CLOSE_CRT] and not records['TX']
        assert any(line.startswith(message) for line in records['CRT'])

    print('Verified both heading wraps, single-byte controls, and wall collision.')
    print('Verified all 160 words and the graphics stream for 50 frames across six runs.')
    print('Verified the 15-frame exit route, bounded yields, guard checks, and cleanup.')


if __name__ == '__main__':
    main()

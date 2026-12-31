"""Exercise native interactive input, camera state and exact rendered frames."""

import base64
import re

from build_wallp import OUTPUT, build
from check_walls import Command, DirectModel, StreamDecoder, format_record, run_harness
from wallview.check_wallv import read_scene, scene_reference

START = (256, 512, 1)
ANGLES = {0: (251, 50), 1: (237, 98), 2: (213, 142)}
PRESENT = "WRITE(TX,FGFX) 'PRESENT'"


def main():
    source = OUTPUT.read_text(encoding='ascii')
    assert source == build()
    labels = re.findall(r'^(\w+)(?::| EQU \*)$', source, re.M)
    assert len(labels) == len(set(labels))
    data = source.rsplit('\nDIRECT\n', 1)[1].split('\nCPL\n', 1)[0].strip()
    formats = dict(re.findall(r'^FORMAT (\w+):([CN0-9,]+)$', source, re.M))
    walls = read_scene(DirectModel(source, data))
    assert min(z for _, az, _, bz, _ in walls for z in (az, bz)) > 608

    def run(keys, *, fail_at=None, corrupt=None, after_frame=None):
        model = DirectModel(source, data)
        if corrupt:
            name, size = corrupt
            model.write(model.address(name), size, 0)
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
                if after_frame:
                    after_frame(current, len(snapshots))

        def io_status(line):
            if line in ('OPEN OUTPUT TX', 'CLOSE TX'):
                calls.append(line)
            return int(line == fail_at)

        status, _, yields, chunks = run_harness(
            source, model, input_values=keys, write_record=capture,
            io_status=io_status, step_limit=160000)
        return status, records, calls, snapshots, yields, chunks

    # Exercise turning after translation, rejecting moves on both sides of
    # the position window and returning to precisely the original camera.
    keys = (4, 4, 8, 6, 8, 2, 8, 4, 2, 6, 6, 6, 8, 8, 2, 2, 2, 8, 4, 9, 0)
    expected_poses = [
        START, (256, 512, 0), (269, 575, 0), (269, 575, 1),
        (244, 516, 1), (269, 575, 1), (269, 575, 0),
        (256, 512, 0), START, (256, 512, 2), (292, 565, 2),
        (256, 512, 2), (220, 459, 2), (256, 512, 2), START,
    ]
    status, records, calls, snapshots, yields, chunks = run(keys)
    assert status == 0, records['CRT']
    assert calls == ['OPEN OUTPUT TX', 'CLOSE TX']
    assert [pose for pose, _, _ in snapshots] == expected_poses
    assert records['CRT'].count(b'CAMERA TURN LIMIT.') == 2
    assert records['CRT'].count(b'CAMERA POSITION LIMIT.') == 3
    assert records['CRT'].count(b'ENTER 4, 6, 8, 2 OR 0.') == 1
    assert b'PREFLIGHT SLICES VERIFIED               80' in records['CRT']
    assert records['CRT'][-2:] == [b'FRAMES SENT                             15',
                                   b'WALL CAMERA TEST COMPLETE.']
    assert chunks and all(1 <= chunk <= 8 for chunk in chunks)
    assert yields == len(snapshots) * (1 + 10 + 10 + 27) + len(chunks)

    expected_tx = [b'GFX ON']
    expected_commands = [Command('GFX', (True,))]
    payloads = []
    for (x, z, heading), compare, actual in snapshots:
        assert compare == int((x, z) == START[:2])
        frame, payload = scene_reference(walls, *ANGLES[heading], camera=(x, z))
        assert frame == actual, (x, z, heading)
        payload = bytes(payload)
        payloads.append(payload)
        expected_tx.extend((b'WALL_FRAME ' + base64.b64encode(payload) + b' 8 0', b'PRESENT'))
        expected_commands.extend((Command('WALL_FRAME', (payload, 8, 0)), Command('PRESENT', ())))
    assert records['TX'] == expected_tx
    assert payloads[0] == payloads[8] == payloads[-1]
    assert payloads[1] != payloads[2] and payloads[2] != payloads[3]
    assert payloads[9] != payloads[10] and payloads[9] != payloads[12]
    wire = b'\r\n'.join(records['TX']) + b'\r\n'
    assert len(wire) == 8 + 242 * len(snapshots)
    decoder = StreamDecoder('ascii', graphics=False)
    commands = [command for i in range(0, len(wire), 17)
                for command in decoder.feed(wire[i:i+17])]
    assert decoder.errors == 0 and commands == expected_commands

    # Mirror the documented CRT0 smoke sequence and check each round trip.
    status, records, calls, snapshots, _, _ = run((4, 6, 8, 2, 6, 4, 2, 8, 0))
    assert status == 0 and len(snapshots) == 9
    assert calls == ['OPEN OUTPUT TX', 'CLOSE TX']
    assert b'FRAMES SENT                              9' in records['CRT']
    assert sum(len(record) + 2 for record in records['TX']) == 2186
    assert all(snapshots[i] == snapshots[0] for i in (2, 4, 6, 8))
    assert all(snapshots[i][2] != snapshots[0][2] for i in (1, 3, 5, 7))

    status, records, calls, snapshots, _, _ = run((0,))
    assert status == 0 and len(snapshots) == 1
    assert records['TX'] == expected_tx[:3] and calls == ['OPEN OUTPUT TX', 'CLOSE TX']

    status, records, calls, _, _, _ = run((), corrupt=('WWGUAR', 4))
    assert status == 1 and not records['TX'] and not calls
    assert b'WALL VIEWPORT BUFFER OR TABLE GUARD BAD.' in records['CRT']

    status, records, calls, _, _, _ = run((4,), corrupt=('WREFB', 2))
    assert status == 1 and records['TX'] == expected_tx[:3]
    assert calls == ['OPEN OUTPUT TX', 'CLOSE TX']
    assert b'FAILED FRAME (0=PREFLIGHT)               2' in records['CRT']

    def damage_guard(model, sent):
        if sent == 1:
            model.write(model.address('WWGUAR'), 4, 0)

    status, records, calls, _, _, _ = run((8,), after_frame=damage_guard)
    assert status == 1 and records['TX'] == expected_tx[:3]
    assert calls == ['OPEN OUTPUT TX', 'CLOSE TX']
    assert b'WALL VIEWPORT BUFFER OR TABLE GUARD BAD.' in records['CRT']

    status, records, calls, _, _, _ = run((), fail_at='READ(CRT,FIN) KEYV')
    assert status == 1 and records['TX'] == expected_tx[:3]
    assert calls == ['OPEN OUTPUT TX', 'CLOSE TX']
    assert b'CRT INPUT ERROR.' in records['CRT']

    status, records, calls, _, _, _ = run((), fail_at='OPEN OUTPUT TX')
    assert status == 1 and not records['TX'] and calls == ['OPEN OUTPUT TX']
    status, records, calls, _, _, _ = run((), fail_at=PRESENT)
    assert status == 1 and records['TX'] == expected_tx[:2]
    assert calls == ['OPEN OUTPUT TX', 'CLOSE TX']
    assert b'FRAMES SENT                              0' in records['CRT']

    print('Verified four controls, exact position and heading, and both movement limits.')
    print('Verified all 160 words for 15 frames in sequence and the decoded stream.')
    print('Verified initial and restored views, bounded batches, and input/output failures.')


if __name__ == '__main__':
    main()

"""Check the native sweep against independently projected wall slices."""

import base64
import re

from build_wallm import OUTPUT, ROOT, build
from check_walls import Command, StreamDecoder, format_record, run_harness
from wallview.check_wallv import DirectModel, read_scene, scene_reference


def main():
    source = OUTPUT.read_text(encoding='ascii')
    assert source == build()
    labels = re.findall(r'^(\w+)(?::| EQU \*)$', source, re.M)
    assert len(labels) == len(set(labels))
    data = source.rsplit('\nDIRECT\n', 1)[1].split('\nCPL\n', 1)[0].strip()
    formats = dict(re.findall(r'^FORMAT (\w+):([CN0-9,]+)$', source, re.M))
    model = DirectModel(source, data)
    walls = read_scene(model)
    center, left, right = (scene_reference(walls, cosine, sine)
                           for cosine, sine in ((237, 98), (251, 50), (213, 142)))
    for label, end_label, (words, _) in zip(
            ('WREF', 'WREFB', 'WREFC'), ('WRGUAR', 'WRBGUA', 'WRCGUA'),
            (center, left, right)):
        start, end = model.address(label), model.address(end_label)
        assert model.memory[start:end] == words
        assert end - start == 320 and model.read(end, 4) == 12345678

    payloads = [bytes(view[1]) for view in (center, left, center, right, center)]
    frames = [b'WALL_FRAME ' + base64.b64encode(payload) + b' 8 0' for payload in payloads]
    preview = (ROOT / 'wallview' / 'preview.gfx').read_bytes().splitlines()
    assert preview == [frames[0], b'PRESENT']
    assert len(set(payloads)) == 3
    # Confirm the changes are visible in slice height and material, not depth alone.
    changes = [sum(a[i:i+2] != b[i:i+2] for i in range(0, 160, 2))
               for a, b in zip(payloads, payloads[1:])]
    assert min(changes) >= 20

    clock = [frame * 8 + offset for frame in range(5) for offset in (0, 1, 2, 4, 7)]

    def run(selection, corrupt=None):
        model = DirectModel(source, data)
        if corrupt:
            name, offset, size = corrupt
            model.write(model.address(name) + offset, size, 0)
        records = {'CRT': [], 'TX': []}
        calls = []

        def capture(line, current_model):
            device, record = format_record(line, current_model, formats)
            records[device].append(record.rstrip())

        def io_status(line):
            if line in ('OPEN OUTPUT TX', 'CLOSE TX'):
                calls.append(line)
            return 0

        status, _, yields, chunks = run_harness(
            source, model, input_values=(selection,), clock_values=clock,
            write_record=capture, io_status=io_status, step_limit=120000)
        return status, records, calls, yields, chunks

    status, records, calls, yields, chunks = run(1)
    assert status == 0, records['CRT']
    expected_tx = [b'GFX ON']
    for frame in frames:
        expected_tx.extend((frame, b'PRESENT'))
    assert records['TX'] == expected_tx
    assert calls == ['OPEN OUTPUT TX', 'CLOSE TX']
    assert all(1 <= chunk <= 8 for chunk in chunks)
    assert yields == 6 * (1 + 10 + 10 + 27) + len(chunks)
    assert records['CRT'][-9:] == [
        b'OPENING SYS002 FOR CAMERA SWEEP.',
        b'FRAMES SENT                              5',
        b'GEOMETRY TENTHS                          5',
        b'VERIFY AND PACK TENTHS                   5',
        b'BASE64 ENCODE TENTHS                    10',
        b'SERIAL WRITE TENTHS                     15',
        b'LOOP ELAPSED TENTHS                     39',
        b'LOOP FPS X100                          128',
        b'WALL CAMERA SWEEP COMPLETE.',
    ]

    wire = b'\r\n'.join(records['TX']) + b'\r\n'
    assert len(wire) == 1218
    decoder = StreamDecoder('ascii', graphics=False)
    commands = [command for i in range(0, len(wire), 17)
                for command in decoder.feed(wire[i:i+17])]
    expected_commands = [Command('GFX', (True,))]
    for payload in payloads:
        expected_commands.extend((Command('WALL_FRAME', (payload, 8, 0)), Command('PRESENT', ())))
    assert decoder.errors == 0 and commands == expected_commands

    status, records, calls, yields, _ = run(0)
    assert status == 0 and not any((records['TX'], calls, yields))
    status, records, calls, _, _ = run(1, ('WRBGUA', 0, 4))
    assert status == 1 and not records['TX'] and not calls
    assert b'WALL VIEWPORT BUFFER OR TABLE GUARD BAD.' in records['CRT']

    # Choose a nonzero word in the second view and verify frame 2 is suppressed.
    offset = next(i for i in range(0, len(left[0]), 2) if left[0][i:i+2] != b'\0\0')
    status, records, calls, _, _ = run(1, ('WREFB', offset, 2))
    assert status == 1 and records['TX'] == expected_tx[:3]
    assert calls == ['OPEN OUTPUT TX', 'CLOSE TX']
    assert b'FAILED FRAME (0=PREFLIGHT)               2' in records['CRT']
    assert b'FRAMES SENT                              1' in records['CRT']

    print(f'Verified 5 frames across 3 views. Adjacent slice changes: {changes}.')
    print('Verified exact return to the baseline view and 1,218 decoded stream bytes.')
    print('Verified bounded work batches, timing totals and failed-frame suppression.')


if __name__ == '__main__':
    main()

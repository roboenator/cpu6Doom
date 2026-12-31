"""Check the frame loop and time accounting with modeled CPL execution."""

import re

from build_wallf import OUTPUT, build
from check_walls import ROOT, Command, DirectModel, StreamDecoder, format_record
from check_walls import parse_ascii, run_harness


def main():
    source = OUTPUT.read_text(encoding='ascii')
    assert source == build()
    labels = re.findall(r'^(\w+)(?::| EQU \*)$', source, re.M)
    assert len(labels) == len(set(labels))
    data = source.rsplit('\nDIRECT\n', 1)[1].split('\nCPL\n', 1)[0].strip()
    formats = dict(re.findall(r'^FORMAT (\w+):([CN0-9,]+)$', source, re.M))
    reference_records = (ROOT / 'wallview' / 'preview.gfx').read_bytes().splitlines()
    expected_frame, present = [parse_ascii(record.decode('ascii'))
                               for record in reference_records]

    def run(selection, clock=(), *, bad_guard=False, fail_io=None, corrupt_after_frames=None):
        model = DirectModel(source, data)
        if bad_guard:
            model.write(model.address('WWGUAR'), 4, 0)
        records = {'CRT': [], 'TX': []}
        device_calls = []

        def capture(line, current_model):
            device, record = format_record(line, current_model, formats)
            records[device].append(record.rstrip())
            if (device == 'TX' and record == b'PRESENT'
                    and records['TX'].count(b'PRESENT') == corrupt_after_frames):
                current_model.write(current_model.address('WREF'), 2, 0)

        def io_status(line):
            if line in ('OPEN OUTPUT TX', 'CLOSE TX'):
                device_calls.append(line)
            return int(line == fail_io)

        status, _, yields, chunks = run_harness(
            source, model, input_values=(selection,), clock_values=clock,
            write_record=capture, io_status=io_status, step_limit=120000)
        return status, records, device_calls, yields, chunks

    # Cross midnight in the first frame. Leave one tick between frames so
    # only total loop time includes the synthetic inter-frame overhead.
    clock = [(863998 + frame * 8 + offset) % 864000
             for frame in range(20) for offset in (0, 1, 2, 4, 7)]
    status, records, calls, yields, chunks = run(2, clock)
    assert status == 0
    assert calls == ['OPEN OUTPUT TX', 'CLOSE TX']
    assert records['TX'] == [b'GFX ON', *(reference_records * 20)]
    wire = b'\r\n'.join(records['TX']) + b'\r\n'
    assert len(wire) == 4848
    decoder = StreamDecoder('ascii', graphics=False)
    commands = [command for start in range(0, len(wire), 17)
                for command in decoder.feed(wire[start:start + 17])]
    assert decoder.errors == 0
    assert commands == [Command('GFX', (True,)), *([expected_frame, present] * 20)]
    assert records['CRT'][-9:] == [
        b'OPENING SYS002 FOR FRAME LOOP.',
        b'FRAMES SENT                             20',
        b'GEOMETRY TENTHS                         20',
        b'VERIFY AND PACK TENTHS                  20',
        b'BASE64 ENCODE TENTHS                    40',
        b'SERIAL WRITE TENTHS                     60',
        b'LOOP ELAPSED TENTHS                    159',
        b'LOOP FPS X100                          125',
        b'WALL FRAME LOOP COMPLETE.',
    ]
    assert all(1 <= chunk <= 8 for chunk in chunks)
    assert yields == 21 * (1 + 10 + 10 + 27) + len(chunks)
    assert chunks == chunks[:len(chunks) // 21] * 21

    # Corrupt the reference after two completed batches to stop the indefinite
    # run. The next frame must fail verification before it writes to SYS002.
    second_batch = [200 + frame * 7 + offset
                    for frame in range(20) for offset in (0, 2, 3, 4, 6)]
    status, loop_records, calls, _, _ = run(
        3, clock + second_batch + [345, 346], corrupt_after_frames=40)
    assert status == 1 and calls == ['OPEN OUTPUT TX', 'CLOSE TX']
    assert loop_records['TX'] == [b'GFX ON', *(reference_records * 40)]
    marker = b'WALL 20-FRAME BATCH COMPLETE. CTRL+C TO STOP.'
    reports = [index for index, record in enumerate(loop_records['CRT']) if record == marker]
    first, second = reports
    assert loop_records['CRT'][first - 7:first] == records['CRT'][-8:-1]
    assert loop_records['CRT'][second - 7:second] == [
        b'FRAMES SENT                             20',
        b'GEOMETRY TENTHS                         40',
        b'VERIFY AND PACK TENTHS                  20',
        b'BASE64 ENCODE TENTHS                    20',
        b'SERIAL WRITE TENTHS                     40',
        b'LOOP ELAPSED TENTHS                    139',
        b'LOOP FPS X100                          143',
    ]
    assert b'FRAMES SENT                              0' in loop_records['CRT'][second + 1:]

    status, records, calls, _, _ = run(1, [0] * 5)
    assert status == 0 and calls == ['OPEN OUTPUT TX', 'CLOSE TX']
    assert records['TX'] == [b'GFX ON', *reference_records]
    assert b'CLOCK TOO COARSE FOR FPS CALCULATION.' in records['CRT']
    assert not any(record.startswith(b'LOOP FPS') for record in records['CRT'])

    status, records, calls, yields, _ = run(0)
    assert status == 0 and not any((records['TX'], calls, yields))

    status, records, calls, _, _ = run(1, bad_guard=True)
    assert status == 1 and not records['TX'] and not calls
    assert b'WALL VIEWPORT BUFFER OR TABLE GUARD BAD.' in records['CRT']

    status, records, calls, _, _ = run(2, clock, corrupt_after_frames=1)
    assert status == 1 and calls == ['OPEN OUTPUT TX', 'CLOSE TX']
    assert records['TX'] == [b'GFX ON', *reference_records]
    failed_frame = b'FAILED FRAME (0=PREFLIGHT)'.ljust(32) + b'2'.rjust(10)
    assert failed_frame in records['CRT']
    assert b'FRAMES SENT                              1' in records['CRT']

    status, records, calls, _, _ = run(1, fail_io='OPEN OUTPUT TX')
    assert status == 1 and not records['TX'] and calls == ['OPEN OUTPUT TX']
    assert b'SYS002 I/O ERROR. CHECK DEVICE ASSIGNMENT.' in records['CRT']

    status, records, calls, _, _ = run(1, [0, 1, 2, 3], fail_io="WRITE(TX,FGFX) 'PRESENT'")
    assert status == 1 and calls == ['OPEN OUTPUT TX', 'CLOSE TX']
    assert records['TX'] == [b'GFX ON', reference_records[0]]
    assert b'FRAMES SENT                              0' in records['CRT']

    print('Verified 20 exact frames, one graphics enable and 20 PRESENT commands.')
    print('Verified two consecutive 20-frame batches with fresh timing totals.')
    print('Verified repeated work batches, midnight rollover and clock totals.')
    print('Verified the smoke run, exit, guard failure and SYS002 error paths.')


if __name__ == '__main__':
    main()

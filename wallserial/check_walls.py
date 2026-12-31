"""Verify the generated native sender against the CenturionGFX decoder."""

import base64
import re
import sys

from build_walls import OUTPUT, ROOT, build

sys.path.insert(0, str(ROOT))
from CenturionGFX.centurion_gfx import Command, StreamDecoder, parse_ascii
from walltst.check_wallt import DirectModel
from wallview.check_wallv import run_harness


def format_record(line, model, formats):
    device, format_name, args = re.fullmatch(r'WRITE\((CRT|TX),(\w+)\) (.+)', line).groups()
    fields = formats[format_name].split(',')
    tokens = re.findall(r"'([^']*)'|(\w+)", args)
    assert len(fields) == len(tokens)
    record = bytearray()
    for field, (literal, name) in zip(fields, tokens):
        width = int(field[1:])
        if field.startswith('N'):
            value = model.read(model.address(name), 4)
            # Native N fields put the minus before the field's padding.
            sign = '-' if value < 0 else ''
            digits = str(abs(value)).rjust(width - len(sign))
            record.extend((sign + digits).encode('ascii'))
        else:
            if name:
                start = model.address(name)
                value = bytes(model.memory[start:start + width]).split(b'\0', 1)[0]
            else:
                value = literal.encode('ascii')
            record.extend(value[:width].ljust(width))
    assert len(record) < 240
    return device, bytes(record)


def main():
    source = OUTPUT.read_text(encoding='ascii')
    assert source == build()
    assert '\nFILE TX:SYS002,SEQ,CLASS=1\n' in source
    data = source.rsplit('\nDIRECT\n', 1)[1].split('\nCPL\n')[0].strip()
    formats = dict(re.findall(r'^FORMAT (\w+):([CN0-9,]+)$', source, re.M))
    preview = (ROOT / 'wallview' / 'preview.gfx').read_text(encoding='ascii')
    expected_frame, present = map(parse_ascii, preview.splitlines())

    def capture(line, model):
        records.append(format_record(line, model, formats))

    def on_device(name):
        return [record for device, record in records if device == name]

    def decode(records):
        stream = StreamDecoder('ascii', graphics=False)
        wire = b'\r'.join(records) + b'\r'
        commands = [cmd for start in range(0, len(wire), 17)
                    for cmd in stream.feed(wire[start:start + 17])]
        assert stream.errors == 0
        return [cmd for cmd in commands if cmd.name != 'CONSOLE']

    records = []
    model = DirectModel(source, data)
    status, _, _, _ = run_harness(source, model, input_values=(1, 0), write_record=capture)
    assert status == 0
    assert decode(on_device('CRT')) == [Command('GFX', (True,)), expected_frame,
                                        present, Command('GFX', (False,))]
    assert not on_device('TX')

    records.clear()
    model = DirectModel(source, data)
    status, _, _, _ = run_harness(source, model, input_values=(2,), write_record=capture)
    assert status == 0
    assert [(device, record.rstrip()) for device, record in records[-5:]] == [
        ('CRT', b'SYS002 OPENING.'),
        ('CRT', b'SYS002 OPEN OK. WRITING PROBE.'),
        ('TX', b'MUX3 TEXT PROBE.'),
        ('CRT', b'SYS002 WRITE OK. CLOSING.'),
        ('CRT', b'SYS002 PROBE SENT.'),
    ]
    assert not decode(on_device('CRT'))

    records.clear()
    model = DirectModel(source, data)
    status, _, _, _ = run_harness(source, model, input_values=(3,), write_record=capture)
    assert status == 0
    assert decode(on_device('TX')) == [Command('GFX', (True,)), expected_frame, present]
    assert b'SYS002 FRAME SENT.' in [record.rstrip() for record in on_device('CRT')]
    assert not decode(on_device('CRT'))

    for payload in (bytes(160), b'\xff' * 160, bytes(range(96, 256))):
        records.clear()
        model = DirectModel(source, data)
        base = model.address('WWIRE')
        model.memory[base:base + 160] = payload
        model.write(model.address('WBAS'), 4, base)
        model.write(model.address('WEND'), 4, base + 160)
        model.write(model.address('SSEL'), 4, 1)
        status, _, yields, _ = run_harness(
            source, model, start='SSERIAL', input_values=(0,), write_record=capture)
        assert status == 0 and yields == 27
        line, = (record for record in on_device('CRT') if record.startswith(b'WALL_FRAME '))
        assert line == b'WALL_FRAME ' + base64.b64encode(payload) + b' 8 0'
        assert decode(on_device('CRT'))[1] == Command('WALL_FRAME', (payload, 8, 0))

    records.clear()
    model = DirectModel(source, data)
    model.write(model.address('WREF'), 2, 999)
    status, _, _, _ = run_harness(source, model, write_record=capture)
    assert status == 1 and not any(record.startswith(b'GFX ') for _, record in records)

    print('Verified the native sender model, exact WALL_FRAME bytes and fragmented CRT output.')
    print('SYS002 text probe and graphics frame stay on the separate output device.')
    print('A viewport verification failure suppresses graphics transmission.')


if __name__ == '__main__':
    main()

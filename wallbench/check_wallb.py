"""Check WALLB's exact results and batch boundaries without the target OS."""

from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from walltst.check_wallt import DirectModel, reference


def main():
    source = Path(__file__).with_name('ZWALLB.CPL').read_text(encoding='ascii')
    assert max(map(len, source.splitlines())) <= 72
    labels = re.findall(r'^(\w+)(?::| EQU \*)$', source, re.M)
    assert len(labels) == len(set(labels))
    assert set(re.findall(r'\bGO TO (\w+)', source)) <= set(labels)
    blocks = re.findall(r'^DIRECT\n(.*?)^CPL$', source, re.M | re.S)
    setup, kernel, batch_svc, *checks, verify, verify_svc, data = blocks
    assert len(checks) == 4
    assert batch_svc.strip() == verify_svc.strip() == 'SVC     7'
    assert 'GTIME(INTEGER,BT0)\nWALLDO:\nDIRECT\n' in source
    assert 'CPL\nIF (PHASE.NE.3) GO TO WYIELD\nGTIME(INTEGER,BT1)\n' in source
    assert 'WYIELD:\nDIRECT\n        SVC     7\nCPL\n' in source
    model = DirectModel(source, data)
    model.run(setup)

    def get(name):
        return model.read(model.address(name), 4)

    def put(name, value):
        model.write(model.address(name), 4, value)

    def words(address, count, *, signed=False):
        return tuple(model.read(address + 2 * i, 2, signed=signed) for i in range(count))

    segments, width = get('NSEGS'), get('WWORDS')
    cosine, sine = get('COSV'), get('SINV')
    assert (segments, width, cosine, sine) == (32, 15, 237, 98)
    assert get('CSUM') == cosine + sine and get('SDIF') == sine - cosine
    inputs, output, table = get('IBASE'), get('OBASE'), get('RBASE')
    assert (inputs, output, table) == tuple(
        model.address(label) for label in ('WINPUT', 'WOUT', 'WREF'))
    assert get('IEND') == inputs + segments * 8 == model.address('WIGUAR')
    assert get('OEND') == output + segments * 2 * width == model.address('WOGUAR')
    assert get('REND') == table + segments * 2 * width == model.address('WRGUAR')

    expected_words = []
    for index in range(0, segments, 2):
        wall = words(inputs + 8 * index, 4, signed=True)
        reverse = words(inputs + 8 * (index + 1), 4, signed=True)
        assert reverse == wall[2:] + wall[:2]
        expected, crossings = reference((cosine, sine, *wall))
        swapped, reversed_crossings = reference((cosine, sine, *reverse))
        assert crossings == reversed_crossings == expected[8] == swapped[8] == 1
        assert swapped == (
            *expected[4:8], *expected[:4], 1, *expected[11:13],
            *expected[9:11], expected[14], expected[13])
        expected_words.extend(expected)
        expected_words.extend(swapped)
    assert tuple(expected_words) == words(table, segments * width)

    lengths = (1, *(int(length) for length in re.findall(
        r'^IF \(SEL\.EQ\.[2-5]\) BSEL=(\d+)$', source, re.M)))
    assert lengths == (1, 4, 8, 16, 32)
    for length in lengths:
        assert segments % length == 0
        put('BLEN', length)
        put('IPTR', inputs)
        put('OPTR', output)
        put('NCROS', 0)
        # Check each batch overwrites only the expected part of its frame.
        fill = b'\xCC' * (2 * segments * width)
        model.memory[output:output + len(fill)] = fill
        for first in range(0, segments, length):
            last = first + length
            model.divisions.clear()
            model.run(kernel, step_limit=250 * length + 20)
            assert model.divisions == [(4, 4), (2, 3), (2, 3)] * length
            assert get('NCROS') == last
            assert get('BLFT') == 0 and get('ILFT') == 0
            assert get('IPTR') == inputs + last * 8
            assert get('OPTR') == output + last * 2 * width
            assert words(output, last * width) == tuple(expected_words[:last * width])
            assert words(get('OPTR'), (segments - last) * width) == (
                (0xCCCC,) * ((segments - last) * width))

        for check, expected in zip(checks, (12345678, 87654321, 12345678, 12345678)):
            model.run(check)
            assert get('GVAL') == expected

        put('RPTR', table)
        put('VPTR', output)
        for index in range(1, segments + 1):
            model.run(verify)
            assert get('WLFT') == 0
            assert get('RPTR') == table + index * 2 * width
            assert get('VPTR') == output + index * 2 * width
        assert get('RPTR') == get('REND') and get('VPTR') == get('OEND')

    # A wrong projected endpoint must stop the native comparison at word 15.
    put('RPTR', table)
    put('VPTR', output)
    model.write(output + 28, 2, 30000)
    model.run(verify)
    assert get('WLFT') == 1 and get('AVAL') == 30000
    assert get('EVAL') == expected_words[14]

    print('32 crossing segments match all 480 independent reference words.')
    print('Batches of 1, 4, 8, 16 and 32 verified with exact division widths.')
    print('Source-level batch cursors, guards and mismatch diagnostics passed.')


if __name__ == '__main__':
    main()

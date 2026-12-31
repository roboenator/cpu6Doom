from fractions import Fraction
from math import ceil, floor
from pathlib import Path
from random import Random
import re


def clip_reference(segment, depth=257):
    points = [segment[:2], segment[2:]]
    visible = [point[1] >= depth for point in points]
    if not any(visible):
        return (0, 0, 0, 0, 0)
    if not all(visible):
        hidden = visible.index(False)
        hx, hz = points[hidden]
        fx, fz = points[1 - hidden]
        intersection = Fraction(hx * (fz - depth) + fx * (depth - hz), fz - hz)
        rounded = ceil(intersection) if intersection <= fx else floor(intersection)
        points[hidden] = (rounded, depth)
    if points[0] == points[1]:
        return (0, 0, 0, 0, 0)
    return (1, *points[0], *points[1])


def clip_kernel(segment, code, labels, constants, declared):
    memory = dict(zip(('AXV', 'AZV', 'BXV', 'BZV'), segment))
    memory.update(constants)

    def operand(text):
        match = re.fullmatch(r'/([A-Z][A-Z0-9]*)(?:(\+2))?\(([24])\)', text)
        assert match, text
        name, offset, size = match.groups()
        assert name in declared or name in constants, name
        assert (offset, size) in {(None, '4'), ('+2', '2')}, text
        return name, int(size)

    def read(name, width):
        value = memory[name]
        if width == 2:
            value = (value + 32768) % 65536 - 32768
        return value

    registers = (0x4444, 0x5555, 0x6666)
    saved = None
    condition = None
    position = 0
    steps = 0
    divisions = 0
    while position < len(code):
        instruction, args = code[position]
        position += 1
        steps += 1
        assert steps <= len(code)
        if instruction == 'STK':
            assert args == 'X,6' and saved is None
            saved = registers
        elif instruction == 'POP':
            assert args == 'X,6' and saved == registers
            saved = None
        elif instruction in ('BGZ', 'JMP/'):
            if instruction == 'JMP/' or condition > 0:
                position = labels[args]
        else:
            source, dest = map(operand, args.split(','))
            value = read(*source)
            assert dest[1] == 4, dest
            previous = read(*dest) if instruction != 'ZAD' else None
            condition = None
            if instruction == 'C':
                condition = previous - value
                continue
            assert dest[0] in declared, dest
            if instruction == 'ZAD':
                result = value
            elif instruction == 'A':
                result = previous + value
            elif instruction == 'S':
                result = previous - value
            elif instruction == 'M':
                if source[1] == 2:
                    assert 0 <= memory[source[0]] <= 32510
                result = previous * value
            elif instruction == 'D':
                assert 1 <= value <= 65535
                quotient = abs(previous) // value
                result = -quotient if previous < 0 else quotient
                divisions += 1
            else:
                raise AssertionError(instruction)
            assert -(1 << 31) <= result < (1 << 31), (segment, instruction, result)
            memory[dest[0]] = result
    assert saved is None
    assert divisions == ((segment[1] < constants['CUTZ']) != (segment[3] < constants['CUTZ']))
    return tuple(memory[name] for name in ('KEEPV', 'AXV', 'AZV', 'BXV', 'BZV'))


def main():
    source = Path(__file__).with_name('ZGEOCLP.CPL').read_text(encoding='ascii')
    assert max(map(len, source.splitlines())) <= 72
    declared = set().union(*(line.split(',') for line in re.findall(r'^INTEGER (.*)$', source, re.M)))
    constants = {name: int(value) for name, value in re.findall(r'^SET (\w+):(-?\d+)$', source, re.M)}
    assert constants['CUTZ'] == 257
    block = source.split('CLIPIT:\nDIRECT\n')[1].split('\nCPL\n')[0]
    assert '\nCPL\nDIRECT\n        SVC     7\nCPL\n' in source.split('CLIPIT:\n')[1]
    code = []
    labels = {}
    for line in block.splitlines():
        instruction, args = line.strip().split(maxsplit=1)
        if args == 'EQU *':
            assert instruction not in labels
            labels[instruction] = len(code)
        else:
            code.append((instruction, args))
    assert code[0] == ('STK', 'X,6') and code[-1] == ('POP', 'X,6')
    assert all(args in labels for instruction, args in code if instruction in ('BGZ', 'JMP/'))

    table = source.split('CASETAB EQU *\n')[1].split('CTAG EQU *\n')[0]
    raw_cases = re.split(r'^C\d\d EQU \*\n', table, flags=re.M)[1:]
    assert len(raw_cases) == constants['CASES']
    assert source.split('CTAG EQU *\n')[1].split('CPL\n')[0].split() == [
        'DW', "X'00BC'", 'DW', "X'614E'",
    ]
    for index, case in enumerate(raw_cases, 1):
        lines = case.splitlines()
        assert len(lines) == 9, index
        matches = [re.fullmatch(r"\s+DW\s+X'([0-9A-F]{4})'", line) for line in lines]
        assert all(matches), index
        words = [int.from_bytes(bytes.fromhex(match[1]), 'big', signed=True)
                 for match in matches]
        segment, expected = tuple(words[:4]), tuple(words[4:])
        assert clip_reference(segment) == expected, (index, segment, expected, clip_reference(segment))
        assert clip_kernel(segment, code, labels, constants, declared) == expected, index

    random = Random(257)
    edge_depths = (-32768, 0, 255, 256, 257, 258, 259, 32767)
    for index in range(5000):
        depths = (random.choices(edge_depths, k=2) if index % 2 else
                  [random.randint(-32768, 32767) for _ in range(2)])
        segment = (random.randint(-32768, 32767), depths[0],
                   random.randint(-32768, 32767), depths[1])
        expected = clip_reference(segment)
        actual = clip_kernel(segment, code, labels, constants, declared)
        assert actual == expected, (segment, actual, expected)
        reverse = clip_kernel(segment[2:] + segment[:2], code, labels, constants, declared)
        assert reverse == (actual[0], *actual[3:], *actual[1:3]), (segment, actual, reverse)
        if actual[0]:
            assert min(actual[2], actual[4]) > 256, (segment, actual)

    print(f'{len(raw_cases)} target fixtures and 5,000 generated segments (both orders) verified.')
    print('Source-level clipping checks passed; native CPL compilation and execution not tested.')


if __name__ == '__main__':
    main()

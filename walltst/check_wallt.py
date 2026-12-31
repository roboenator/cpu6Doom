"""Check WALLT's fixture words and DIRECT blocks with a source-level model."""

from fractions import Fraction
from math import trunc
from pathlib import Path
import re
import sys


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from geoclip.check_geoclip import clip_reference


def reference(inputs, camera=(256, 512)):
    cosine, sine, ax, az, bx, bz = inputs
    rotated = []
    for x, z in ((ax, az), (bx, bz)):
        dx, dz = x - camera[0], z - camera[1]
        rotated.extend(((dx * cosine - dz * sine) // 256,
                        (dx * sine + dz * cosine) // 256))

    if any(not -32768 <= value <= 32767 for value in rotated):
        output = (2, 0, 0, 0, 0, 0, 0)
        crossings = 0
    else:
        crossings = int((rotated[1] < 257) != (rotated[3] < 257))
        keep, ax, az, bx, bz = clip_reference(tuple(rotated))
        px = [160 + trunc(Fraction(x * 160, z))
              for x, z in ((ax, az), (bx, bz))] if keep else [0, 0]
        output = (keep, ax, az, bx, bz, *px)

    rotated_words = [word for coord in rotated for word in (coord >> 16, coord)]
    return tuple(word & 0xFFFF for word in (*rotated_words, *output)), crossings


class DirectModel:
    def __init__(self, source, data):
        self.memory = bytearray([0xA5]) * 65536
        self.addresses = {}
        self.divisions = []

        variables = [
            name for line in re.findall(r'^INTEGER (.+)$', source, re.M)
            for name in line.split(',')
        ]
        constants = re.findall(r'^SET (\w+):(-?\d+)$', source, re.M)
        for name in [*variables, *(name for name, value in constants)]:
            assert name not in self.addresses
            self.addresses[name] = 0x100 + 4 * len(self.addresses)
        address = 0x100 + 4 * len(self.addresses)
        self.addresses['STATUS'] = address
        self.write(address, 4, 0)
        address += 4
        for name, width in re.findall(r'^STRING (\w+)\((\d+)\)$', source, re.M):
            assert name not in self.addresses
            self.addresses[name] = address
            address += int(width)
        for record, field in re.findall(
                r'^RECORD (\w+)\(1\)\nSTRING (\w+)\(1\)\nENDREC$', source, re.M):
            assert record not in self.addresses
            self.addresses[record] = self.addresses[field]
        assert address < 0x1000
        for name, value in constants:
            self.write(self.addresses[name], 4, int(value))
        for name, value in re.findall(r'^(\w+)=(\d+)$',
                                      source.split('\nDIRECT\n')[0], re.M):
            self.write(self.addresses[name], 4, int(value))

        address = 0x1000
        for line in data.splitlines():
            name, value = line.strip().split(maxsplit=1)
            if value == 'EQU *':
                assert name not in self.addresses
                self.addresses[name] = address
            elif name == 'DW':
                assert re.fullmatch(r"X'[0-9A-F]{4}'", value), line
                self.write(address, 2, int(value[2:-1], 16))
                address += 2
            elif name == 'DB':
                fill, count = map(int, value.split(','))
                assert fill == 0 and count > 0, line
                self.memory[address:address + count] = bytes(count)
                address += count
            else:
                raise AssertionError(line)

    def address(self, operand):
        name, _, offset = operand.partition('+')
        return self.addresses[name] + int(offset or 0)

    def operand(self, text):
        match = re.fullmatch(r'/([A-Z0-9+]+)\(([1234])\)', text)
        assert match, text
        return self.address(match[1]), int(match[2])

    def read(self, address, width, *, signed=True):
        return int.from_bytes(self.memory[address:address + width], 'big', signed=signed)

    def write(self, address, width, value):
        self.memory[address:address + width] = (
            value % (1 << (width * 8))).to_bytes(width, 'big')

    def run(self, block, *, step_limit=1000):
        code = []
        labels = {}
        for line in block.splitlines():
            parts = line.strip().split(maxsplit=1)
            op = parts[0]
            arg = parts[1] if len(parts) == 2 else ''
            if arg == 'EQU *':
                assert op not in labels
                labels[op] = len(code)
            else:
                code.append((op, arg))

        registers = dict(A=0, B=0, X=0x4444, Y=0x5555, Z=0x6666)
        originals = registers.copy()
        saved = None
        condition = None
        index = 0
        steps = 0

        while index < len(code):
            steps += 1
            assert steps < step_limit, 'DIRECT block failed to terminate'
            op, arg = code[index]
            index += 1
            if op == 'STK':
                assert arg == 'X,6' and saved is None
                saved = {reg: registers[reg] for reg in 'XYZ'}
            elif op == 'POP':
                assert arg == 'X,6' and saved is not None
                registers.update(saved)
                saved = None
            elif op in ('XAY', 'XAZ'):
                registers[op[-1]] = registers['A']
            elif op == 'XFR':
                src, dst = arg.split(',')
                registers[dst] = registers[src]
            elif op == 'AAB':
                registers['B'] = (registers['A'] + registers['B']) & 0xFFFF
            elif op == 'LDB=':
                registers['B'] = self.address(arg)
            elif op in ('LDA=', 'LDA/', 'LDA+', 'STA/', 'STA+', 'DCA', 'SLA'):
                if op.endswith('+'):
                    assert arg in ('X+', 'Y+', 'Z+')
                    address = registers[arg[0]]
                    registers[arg[0]] += 2
                elif op.endswith('/'):
                    address = self.address(arg)
                if op.startswith('STA'):
                    self.write(address, 2, registers['A'])
                    continue
                if op == 'DCA':
                    assert arg == ''
                    registers['A'] = (registers['A'] - 1) & 0xFFFF
                elif op == 'SLA':
                    assert arg == ''
                    registers['A'] = (registers['A'] << 1) & 0xFFFF
                elif op == 'LDA=':
                    registers['A'] = int(arg) if arg.isdigit() else self.address(arg)
                else:
                    registers['A'] = self.read(address, 2, signed=False)
                condition = registers['A'] if registers['A'] < 32768 else registers['A'] - 65536
            elif op in ('BGZ', 'BZ', 'BNZ', 'JMP/'):
                target = labels[arg]
                if (op == 'JMP/' or (op == 'BGZ' and condition > 0)
                        or (op == 'BZ' and condition == 0)
                        or (op == 'BNZ' and condition != 0)):
                    index = target
            else:
                src, dst = map(self.operand, arg.split(','))
                left, right = self.read(*src), self.read(*dst)
                if op == 'C':
                    condition = right - left
                    continue
                if op == 'D':
                    assert (src[1], dst[1]) in ((4, 4), (2, 3))
                    assert left >= (257 if dst[1] == 3 else 1)
                    self.divisions.append((src[1], dst[1]))
                    result = trunc(Fraction(right, left))
                else:
                    result = {'ZAD': lambda: left, 'A': lambda: right + left,
                              'S': lambda: right - left, 'M': lambda: right * left}[op]()
                limit = 1 << (8 * dst[1] - 1)
                assert -limit <= result < limit, (op, arg, result)
                self.write(*dst, result)
                condition = result
        assert saved is None
        assert all(registers[reg] == originals[reg] for reg in 'XYZ')


def main():
    source = Path(__file__).with_name('ZWALLT.CPL').read_text(encoding='ascii')
    assert max(map(len, source.splitlines())) <= 72
    setup, kernel, svc, *guard_checks, data = re.findall(
        r'^DIRECT\n(.*?)^CPL$', source, re.M | re.S)
    assert len(guard_checks) == 3
    assert svc.strip() == 'SVC     7'
    assert '\nCPL\nDIRECT\n        SVC     7\nCPL\n' in source
    model = DirectModel(source, data)
    model.run(setup)

    def long(name):
        return model.read(model.address(name), 4)

    count, width = long('CASES'), long('WWORDS')
    start, end = model.address('CASETAB'), model.address('CTAG')
    assert long('IPTR') == start and long('IEND') == end
    assert start + count * (6 + width) * 2 == end
    output = model.address('WOUT')
    assert model.address('WGUARD') == long('OFIN') == output + 2 * width

    def run_case(index):
        address = start + index * (6 + width) * 2
        assert model.address(f'W{index + 1:02}') == address
        assert long('IPTR') == address
        inputs = tuple(model.read(address + 2 * i, 2) for i in range(6))
        expected, crossings = reference(inputs)
        stored = tuple(model.read(address + 12 + 2 * i, 2, signed=False)
                       for i in range(width))
        assert stored == expected, (index + 1, stored, expected)

        model.divisions.clear()
        model.run(kernel)
        actual = tuple(model.read(output + 2 * i, 2, signed=False) for i in range(width))
        assert actual == expected, (index + 1, actual, expected)
        assert long('WLFT') == 0 and long('OEND') == long('OFIN')
        assert long('IPTR') == address + (6 + width) * 2
        projections = 2 if stored[8] == 1 else 0
        assert model.divisions == [(4, 4)] * crossings + [(2, 3)] * projections

    for index in range(count):
        run_case(index)

    assert long('IPTR') == long('IEND')
    for check, expected in zip(guard_checks, (12345678, 87654321, 12345678)):
        model.run(check)
        assert long('GVAL') == expected

    # Corrupt the tenth expected word in case 1 and verify the failure state.
    model.write(model.address('IPTR'), 4, start)
    mismatch = start + (6 + 9) * 2
    model.write(mismatch, 2, 123)
    model.run(kernel)
    assert width - long('WLFT') + 1 == 10
    assert long('EVAL') == 123 and long('AVAL') == -951
    assert long('OEND') == long('OFIN')

    print(f'{count} wall fixtures match the independent rotation, clip and projection model.')
    print('Source-level output words, cursors, guards and mismatch diagnostics verified.')


if __name__ == '__main__':
    main()

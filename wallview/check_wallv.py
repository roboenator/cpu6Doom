"""Check WALLV's native viewport pipeline with an independent wall-ray model."""

import argparse
import ast
import base64
from fractions import Fraction
import operator
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from CenturionGFX.centurion_gfx import parse_ascii
from walltst.check_wallt import DirectModel, reference


def signed(word):
    return word if word < 32768 else word - 65536


def read_scene(model):
    count = model.read(model.address('NWALLS'), 4)
    scene = model.address('WSCENE')
    assert scene + count * 10 == model.address('WSGUAR')
    return [
        tuple(model.read(scene + wall * 10 + 2 * word, 2) for word in range(5))
        for wall in range(count)
    ]


def scene_reference(walls, cosine=237, sine=98, camera=(256, 512)):
    projected = []
    for *endpoints, material in walls:
        words, _ = reference((cosine, sine, *endpoints), camera)
        keep, _, za, _, zb, xa, xb = map(signed, words[8:])
        if keep == 1:
            left, right = sorted(((xa, za), (xb, zb)))
            projected.append((left, right, material))

    frame = bytearray()
    wire = bytearray()
    for x in range(2, 320, 4):
        candidates = []
        for (xl, zl), (xr, zr), material in projected:
            if xl <= x < xr:
                blend = Fraction(x - xl, xr - xl)
                near = int((1 - blend) * (8388607 // zl) + blend * (8388607 // zr))
                candidates.append((near, material))
        near, material = max(candidates, key=lambda hit: hit[0], default=(0, 0))
        height = min(255, round_half_up(Fraction(near * 85, 8192)))
        pair = bytes((height, material))
        frame.extend(near.to_bytes(2, 'big') + pair)
        wire.extend(pair)
    return frame, wire


def round_half_up(value):
    return int(value + Fraction(1, 2))


def run_harness(source, model, **kwargs):
    """Run one source task to completion."""
    steps = harness_steps(source, model, **kwargs)
    while True:
        try:
            next(steps)
        except StopIteration as result:
            return result.value


def harness_steps(source, model, *, start=None, input_values=(), write_record=None,
                  clock_values=(), io_status=None, native_io=None, step_limit=4000,
                  cpl_order=False):
    """Run CPL and DIRECT, yielding at modeled SVCs and mailbox operations."""
    statements = re.findall(r'^DIRECT\n(.*?)^CPL$|^(\S[^\n]*)$',
                            source.split('\nENTRY\n', 1)[1], re.M | re.S)
    labels = {line[:-1]: index for index, (_, line) in enumerate(statements)
              if line.endswith(':')}
    subroutines = {line.split()[1]: index for index, (_, line) in enumerate(statements)
                   if line.startswith('SUBROUTINE ')}
    return_stack = []
    operations = {ast.Add: operator.add, ast.Sub: operator.sub,
                  ast.Mult: operator.mul, ast.Div: lambda a, b: int(Fraction(a, b))}
    comparisons = {'EQ': operator.eq, 'NE': operator.ne, 'LT': operator.lt,
                   'LE': operator.le, 'GT': operator.gt, 'GE': operator.ge}

    def value(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return node.value
        if isinstance(node, ast.Name):
            return model.read(model.address(node.id), 4)
        assert isinstance(node, ast.BinOp), node
        return operations[type(node.op)](value(node.left), value(node.right))

    cpl_operations = {symbol: operations[op] for symbol, op in (
        ('+', ast.Add), ('-', ast.Sub), ('*', ast.Mult), ('/', ast.Div))}

    def cpl_value(expression):
        # CPL gives all four operators the same precedence within parentheses.
        tokens = iter(re.findall(r'[A-Z0-9]+|[^\s]', expression))
        token = next(tokens, None)

        def advance():
            nonlocal token
            token = next(tokens, None)

        def operand():
            term = token
            advance()
            if term == '(':
                result = sequence()
                assert token == ')', expression
                advance()
                return result
            if term in ('+', '-'):
                return cpl_operations[term](0, operand())
            assert term and term.isalnum(), expression
            return int(term) if term.isdecimal() else model.read(model.address(term), 4)

        def sequence():
            result = operand()
            while token in cpl_operations:
                operation = cpl_operations[token]
                advance()
                result = operation(result, operand())
            return result

        result = sequence()
        assert token is None, expression
        return result

    def evaluate(expression):
        if cpl_order:
            return cpl_value(expression)
        return value(ast.parse(expression, mode='eval').body)

    index = labels[start] if start else 0
    inputs = iter(input_values)
    clock = iter(clock_values)
    output = []
    yields = 0
    slice_batches = []
    pending_yield = False
    for _ in range(step_limit):
        block, line = statements[index]
        index += 1
        opcodes = block.split()
        if opcodes and opcodes == ['SVC', '7'] * (len(opcodes) // 2):
            pending_yield = False
            for _ in range(len(opcodes) // 2):
                yields += 1
                yield
            continue
        assert not pending_yield, 'Work batch failed to yield before CPL resumed'
        if block:
            if 'WRAST EQU *' in block:
                slice_batches.append(evaluate('CHUNK'))
            if any(label in block for label in ('WSEG EQU *', 'WCLOOP EQU *',
                                                 'WRAST EQU *', 'WVLOOP EQU *')):
                pending_yield = True
            model.run(block, step_limit=3000)
            continue
        if line in ('OPEN IO CRT', 'OPEN IO(CRT)', 'CLOSE CRT',
                    'OPEN OUTPUT TX', 'CLOSE TX'):
            if io_status:
                model.write(model.address('STATUS'), 4, io_status(line))
            continue
        if line.endswith(':'):
            continue
        if line.startswith('IF (STATUS) '):
            if evaluate('STATUS') == 0:
                continue
            line = line.removeprefix('IF (STATUS) ')
        elif line.startswith('IF '):
            match = re.fullmatch(r'IF \((.+)\.([A-Z]{2})\.(.+?)\) (.+)', line)
            assert match, line
            left, compare, right, line = match.groups()
            if not comparisons[compare](evaluate(left), evaluate(right)):
                continue
        if line.startswith('GO TO '):
            index = labels[line.split()[-1]]
        elif line == 'RETURN':
            index = return_stack.pop()
        elif line.startswith('CALL ') and line[5:] in subroutines:
            return_stack.append(index)
            index = subroutines[line[5:]] + 1
        elif native_io and line in ('OPEN IO MBX', 'CLOSE MBX', 'HOLD(MBX)',
                                     'FREE(MBX)', 'READB(MBX,DREC)',
                                     'WRITEB(MBX,DREC)', 'CALL CLREC(DREC)'):
            status = native_io(line, model)
            model.write(model.address('STATUS'), 4, status)
            yield
        elif line.startswith('WRITE('):
            if io_status:
                status = io_status(line)
                model.write(model.address('STATUS'), 4, status)
                if status:
                    continue
            if write_record:
                write_record(line, model)
            else:
                match = re.fullmatch(r"WRITE\(CRT,F(?:TXT|NUM)\) '([^']+)'(?:,(\w+))?", line)
                assert match, line
                label, operand = match.groups()
                output.append((label, evaluate(operand) if operand else None))
        elif line.startswith(('READ(', 'READB(')):
            if line.startswith('READB('):
                match = re.fullmatch(r'READB\(CRT,(\w+)\)', line)
                width = 1
            else:
                match = re.fullmatch(r'READ\(CRT,F(?:IN|ID)\) (\w+)', line)
                width = 4
            assert match, line
            if io_status:
                status = io_status(line)
                model.write(model.address('STATUS'), 4, status)
                if status:
                    continue
            model.write(model.address(match[1]), width, next(inputs))
        elif line.startswith('GTIME('):
            match = re.fullmatch(r'GTIME\(INTEGER,(\w+)\)', line)
            assert match, line
            model.write(model.address(match[1]), 4, next(clock))
        elif line.startswith('STOP '):
            return int(line.split()[-1]), output, yields, slice_batches
        else:
            name, expression = line.split('=', 1)
            result = evaluate(expression)
            assert -(1 << 31) <= result < 1 << 31, (line, result)
            model.write(model.address(name), 4, result)
    raise AssertionError('CPL harness failed to terminate')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--preview', type=Path, help='write a CenturionGFX replay file')
    args = parser.parse_args()
    source = Path(__file__).with_name('ZWALLV.CPL').read_text(encoding='ascii')
    assert max(map(len, source.splitlines())) <= 72
    labels = re.findall(r'^(\w+)(?::| EQU \*)$', source, re.M)
    assert len(labels) == len(set(labels))
    data = source.rsplit('\nDIRECT\n', 1)[1].split('\nCPL\n')[0].strip()
    model = DirectModel(source, data)
    walls = read_scene(model)
    assert len(walls) == 8
    frame, wire = scene_reference(walls)
    expected = model.address('WREF')
    assert len(frame) == 320 and len(wire) == 160
    assert model.memory[expected:expected + 320] == frame

    # Verify that the scene exercises edge coverage, near overlap, tie order,
    # clipping at the near plane, height saturation and the background gap.
    assert wire[1] == 0x4F and wire[-1] == 0x9F
    assert 0xCF in wire[1::2] and 0xAF in wire[1::2]
    assert not set(wire[1::2]) & {0xBF, 0xDF, 0x5F, 0xEF}
    assert 255 in wire[0::2] and 0 in wire[0::2]

    frame_base, wire_base = model.address('WFRAME'), model.address('WWIRE')
    model.memory[frame_base:frame_base + 320] = b'\xCC' * 320
    model.memory[wire_base:wire_base + 160] = b'\xCC' * 160
    status, output, yields, chunks = run_harness(source, model)
    assert status == 0, output
    assert output[-2:] == [('WALL SLICES VERIFIED', 80),
                           ('WALL VIEWPORT TEST COMPLETE.', None)]
    assert chunks and max(chunks) == 8 and min(chunks) > 0
    assert yields == 1 + 10 + len(chunks) + 10
    assert model.divisions.count((4, 4)) == 1 + sum(chunks)  # Near clip plus depth samples.
    assert model.memory[frame_base:frame_base + 320] == frame
    assert model.memory[wire_base:wire_base + 160] == wire

    # Change one reference payload word to exercise the native failure report.
    altered = DirectModel(source, data)
    altered.write(expected + 9 * 4 + 2, 2, 17)
    status, output, _, _ = run_harness(source, altered)
    assert status == 1 and ('FAILED SLICE', 10) in output
    assert ('FIELD (1=DEPTH, 2=WIRE PAIR)', 2) in output and ('EXPECTED WORD', 17) in output

    payload = base64.b64encode(wire).decode('ascii')
    replay = f'WALL_FRAME {payload} 8 0\nPRESENT\n'
    draw, present = map(parse_ascii, replay.splitlines())
    assert draw.name == 'WALL_FRAME' and draw.args == (bytes(wire), 8, 0)
    assert present.name == 'PRESENT'
    if args.preview:
        args.preview.write_bytes(replay.encode('ascii'))
    print('80 visibility and wall-height results match all 160 reference words.')
    print('160-byte WALL_FRAME payload, guards, cursors and bounded yields verified.')


if __name__ == '__main__':
    main()

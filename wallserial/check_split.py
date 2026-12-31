"""Exercise both generated CPU6 tasks against a modeled record mailbox."""

import argparse
import base64
from collections import defaultdict
from itertools import count
from pathlib import Path
import re
import struct
from unittest.mock import patch

from build_game2 import START, build as build_game2
from build_split import DRAW, DRAWB, GAME, build
from check_game1 import BLOCK, WIN
from check_game2 import PICKUP, TO_SECOND, TO_THIRD, sprite_reference
from check_walls import DirectModel, StreamDecoder, format_record, run_harness
from wallview.check_wallv import harness_steps
from CenturionGFX.native_packets import decode_packet
from mux3_bridge import ArrivalTrace, PacketLog, TcpSerialChannel

REQUEST = struct.Struct('>13i344xi')
OPEN = 'OPEN IO MBX'
CLOSE = 'CLOSE MBX'
READ = 'READB(MBX,DREC)'
WRITE = 'WRITEB(MBX,DREC)'
QUIT_ROUTE = TO_THIRD + b'888828888'
ENCOUNTER_ROUTE = b'5' + TO_THIRD + b'8888' + b'5' + b'8655' + b'488'
SPRITE_PREFIX = b'SPRITE_SPAN '
ARM_PREFIXES = (b'SPRITE_SPAN 3 ', b'SPRITE_SPAN 4 ')


def load(source):
    """Check comment syntax, then map the packed record in the source model."""
    stripped = []
    direct = False
    for line in source.splitlines(keepends=True):
        if line.startswith((';', '*')):
            assert line[0] == ('*' if direct else ';'), line
            continue
        if line == 'DIRECT\n':
            direct = True
        elif line == 'CPL\n':
            direct = False
        stripped.append(line)
    source = ''.join(stripped)
    local_calls = set(re.findall(r'^SUBROUTINE (\w+)', source, re.M))
    external_calls = set(re.findall(r'\bCALL (\w+)', source)) - local_calls
    declarations = set(re.findall(r'^EXTERNAL (\w+)$', source, re.M))
    assert external_calls == declarations, (external_calls, declarations)
    data = source.rsplit('\nDIRECT\n', 1)[1].split('\nCPL\n', 1)[0].strip()
    model = DirectModel(source, data)
    record = re.search(r'^RECORD DREC\(400\)\n(.*?)^ENDREC$', source, re.M | re.S)
    if record:
        fields = {}
        offset = 0
        for line in record[1].splitlines():
            kind, names = line.split(' ', 1)
            for field in names.split(','):
                if kind == 'INTEGER':
                    name, width = field, 4
                else:
                    assert kind == 'STRING'
                    name, width = re.fullmatch(r'(\w+)\((\d+)\)', field).groups()
                    # Native CPL reserves an additional terminator byte per string.
                    width = int(width) + 1
                fields[name] = offset
                offset += width
        assert offset == REQUEST.size, f'DREC fields occupy {offset} bytes'
        assert (fields['MPAD1'], fields['MPAD2'], fields['MTAIL']) == (52, 224, 396)
        # The DIRECT data is already initialized. Place this model-only
        # record away from it and from the ordinary CPL variable table.
        base = 0x6000
        model.memory[base:base + offset] = b'\xa5' * offset
        model.addresses['DREC'] = base
        model.addresses.update({name: base + offset for name, offset in fields.items()})
    formats = dict(re.findall(r'^FORMAT (\w+):([CN0-9,]+)$', source, re.M))
    return source, model, formats


class Mailbox:
    def __init__(self, *, damage=None, failed_free=None, existing_records=None):
        self.open = set()
        self.held = {}
        self.records = dict(existing_records or {})
        self.written = defaultdict(list)
        self.damage = damage
        self.failed_free = failed_free
        self.closed_with_keys = []

    def operate(self, task, line, model):
        key = model.read(model.address('RKEY'), 4)
        addr = model.address('DREC')
        if line == OPEN:
            assert task not in self.open
            self.open.add(task)
            return 0
        assert task in self.open
        if line == CLOSE:
            self.open.remove(task)
            for lock in list(self.held):
                if self.held[lock] == task:
                    self.closed_with_keys.append((task, lock))
                    del self.held[lock]
        elif line == 'HOLD(MBX)':
            assert key in (1, 2)
            if key in self.held:
                assert self.held[key] != task, (task, key)
                return 1
            self.held[key] = task
        elif line == 'FREE(MBX)':
            assert self.held.get(key) == task, (task, key, self.held)
            if self.failed_free == (task, key):
                self.failed_free = None
                return 2
            del self.held[key]
        elif line == 'CALL CLREC(DREC)':
            assert task == 'game'
            model.memory[addr:addr + REQUEST.size] = bytes(REQUEST.size)
        elif line == WRITE:
            assert (task, key) in (('game', 3), ('draw', 4))
            payload = bytes(model.memory[addr:addr + 400])
            assert payload[52:396] == bytes(344), (task, key)
            if self.damage:
                payload = self.damage(key, payload)
            self.records[key] = payload
            self.written[key].append(REQUEST.unpack(payload))
        elif line == READ:
            assert (task, key) in (('draw', 3), ('game', 4))
            signal = 1 if key == 3 else 2
            assert signal in self.held and self.held[signal] != task
            model.memory[addr:addr + 400] = self.records[key]
        else:
            raise AssertionError(line)
        return 0


def run(sources, keys, *, damage=None, failed_free=None, fail_tx=None,
        draw_source=DRAW,
        launch_game=True, launch_draw=True, existing_records=None, startup=None):
    mailbox = Mailbox(damage=damage, failed_free=failed_free, existing_records=existing_records)
    wire, consoles, frames = [], {'game': [], 'draw': []}, []
    steps, results = {}, {}
    clock_at = {}

    def task_runner(task, path, input_keys):
        source, model, formats = load(sources[path])

        def capture(line, current):
            device, record = format_record(line, current, formats)
            if device == 'CRT':
                consoles[task].append(record.rstrip())
                return
            assert task == 'draw'
            wire.append(record.rstrip())
            if record in (b'PRESENT', b'B0', b'B1'):
                start = current.address('WFRAME')
                frames.append(bytes(current.memory[start:start + 320]))

        def clock():
            for now in count(step=40):
                clock_at[task] = now
                yield now

        return harness_steps(source, model, input_values=input_keys,
                             clock_values=clock(), write_record=capture,
                             io_status=lambda line: int(line.startswith(fail_tx)) if fail_tx else 0,
                             native_io=lambda line, current: mailbox.operate(task, line, current),
                             step_limit=500000, cpl_order=True)

    if launch_draw:
        steps['draw'] = task_runner('draw', draw_source, b'')
    if launch_game:
        steps['game'] = task_runner('game', GAME, keys)
    if startup:
        first, tenths = startup
        while clock_at.get(first, 0) < tenths:
            next(steps[first])
    while steps:
        for task, runner in list(steps.items()):
            try:
                next(runner)
            except StopIteration as result:
                results[task] = result.value[0]
                del steps[task]
    assert not mailbox.open and not mailbox.held and not mailbox.closed_with_keys
    return results, mailbox.written, consoles, wire, frames


def reference(keys):
    source, model, formats = load(build_game2())
    wire, frames = [], []

    def capture(line, current):
        device, record = format_record(line, current, formats)
        if device == 'TX':
            wire.append(record.rstrip())
        if record == b'PRESENT':
            start = current.address('WFRAME')
            frames.append(bytes(current.memory[start:start + 320]))

    status, *_ = run_harness(source, model, input_values=keys, write_record=capture,
                             step_limit=180000)
    assert status == 0
    return wire, frames



def wall_output(wire, frames):
    return [row for row in wire if not row.startswith((SPRITE_PREFIX, b'SOUND ', b'NOTICE '))], frames


def check_sprites(wire, frames, requests):
    decoder = StreamDecoder('ascii', graphics=False)
    payload = b'\r\n'.join(wire) + b'\r\n'
    commands = [cmd for i in range(0, len(payload), 17)
                for cmd in decoder.feed(payload[i:i + 17])]
    frame_spans = []
    spans = []
    for command in commands:
        if command.name == 'SPRITE_SPAN':
            spans.append(command)
        if command.name == 'PRESENT':
            frame_spans.append(spans)
            spans = []
    assert not decoder.errors and not spans and len(frame_spans) == len(frames)
    requests = [request for request in requests if request[3] in (1, 6, 7)]
    assert len(requests) == len(frames)
    for index, (frame, request, commands) in enumerate(zip(frames, requests, frame_spans)):
        walls = struct.unpack('>160H', frame)
        world, _ = sprite_reference(request[5:8], walls, request[8],
                                    floor_bases=(40960, 30720), stunned=bool(request[1]),
                                    cell_near=128)
        assert commands[:-1] == world, (index + 1, commands[:-1], world)
        assert commands[-1].args[0] == 3 + request[8]
    return [[command.args for command in commands] for commands in frame_spans]


def check_packet_widths(source):
    # Exercise the actual sender against synthetic style counts through raw fallback.
    class CapturedWall(Exception):
        pass

    for count, length in ((1, 130), (8, 130), (9, 146), (14, 146), (15, 162),
                          (20, 162), (21, 194), (32, 194), (33, 218), (80, 218)):
        program, model, formats = load(source)
        pairs = bytes(value for i in range(80)
                      for value in (i * 7 % 256, 0xFF - min(i, count - 1)))
        start = model.address('WWIRE')
        model.memory[start:start + len(pairs)] = pairs
        for symbol, value in (('FRM', 1), ('WBAS', start), ('WEND', start + len(pairs))):
            model.write(model.address(symbol), 4, value)

        def capture(line, current):
            device, record = format_record(line, current, formats)
            assert device == 'TX' and len(record) == length
            packet = decode_packet(record)
            assert packet.args == (pairs, 8, 0)
            assert packet.runs == (count if length < 218 else 0)
            raise CapturedWall

        try:
            for _ in harness_steps(program, model, start='CPACK', write_record=capture,
                                   cpl_order=True):
                pass
        except CapturedWall:
            continue
        raise AssertionError('compact wall record was not written')


def check_compact(sources, encounter_wire, encounter_frames, preview):
    results, _, _, rows, frames = run(sources, ENCOUNTER_ROUTE, draw_source=DRAWB)
    assert results == {'game': 0, 'draw': 0} and frames == encounter_frames
    assert rows[0] == b'BG' and rows[-2:] == [b'B1', b'BX']
    legacy = b'\r\n'.join(encounter_wire) + b'\r\n'
    compact = b'\r\n'.join(rows) + b'\r\n'
    expected = StreamDecoder('ascii', graphics=False).feed(legacy)

    for chunk in (1, 17, 4096):
        decoder = StreamDecoder('ascii', graphics=False)
        actual = [item for start in range(0, len(compact), chunk)
                  for item in decoder.feed(compact[start:start + chunk])]
        assert not decoder.errors and actual == expected

    # A damaged packet cannot trigger a partial frame commit. A new wall
    # packet resynchronizes the renderer at the next complete frame.
    wall = rows[1]
    payload = bytearray(base64.b64decode(wall[2:]))
    payload[80] = 81
    damaged = b'BW' + base64.b64encode(payload)
    decoder = StreamDecoder('ascii', graphics=False)
    messages = []
    with patch('CenturionGFX.centurion_gfx.LOG.warning'):
        commands = decoder.feed(b'\r'.join((b'BG', damaged, b'B0', wall, b'B1', b'')))
    assert decoder.errors == 2
    assert [cmd.name for cmd in commands] == ['GFX', 'WALL_FRAME', 'SPRITE_SPAN', 'PRESENT']
    assert commands[-2].args[0] == 4

    trace = ArrivalTrace()
    channel = TcpSerialChannel(None, trace, PacketLog(messages.append))
    channel.peer = object()  # Keep the output buffered as it would be before poll().
    for start in range(0, len(compact), 11):
        channel.send(compact[start:start + 11])
    assert channel.outgoing == compact
    assert b''.join(bytes.fromhex(data) for _, data in trace.events) == compact
    assert len(messages) == len(rows)
    assert '80 slices' in messages[1] and '5 style runs' in messages[1]
    assert any('x=-23' in row for row in messages)
    assert messages[-1].endswith('SOUND EXIT')
    assert [row.split()[2:] for row in messages if 'NOTICE' in row or 'PULSE' in row] == [
        ['B', 'NOTICE', 'UNPOWERED'], ['B', 'PULSE', 'MISS'], ['B', 'PULSE'],
        ['B', 'PULSE', 'AGAIN'],
    ]
    messages.clear()
    channel.packet_log.feed(damaged + b'\r' + b'BW' * 160 + b'\r' + b'B0\r')
    assert len(messages) == 3 and all('rejected' in row for row in messages[:2])
    assert messages[-1].endswith('PRESENT arm=idle')

    for output in ('FC16', 'FCSP', 'FCMD'):
        failed, _, _, _, failed_frames = run(sources, b'0', draw_source=DRAWB,
                                              fail_tx=f'WRITE(TX,{output})')
        assert failed == {'game': 1, 'draw': 1} and not failed_frames, output
    check_packet_widths(sources[DRAWB])
    assert len(compact) * 2 < len(legacy)
    if preview:
        preview.write_bytes(compact)
    print(f'Compact stream matches all {len(frames)} frames and cues, '
          f'{len(compact):,} vs {len(legacy):,} bytes including CR/LF.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview', type=Path, help='write the encounter graphics stream')
    parser.add_argument('--compact-preview', type=Path, help='write the compact encounter stream')
    args = parser.parse_args()
    sources = build()
    for path, source in sources.items():
        assert source == path.read_text(encoding='ascii')
    assert 'WRITE(TX,' not in sources[GAME] and 'READB(CRT,' not in sources[DRAW]

    results, messages, crt, wire, frames = run(sources, QUIT_ROUTE)
    assert results == {'game': 0, 'draw': 0}
    assert WIN in crt['game'] and crt['game'].count(PICKUP) == 1 and BLOCK not in crt['game']
    assert wire[-2:] == [b'PRESENT', b'SOUND EXIT']
    assert len(frames) == 29
    assert wall_output(wire, frames) == wall_output(*reference(QUIT_ROUTE))
    check_sprites(wire, frames, messages[3])
    assert len(messages[3]) == len(messages[4]) == 30
    for sequence, (request, reply) in enumerate(zip(messages[3], messages[4]), start=1):
        verb = 1
        if sequence > len(frames):
            verb = 8
        elif request[8] == 1 and messages[3][sequence - 2][8] == 0:
            verb = 7
        assert request[:5] == (6, 0, sequence, verb, 2)
        assert reply[:5] == (6, 0, sequence, 3, 2)
        assert request[5:-1] == reply[5:-1]
        assert request[-1] == sequence + 1000 and reply[-1] == sequence + 2000
    assert messages[3][0][5:13] == (*START, 0, 0, 1510, 2800, 1284, 2436)
    assert messages[3][-1][5:9] == (1284, 2820, 0, 1)

    overlays = [row for row in wire if row.startswith(ARM_PREFIXES)]
    assert len(overlays) == len(frames)
    for overlay, request in zip(overlays, messages[3]):
        assert int(overlay.split()[1]) == 3 + request[8]
    assert all(wire[index - 1].startswith(ARM_PREFIXES)
               for index, row in enumerate(wire) if row == b'PRESENT')

    results, action_messages, crt, encounter_wire, encounter_frames = run(sources, ENCOUNTER_ROUTE)
    assert results == {'game': 0, 'draw': 0} and len(encounter_frames) == 30
    game_events = [b'ARM UNPOWERED. FIND THE POWER CELL.', PICKUP,
                   b'PULSE MISSED.', b'CREATURE STUNNED.',
                   b'CREATURE ALREADY STUNNED.', WIN]
    assert [row for row in crt['game'] if row in game_events] == game_events
    requests, replies = action_messages[3], action_messages[4]
    snapshots = [request for request in requests if request[3] in (1, 6, 7)]
    assert len(snapshots) == 30 and len(requests) == 34
    assert requests[-1][3] == 8
    assert all(reply[1] == request[1] for request, reply in zip(requests, replies))
    cues = [request for request in requests if request[3] in (5, 6, 9, 10)]
    assert [(cue[3], cue[1], cue[8]) for cue in cues] == [
        (9, 0, 0), (5, 0, 1), (6, 1, 1), (10, 1, 1),
    ]
    # Cue-only misses and repeats use the already visible powered frame.
    # A hit signals the flash before transmitting the changed scene.
    cue_frames = []
    sounds = []
    presented = 0
    for row in encounter_wire:
        if row == b'PRESENT':
            presented += 1
        if row.startswith(b'PULSE'):
            cue_frames.append((row, presented))
        if row.startswith(b'SOUND '):
            sounds.append((row, presented))
    assert cue_frames == [(b'PULSE MISS', 24), (b'PULSE', 26),
                          (b'PULSE AGAIN', 27)], cue_frames
    assert encounter_wire.count(b'NOTICE UNPOWERED') == 1
    assert encounter_wire.index(b'NOTICE UNPOWERED') == encounter_wire.index(b'PRESENT') + 1
    assert sounds == [(b'SOUND PICKUP', 24), (b'SOUND STUN', 26),
                      (b'SOUND EXIT', 30)], sounds
    assert encounter_wire[-1] == b'SOUND EXIT'
    assert [request[1] for request in snapshots] == [0] * 26 + [1] * 4
    assert snapshots[25][5:9] == snapshots[26][5:9] == (1284, 2564, 1, 1)
    assert encounter_frames[25] == encounter_frames[26]

    # A negative X places its sign immediately after the native sprite ID.
    assert any(row.startswith(b'SPRITE_SPAN   1-   23') for row in encounter_wire)
    frame_spans = check_sprites(encounter_wire, encounter_frames, snapshots)
    assert [span[0] for span in frame_spans[25]] == [0, 4]
    assert [span[0] for span in frame_spans[26]] == [2, 4]
    active, stunned = frame_spans[25][0], frame_spans[26][0]
    assert active[1] == stunned[1] and active[3] == stunned[3] and active[5:] == stunned[5:]
    assert active[2] + active[4] == stunned[2] + stunned[4]
    assert active[2] < stunned[2] and active[4] > stunned[4]
    assert all(any(span[0] == 1 for span in frame_spans[i]) for i in (19, 20))
    # The cell stays visible at depths 256 and 128, then vanishes on pickup.
    assert [span for span in frame_spans[21] if span[0] == 1] == [(1, 127, 150, 67, 90, 31, 49)]
    assert [span for span in frame_spans[22] if span[0] == 1] == [(1, 93, 180, 135, 180, 23, 57)]
    assert all(span[0] != 1 for spans in frame_spans[23:] for span in spans)
    assert frame_spans[22][-1][0] == 3 and frame_spans[23][-1][0] == 4
    if args.preview:
        args.preview.write_bytes(b'\r\n'.join(encounter_wire) + b'\r\n')
    check_compact(sources, encounter_wire, encounter_frames, args.compact_preview)

    # The next pair opens the same mailbox with the previous stop still on disk.
    existing_records = {key: REQUEST.pack(*records[-1]) for key, records in messages.items()}
    blocked_route = TO_SECOND + b'888880'
    results, blocked, crt, blocked_wire, blocked_frames = run(
        sources, blocked_route, existing_records=existing_records)
    assert blocked[3][0][2] == 1 and blocked[4][0][2] == 1
    assert results == {'game': 0, 'draw': 0} and BLOCK in crt['game'] and WIN not in crt['game']
    assert wall_output(blocked_wire, blocked_frames) == wall_output(*reference(blocked_route))
    check_sprites(blocked_wire, blocked_frames, blocked[3])
    blocked_count = crt['game'].count(BLOCK)
    assert len(blocked[3]) == len(blocked_frames) + 1 + blocked_count
    assert blocked[3][-1][3] == 2 and blocked_wire.count(b'NOTICE BLOCKED') == blocked_count
    results, _, _, blocked_compact, compact_frames = run(sources, blocked_route, draw_source=DRAWB)
    assert results == {'game': 0, 'draw': 0} and compact_frames == blocked_frames
    assert blocked_compact.count(b'BL') == blocked_count

    # Let each task wait alone beyond the old 60-second game startup limit.
    for first in ('game', 'draw'):
        results, messages, _, startup_wire, startup_frames = run(
            sources, b'0', startup=(first, 800))
        assert results == {'game': 0, 'draw': 0}, first
        assert [request[3] for request in messages[3]] == [1, 2], first
        assert not any(row.startswith(b'SOUND ') for row in startup_wire), first
        assert wall_output(startup_wire, startup_frames) == wall_output(*reference(b'0')), first
        check_sprites(startup_wire, startup_frames, messages[3])

    # Reject an old protocol, bad sequence, invalid heading or corrupt tag.
    for case in ('old_version', 'sequence', 'heading', 'stun', 'tail',
                 'unpowered_cue', 'reply', 'empty'):
        def damage(key, payload):
            if key == 3 and case == 'empty':
                return bytes(REQUEST.size)
            if key == 3 and case == 'old_version':
                fields = list(REQUEST.unpack(payload))
                fields[0] = 5
                return REQUEST.pack(*fields)
            if key == 3 and case == 'unpowered_cue':
                fields = list(REQUEST.unpack(payload))
                fields[3] = 5
                return REQUEST.pack(*fields)
            if key == 3 and case in ('sequence', 'heading', 'stun', 'tail'):
                fields = list(REQUEST.unpack(payload))
                field = {'sequence': 2, 'heading': 7, 'stun': 1, 'tail': -1}[case]
                fields[field] += 100
                return REQUEST.pack(*fields)
            if key == 4 and case == 'reply':
                return payload[:-4] + bytes(4)
            return payload

        results, messages, crt, _, faulty_frames = run(sources, b'0', damage=damage)
        assert results == {'game': 1, 'draw': 1} and WIN not in crt['game'], case
        # When a valid snapshot was acknowledged with a damaged reply, the
        # renderer can complete that accepted frame as the requester exits.
        assert len(faulty_frames) == int(case == 'reply'), case
        request = messages[3][0]
        reply = messages[4][0]
        for task, seen in [('draw', request), ('game', reply)]:
            if task == 'draw' and case == 'reply':
                continue
            assert [int(line.split()[-1]) for line in crt[task]
                    if line.startswith(b'STUN READ')] == [seen[1]]
            for label, expected in [(b'SEQ READ', (seen[2], 1)),
                                    (b'VERSION / TYPE READ', (seen[0], seen[3])),
                                    (b'MAP / TAIL READ', (seen[4], seen[-1]))]:
                reports = [tuple(map(int, line[24:].split())) for line in crt[task]
                           if line.startswith(label)]
                assert reports == [expected], (case, task, label, reports)
        if case == 'sequence':
            for task, error, phase, key in [('game', 7, 5, 4), ('draw', 8, 16, 2)]:
                fields = (b'IPC ERROR', b'PHASE', b'SEQUENCE', b'RECORD KEY')
                assert [int(line.split()[-1]) for line in crt[task]
                        if line.startswith(fields)] == [error, phase, 1, key]

    # Even a matching old first response cannot substitute for a live peer.
    first_records = {key: REQUEST.pack(*records[0]) for key, records in blocked.items()}
    for option in ('launch_game', 'launch_draw'):
        results, messages, crt, _, failed_frames = run(
            sources, b'0', existing_records=first_records, **{option: False})
        assert not messages[4]
        task, phase = ('draw', 11) if option == 'launch_game' else ('game', 4)
        assert results == {task: 1} and not failed_frames
        assert [int(line.split()[-1]) for line in crt[task]
                if line.startswith((b'IPC ERROR', b'PHASE'))] == [2, phase]
    for output in ('FPKT', 'FARM'):
        results, _, _, _, failed_frames = run(sources, b'0', fail_tx=f'WRITE(TX,{output})')
        assert results == {'game': 1, 'draw': 1} and not failed_frames, output
    before_miss = b'5' + TO_THIRD + b'88885'
    results, _, crt, _, cue_error_frames = run(
        sources, before_miss + b'0', fail_tx="WRITE(TX,FSND) 'PULSE MISS'")
    assert results['draw'] == 1 and len(cue_error_frames) == 24
    assert b'SYS002 I/O ERROR. CHECK DEVICE ASSIGNMENT.' in crt['draw']
    results, _, _, _, _ = run(sources, b'0', failed_free=('game', 1))
    assert results['game'] == 1

    print('Verified 29 split frames against XGAME2 wall words and an independent sprite model.')
    print('Verified encounter messages and sound cues across 30 frames, plus blocked moves.')
    print('Verified collision, quit, final-view delivery, and mailbox reuse without an ID.')
    print('Verified native record field widths, both startup orders, and rejection diagnostics.')


if __name__ == '__main__':
    main()

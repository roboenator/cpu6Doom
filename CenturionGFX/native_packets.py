"""Decode the CPU6's compact packets carried by printable SYS002 records."""

import base64
import binascii
import struct
from dataclasses import dataclass


SLICE_COUNT = 80
WALL_PALETTES = (8, 0)
ARM = {
    b'B0': (3, 176, 156, 128, 84, 0, 80),
    b'B1': (4, 168, 148, 128, 92, 0, 80),
}
GAME_MESSAGES = {
    'UNPOWERED': 'ARM UNPOWERED. FIND THE POWER CELL.',
    'BLOCKED': 'WALL BLOCKED.',
    'MISS': 'PULSE MISSED.',
    'AGAIN': 'CREATURE ALREADY STUNNED.',
    'PICKUP': 'PICKUP COLLECTED.',
    'STUN': 'CREATURE STUNNED.',
    'EXIT': 'EXIT REACHED. LEVEL COMPLETE.',
}
NOTICE_TYPES = ('UNPOWERED', 'BLOCKED')
PULSE_RESULTS = ('MISS', 'AGAIN')
CONTROL = {
    b'BG': ('GFX', (True,)),
    b'BP': ('PULSE', ()),
    b'BM': ('PULSE', ('MISS',)),
    b'BA': ('PULSE', ('AGAIN',)),
    b'BU': ('NOTICE', ('UNPOWERED',)),
    b'BL': ('NOTICE', ('BLOCKED',)),
    b'BC': ('SOUND', ('PICKUP',)),
    b'BT': ('SOUND', ('STUN',)),
    b'BX': ('SOUND', ('EXIT',)),
}
TAGS = {b'BW', b'BR', b'BS'} | ARM.keys() | CONTROL.keys()
MAX_RECORD = 218
SPRITE = struct.Struct('>BBhhHHH')


class PacketError(ValueError):
    pass


@dataclass(frozen=True)
class Packet:
    tag: bytes
    name: str
    args: tuple
    runs: int = 0


def is_packet(line):
    return bytes(line[:2]) in TAGS


def decode_packet(line):
    """Decode one record without its CR/LF terminator."""
    tag, encoded = line[:2], line[2:]
    if tag in ARM or tag in CONTROL:
        if encoded:
            raise PacketError('unexpected control payload')
        name, args = ('PRESENT', ARM[tag]) if tag in ARM else CONTROL[tag]
        return Packet(tag, name, args)

    lengths = {b'BW': (128, 144, 160, 192), b'BR': (216,), b'BS': (16,)}
    if tag not in lengths or len(encoded) not in lengths[tag]:
        raise PacketError('invalid payload length')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise PacketError('invalid packed payload') from exc
    if base64.b64encode(raw) != encoded:
        raise PacketError('noncanonical packed payload')

    if tag == b'BS':
        if len(raw) != SPRITE.size:
            raise PacketError('invalid sprite payload length')
        skin, first, x, y, width, height, end = SPRITE.unpack(raw)
        if not (skin <= 2 and 0 <= first < end <= SLICE_COUNT and
                1 <= width <= 320 and 1 <= height <= 240):
            raise PacketError('invalid sprite bounds or skin')
        return Packet(tag, 'SPRITE_SPAN', (skin, x, y, width, height, first, end))

    if tag == b'BR':
        if len(raw) != 2 * SLICE_COUNT:
            raise PacketError('invalid raw wall payload length')
        return Packet(tag, 'WALL_FRAME', (raw, *WALL_PALETTES))

    if len(raw) != len(encoded) * 3 // 4:
        raise PacketError('invalid wall payload padding')
    walls = bytearray(2 * SLICE_COUNT)
    walls[::2] = raw[:SLICE_COUNT]
    first = 0
    for runs, offset in enumerate(range(SLICE_COUNT, len(raw) - 1, 2), 1):
        end, style = raw[offset:offset + 2]
        if not first < end <= SLICE_COUNT:
            raise PacketError('invalid wall style interval')
        walls[2 * first + 1:2 * end:2] = bytes([style]) * (end - first)
        if end == SLICE_COUNT:
            if any(raw[offset + 2:]):
                raise PacketError('nonzero wall packet padding')
            return Packet(tag, 'WALL_FRAME', (bytes(walls), *WALL_PALETTES), runs)
        first = end
    raise PacketError('wall styles do not cover the viewport')


def describe(packet):
    if packet.name == 'WALL_FRAME':
        walls, ceiling, floor = packet.args
        visible = sum(bool(height) for height in walls[::2])
        mode = f'{packet.runs} style runs' if packet.runs else 'raw height/style pairs'
        return (f'WALL_FRAME {len(walls) // 2} slices, {visible} visible, '
                f'{mode}, ceiling={ceiling}, floor={floor}')
    if packet.name == 'PRESENT':
        return f'PRESENT arm={"powered" if packet.tag == b"B1" else "idle"}'
    if packet.name == 'SPRITE_SPAN':
        skin, x, y, width, height, first, end = packet.args
        return (f'SPRITE_SPAN skin={skin} x={x} y={y} size={width}x{height} '
                f'slices={first}..{end - 1}')
    if packet.name == 'GFX':
        return 'GFX ON'
    return ' '.join((packet.name, *packet.args))

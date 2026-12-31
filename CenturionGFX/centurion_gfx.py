#!/usr/bin/env python3
"""CenturionGFX v0.1 - serial graphics terminal (Python 3.9+)."""
import argparse
import base64
import binascii
import logging
import os
import re
import shlex
import struct
import sys
import time
from dataclasses import dataclass
from pathlib import Path

if __package__:
    from .native_packets import (GAME_MESSAGES, NOTICE_TYPES, PULSE_RESULTS,
                                 PacketError, decode_packet, is_packet)
    from .window_controls import SOUND_CUES, SoundEffects, WindowControls
else:
    from native_packets import (GAME_MESSAGES, NOTICE_TYPES, PULSE_RESULTS,
                                PacketError, decode_packet, is_packet)
    from window_controls import SOUND_CUES, SoundEffects, WindowControls

LOG = logging.getLogger("centuriongfx")
MAX_LINE = 16384
MAX_PACKET = 16384
PULSE_SECONDS = 0.22
NOTICE_SECONDS = 5.0
EGA = [(0,0,0),(0,0,170),(0,170,0),(0,170,170),(170,0,0),
       (170,0,170),(170,85,0),(170,170,170),(85,85,85),(85,85,255),
       (85,255,85),(85,255,255),(255,85,85),(255,85,255),(255,255,85),(255,255,255)]
OPS = {1:"CLEAR", 2:"PIXEL", 3:"LINE", 4:"RECT", 5:"FILL_RECT",
       6:"VLINE", 7:"TEXT", 8:"SPRITE", 9:"PALETTE",
       16:"WALL_FRAME", 17:"PRESENT", 32:"KEY_EVENT", 33:"GFX"}


POWERED_ARM_MASK = (
    '..........ddd...........',
    '.........dmmmd..........',
    '........dcgggcd.........',
    '........dcgwgcd.........',
    '.......ddcgwgcdd........',
    '......dmcgwwwgcdd.......',
    '......dcgwwwwwgcd.......',
    '......dmcgggggcdd.......',
    '.......dmmccmmd.........',
    '.......dmhhhmmdd........',
    '........dhhhmhhhd.......',
    '.........dhhhhhhhd......',
    '..........dllllhhhd.....',
    '...........dllllhbbd....',
    '............dllbhbbbd...',
    '.............dbbbbbbbd..',
    '..............dbbbbbbbd.',
    '...............dbbbbbbbd',
)


ARM_MASK = POWERED_ARM_MASK[:2] + (
    '........dmiiimd.........',
    '........dmiiimd.........',
    '.......ddmmmmdd.........',
    '......dmmssssmmd........',
    '......dmsssmsmmd........',
    '......dmsmmmsmmd........',
    '.......dmssssmd.........',
) + POWERED_ARM_MASK[9:]


# Original Green Exit sprite masks. Dots are transparent.
WORLD_SPRITES = (
    (
        '....d..d....',
        '...drrrrd...',
        '..drrrrrrd..',
        '..dyyrryyd..',
        '..drrrrrrd..',
        '.drrrrrrrrd.',
        'ddrdddrrdrdd',
        'd.rrddrddr.d',
        '..drrrrrrd..',
        '..dddrrddd..',
        '.drrd..drrd.',
        'ddddd..ddddd',
    ),
    (
        '...cccccc...',
        '..cggggggc..',
        '..cggwwggc..',
        '..cgwggwgc..',
        '..cggwwggc..',
        '..cggggggc..',
        '..cggwwggc..',
        '..cgwggwgc..',
        '..cggwwggc..',
        '..cggggggc..',
        '..cccccccc..',
        '...cccccc...',
    ),
    # Stunned creature, then the two first-person arm poses.
    (
        '............',
        '............',
        '............',
        '............',
        '...d....d...',
        '..dmmmmssd..',
        '.dsmwmwmsd..',
        '.dssssssssd.',
        'dssssssssssd',
        'ddssssssssdd',
        'ddssssssssdd',
        '.dddddddddd.',
    ),
    ARM_MASK,
    POWERED_ARM_MASK,
)
WORLD_COLORS = {'d': (87, 35, 46), 'r': (205, 83, 64), 'y': (255, 215, 97),
                'c': (37, 115, 138), 'g': (85, 235, 219), 'w': (233, 255, 255),
                's': (61, 78, 96), 'm': (117, 140, 152), 'i': (186, 206, 210),
                'b': (40, 68, 84), 'h': (144, 89, 55), 'l': (216, 155, 105)}


class ProtocolError(ValueError):
    pass


@dataclass(frozen=True)
class Command:
    name: str
    args: tuple = ()


def number(s, low, high):
    try:
        value = int(s, 16) if s.lower().startswith("0x") else int(s, 10)
    except (ValueError, AttributeError) as exc:
        raise ProtocolError(f"invalid number {s!r}") from exc
    if not low <= value <= high:
        raise ProtocolError(f"number {value} outside {low}..{high}")
    return value


def coord(s):
    return number(s, -32768, 32767)


def extent(s):
    return number(s, 0, 32767)


def byte(s):
    return number(s, 0, 255)


def color(s):
    if isinstance(s, str) and s.startswith("#") and len(s) == 7:
        try:
            return tuple(bytes.fromhex(s[1:]))
        except ValueError as exc:
            raise ProtocolError("invalid RGB color") from exc
    return byte(s)


def wall_data(s):
    try:
        payload = base64.b64decode(s, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ProtocolError("invalid WALL_FRAME base64") from exc
    if not payload or len(payload) % 2 or len(payload) > 8192:
        raise ProtocolError("WALL_FRAME requires 1..4096 pairs of bytes")
    return payload


# Native XDRAW writes a C11 opcode followed by these CPL N fields.
SPRITE_FIELD_WIDTHS = (4, 6, 6, 5, 5, 4, 4)


def native_sprite_fields(line):
    record = line.lstrip()
    opcode = record[:11].rstrip().upper()
    if opcode not in ("SPRITE_SPAN", "SPRITSPAN"):
        return None
    record_width = 11 + sum(SPRITE_FIELD_WIDTHS)
    if len(record) < record_width or record[record_width:].strip():
        return None
    fields = []
    offset = 11
    for width in SPRITE_FIELD_WIDTHS:
        field = record[offset:offset + width].strip()
        offset += width
        # CPL can put a minus at the field edge, separated from the digits.
        match = re.fullmatch(r"([+-]?) *([0-9]+) *([+-]?)", field)
        if not match:
            return None
        leading, digits, trailing = match.groups()
        if leading and trailing:
            return None
        fields.append((leading or trailing) + digits)
    return fields


def sprite_span_args(args):
    if len(args) != 7:
        raise ProtocolError("SPRITE_SPAN requires 7 arguments")
    sprite = number(args[0], 0, len(WORLD_SPRITES) - 1)
    first, end = number(args[5], 0, 79), number(args[6], 1, 80)
    if first >= end:
        raise ProtocolError("SPRITE_SPAN requires a nonempty slice interval")
    return (sprite, coord(args[1]), coord(args[2]), number(args[3], 1, 320),
            number(args[4], 1, 240), first, end)


def parse_ascii(line):
    """Decode a single ASCII graphics command; no display dependencies."""
    try:
        tokens = shlex.split(line, comments=False)
    except ValueError as exc:
        raise ProtocolError(str(exc)) from exc
    if not tokens:
        return None
    name = tokens[0].upper()
    # Accept the opcode observed in earlier native XDRAW output.
    if name == "SPRITSPAN":
        name = "SPRITE_SPAN"
    a = tokens[1:]
    def arity(n):
        if len(a) != n:
            raise ProtocolError(f"{name} requires {n} arguments")
    if name == "GFX":
        arity(1)
        if a[0].upper() not in ("ON", "OFF"):
            raise ProtocolError("GFX requires ON or OFF")
        return Command(name, (a[0].upper() == "ON",))
    if name == "PRESENT" or (name == "PULSE" and not a):
        arity(0)
        return Command(name)
    if name in ("NOTICE", "PULSE"):
        arity(1)
        event = a[0].upper()
        if event not in (NOTICE_TYPES if name == "NOTICE" else PULSE_RESULTS):
            raise ProtocolError(f"unknown {name.lower()} event {event!r}")
        return Command(name, (event,))
    if name == "SOUND":
        arity(1)
        cue = a[0].upper()
        if cue not in SOUND_CUES:
            raise ProtocolError(f"unknown sound cue {cue!r}")
        return Command(name, (cue,))
    if name == "CLEAR":
        arity(1)
        vals = (color(a[0]),)
    elif name == "PIXEL":
        arity(3)
        vals = (coord(a[0]), coord(a[1]), color(a[2]))
    elif name == "LINE":
        arity(5)
        vals = tuple(coord(v) for v in a[:4]) + (color(a[4]),)
    elif name in ("RECT", "FILL_RECT"):
        arity(5)
        vals = (coord(a[0]), coord(a[1]), extent(a[2]), extent(a[3]), color(a[4]))
    elif name == "VLINE":
        arity(4)
        vals = (coord(a[0]), coord(a[1]), coord(a[2]), color(a[3]))
    elif name == "TEXT":
        if len(a) < 4:
            raise ProtocolError("TEXT requires x y color text")
        vals = (coord(a[0]), coord(a[1]), color(a[2]), " ".join(a[3:]))
    elif name == "SPRITE":
        arity(3)
        vals = (byte(a[0]), coord(a[1]), coord(a[2]))
    elif name == "SPRITE_SPAN":
        try:
            vals = sprite_span_args(a)
        except ProtocolError:
            # A sign at the start of a CPL field can touch the previous field.
            native_fields = native_sprite_fields(line)
            if native_fields is None:
                raise
            vals = sprite_span_args(native_fields)
    elif name == "PALETTE":
        arity(4)
        vals = tuple(byte(v) for v in a)
    elif name == "WALL_FRAME":
        if len(a) not in (1, 3):
            raise ProtocolError("WALL_FRAME requires base64 [ceiling floor]")
        vals = (wall_data(a[0]), color(a[1]) if len(a)==3 else 8,
                color(a[2]) if len(a)==3 else 6)
    else:
        raise ProtocolError(f"unknown command {name}")
    return Command(name, vals)


def cobs_encode(data):
    result = bytearray([0])
    index, code = 0, 1
    for v in data:
        if v == 0:
            result[index] = code
            index = len(result)
            result.append(0)
            code = 1
        else:
            result.append(v)
            code += 1
            if code == 255:
                result[index] = code
                index = len(result)
                result.append(0)
                code = 1
    result[index] = code
    return bytes(result)


def cobs_decode(data):
    if not data or 0 in data:
        raise ProtocolError("invalid COBS packet")
    result = bytearray()
    i = 0
    while i < len(data):
        code = data[i]
        i += 1
        end = i + code - 1
        if end > len(data):
            raise ProtocolError("truncated COBS packet")
        result.extend(data[i:end])
        i = end
        if code < 255 and i < len(data):
            result.append(0)
    return bytes(result)


def packet(opcode, payload=b"", sequence=0):
    """Version 1 header, CRC-16/CCITT-FALSE, COBS encoding, zero terminator."""
    if len(payload) > MAX_PACKET-7:
        raise ProtocolError("payload too large")
    header = struct.pack(">BBBH", 1, sequence & 255, opcode, len(payload))
    raw = header + payload
    raw += struct.pack(">H", binascii.crc_hqx(raw, 0xffff))
    return cobs_encode(raw) + b"\0"


def parse_binary(encoded):
    raw = cobs_decode(encoded)
    if len(raw) < 7 or len(raw) > MAX_PACKET:
        raise ProtocolError("invalid packet length")
    version, seq, opcode, size = struct.unpack(">BBBH", raw[:5])
    if version != 1 or size != len(raw)-7:
        raise ProtocolError("invalid version or payload length")
    if binascii.crc_hqx(raw[:-2], 0xffff) != int.from_bytes(raw[-2:], "big"):
        raise ProtocolError("CRC mismatch")
    p = raw[5:-2]
    name = OPS.get(opcode)
    formats = {1:">B",2:">hhB",3:">hhhhB",4:">hhHHB",5:">hhHHB",
               6:">hhhB",8:">Bhh",9:">BBBB",17:">",33:">B"}
    if opcode in formats:
        try:
            args = struct.unpack(formats[opcode], p)
        except struct.error as exc:
            raise ProtocolError(f"invalid {name} payload length") from exc
        if opcode in (4,5) and any(v>32767 for v in args[2:4]):
            raise ProtocolError("rectangle extent too large")
        if opcode == 33:
            if args[0] not in (0,1):
                raise ProtocolError("invalid GFX mode")
            args = (bool(args[0]),)
    elif opcode == 7:
        if len(p) < 5:
            raise ProtocolError("short TEXT payload")
        try:
            args = struct.unpack(">hhB",p[:5]) + (p[5:].decode("utf-8"),)
        except UnicodeDecodeError as exc:
            raise ProtocolError("invalid UTF-8 text") from exc
    elif opcode == 16:
        if len(p)<4 or (len(p)-2)%2 or len(p)-2>8192:
            raise ProtocolError("invalid WALL_FRAME payload")
        args = (p[2:], p[0], p[1])
    elif opcode == 32:
        raise ProtocolError("KEY_EVENT is terminal-to-host only")
    else:
        raise ProtocolError(f"unknown opcode 0x{opcode:02x}")
    return seq, Command(name, args)


class StreamDecoder:
    """Bounded, incremental stream framing; rejects bad frames and resynchronizes."""
    def __init__(self, protocol="ascii", graphics=True):
        self.protocol = protocol
        self.graphics = graphics
        self.buffer = bytearray()
        self.dropping = False
        self.errors = 0
        self.commands = 0
        self.last_sequence = None
        self.native_frame = False

    def native_commands(self, line):
        packet = decode_packet(line)
        if packet.name == "WALL_FRAME":
            self.native_frame = True
        elif packet.name in ("PRESENT", "SPRITE_SPAN"):
            if not self.native_frame:
                raise PacketError(f"{packet.name} without a compact wall packet")
            if packet.name == "PRESENT":
                self.native_frame = False
                return (Command("SPRITE_SPAN", packet.args), Command("PRESENT"))
        elif packet.name == "GFX":
            self.native_frame = False
            self.graphics = True
        return (Command(packet.name, packet.args),)

    def feed(self, data):
        output = []
        limit = MAX_LINE if self.protocol == "ascii" else MAX_PACKET+70
        for b in data:
            end = b in (10,13) if self.protocol=="ascii" else b==0
            if end:
                if self.dropping:
                    self.dropping = False
                elif self.buffer:
                    try:
                        if (self.protocol == "ascii" and is_packet(self.buffer) and
                                (self.graphics or self.buffer == b"BG")):
                            commands = self.native_commands(bytes(self.buffer))
                            output.extend(commands)
                            self.commands += len(commands)
                            self.buffer.clear()
                            continue
                        if self.protocol == "ascii":
                            line = self.buffer.decode("ascii", errors="strict")
                            if not self.graphics and line.strip().upper() != "GFX ON":
                                cmd = Command("CONSOLE", (line,))
                            else:
                                cmd = parse_ascii(line)
                            if self.native_frame:
                                self.native_frame = False
                                if cmd and cmd.name == "PRESENT":
                                    raise PacketError("ASCII commit during compact frame")
                        else:
                            self.last_sequence, cmd = parse_binary(bytes(self.buffer))
                        if cmd:
                            if cmd.name == "GFX" and self.protocol == "ascii":
                                self.graphics = cmd.args[0]
                            output.append(cmd)
                            self.commands += 1
                    except (ProtocolError, UnicodeError, PacketError) as exc:
                        self.native_frame = False
                        self.errors += 1
                        LOG.warning("Rejected frame: %s", exc)
                self.buffer.clear()
            elif not self.dropping:
                if len(self.buffer) >= limit:
                    self.errors += 1
                    LOG.warning("Oversize frame discarded")
                    self.native_frame = False
                    self.buffer.clear()
                    self.dropping = True
                else:
                    self.buffer.append(b)
        return output


class Renderer:
    """Logical back/front buffers, independent of physical window size."""
    def __init__(self, pg, resolution, font_size=12, auto_present=False,
                 sprite_dir=None, sound=None):
        self.pg = pg
        self.width, self.height = resolution
        self.back = pg.Surface(resolution)
        self.front = pg.Surface(resolution)
        self.back.fill((0,0,0))
        self.front.fill((0,0,0))
        self.palette = [(round(((n>>5)&7)*255/7),round(((n>>2)&7)*255/7),
                         (n&3)*85) for n in range(256)]
        self.palette[:16] = EGA
        self.font = pg.font.Font(None, font_size)
        self.auto_present = auto_present
        self.frames = 0
        self.dirty = True
        self.sprites = {}
        self.world_sprites = {}
        self.console_lines = []
        self.splash_visible = False
        self.back_emitter = None
        self.front_emitter = None
        self.pulse_until = None
        self.pulse_glow = None
        self.notice = None
        self.notice_until = None
        self.sound = sound
        self.audio_cues = 0
        self.audio_started = 0
        if sprite_dir:
            for path in Path(sprite_dir).glob("*.png"):
                if path.stem.isdecimal() and 0 <= int(path.stem) <= 255:
                    self.sprites[int(path.stem)] = pg.image.load(str(path)).convert_alpha()

    def rgb(self, value):
        return self.palette[value] if isinstance(value,int) else value

    def show_splash(self):
        path = Path(__file__).with_name("assets") / "cpu6doom-splash.png"
        image = self.pg.image.load(str(path)).convert()
        scale = min(self.width / image.get_width(), self.height / image.get_height())
        size = tuple(max(1, round(length * scale)) for length in image.get_size())
        image = self.pg.transform.scale(image, size)
        self.front.fill((0, 0, 0))
        self.front.blit(image, image.get_rect(center=self.front.get_rect().center))
        self.splash_visible = True
        if self.sound is not None:
            self.sound.set_title_active(True)
        self.front_emitter = self.pulse_until = None
        self.notice = self.notice_until = None
        self.dirty = True

    def present(self):
        if self.splash_visible and self.sound is not None:
            self.sound.set_title_active(False)
        self.splash_visible = False
        self.front.blit(self.back,(0,0))
        self.front_emitter = self.back_emitter
        if self.front_emitter is None:
            self.pulse_until = None
        self.frames += 1
        self.dirty = True

    def execute(self, command):
        p, s = self.pg, self.back
        name, a = command.name, command.args
        if name == "CLEAR":
            self.back_emitter = None
            s.fill(self.rgb(a[0]))
        elif name == "PIXEL":
            if 0 <= a[0] < self.width and 0 <= a[1] < self.height:
                s.set_at(a[:2],self.rgb(a[2]))
        elif name == "LINE":
            p.draw.line(s,self.rgb(a[4]),a[:2],a[2:4])
        elif name in ("RECT","FILL_RECT"):
            p.draw.rect(s,self.rgb(a[4]),p.Rect(*a[:4]),1 if name=="RECT" else 0)
        elif name == "VLINE":
            p.draw.line(s,self.rgb(a[3]),(a[0],a[1]),(a[0],a[2]))
        elif name == "TEXT":
            s.blit(self.font.render(a[3].replace("\0",""), True, self.rgb(a[2])),a[:2])
        elif name == "PALETTE":
            self.palette[a[0]] = a[1:]
            return
        elif name == "SPRITE":
            if a[0] not in self.sprites:
                raise ProtocolError(f"sprite {a[0]} not loaded")
            s.blit(self.sprites[a[0]],a[1:])
        elif name == "WALL_FRAME":
            self.draw_wall(*a)
        elif name == "SPRITE_SPAN":
            self.draw_sprite_span(*a)
        elif name == "PRESENT":
            self.present()
            return
        elif name == "PULSE":
            if self.front_emitter is not None:
                self.pulse_until = time.monotonic() + PULSE_SECONDS
                self.dirty = True
            self.play_cue("PULSE")
            if a:
                self.show_notice(a[0])
            return
        elif name == "SOUND":
            self.play_cue(a[0])
            self.show_notice(a[0])
            return
        elif name == "NOTICE":
            self.show_notice(a[0])
            return
        elif name == "GFX":
            self.back_emitter = self.front_emitter = self.pulse_until = None
            self.notice = self.notice_until = None
            self.dirty = True
            s.fill((0,0,0))
            self.console_lines.clear()
            # GFX ON arrives before the first wall frame. Keep the title visible
            # while the host prepares that frame in the back buffer.
            if not (self.splash_visible and a[0]):
                self.present()
            return
        elif name == "CONSOLE":
            self.back_emitter = None
            self.console_lines.append(a[0].expandtabs(8))
            step = self.font.get_linesize()
            self.console_lines = self.console_lines[-max(1,self.height//step):]
            s.fill((0,0,0))
            for i,line in enumerate(self.console_lines):
                s.blit(self.font.render(line, True, (100,255,120)),(0,i*step))
            self.present()
            return
        else:
            raise ProtocolError(f"unhandled command {name}")
        if self.auto_present:
            self.present()

    def draw_wall(self, data, ceiling, floor):
        """Each CPU6-projected column is [normalized height, material:shade]."""
        self.back_emitter = None
        s = self.back
        w,h = self.width,self.height
        mid = h//2
        s.fill(self.rgb(ceiling),(0,0,w,mid))
        s.fill(self.rgb(floor),(0,mid,w,h-mid))
        count = len(data)//2
        for i in range(count):
            x0, x1 = i*w//count, (i+1)*w//count
            height = (data[2*i]*h+127)//255
            if x1 == x0 or height == 0:
                continue
            material, shade = data[2*i+1]>>4, data[2*i+1]&15
            rgb = tuple(v*shade//15 for v in self.palette[material])
            self.pg.draw.rect(s,rgb,(x0,(h-height)//2,x1-x0,height))

    def draw_sprite_span(self, sprite, x, y, width, height, first, end):
        """Scale a projected rectangle and blit only the host-visible slices."""
        left, right = x * self.width // 320, (x + width) * self.width // 320
        top, bottom = y * self.height // 240, (y + height) * self.height // 240
        projected = self.pg.Rect(left, top, right - left, bottom - top)
        clip_left, clip_right = first * self.width // 80, end * self.width // 80
        visible = projected.clip(self.back.get_rect()).clip(
            (clip_left, 0, clip_right - clip_left, self.height))
        if not visible.width or not visible.height:
            return

        if sprite == 4:
            # The illuminated lens is at (11, 5) in the 24 x 18 mask.
            emitter = (left + projected.width * 11 // 24,
                       top + projected.height * 5 // 18)
            if visible.collidepoint(emitter):
                self.back_emitter = emitter
        elif sprite == 3:
            self.back_emitter = None

        if sprite not in self.world_sprites:
            rows = WORLD_SPRITES[sprite]
            image = self.pg.Surface((len(rows[0]), len(rows)), self.pg.SRCALPHA)
            for row, pixels in enumerate(rows):
                for column, token in enumerate(pixels):
                    if token != '.':
                        image.set_at((column, row), WORLD_COLORS[token])
            self.world_sprites[sprite] = image
        scaled = self.pg.transform.scale(self.world_sprites[sprite], projected.size)
        self.back.blit(scaled, visible.topleft, visible.move(-left, -top))

    def play_cue(self, cue):
        self.audio_cues += 1
        if self.sound is not None and self.sound.play(cue):
            self.audio_started += 1

    def expire_pulse(self, now):
        if self.pulse_until is not None and now >= self.pulse_until:
            self.pulse_until = None
            self.dirty = True

    def show_notice(self, event):
        self.notice = GAME_MESSAGES[event]
        self.notice_until = None if event == "EXIT" else time.monotonic() + NOTICE_SECONDS
        self.dirty = True

    def expire_notice(self, now):
        if self.notice_until is not None and now >= self.notice_until:
            self.notice = self.notice_until = None
            self.dirty = True

    def draw_notice(self, viewport, view):
        pg = self.pg
        font = pg.font.Font(None, min(34, max(14, view.width // 23 + 6)))
        lines = self.notice.replace(". ", ".\n").splitlines()
        labels = [font.render(line, True, (234, 248, 251)) for line in lines]
        padding = max(4, font.get_height() // 3)
        size = (max(label.get_width() for label in labels) + padding * 2,
                len(labels) * font.get_linesize() + padding * 2)
        panel = pg.Surface(size, pg.SRCALPHA)
        panel.fill((10, 19, 28, 235))
        pg.draw.rect(panel, (82, 167, 174), panel.get_rect(), 1)
        for index, label in enumerate(labels):
            panel.blit(label, ((size[0] - label.get_width()) // 2,
                               padding + index * font.get_linesize()))
        scale = min(1, max(1, view.width - 4) / size[0],
                    max(1, view.height - 4) / size[1])
        if scale < 1:
            panel = pg.transform.smoothscale(panel, tuple(max(1, int(v * scale)) for v in size))
        top = view.top + min(view.height // 18, (view.height - panel.get_height()) // 2)
        viewport.blit(panel, panel.get_rect(midtop=(view.centerx, top)))

    def display(self, screen, controls=None):
        viewport = screen
        if controls is not None:
            height = controls.toolbar_height(screen)
            viewport = screen.subsurface((0, height, screen.get_width(), screen.get_height() - height))
        w,h = viewport.get_size()
        scale = min(w/self.width,h/self.height)
        dw,dh = max(1,round(self.width*scale)),max(1,round(self.height*scale))
        viewport.fill((0,0,0))
        left, top = (w - dw) // 2, (h - dh) // 2
        viewport.blit(self.pg.transform.scale(self.front, (dw, dh)), (left, top))
        if self.pulse_until is not None:
            if self.pulse_glow is None:
                pg = self.pg
                glow = pg.Surface((48, 48), pg.SRCALPHA)
                pg.draw.circle(glow, (43, 224, 255, 76), (24, 24), 23)
                pg.draw.circle(glow, (69, 246, 255, 145), (24, 24), 17)
                pg.draw.polygon(glow, (155, 255, 255, 225),
                                [(24, 1), (28, 19), (45, 24), (28, 28),
                                 (24, 44), (20, 28), (3, 24), (20, 19)])
                pg.draw.circle(glow, (247, 255, 255), (24, 24), 8)
                self.pulse_glow = glow
            size = max(1, 48 * dw // 320), max(1, 48 * dh // 240)
            glow = self.pg.transform.scale(self.pulse_glow, size)
            x, y = self.front_emitter
            center = (left + x * dw // self.width, top + y * dh // self.height)
            viewport.blit(glow, glow.get_rect(center=center))
        if self.notice is not None:
            self.draw_notice(viewport, self.pg.Rect(left, top, dw, dh))
        if controls is not None:
            controls.draw(screen)
        self.pg.display.flip()
        self.dirty = False


def dimensions(value):
    try:
        w,h = map(int,value.lower().split("x"))
        if not 1<=w<=4096 or not 1<=h<=4096:
            raise ValueError
        return (w,h)
    except ValueError:
        raise argparse.ArgumentTypeError("use WIDTHxHEIGHT, each 1..4096")


def positive(value):
    n = int(value)
    if n <= 0:
        raise argparse.ArgumentTypeError("must be positive")
    return n


def options(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--window","--screen-size",type=dimensions,default=(960,720),
                   help="output window size (default 960x720)")
    p.add_argument("--resolution",type=dimensions,default=(320,240),
                   help="logical drawing resolution (default 320x240)")
    p.add_argument("--fullscreen",action="store_true",help="fullscreen at current display mode")
    p.add_argument("--display",type=int,default=0,help="SDL display index")
    p.add_argument("--port","--com-port",default="/dev/ttyUSB0",help="serial device or pySerial URL")
    p.add_argument("--baud",type=positive,default=9600)
    p.add_argument("--data-bits",type=int,choices=(5,6,7,8),default=7)
    p.add_argument("--parity",type=str.upper,choices=("N","E","O","M","S"),default="E")
    p.add_argument("--stop-bits",type=float,choices=(1,1.5,2),default=1)
    p.add_argument("--flow-control",choices=("none","xonxoff","rtscts","dsrdtr"),default="none")
    p.add_argument("--protocol",choices=("ascii","binary"),default="ascii")
    p.add_argument("--keyboard-mode",choices=("auto","raw","events","off"),default="auto")
    p.add_argument("--text-mode",action="store_true",help="start in basic ASCII text display mode")
    p.add_argument("--auto-present",action="store_true",help="present after each drawing command")
    p.add_argument("--font-size",type=positive,default=12)
    p.add_argument("--fps",type=positive,default=60,help="display event-loop maximum FPS")
    p.add_argument("--sprite-dir",type=Path,help="optional directory of numbered PNG sprites (0.png etc.)")
    p.add_argument("--splash", action="store_true",
                   help="show the cpu6Doom title screen and loop its music until the first frame")
    p.add_argument("--stats",action="store_true",help="show diagnostic counts in title/log")
    src=p.add_mutually_exclusive_group()
    src.add_argument("--demo",action="store_true",help="animated protocol demo, no serial hardware")
    src.add_argument("--input-file",type=Path,help="replay protocol bytes from a file, no serial hardware")
    p.add_argument("--headless",action="store_true",help="SDL dummy driver, no physical display")
    p.add_argument("--capture",type=Path,help="save final logical front buffer as PNG on exit")
    p.add_argument("--duration",type=float,default=0,help="exit after N seconds (0 = run until closed)")
    args=p.parse_args(argv)
    if args.duration<0:
        p.error("--duration cannot be negative")
    if args.protocol=="binary" and (args.data_bits!=8 or args.flow_control=="xonxoff"):
        p.error("binary requires --data-bits 8 and no XON/XOFF flow control")
    if args.protocol=="binary" and args.text_mode:
        p.error("--text-mode is only supported with ASCII")
    if args.protocol=="ascii" and args.data_bits<7:
        p.error("ASCII requires at least 7 data bits")
    if args.keyboard_mode=="auto":
        args.keyboard_mode="events" if args.protocol=="binary" else "raw"
    if args.protocol=="binary" and args.keyboard_mode=="raw":
        p.error("binary requires keyboard events or off")
    return args


def keyboard_bytes(pg,event,mode,protocol,sequence):
    if mode=="off":
        return b""
    down=event.type==pg.KEYDOWN
    if mode=="events":
        key=pg.key.name(event.key)
        # UTF-8 is not needed in ASCII mode: use the Unicode code point.
        value=ord(event.unicode[0]) if down and getattr(event,"unicode","") else 0
        payload=f"KEY {'DOWN' if down else 'UP'} {event.scancode} {event.mod} {value} {key}".encode("ascii","replace")
        return packet(32,payload,sequence) if protocol=="binary" else payload+b"\r\n"
    if not down:
        return b""
    special={pg.K_UP:b"\x1b[A",pg.K_DOWN:b"\x1b[B",pg.K_RIGHT:b"\x1b[C",
             pg.K_LEFT:b"\x1b[D",pg.K_RETURN:b"\r",pg.K_KP_ENTER:b"\r",
             pg.K_BACKSPACE:b"\x08",pg.K_TAB:b"\t",pg.K_ESCAPE:b"\x1b",
             pg.K_DELETE:b"\x7f"}
    if event.key in special:
        return special[event.key]
    return getattr(event,"unicode","").encode("ascii","ignore")


def demo_bytes(t, width, height, protocol, sequence):
    # Synthetic projected columns only: the real host would supply these.
    import math
    data=bytes(v for i in range(80) for v in (
        max(0,min(255,int(120+80*math.sin(i*.08+t*1.2)+30*math.cos(i*.2-t)))),
        (6 if i<40 else 7)*16 + 6+(i%10)))
    label="CENTURION GFX  |  SERIAL PROTOCOL DEMO"
    if protocol=="ascii":
        return (f"WALL_FRAME {base64.b64encode(data).decode()} 8 0\n"
                f"TEXT 3 3 15 \"{label}\"\nPRESENT\n").encode()
    return (packet(16,bytes([8,0])+data,sequence)+
            packet(7,struct.pack(">hhB",3,3,15)+label.encode(),sequence+1)+
            packet(17,b"",sequence+2))


def main(argv=None):
    args=options(argv)
    logging.basicConfig(level=logging.INFO,format="%(levelname)s: %(message)s")
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT","1")
    if args.headless:
        os.environ["SDL_VIDEODRIVER"]="dummy"
        os.environ["SDL_AUDIODRIVER"]="dummy"
    try:
        import pygame as pg
        import serial
    except ImportError as exc:
        LOG.error("Install dependencies: python3 -m pip install -r requirements.txt (%s)",exc)
        return 1
    ser=None
    replay=None
    socket_transport=args.port.lower().startswith("socket://")
    try:
        pg.display.init()
        pg.font.init()
        flags=pg.FULLSCREEN if args.fullscreen else pg.RESIZABLE
        window=(0,0) if args.fullscreen else args.window
        screen=pg.display.set_mode(window,flags,display=args.display)
        pg.display.set_caption("CenturionGFX")
        sound = None if args.headless else SoundEffects(pg)
        controls = None if args.headless else WindowControls(pg, sound)
        renderer=Renderer(pg,args.resolution,args.font_size,args.auto_present,args.sprite_dir,sound)
        if args.splash:
            renderer.show_splash()
        decoder=StreamDecoder(args.protocol,not args.text_mode)
        if args.input_file:
            replay=args.input_file.open("rb")
        elif not args.demo:
            ser=serial.serial_for_url(args.port,baudrate=args.baud,bytesize=args.data_bits,
                parity=args.parity,stopbits=args.stop_bits,timeout=0,write_timeout=.1,
                xonxoff=args.flow_control=="xonxoff",rtscts=args.flow_control=="rtscts",
                dsrdtr=args.flow_control=="dsrdtr")
            if socket_transport:
                LOG.info("Opened %s",args.port)
            else:
                LOG.info("Opened %s at %s %s%s%s flow=%s",args.port,args.baud,
                         args.data_bits,args.parity,args.stop_bits,args.flow_control)
        else:
            LOG.info("Demo: no serial port opened")
        clock=pg.time.Clock()
        start=time.monotonic()
        last_stats=start
        last_demo=start-1
        last_frames=0
        rx=tx=seq=render_errors=0
        running=True
        replay_eof=False
        while running:
            now=time.monotonic()
            for event in pg.event.get():
                if event.type==pg.QUIT:
                    running=False
                elif controls is not None and controls.handle(event, screen):
                    renderer.dirty = True
                elif event.type in (pg.KEYDOWN,pg.KEYUP):
                    if event.type==pg.KEYDOWN and event.key==pg.K_F12:
                        running=False
                        continue
                    if ser and event.key!=pg.K_F12:
                        outbound=keyboard_bytes(pg,event,args.keyboard_mode,args.protocol,seq)
                        if outbound:
                            try:
                                tx+=ser.write(outbound)
                            except serial.SerialTimeoutException:
                                LOG.warning("Keyboard transmit timed out")
                            seq=(seq+1)&255
                elif event.type==pg.VIDEORESIZE:
                    renderer.dirty=True
                    screen=pg.display.get_surface()
            data=b""
            if args.demo and now-last_demo>=.08:
                data=demo_bytes(now-start,*args.resolution,args.protocol,seq)
                last_demo=now
                seq=(seq+3)&255
            elif replay and not replay_eof:
                data=replay.read(4096)
                if not data:
                    # ASCII replay files may omit the final newline.
                    data=b"\n" if args.protocol=="ascii" and decoder.buffer else b""
                    replay_eof=True
                    if decoder.buffer and args.protocol=="binary":
                        decoder.errors+=1
                        LOG.warning("Incomplete binary frame at EOF")
            elif ser:
                waiting=ser.in_waiting
                if waiting:
                    # pySerial's raw TCP transport reports readiness, not a byte count.
                    data=ser.read(65536 if socket_transport else min(65536,waiting))
            if data:
                rx+=len(data)
                for cmd in decoder.feed(data):
                    try:
                        renderer.execute(cmd)
                    except (ProtocolError, ValueError, pg.error) as exc:
                        render_errors+=1
                        LOG.warning("Drawing error: %s",exc)
            renderer.expire_pulse(now)
            renderer.expire_notice(now)
            if renderer.dirty:
                renderer.display(screen, controls)
            if args.stats and now-last_stats>=1:
                fps=(renderer.frames-last_frames)/(now-last_stats)
                info=(f"CenturionGFX | {fps:.1f} updates/s | RX {rx} | TX {tx} | "
                      f"commands {decoder.commands} | errors {decoder.errors+render_errors} | "
                      f"sound cues {renderer.audio_cues} | started {renderer.audio_started}")
                pg.display.set_caption(info)
                LOG.info(info)
                last_stats,last_frames=now,renderer.frames
            if (args.duration and now-start>=args.duration) or (replay_eof and args.capture):
                running=False
            clock.tick(args.fps)
        if args.capture:
            pg.image.save(renderer.front,str(args.capture))
            LOG.info("Saved %s",args.capture)
        LOG.info("RX=%d TX=%d commands=%d frames=%d errors=%d sound cues=%d started=%d",
                 rx, tx, decoder.commands, renderer.frames, decoder.errors+render_errors,
                 renderer.audio_cues, renderer.audio_started)
        return 2 if decoder.errors or render_errors else 0
    except (OSError, serial.SerialException, pg.error) as exc:
        LOG.error("%s",exc)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        if ser: ser.close()
        if replay: replay.close()
        pg.quit()


if __name__=="__main__":
    sys.exit(main())

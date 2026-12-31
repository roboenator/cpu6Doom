import base64
import binascii
import os
import random
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"]="dummy"
os.environ["SDL_AUDIODRIVER"]="dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"]="1"
import pygame as pg
from window_controls import SoundEffects, WindowControls
from centurion_gfx import (Command, ProtocolError, StreamDecoder, Renderer, options,
                          parse_ascii, parse_binary, cobs_encode,cobs_decode,
                          packet,MAX_LINE,keyboard_bytes)


class ProtocolTests(unittest.TestCase):
    def test_ascii_commands(self):
        cases={
            "clear 0":Command("CLEAR",(0,)),
            "PIXEL -1 3 #00ff80":Command("PIXEL",(-1,3,(0,255,128))),
            "TEXT 0 2 0x0f \"hello world\"":Command("TEXT",(0,2,15,"hello world")),
            "RECT -2 4 10 20 7":Command("RECT",(-2,4,10,20,7)),
            "FILL_RECT 0 0 320 240 8":Command("FILL_RECT",(0,0,320,240,8)),
            "LINE -1 2 3 4 5":Command("LINE",(-1,2,3,4,5)),
            "VLINE 2 3 4 5":Command("VLINE",(2,3,4,5)),
            "PALETTE 2 4 5 6":Command("PALETTE",(2,4,5,6)),
            "SPRITE 1 2 3":Command("SPRITE",(1,2,3)),
            "SPRITE_SPAN 0 -8 30 40 60 0 8":Command("SPRITE_SPAN",(0,-8,30,40,60,0,8)),
            "PRESENT":Command("PRESENT"),
            "sound pickup":Command("SOUND",("PICKUP",)),
            "SOUND STUN":Command("SOUND",("STUN",)),
            "SOUND EXIT":Command("SOUND",("EXIT",)),
            "GFX ON":Command("GFX",(True,)),
        }
        for line,expected in cases.items():
            with self.subTest(line=line):
                self.assertEqual(parse_ascii(line),expected)

    def test_sound_commands_allow_only_known_cues(self):
        for line in ("SOUND", "SOUND PICKUP STUN", "SOUND UNKNOWN"):
            with self.subTest(line=line), self.assertRaises(ProtocolError):
                parse_ascii(line)

    def test_fragmentation_and_resync(self):
        d=StreamDecoder()
        self.assertEqual(d.feed(b"PIX"),[])
        self.assertEqual(d.feed(b"EL 5 6 7\r"),[Command("PIXEL",(5,6,7))])
        self.assertEqual(d.feed(b"\nBAD\r\nCLEAR 0\n"),[Command("CLEAR",(0,))])
        self.assertEqual(d.errors,1)
        self.assertEqual(d.feed(b"x"*(MAX_LINE+1)+b"\nPRESENT\n"),[Command("PRESENT")])
        self.assertEqual(d.errors,2)

    def test_ascii_rejections(self):
        for line in ["PIXEL 1 2","FILL_RECT 1 2 -1 1 2","CLEAR 256",
                     "LINE 40000 0 0 0 1","TEXT 2 3 4 \"oops",
                     "WALL_FRAME !!!","WALL_FRAME AA==","WALL_FRAME",
                     "CLEAR #00zz00","PRESENT extra",
                     "SPRITE_SPAN 0 0 0 10 10 3 3", "SPRITE_SPAN 0 0 0 320 241 0 1",
                     "SPRITE_SPAN 0 0 0 10 10 4 81", "SPRITE_SPAN 5 0 0 10 10 0 2"]:
            with self.subTest(line=line):
                with self.assertRaises(ProtocolError): parse_ascii(line)

    def test_console_mode(self):
        d=StreamDecoder()
        self.assertEqual(d.feed(b"GFX OFF\r\nHELLO\nGFX ON\nPRESENT\n"),
                         [Command("GFX",(False,)),Command("CONSOLE",("HELLO",)),
                          Command("GFX",(True,)),Command("PRESENT")])

    def test_native_sprite_opcode(self):
        decoder = StreamDecoder(graphics=False)
        stream = (b"GFX ON\r\nSPRITSPAN 0 -8 30 40 60 0 8\r\n"
                  b"SPRITSPAN 3 176 156 128 84 0 80\r\nPRESENT\r\n")
        self.assertEqual(decoder.feed(stream), [
            Command("GFX", (True,)),
            Command("SPRITE_SPAN", (0, -8, 30, 40, 60, 0, 8)),
            Command("SPRITE_SPAN", (3, 176, 156, 128, 84, 0, 80)),
            Command("PRESENT"),
        ])
        self.assertEqual(decoder.errors, 0)
        with self.assertRaises(ProtocolError):
            parse_ascii("SPRITSPAN 3 0 0 128 84 80 80")

    def test_native_signed_sprite_fields(self):
        decoder = StreamDecoder(graphics=False)
        self.assertEqual(decoder.feed(b"GFX ON\r\n"), [Command("GFX", (True,))])
        suffix = b"-   23   141   47   63   0   6\r\n"
        for sprite in (0, 1, 2):
            prefix = f"SPRITE_SPAN   {sprite}".encode("ascii")
            with self.subTest(sprite=sprite):
                self.assertEqual(decoder.feed(prefix + suffix), [
                    Command("SPRITE_SPAN", (sprite, -23, 141, 47, 63, 0, 6)),
                ])
        self.assertEqual(decoder.feed(b"SPRITSPAN     0    52-   12   47   63   0   6\r\n"), [
            Command("SPRITE_SPAN", (0, 52, -12, 47, 63, 0, 6)),
        ])
        self.assertEqual(decoder.feed(b"PRESENT\r\n"), [Command("PRESENT")])
        self.assertEqual(decoder.errors, 0)
        for line in ("SPRITE_SPAN 0- 23 141 47 63 0 6",
                     "SPRITE_SPAN   0-  23-   141   47   63   0   6",
                     "SPRITE_SPAN   0-   23   141   47   63   0  81"):
            with self.subTest(line=line):
                with self.assertRaises(ProtocolError):
                    parse_ascii(line)

    def test_game_message_packets(self):
        cases = (
            (b"BU", "NOTICE UNPOWERED", Command("NOTICE", ("UNPOWERED",))),
            (b"BL", "NOTICE BLOCKED", Command("NOTICE", ("BLOCKED",))),
            (b"BM", "PULSE MISS", Command("PULSE", ("MISS",))),
            (b"BA", "PULSE AGAIN", Command("PULSE", ("AGAIN",))),
        )
        decoder = StreamDecoder("ascii", graphics=False)
        decoder.feed(b"BG\r\n")
        for tag, line, command in cases:
            self.assertEqual(decoder.feed(tag[:1]), [])
            self.assertEqual(decoder.feed(tag[1:] + b"\r\n"), [command])
            self.assertEqual(parse_ascii(line), command)
        self.assertEqual(decoder.errors, 0)
        for line in ("NOTICE", "NOTICE SOMETHING", "PULSE EXIT", "PULSE MISS AGAIN"):
            with self.assertRaises(ProtocolError):
                parse_ascii(line)

    def test_wall_frame(self):
        b=bytes([255,0x6f,0,0x70,135,0x13])
        self.assertEqual(parse_ascii("WALL_FRAME "+base64.b64encode(b).decode()+" 1 2"),
                         Command("WALL_FRAME",(b,1,2)))
        self.assertEqual(parse_binary(packet(16,b"\1\2"+b,9)[:-1]),
                         (9,Command("WALL_FRAME",(b,1,2))))

    def test_cobs_random(self):
        rng=random.Random(2026)
        for n in [0,1,2,253,254,255,256,508,4096]:
            for data in [bytes(n), b"x"*n, bytes(rng.randrange(256) for _ in range(n))]:
                with self.subTest(n=n):
                    enc=cobs_encode(data)
                    self.assertNotIn(0,enc)
                    self.assertEqual(cobs_decode(enc),data)
        with self.assertRaises(ProtocolError): cobs_decode(b"\x03\x01")

    def test_binary_all_primitives(self):
        cases=[
            (1,b"\x0f",Command("CLEAR",(15,))),
            (2,struct.pack(">hhB",-1,2,3),Command("PIXEL",(-1,2,3))),
            (3,struct.pack(">hhhhB",-1,2,3,4,5),Command("LINE",(-1,2,3,4,5))),
            (4,struct.pack(">hhHHB",1,2,3,4,5),Command("RECT",(1,2,3,4,5))),
            (5,struct.pack(">hhHHB",1,2,3,4,5),Command("FILL_RECT",(1,2,3,4,5))),
            (6,struct.pack(">hhhB",1,-2,3,4),Command("VLINE",(1,-2,3,4))),
            (7,struct.pack(">hhB",1,2,3)+b"hello",Command("TEXT",(1,2,3,"hello"))),
            (8,struct.pack(">Bhh",1,2,3),Command("SPRITE",(1,2,3))),
            (9,b"\x01\x02\x03\x04",Command("PALETTE",(1,2,3,4))),
            (17,b"",Command("PRESENT")),
        ]
        for op,payload,expected in cases:
            self.assertEqual(parse_binary(packet(op,payload,255)[:-1]),(255,expected))

    def test_binary_crc_and_recovery(self):
        good=packet(1,b"\x04",12)
        raw=bytearray(cobs_decode(good[:-1]))
        raw[-1]^=1
        bad=cobs_encode(raw)+b"\0"
        d=StreamDecoder("binary")
        self.assertEqual(d.feed(good[:3]),[])
        self.assertEqual(d.feed(good[3:]+bad+packet(17,b"",13)),
                         [Command("CLEAR",(4,)),Command("PRESENT")])
        self.assertEqual(d.errors,1)
        self.assertEqual(d.last_sequence,13)
        with self.assertRaises(ProtocolError):
            parse_binary(packet(2,b"")[ :-1])

    def test_options(self):
        a=options(["--resolution","640x480","--screen-size","1920x1080",
                   "--com-port","COM3","--baud","19200","--parity","N",
                   "--data-bits","8","--stop-bits","2","--flow-control","rtscts",
                   "--protocol","binary"])
        self.assertEqual(a.resolution,(640,480))
        self.assertEqual(a.window,(1920,1080))
        self.assertEqual((a.port,a.baud,a.data_bits,a.parity,a.stop_bits,a.flow_control),
                         ("COM3",19200,8,"N",2,"rtscts"))
        self.assertEqual(a.keyboard_mode,"events")


class DrawingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.display.init()
        pg.font.init()
        pg.display.set_mode((100,100))
    @classmethod
    def tearDownClass(cls):
        pg.quit()

    def test_primitives_and_front_buffer(self):
        r=Renderer(pg,(32,24))
        for cmd in ["CLEAR 0","PALETTE 42 1 2 3","FILL_RECT 2 3 5 6 42",
                    "PIXEL 0 0 #ffffff","VLINE 8 0 9 12","LINE 1 20 5 20 15",
                    "RECT 10 10 4 4 14","TEXT 15 0 15 A"]:
            r.execute(parse_ascii(cmd))
        self.assertEqual(r.front.get_at((0,0))[:3],(0,0,0))
        r.execute(parse_ascii("PRESENT"))
        self.assertEqual(r.front.get_at((0,0))[:3],(255,255,255))
        self.assertEqual(r.front.get_at((3,4))[:3],(1,2,3))
        self.assertEqual(r.front.get_at((8,5))[:3],(255,85,85))
        self.assertEqual(r.front.get_at((3,20))[:3],(255,255,255))
        self.assertEqual(r.front.get_at((10,10))[:3],(255,255,85))
        self.assertEqual(r.frames,1)

    def test_game_notices_overlay_the_scene_and_expire(self):
        screen = pg.display.get_surface()
        renderer = Renderer(pg, (320, 240))
        renderer.execute(parse_ascii("PRESENT"))
        renderer.display(screen)
        scene = pg.image.tostring(screen, "RGB")
        front = pg.image.tostring(renderer.front, "RGB")
        events = (
            ("NOTICE UNPOWERED", "ARM UNPOWERED. FIND THE POWER CELL."),
            ("NOTICE BLOCKED", "WALL BLOCKED."),
            ("SOUND PICKUP", "PICKUP COLLECTED."),
            ("PULSE MISS", "PULSE MISSED."),
            ("SOUND STUN", "CREATURE STUNNED."),
            ("PULSE AGAIN", "CREATURE ALREADY STUNNED."),
            ("SOUND EXIT", "EXIT REACHED. LEVEL COMPLETE."),
        )
        with patch("centurion_gfx.time.monotonic", return_value=10.0):
            for line, message in events:
                renderer.execute(parse_ascii(line))
                self.assertEqual(renderer.notice, message)
                self.assertTrue(renderer.dirty)
                renderer.display(screen)
                self.assertNotEqual(pg.image.tostring(screen, "RGB"), scene)
                self.assertEqual(pg.image.tostring(renderer.front, "RGB"), front)
                self.assertEqual(renderer.frames, 1)
                renderer.expire_notice(14.9)
                self.assertEqual(renderer.notice, message)
                renderer.expire_notice(15.0)
                if line != "SOUND EXIT":
                    self.assertIsNone(renderer.notice)
                    renderer.display(screen)
                    self.assertEqual(pg.image.tostring(screen, "RGB"), scene)
        renderer.expire_notice(600.0)
        self.assertEqual(renderer.notice, "EXIT REACHED. LEVEL COMPLETE.")
        renderer.execute(parse_ascii("GFX ON"))
        self.assertIsNone(renderer.notice)
        self.assertEqual(renderer.audio_cues, 5)

    def test_splash_survives_graphics_on_until_first_presentation(self):
        renderer = Renderer(pg, (420, 240))
        renderer.show_splash()
        title_pixels = pg.image.tostring(renderer.front, "RGB")
        self.assertEqual(renderer.front.get_at((0, 120))[:3], (0, 0, 0))
        self.assertNotEqual(renderer.front.get_at((210, 180))[:3], (0, 0, 0))
        self.assertEqual(renderer.frames, 0)

        renderer.execute(parse_ascii("GFX ON"))
        renderer.execute(Command("WALL_FRAME", (bytes([255, 0x2f]), 8, 0)))
        self.assertEqual(pg.image.tostring(renderer.front, "RGB"), title_pixels)
        self.assertEqual(renderer.frames, 0)

        renderer.execute(parse_ascii("PRESENT"))
        self.assertEqual(renderer.front.get_at((0, 0))[:3], (0, 170, 0))
        self.assertEqual(renderer.frames, 1)
        renderer.execute(parse_ascii("GFX ON"))
        self.assertEqual(renderer.front.get_at((0, 0))[:3], (0, 0, 0))
        self.assertEqual(renderer.frames, 2)

    def test_title_music_follows_splash_and_sound_toggle(self):
        sound = SoundEffects(pg)
        self.addCleanup(pg.mixer.quit)
        renderer = Renderer(pg, (320, 240), sound=sound)
        self.assertFalse(pg.mixer.music.get_busy())
        renderer.show_splash()
        self.assertTrue(pg.mixer.music.get_busy())
        sound.toggle()
        self.assertFalse(pg.mixer.music.get_busy())
        sound.toggle()
        self.assertTrue(pg.mixer.music.get_busy())
        renderer.execute(parse_ascii("GFX ON"))
        self.assertTrue(pg.mixer.music.get_busy())
        renderer.execute(parse_ascii("PRESENT"))
        self.assertFalse(pg.mixer.music.get_busy())
        sound.toggle()
        sound.toggle()
        self.assertFalse(pg.mixer.music.get_busy())
        renderer.execute(parse_ascii("SOUND EXIT"))
        self.assertTrue(sound.effects["EXIT"].get_num_channels())

    def test_wall_projection(self):
        r=Renderer(pg,(10,10))
        r.execute(Command("WALL_FRAME",(bytes([255,0x2f,0,0x3f]),1,4)))
        r.present()
        self.assertEqual(r.front.get_at((0,0))[:3],(0,170,0))
        self.assertEqual(r.front.get_at((9,0))[:3],(0,0,170))
        self.assertEqual(r.front.get_at((9,9))[:3],(170,0,0))

    def test_projected_sprite_span(self):
        renderer = Renderer(pg, (643, 480))
        renderer.execute(parse_ascii("CLEAR 1"))
        # The left part of the rectangle is offscreen. Slice 1 alone is visible.
        renderer.execute(parse_ascii("SPRITE_SPAN   1-   12    25   36   24   1   2"))
        self.assertEqual(renderer.front.get_at((10, 70))[:3], (0, 0, 0))
        renderer.present()
        self.assertEqual(renderer.front.get_at((7, 70))[:3], (0, 0, 170))
        self.assertEqual(renderer.front.get_at((8, 70))[:3], (85, 235, 219))
        self.assertEqual(renderer.front.get_at((16, 70))[:3], (0, 0, 170))
        self.assertEqual(renderer.front.get_at((10, 47))[:3], (0, 0, 170))

    def test_arm_layer_and_power_indicator(self):
        renderer = Renderer(pg, (320, 240))
        indicator_colors = {(85, 235, 219), (233, 255, 255)}
        for sprite, expected in ((3, False), (4, True)):
            for line in ('CLEAR 1', 'FILL_RECT 24 24 144 108 4',
                         f'SPRITE_SPAN {sprite} 24 24 144 108 0 80', 'PRESENT'):
                renderer.execute(parse_ascii(line))
            self.assertEqual(renderer.front.get_at((24, 24))[:3], (170, 0, 0))
            pixels = {renderer.front.get_at((x, 24 + 6 * 6))[:3] for x in range(24, 168)}
            self.assertIn((87, 35, 46), pixels)
            self.assertEqual(bool(pixels & indicator_colors), expected)

    def test_sound_toggle_and_about_preserve_displayed_frame(self):
        screen = pg.display.set_mode((640, 480))
        sound = SoundEffects(pg)
        self.addCleanup(pg.mixer.quit)
        self.assertEqual(set(sound.effects), {"PULSE", "PICKUP", "STUN", "EXIT"})
        self.assertTrue(sound.enabled)
        self.assertTrue(all(effect.get_length() > 0 for effect in sound.effects.values()))
        controls = WindowControls(pg, sound)
        renderer = Renderer(pg, (320, 240), sound=sound)
        renderer.execute(parse_ascii("CLEAR 3"))
        renderer.execute(parse_ascii("PRESENT"))
        frame = pg.image.tobytes(renderer.front, "RGB")
        renderer.execute(parse_ascii("PULSE"))
        self.assertIsNone(renderer.pulse_until)
        self.assertTrue(sound.effects["PULSE"].get_num_channels())
        renderer.execute(parse_ascii("SOUND EXIT"))
        self.assertTrue(sound.effects["EXIT"].get_num_channels())
        about, toggle = controls.buttons(screen)
        for rect in (about, toggle):
            event = pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=rect.center)
            self.assertTrue(controls.handle(event, screen))
        self.assertTrue(controls.about_open)
        self.assertFalse(sound.enabled)
        self.assertFalse(pg.mixer.get_busy())
        renderer.execute(parse_ascii("SOUND PICKUP"))
        self.assertFalse(pg.mixer.get_busy())
        self.assertEqual((renderer.audio_cues, renderer.audio_started), (3, 2))
        renderer.display(screen, controls)
        self.assertEqual(pg.image.tobytes(renderer.front, "RGB"), frame)
        self.assertEqual(renderer.frames, 1)
        for kind in (pg.KEYDOWN, pg.KEYUP):
            self.assertTrue(controls.handle(pg.event.Event(kind, key=pg.K_ESCAPE), screen))
        self.assertFalse(controls.about_open)
        controls.handle(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=toggle.center), screen)
        self.assertTrue(sound.enabled)
        renderer.execute(parse_ascii("SPRITE_SPAN 4 168 148 128 92 0 80"))
        renderer.execute(parse_ascii("PRESENT"))
        renderer.execute(parse_ascii("PULSE"))
        self.assertTrue(sound.effects["PULSE"].get_num_channels())

    def test_pulse_overlays_the_powered_arm_until_timeout(self):
        screen = pg.display.set_mode((320, 240))
        renderer = Renderer(pg, (320, 240))
        pulse = parse_ascii("PULSE")
        self.assertEqual(pulse, Command("PULSE"))
        with self.assertRaises(ProtocolError):
            parse_ascii("PULSE 1")

        renderer.execute(pulse)
        self.assertIsNone(renderer.pulse_until)
        for line in ("CLEAR 1", "SPRITE_SPAN 4 168 148 128 92 0 80", "PRESENT"):
            renderer.execute(parse_ascii(line))
        emitter = (226, 173)
        renderer.display(screen)
        original = pg.image.tostring(renderer.front, "RGB")
        original_screen = pg.image.tostring(screen, "RGB")
        renderer.execute(pulse)
        deadline = renderer.pulse_until
        renderer.expire_pulse(deadline - 0.01)
        renderer.display(screen)
        self.assertEqual(screen.get_at(emitter)[:3], (247, 255, 255))
        self.assertEqual(pg.image.tostring(renderer.front, "RGB"), original)
        self.assertEqual(renderer.frames, 1)

        renderer.expire_pulse(deadline)
        self.assertTrue(renderer.dirty)
        renderer.display(screen)
        self.assertEqual(pg.image.tostring(screen, "RGB"), original_screen)
        self.assertEqual(renderer.frames, 1)

        renderer.execute(pulse)
        renderer.execute(parse_ascii("GFX ON"))
        renderer.execute(pulse)
        self.assertIsNone(renderer.pulse_until)

    def test_keyboard(self):
        event=pg.event.Event(pg.KEYDOWN,{"key":pg.K_w,"scancode":26,"mod":0,"unicode":"w"})
        self.assertEqual(keyboard_bytes(pg,event,"raw","ascii",0),b"w")
        self.assertEqual(keyboard_bytes(pg,event,"events","ascii",0),b"KEY DOWN 26 0 119 w\r\n")
        raw=cobs_decode(keyboard_bytes(pg,event,"events","binary",9)[:-1])
        self.assertEqual(raw[:3],bytes([1,9,32]))
        self.assertEqual(binascii.crc_hqx(raw[:-2],0xffff),int.from_bytes(raw[-2:],"big"))


@unittest.skipUnless(sys.platform.startswith("linux"),"Linux PTY required")
class SerialIntegration(unittest.TestCase):
    def test_virtual_serial_fragmented(self):
        import pty
        master,slave=pty.openpty()
        try:
            with tempfile.TemporaryDirectory() as td:
                path=Path(td)/"serial.png"
                app=Path(__file__).with_name("centurion_gfx.py")
                proc=subprocess.Popen([sys.executable,str(app),"--headless","--port",
                    os.ttyname(slave),"--data-bits","8","--parity","N","--resolution","32x24",
                    "--duration","1.5","--capture",str(path)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                try:
                    # Wait until the process has opened the PTY before sending.
                    self.assertIn(b"Opened",proc.stderr.readline())
                    os.write(master,b"CLEAR 0\nFILL_")
                    time.sleep(.05)
                    os.write(master,b"RECT 2 3 5 6 12\nPRE")
                    time.sleep(.02)
                    os.write(master,b"SENT\n")
                    _,err=proc.communicate(timeout=5)
                    self.assertEqual(proc.returncode,0,err.decode())
                    self.assertIn(b"commands=3 frames=1 errors=0",err)
                    image=pg.image.load(str(path))
                    self.assertEqual(image.get_at((3,4))[:3],(255,85,85))
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.communicate()
        finally:
            os.close(master)
            os.close(slave)


if __name__=="__main__":
    unittest.main(verbosity=2)

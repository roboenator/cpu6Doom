"""Local audio and window controls for CenturionGFX."""

import logging
from pathlib import Path


ASSETS = Path(__file__).with_name('assets')
FREEDOOM_ASSETS = ASSETS / 'freedoom'
TITLE_MUSIC = ASSETS / 'cpu6doom-title.wav'
EFFECT_FILES = {
    'PULSE': 'dsplasma.wav',
    'PICKUP': 'dsitemup.wav',
    'STUN': 'dsdmpain.wav',
    'EXIT': 'dsswtchx.wav',
}
SOUND_CUES = ('PICKUP', 'STUN', 'EXIT')
LOG = logging.getLogger('centuriongfx')


class SoundEffects:
    def __init__(self, pg):
        self.pg = pg
        self.effects = {}
        self.enabled = False
        self.title_active = False
        self.title_loaded = False
        try:
            pg.mixer.init()
            effects = {cue: pg.mixer.Sound(str(FREEDOOM_ASSETS / filename))
                       for cue, filename in EFFECT_FILES.items()}
        except (OSError, pg.error) as exc:
            LOG.warning('Sound unavailable: %s', exc)
            return
        for effect in effects.values():
            effect.set_volume(0.5)
        self.effects = effects
        self.enabled = True
        LOG.info('Sound ready: %d effects loaded', len(effects))

    def play(self, cue):
        if not self.enabled:
            return False
        effect = self.effects[cue]
        effect.stop()
        return effect.play() is not None

    def set_title_active(self, active):
        if self.title_active != active:
            self.title_active = active
            self.update_title_music()

    def update_title_music(self):
        if not (self.title_active and self.enabled):
            if self.title_loaded:
                self.pg.mixer.music.stop()
            return
        try:
            if not self.title_loaded:
                self.pg.mixer.music.load(str(TITLE_MUSIC))
                self.pg.mixer.music.set_volume(0.75)
                self.title_loaded = True
            self.pg.mixer.music.play(loops=-1)
        except (OSError, self.pg.error) as exc:
            LOG.warning('Splash music unavailable: %s', exc)

    def toggle(self):
        if self.effects:
            self.enabled = not self.enabled
            self.update_title_music()
            if not self.enabled:
                for effect in self.effects.values():
                    effect.stop()


class WindowControls:
    def __init__(self, pg, sound):
        self.pg = pg
        self.sound = sound
        self.about_open = False
        self.escape_down = False
        self.font = pg.font.Font(None, 23)
        self.panel = self.about_panel()

    @staticmethod
    def toolbar_height(screen):
        return min(42, screen.get_height() - 1)

    def buttons(self, screen):
        button_height = max(0, self.toolbar_height(screen) - 12)
        scale = min(1, screen.get_width() / 301)
        return tuple(self.pg.Rect(round(left * scale), 6, round(width * scale), button_height)
                     for left, width in ((8, 114), (129, 164)))

    def handle(self, event, screen):
        """Return whether a window control consumed the event."""
        pg = self.pg
        if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            about, sound = self.buttons(screen)
            if about.collidepoint(event.pos):
                self.about_open = not self.about_open
                return True
            if sound.collidepoint(event.pos):
                self.sound.toggle()
                return True
        if event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE and self.about_open:
            self.about_open = False
            self.escape_down = True
            return True
        if event.type in (pg.KEYDOWN, pg.KEYUP) and event.key == pg.K_ESCAPE and self.escape_down:
            if event.type == pg.KEYUP:
                self.escape_down = False
            return True
        return False

    def about_panel(self):
        pg = self.pg
        panel = pg.Surface((490, 323))
        panel.fill((24, 32, 41))
        pg.draw.rect(panel, (83, 110, 129), panel.get_rect(), 1)
        heading = pg.font.Font(None, 34)
        panel.blit(heading.render('CenturionGFX', True, (239, 247, 251)), (22, 17))
        lines = (
            'Serial graphics terminal for the Centurion CPU6',
            'cpu6Doom created by Eric Lundquist',
            'Development assistance by OpenAI Codex',
            'Sound effects from Freedoom 0.13.0 (BSD 3-Clause)',
            'Copyright \u00a9 2001\u20132024, Freedoom contributors',
            'https://freedoom.github.io/',
            'Full license and credits in assets/freedoom/',
            'Original title music generated with OpenAI Sound',
        )
        for y, line in zip((55, 91, 116, 154, 179, 204, 240, 279), lines):
            panel.blit(self.font.render(line, True, (204, 219, 229)), (22, y))
        return panel

    def draw(self, screen):
        pg = self.pg
        height = self.toolbar_height(screen)
        if self.about_open:
            viewport = screen.subsurface((0, height, screen.get_width(), screen.get_height() - height))
            dim = pg.Surface(viewport.get_size(), pg.SRCALPHA)
            dim.fill((3, 8, 13, 180))
            viewport.blit(dim, (0, 0))
            scale = min(1, max(1, viewport.get_width() - 12) / self.panel.get_width(),
                        max(1, viewport.get_height() - 12) / self.panel.get_height())
            size = tuple(max(1, round(side * scale)) for side in self.panel.get_size())
            panel = pg.transform.smoothscale(self.panel, size)
            viewport.blit(panel, panel.get_rect(center=viewport.get_rect().center))
        screen.fill((17, 24, 32), (0, 0, screen.get_width(), height))
        about_label = 'Close About' if self.about_open else 'About'
        sound_label = 'Sound on' if self.sound.enabled else 'Sound off'
        if not self.sound.effects:
            sound_label = 'Sound unavailable'
        buttons = zip(self.buttons(screen), (about_label, sound_label),
                      (True, bool(self.sound.effects)))
        for rect, label, enabled in buttons:
            if rect.height < 2 or rect.width < 12:
                continue
            pg.draw.rect(screen, (35, 47, 58), rect, border_radius=5)
            pg.draw.rect(screen, (83, 110, 129), rect, 1, border_radius=5)
            color = (224, 237, 244) if enabled else (145, 160, 172)
            text = self.font.render(label, True, color)
            if text.get_width() > rect.width - 8:
                width = rect.width - 8
                height = max(1, round(text.get_height() * width / text.get_width()))
                text = pg.transform.smoothscale(text, (width, height))
            screen.blit(text, text.get_rect(center=rect.center))

#!/usr/bin/env python3
"""Synthesize the PHASE demonstration, including the music, from first principles."""

import math
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

W, H, RATE = 1600, 900, 48000
INK = (18, 25, 41)
CREAM = (248, 239, 220)
FIRE = (237, 70, 53)
JADE = (84, 202, 187)
BLACK = (9, 16, 30)
TAU = math.tau


def transform(x, y, angle):
    a = math.radians(angle)
    return x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)


class Print:
    """Continuous colour fields interleaved with supersampled linework."""

    def __init__(self, colour, seed):
        self.rng = np.random.default_rng(seed)
        self.x = np.arange(W, dtype="f")[None, :]
        self.y = np.arange(H, dtype="f")[:, None]
        self.rgb = np.full((H, W, 3), colour, dtype="f")
        self.sheet = None

    def flush(self):
        if self.sheet is not None:
            layer = np.asarray(self.sheet.resize((W, H), Image.Resampling.LANCZOS))
            self.sheet = None
            self.tint(layer[:, :, 3].astype("f") / 255, layer[:, :, :3])

    def tint(self, opacity, colour):
        self.flush()
        alpha = np.clip(opacity, 0, 1)[..., None]
        self.rgb += (np.asarray(colour, dtype="f") - self.rgb) * alpha

    def linework(self):
        if self.sheet is None:
            self.sheet = Image.new("RGBA", (2 * W, 2 * H))
        return ImageDraw.Draw(self.sheet)

    def dot(self, x, y, r, colour):
        self.linework().ellipse((2 * (x - r), 2 * (y - r), 2 * (x + r), 2 * (y + r)), fill=colour)

    def path(self, points, colour, width=1, solid=False):
        p = [(round(x * 2), round(y * 2)) for x, y in points]
        draw = self.linework()
        if solid:
            draw.polygon(p, fill=colour)
        else:
            draw.line(p, fill=colour, width=round(2 * width), joint="curve")

    def orbit(self, x, y, rx, ry, angle, colour, width=1, span=(0, 360), ticks=0):
        def point(t, distance=0):
            a = math.radians(t)
            u, v = transform((rx + distance) * math.cos(a), (ry + distance) * math.sin(a), angle)
            return x + u, y + v

        arc = np.linspace(*span, int(abs(span[1] - span[0]) * 1.5) + 2)
        self.path([point(t) for t in arc], colour, width)
        for j in range(ticks):
            t = span[0] + (span[1] - span[0]) * j / ticks
            self.path([point(t, 4), point(t, 17 if j % 6 == 0 else 9)], colour)

    def sparkle(self, x, y, size, colour):
        self.path(
            [
                (x + a * size, y + b * size)
                for a, b in (
                    (0, -1),
                    (0.13, -0.15),
                    (0.8, 0),
                    (0.13, 0.15),
                    (0, 1),
                    (-0.13, 0.15),
                    (-0.8, 0),
                    (-0.13, -0.15),
                )
            ],
            colour,
            solid=True,
        )

    def dust(self, low, high, colour):
        for x, y, r in self.rng.uniform(size=(135, 3)):
            self.dot(low + x * (high - low), y * H, 0.4 + r**5 * 1.8, colour)

    def disc(self, cx, cy, r, face=BLACK, label=FIRE, ratio=1.0, angle=0, light=0.0):
        """Concentric microgrooves with two opposing anisotropic reflections."""
        u, v = transform(self.x - cx, self.y - cy, -angle)
        v /= ratio
        dist = np.hypot(u, v)
        azimuth = np.arctan2(v, u)
        d = dist / r
        self.tint((r - dist) * ratio + 0.5, face)
        shine = np.abs(np.cos(azimuth + light + 0.025 * np.sin(19 * d)))
        glaze = 0.07 * shine**3 + 0.27 * shine**17 + 0.15 * shine**120
        glaze += 0.1 * np.abs(np.sin(azimuth + light - 0.25)) ** 56
        step = max(4.6, 3.4 / ratio)
        groove = (0.5 + 0.5 * np.cos(dist * (TAU / step))) ** 2
        band = (d > 0.36) & (d < 0.973)
        for a in (0.48, 0.65, 0.82):
            band &= np.abs(d - a) > 0.009
        self.tint((d < 0.99) * glaze * (0.84 - 0.46 * groove * band), CREAM)
        self.tint((0.16 + 0.17 * glaze) * band * groove, JADE if face == BLACK else INK)
        for a in (0.339, 0.357, 0.481, 0.651, 0.821, 0.973, 0.992):
            self.orbit(cx, cy, r * a, r * a * ratio, angle, (*CREAM, 144), 1)
        self.orbit(cx, cy, r, r * ratio, angle, INK, 3)
        self.tint((0.31 * r - dist) * ratio + 0.5, label)
        # Cut-paper label with an opposed pair of graphic crescents.
        spot = INK if label == CREAM else CREAM
        self.tint((d < 0.31) & (np.hypot(u - 0.12 * r, v + 0.08 * r) < 0.21 * r), spot)
        self.tint(
            (d < 0.31) & (np.hypot(u - 0.174 * r, v + 0.12 * r) < 0.16 * r),
            JADE if label != JADE else FIRE,
        )
        self.orbit(cx, cy, 0.284 * r, 0.284 * r * ratio, angle, INK, 1)
        self.tint((0.027 * r - dist) * ratio + 0.5, BLACK)
        self.tint((0.012 * r - dist) * ratio + 0.5, CREAM)

    def save(self, destination):
        self.flush()
        # A shared paper tooth, sparse ink pinholes and coarser ink variation.
        noise = self.rng.standard_normal((H, W), dtype="f")
        coarse = self.rng.normal(128, 2.4, (120, 200)).astype("uint8")
        paper = np.asarray(Image.fromarray(coarse).resize((W, H)), dtype="f") - 127.5
        self.rgb += (noise * 5 + paper + (noise > 3.2) * 54 - (noise < -3.15) * 40)[:, :, None]
        Image.fromarray(np.clip(self.rgb, 0, 255).astype("uint8")).save(destination)


def satellite():
    p = Print(INK, 124)
    x, y = 1126, 452
    p.tint(0.24 * np.exp(-((p.x - 1180) ** 2 + (p.y - 414) ** 2) / 360000), (20, 110, 115))
    p.dust(560, W, CREAM)
    p.orbit(x, y, 475, 475, 0, (*JADE, 145), span=(110, 315), ticks=72)
    p.orbit(x, y, 461, 461, 0, (*CREAM, 92))
    p.dot(1180, 410, 385, FIRE)
    p.orbit(x, y, 566, 112, -30, CREAM, 6)
    p.orbit(x, y, 606, 146, -30, JADE, 1.5)
    p.disc(x, y, 360, light=0.97)
    for r, width, colour in [(112, 6, CREAM), (121, 2, FIRE), (146, 1.5, JADE)]:
        p.orbit(x, y, 566 + (r - 112) * 1.18, r, -30, colour, width, (0, 180))
    p.dot(1422, 81, 36, INK)
    p.dot(1428, 74, 28, JADE)
    p.dot(694, 804, 18, CREAM)
    p.sparkle(803, 177, 32, CREAM)
    p.sparkle(1496, 587, 20, JADE)
    p.sparkle(638, 514, 10, FIRE)
    return p


def stylus():
    p = Print(FIRE, 93)
    p.tint(0.3 * (1 - p.y / H), (255, 111, 55))
    x, y, r = 246, 443, 753
    p.orbit(x, y, r + 63, r + 63, 0, CREAM, 1, (-45, 45), 48)
    p.orbit(x, y, r + 91, r + 91, 0, (*INK, 149), 1, (-45, 45))
    p.dot(x + 25, y + 8, r, (146, 43, 44))
    p.disc(x, y, r, label=CREAM, light=0.64)

    # Tangential headshell and stylus. All positions follow one local axis.
    def at(a, b):
        dx, dy = transform(a, b, -56)
        return 621 + dx, 571 + dy

    def strip(a, b, w, h, colour):
        p.path([at(a, b), at(a + w, b), at(a + w, b + h), at(a, b + h)], colour, solid=True)

    strip(-45, 12, 877, 50, (3, 9, 21, 140))
    strip(101, -21, 765, 42, INK)
    strip(101, -16, 765, 27, CREAM)
    strip(101, 4, 765, 8, JADE)
    for h, col in [(51, INK), (44, CREAM), (37, INK)]:
        p.path(
            [
                at(-56, -h),
                at(126, -h),
                at(185, -h * 0.47),
                at(185, h * 0.47),
                at(126, h),
                at(-56, h),
            ],
            col,
            solid=True,
        )
    strip(-42, -37, 39, 74, FIRE)
    for a in (18, 46, 74):
        strip(a, -26, 11, 52, JADE)
    for b in (-18, 18):
        p.dot(*at(113, b), 8, CREAM)
        p.dot(*at(113, b), 3, BLACK)
    strip(8, -149, 12, 108, CREAM)
    strip(-38, -165, 93, 19, CREAM)
    p.sparkle(*at(-59, 0), 39, CREAM)
    return p


def eclipse():
    p = Print((10, 21, 42), 456)
    x, y, r = 800, 445, 306
    d = np.hypot(p.x - x, p.y - y)
    p.tint(0.8 * np.exp(-np.abs(d - r) / 155), (27, 129, 140))
    p.tint(0.84 * np.exp(-np.abs(d - r) / 23), JADE)
    p.dust(0, W, (*CREAM, 194))
    p.orbit(x, y, 371, 371, 0, (*JADE, 166), 1, ticks=144)
    for j in range(6):
        p.orbit(x, y, 625 + j * 43, 102 + j * 13, -14, (*JADE, 180 - j * 18), 1)
    p.dot(x + 11, y - 12, r, CREAM)
    p.dot(x, y, r, BLACK)
    p.orbit(x, y, r, r, 0, JADE, 2)
    p.orbit(x, y, r - 21, r - 21, 0, (22, 43, 61), 2)
    for j in range(4):
        p.orbit(x, y, 625 + j * 43, 102 + j * 13, -14, (*JADE, 184 - j * 34), 1, (0, 65))
        p.orbit(x, y, 625 + j * 43, 102 + j * 13, -14, (*JADE, 184 - j * 34), 1, (116, 180))
    fx, fy = 1020, 221
    p.tint(0.91 * np.exp(-np.hypot(p.x - fx, p.y - fy) / 42), CREAM)
    p.sparkle(fx, fy, 57, CREAM)
    p.path([(fx - 181, fy), (fx + 181, fy)], CREAM)
    p.dot(322, 636, 38, FIRE)
    p.orbit(322, 636, 50, 50, 0, CREAM)
    p.dot(1445, 277, 10, CREAM)
    return p


def stack():
    p = Print(CREAM, 272)
    x, y = 1125, 452
    p.orbit(x, y, 476, 476, 0, (*INK, 145), 1, (58, 302), ticks=84)
    p.orbit(x, y, 410, 410, 0, FIRE)
    for j, colour in enumerate((JADE, FIRE, BLACK)):
        cy = y + (1 - j) * 176
        p.disc(x, cy, 409, colour, (FIRE, CREAM, JADE)[j], 0.322, -15, 0.63)
        p.orbit(x, cy, 426, 142, -15, INK, 1)
    p.dot(x, 90, 17, FIRE)
    p.path([(x, 90), (x, 276)], FIRE, 2)
    p.dot(x, 276, 6, CREAM)
    p.sparkle(766, 128, 29, FIRE)
    p.sparkle(1424, 716, 27, INK)
    p.dot(695, 730, 47, FIRE)
    p.orbit(695, 730, 58, 58, 0, INK, 1)
    return p


def pulse(destination):
    """Four bars at 120 bpm. MIDI numbers here specify oscillator pitches."""
    rng = np.random.default_rng(661)
    rhythm, keys = np.zeros((2, 8 * RATE, 2))
    grid = RATE // 8  # Sixteenth notes

    def time(seconds):
        return np.arange(round(seconds * RATE)) / RATE

    def hz(note):
        return 440 * 2 ** ((note - 69) / 12)

    def put(bus, step, sound, pan=0.0):
        pos = round(step * grid)
        n = min(len(sound), len(bus) - pos)
        bus[pos : pos + n] += sound[:n, None] * np.sqrt([1 - pan, 1 + pan])

    def noise(t, low, high):
        f = np.fft.rfftfreq(len(t), 1 / RATE)
        spectrum = np.fft.rfft(rng.normal(size=len(t)))
        bp = (1 - np.exp(-((f / low) ** 4))) * np.exp(-((f / high) ** 4))
        y = np.fft.irfft(spectrum * bp, len(t))
        return y / y.std()

    # Pitch-dropping sine drum, noisy handclaps, alternating open/closed metal.
    t = time(0.44)
    kick = 0.60 * np.sin(TAU * (54 * t + 2.35 * (1 - np.exp(-71 * t)))) * np.exp(-12 * t)
    kick += 0.105 * noise(t, 900, 6500) * np.exp(-365 * t)
    for step in (0, 4, 8, 12, 15, 16, 20, 24, 28, 32, 38, 40, 44, 48, 52, 56, 60):
        put(rhythm, step, kick * (0.63 if step == 15 else 1))
    for step in (4, 12, 20, 28, 44, 52, 60):
        body = np.sin(TAU * (179 * t + 0.36 * (1 - np.exp(-116 * t)))) * np.exp(-26 * t)
        envelope = sum(np.where(t >= s, np.exp(-87 * (t - s)), 0) for s in (0, 0.011, 0.023))
        clap = noise(t, 800, 8600) * (envelope + 0.5 * np.exp(-18 * t))
        put(rhythm, step, 0.175 * body + 0.126 * clap, 0.07)
    for step in range(2, 60, 2):
        if 32 <= step < 40:
            continue
        offbeat = step % 4 == 2
        hat = noise(t, 6400, 15500) * np.exp(-t * (22 if offbeat else 83))
        put(rhythm, step, hat * (0.053 if offbeat else 0.024), 0.29 if step % 8 == 2 else -0.26)

    # Short, lightly saturated syncopated bass. Leave the downbeat for the kick.
    for bar, note in enumerate((38, 34, 31, 33)):
        for offset, interval, length in (
            (0.56, 0, 0.31),
            (3, 12, 0.12),
            (6, 0, 0.28),
            (9, 7, 0.29),
            (11, 12, 0.11),
            (14, 0, 0.20),
        ):
            if bar == 3 and offset >= 11:
                continue
            t = time(length)
            phase = TAU * hz(note + interval) * t
            tone = np.sin(phase) + 0.28 * np.sin(2 * phase) + 0.16 * np.sin(3 * phase)
            amp = (1 - np.exp(-330 * t)) * np.exp(-2 * t) * np.clip((length - t) * 19, 0, 1)
            put(rhythm, bar * 16 + offset, 0.29 * np.tanh(1.27 * tone) * amp)

    # Wide, slowly detuned chord bed beneath a glassy frequency-modulated lead.
    chords = (
        (50, 57, 60, 65, 76),
        (46, 53, 57, 62, 72),
        (43, 50, 53, 58, 69),
        (45, 52, 55, 62, 71),
    )
    t = time(2.68)
    for j, chord in enumerate(chords):
        env = 0.036 * (1 - np.exp(-24 * t)) * np.exp(-0.65 * t) * np.clip((2.68 - t) * 1.38, 0, 1)
        for idx, note in enumerate(chord):
            for side in (-1, 1):
                ph = TAU * hz(note) * (1 + side * 0.0023) * t + 0.47 * idx
                put(keys, 16 * j, env * (np.sin(ph) + 0.21 * np.sin(ph * 2)), side * 0.70)
    motif = [
        (0, 74),
        (3, 81),
        (6, 76),
        (10, 72),
        (12, 69),
        (14, 72),
        (16, 74),
        (19, 81),
        (22, 77),
        (27, 76),
        (30, 72),
        (32, 79),
        (38, 74),
        (41, 70),
        (44, 69),
        (46, 65),
        (48, 76),
        (51, 73),
        (54, 69),
        (56, 76),
        (59, 81),
        (60, 74),
    ]
    t = time(1.6)
    for j, (step, note) in enumerate(motif):
        ph = TAU * hz(note) * t
        bell = np.sin(ph + 0.96 * np.sin(ph * 2.006) * np.exp(-15 * t)) + 0.15 * np.sin(ph * 3.013)
        env = (1 - np.exp(-760 * t)) * (0.14 * np.exp(-6 * t) + 0.035 * np.exp(-3 * t))
        put(keys, step, bell * env, 0.28 * math.sin(j * 1.72))

    # Dotted-eighth stereo echoes and diffuse early reflections.
    for delay, gain in [(3 * grid, 0.23), (6 * grid, 0.13), (9 * grid, 0.075)]:
        keys[delay:] += keys[:-delay, ::-1] * gain
    room = np.zeros_like(keys)
    for delay in rng.integers(1170, 7200, size=11):
        room[delay:] += keys[:-delay] * rng.uniform(-0.05, 0.05, size=2)
    for step in (16, 32, 48):
        t = time(0.75)
        put(keys, step - 6, noise(t, 1500, 9500) * 0.043 * (t / 0.75) ** 4, -0.35)
    mix = rhythm + keys + room
    mix *= np.clip((8 - time(8)) * 4.4, 0, 1)[:, None]
    mix[:128] *= np.linspace(0, 1, 128)[:, None]
    mix = np.tanh(1.54 * mix)
    pcm = np.rint(mix * (28672 / np.max(np.abs(mix)))).astype("<i2")
    with wave.open(str(destination), "wb") as f:
        f.setparams((2, 2, RATE, len(pcm), "NONE", "not compressed"))
        f.writeframes(pcm.tobytes())


def build(root: Path):
    """Write four 16:9 covers and an eight-second stereo score."""
    media = Path(root) / "media"
    media.mkdir(parents=True, exist_ok=True)
    for i, make in enumerate((satellite, stylus, eclipse, stack), 1):
        make().save(media / f"{i:02}.png")
    pulse(media / "pulse.wav")

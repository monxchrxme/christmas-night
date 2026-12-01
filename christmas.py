"""A glowing, animated ASCII winter night. Run with: python christmas.py."""

from __future__ import annotations

import argparse
import ctypes
import math
import os
import random
import statistics
import sys
import time
from functools import lru_cache
from pathlib import Path

from window_placement import launcher_window_rect

os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
try:
    import pygame as pg
except ImportError:
    raise SystemExit("Установите зависимости: python -m pip install -r requirements.txt")


W, H = 1280, 960
DEFAULT_WINDOW_SIZE = (1280, 960)
MIN_WINDOW_SIZE = (640, 480)
CX, TOP, BASE = 640, 159, 852
SNOW_COUNT = 3200
MAX_SNOW = 2.5
FIREWORK_COLORS = ((255, 182, 70), (92, 220, 255), (255, 100, 116), (255, 226, 155))
TAU = math.tau


def tint(color, amount):
    return tuple(max(0, min(255, int(c * amount))) for c in color)


def ease(value):
    value = max(0.0, min(1.0, value))
    return value * value * (3 - 2 * value)


class Ink:
    """Cache glyphs and soft lights; no font rendering in the particle loop."""

    def __init__(self):
        self.font_path = pg.font.match_font("menlo,dejavusansmono,consolas,courier")
        self.fonts = {}
        self.glyphs = {}
        self.lights = {}

    def font(self, size):
        if size not in self.fonts:
            self.fonts[size] = pg.font.Font(self.font_path, size)
        return self.fonts[size]

    def glyph(self, char, color, size=10):
        key = char, color, size
        if key not in self.glyphs:
            self.glyphs[key] = self.font(size).render(char, True, color)
        return self.glyphs[key]

    def char(self, target, char, x, y, color, size=10):
        target.blit(self.glyph(char, color, size), (int(x), int(y)))

    def glow(self, target, x, y, radius, color, power=1.0):
        # Quantization bounds the cache while lights flicker continuously.
        power = round(max(0.0, min(1.5, power)) * 8) / 8
        key = radius, color, power
        if key not in self.lights:
            light = pg.Surface((radius * 2 + 2, radius * 2 + 2))
            for r in range(radius, 0, -2):
                strength = (1 - r / radius) ** 2 * power * 0.36
                pg.draw.circle(light, tint(color, strength), (radius + 1, radius + 1), r)
            self.lights[key] = light
        target.blit(self.lights[key], (int(x - radius), int(y - radius)), special_flags=pg.BLEND_RGB_ADD)


class Snowflake:
    def __init__(self, rng, scattered=True):
        self.depth = rng.choices((0, 1, 2), (0.43, 0.40, 0.17))[0]
        self.x = rng.uniform(-30, W + 30)
        self.y = rng.uniform(0, H) if scattered else rng.uniform(-60, -10)
        self.speed = rng.uniform(18, 34) * (1 + self.depth * 0.75)
        self.phase = rng.uniform(0, TAU)
        self.char = rng.choice((".", ".", "+", "*"))
        self.sprite = None

    def update(self, dt, time, wind):
        self.y += self.speed * dt
        self.x += (wind + math.sin(time * 0.65 + self.phase) * 12) * dt * (1 + self.depth * 0.35)
        if self.y > H + 15:
            self.y = -15
        self.x = (self.x + 30) % (W + 60) - 30

    def draw(self, surface, ink):
        color = ((77, 110, 143), (152, 184, 211), (224, 240, 247))[self.depth]
        ink.char(surface, self.char, self.x, self.y, color, (9, 11, 14)[self.depth])


def build_spark_palette(ink, color):
    """Small emissive glyphs, prepared once for all moving sparks."""
    styles = []
    for char in (".", "+", "*", ":"):
        frames = []
        for level in range(16):
            image = pg.Surface((14, 14))
            if level:
                strength = (level / 15) ** 1.2
                hot = max(0, (level - 12) / 3) * 0.72
                rgb = tuple(int(c * (1 - hot) + 255 * hot) for c in color)
                pg.draw.circle(image, tint(color, strength * 0.045), (7, 7), 6)
                pg.draw.circle(image, tint(color, strength * 0.12), (7, 7), 3)
                ink.char(image, char, 4, 1, tint(rgb, strength), 10)
            frames.append(image)
        styles.append(frames)
    return styles


class Firework:
    """Independent 3D-projected sparks with drag, gravity, trails and lifetimes.

    Blit tuples and rectangles are allocated before the animation. Launching a
    rocket only resets a pool entry, so a burst does not trigger a heap of work.
    """

    def __init__(self, color, rng, palette):
        self.x = self.y = 0.0
        self.color = color
        self.age, self.duration = 5.0, 4.0
        self.rotation, self.speed_scale = 0.0, 1.0
        self.particles = []
        self.blits = []
        self.rocket = pg.Surface((10, 60), pg.SRCALPHA)
        for i in range(10):
            pg.draw.circle(self.rocket, (*tint(color, 1 - i / 10), 255), (5, i * 5 + 2), 1)
        for _ in range(680):
            angle = rng.uniform(0, TAU)
            # A projected spherical shell is dense at first, then separates
            # into individual falling sparks instead of scaling a circle.
            z = rng.uniform(-1, 1)
            speed = rng.uniform(260, 340) * math.sqrt(1 - z * z)
            if rng.random() < 0.16:
                speed *= rng.uniform(0.3, 0.75)
            vx, vy = math.cos(angle) * speed, math.sin(angle) * speed
            life = rng.uniform(1.55, 3.8)
            style = rng.choices((0, 1, 2, 3), (0.46, 0.27, 0.15, 0.12))[0]
            rects = [pg.Rect(-30, -30, 0, 0) for _ in range(3)]
            choices = [[(palette[style if j == 0 else 0][level], rects[j])
                        for level in range(16)] for j in range(3)]
            self.particles.append((vx, vy, life, rng.uniform(0, TAU), rng.uniform(10, 25),
                                   rng.uniform(0.75, 1.0), rects, choices))
            self.blits.extend((choices[0][0], choices[1][0], choices[2][0]))

    def reset(self, x, y, rng, launch):
        self.x, self.y = x, y
        self.age = -0.7 if launch else 0.0
        self.rotation = rng.uniform(0, TAU)
        self.speed_scale = rng.uniform(0.83, 1.13)

    def update(self, dt):
        self.age += dt

    def draw(self, surface, ink):
        age = self.age
        if age < 0:
            y = self.y + (-age / 0.7) ** 1.5 * (H - self.y)
            ink.glow(surface, self.x, y, 18, self.color)
            surface.blit(self.rocket, (int(self.x - 5), int(y)))
            return
        if age < 0.25:
            ink.glow(surface, self.x, self.y, 80, self.color, 1 - age * 4)
        # Analytic motion is independent of the rendering frame rate.
        t1, t2 = max(0, age - 0.045), max(0, age - 0.10)
        travel = (1 - math.exp(-0.85 * age)) / 0.85
        travel1 = (1 - math.exp(-0.85 * t1)) / 0.85
        travel2 = (1 - math.exp(-0.85 * t2)) / 0.85
        fall = 78 / 0.85 * (age - travel)
        fall1 = 78 / 0.85 * (t1 - travel1)
        fall2 = 78 / 0.85 * (t2 - travel2)
        cos, sin = math.cos(self.rotation) * self.speed_scale, math.sin(self.rotation) * self.speed_scale
        index = 0
        for vx, vy, life, phase, rate, intensity, rects, choices in self.particles:
            if age >= life:
                self.blits[index] = choices[0][0]
                self.blits[index + 1] = choices[1][0]
                self.blits[index + 2] = choices[2][0]
                index += 3
                continue
            dx, dy = vx * cos - vy * sin, vx * sin + vy * cos
            remaining = (life - age) / life
            fade = min(1.0, remaining * 2.1) ** 0.7
            flicker = 0.82 + 0.18 * math.sin(phase + age * rate)
            level = min(15, max(1, int(15 * fade * intensity * flicker)))
            rects[0].x, rects[0].y = int(self.x + dx * travel - 7), int(self.y + dy * travel + fall - 7)
            rects[1].x, rects[1].y = int(self.x + dx * travel1 - 7), int(self.y + dy * travel1 + fall1 - 7)
            rects[2].x, rects[2].y = int(self.x + dx * travel2 - 7), int(self.y + dy * travel2 + fall2 - 7)
            self.blits[index] = choices[0][level]
            self.blits[index + 1] = choices[1][int(level * 0.55)]
            self.blits[index + 2] = choices[2][int(level * 0.23)]
            index += 3
        surface.fblits(self.blits, pg.BLEND_RGB_ADD)


class WinterNight:
    def __init__(self, seed=12, reduced_motion=False, ink=None):
        self.seed = seed
        self.rng = random.Random(seed)
        self.ink = ink or Ink()
        self.reduced_motion = reduced_motion
        self.time = 0.0
        self.snow_level = 1.0
        self.wind = 11
        self.auto_fireworks = not reduced_motion
        self.firework_level = 2
        self.next_firework = 5.4
        self.firework_side = -1
        self.fireworks = []
        self.snow = [Snowflake(self.rng) for _ in range(SNOW_COUNT)]
        self.snow_layers = [[], [], []]
        for flake in self.snow:
            color = ((94, 133, 167), (181, 208, 228), (245, 252, 255))[flake.depth]
            flake.sprite = self.ink.glyph(flake.char, color, (8, 10, 12)[flake.depth])
            flake.rect = pg.Rect(int(flake.x), int(flake.y), 0, 0)
            self.snow_layers[flake.depth].append((flake.sprite, flake.rect))
        self.snow_big_options = []
        for flake in self.snow:
            if flake.depth == 2:
                options = [(self.ink.glyph(flake.char, (245, 252, 255), size), flake.rect)
                           for size in (12, 17, 22)]
                self.snow_big_options.append(options)
        self.lamps = []
        self.gift_sprites = []
        self.background = self.build_background()
        self.tree = self.build_tree()
        self.decorations = self.build_decorations()
        self.gifts = self.build_gifts()
        self.tree_glow = self.build_tree_glow()
        self.completed = self.background.copy()
        self.completed.blit(self.tree_glow, (0, 0), special_flags=pg.BLEND_RGB_ADD)
        self.foliage_blits = []
        foliage = self.tree.copy()
        foliage.blit(self.decorations, (0, 0))
        for y in range(TOP - 20, BASE + 20, 16):
            bounds = pg.Rect(CX - 255, y, 510, min(16, H - y))
            self.foliage_blits.append((foliage.subsurface(bounds).copy(), bounds.copy()))
        self.gifts_crop = self.gifts.subsurface(pg.Rect(305, 730, 700, 200)).copy()
        self.spark_palettes = {color: build_spark_palette(self.ink, color) for color in FIREWORK_COLORS}
        self.firework_pool = [Firework(color, random.Random(seed + i * 317 + j), self.spark_palettes[color])
                             for i, color in enumerate(FIREWORK_COLORS) for j in range(3)]
        warmup = pg.Surface((1, 1))
        for color in FIREWORK_COLORS:
            self.ink.glow(warmup, 0, 0, 18, color)
            for step in range(9):
                self.ink.glow(warmup, 0, 0, 80, color, step / 8)
        self.star_sprite = self.build_star()
        self.star_frames = self.build_star_animation()
        self.prepare_lamps()

    def set_snow(self, value):
        self.snow_level = max(0.0, min(MAX_SNOW, round(value, 2)))
        variant = min(2, max(0, int((self.snow_level - 1) * 1.6)))
        for i, options in enumerate(self.snow_big_options):
            self.snow_layers[2][i] = options[variant]
        return self.snow_level

    def change_fireworks(self, delta):
        self.firework_level = max(1, min(5, self.firework_level + delta))
        return self.firework_level

    def sway(self, y):
        u = max(0, min(1, (y - TOP) / (BASE - TOP)))
        return round(math.sin(self.time * 0.8 + u * 2.2) * (1 - u) * 3)

    def restart(self):
        """Reset motion without rebuilding fonts, forest, gifts or fireworks."""
        self.time = 0.0
        self.next_firework = 5.4
        self.firework_side = -1
        self.fireworks.clear()
        for flake in self.snow:
            flake.x, flake.y = self.rng.uniform(-30, W + 30), self.rng.uniform(0, H)
            flake.rect.x, flake.rect.y = int(flake.x), int(flake.y)

    def toggle_fireworks(self):
        self.auto_fireworks = not self.auto_fireworks
        if self.auto_fireworks:
            self.next_firework = self.time
        return self.auto_fireworks

    def build_background(self):
        rng, ink = self.rng, self.ink
        surface = pg.Surface((W, H))
        for y in range(H):
            k = y / H
            pg.draw.line(surface, (int(3 + k * 2), int(8 + k * 7), int(18 + k * 13)), (0, y), (W, y))
        ink.glow(surface, 185, 104, 120, (59, 120, 193), 0.8)
        for _ in range(320):
            x, y = rng.randrange(W), rng.randrange(670)
            ink.char(surface, rng.choice((".", ".", "+")), x, y,
                     rng.choice(((28, 50, 73), (50, 76, 103), (79, 104, 126))), 9)
        # The moon is made from type too, including a faint shaded edge.
        for y in range(-44, 45, 6):
            for x in range(-44, 45, 5):
                if x * x + y * y < 44 ** 2:
                    crater = math.sin(x * 0.21 + y * 0.13) * math.sin(y * 0.19 - x * 0.08)
                    shade = 0.8 + crater * 0.15 - max(0, -x - 13) / 95
                    ink.char(surface, rng.choice(("=", "-", "+", "o")), 183 + x, 105 + y, tint((190, 229, 241), shade), 9)
        # Distant forest: several layers of individually shaded ASCII pines.
        for layer in range(3):
            for x in range(-40, W + 60, 28 + layer * 16):
                height = rng.randrange(55, 155) + layer * 15
                bottom = 611 + layer * 25 + rng.randrange(-8, 14)
                peak = bottom - height
                for y in range(peak, bottom, 6):
                    u = (y - peak) / height
                    width = u * (18 + layer * 9) * (0.78 + 0.22 * math.sin(u * 25))
                    for xx in range(int(x - width), int(x + width), 6):
                        if rng.random() < 0.15:
                            continue
                        color = rng.choice(((17, 47, 93), (24, 67, 132), (35, 88, 167)))
                        ink.char(surface, rng.choice(("/", "^", "|", ":", ".")), xx, y,
                                 tint(color, 0.65 + layer * 0.25), 9)
        # Perspective snowdrifts, with scattered flecks catching the blue light.
        for y in range(645, H, 6):
            for x in range(0, W, 6):
                ripple = math.sin(x * 0.016 + y * 0.085) + math.sin(x * 0.035 - y * 0.12)
                if rng.random() < 0.23:
                    continue
                k = (y - 645) / (H - 645)
                strength = (0.33 + 0.22 * ripple + rng.random() * 0.35) * (0.65 + k * 0.4)
                color = tint((57, 131, 218), max(0.18, strength))
                ink.char(surface, rng.choice(("-", "_", ".", "~", ":")), x, y, color, 10)
        for _ in range(700):
            x, y = rng.randrange(W), rng.randrange(650, H)
            ink.char(surface, ".", x, y, rng.choice(((39, 83, 123), (61, 121, 163), (111, 160, 190))), 10)
        # A restrained pool of light beneath the tree.
        overlay = pg.Surface((W, H), pg.SRCALPHA)
        for r in range(220, 0, -4):
            pg.draw.ellipse(overlay, (13, 93, 63, 2), (CX - r * 1.4, BASE + 6 - r * 0.17, r * 2.8, r * 0.34))
        surface.blit(overlay, (0, 0))
        for _ in range(160):
            x, y = rng.gauss(CX, 130), rng.uniform(BASE + 10, H)
            ink.char(surface, rng.choice(("-", ".", "_")), x, y, (16, rng.randrange(45, 95), 58), 9)
        return surface

    @staticmethod
    def half_width(u, side=1):
        tier = (u * 14 + math.sin(u * 19 + side) * 0.08) % 1
        branch = 0.77 + 0.23 * tier ** 0.48
        needles = 1 + 0.024 * math.sin(u * 231 + side * 2) + 0.019 * math.sin(u * 477 - side)
        asymmetry = 1 + 0.025 * math.sin(u * 27 + side * 1.8)
        return max(2, u * 239 * branch * needles * asymmetry)

    def build_tree(self):
        rng, ink = self.rng, self.ink
        surface = pg.Surface((W, H), pg.SRCALPHA)
        # Dense horizontal bands match the luminous type in the video.
        points = [(CX, TOP)]
        for y in range(TOP, BASE + 1, 3):
            u = (y - TOP) / (BASE - TOP)
            points.append((CX + self.half_width(u, 1), y))
        points += [(CX - self.half_width((y - TOP) / (BASE - TOP), -1), y)
                   for y in range(BASE, TOP - 1, -3)]
        pg.draw.polygon(surface, (3, 56, 23), points)
        palette = ((18, 158, 60), (24, 193, 73), (37, 224, 91),
                   (53, 249, 113), (89, 255, 145), (138, 255, 177))
        for y in range(TOP + 2, BASE, 5):
            u = (y - TOP) / (BASE - TOP)
            left, right = self.half_width(u, -1), self.half_width(u, 1)
            band = math.sin(u * TAU * 14)
            for x in range(int(CX - left), int(CX + right), 4):
                center_light = 1 - abs((x - CX) / max(1, (left + right) / 2))
                patch = math.sin(x * 0.037 + y * 0.029) * math.sin(y * 0.061 - x * 0.014)
                patch += math.sin(x * 0.103 - y * 0.047) * 0.45
                index = max(0, min(5, round(2 + center_light + band * 0.65 + patch * 1.4 + rng.uniform(-0.7, 0.7))))
                char = rng.choice(("=", "=", "-", "_", "+", "~", "/", "\\"))
                ink.char(surface, char, x + rng.choice((0, 0, 0, 1)), y - 1 + rng.choice((0, 0, 1)), palette[index], 8)
                if rng.random() < 0.025:
                    ink.char(surface, ".", x, y, (187, 255, 212), 10)
        # Broad branch tips dusted with a handful of icy characters.
        for n in range(1, 15):
            u = n / 14.35
            y = TOP + u * (BASE - TOP)
            for side in (-1, 1):
                half = self.half_width(u, side)
                for j in range(int(half / 4)):
                    x = CX + side * j * 4
                    yy = y + (j * 4 / half) ** 1.5 * 10 + math.sin(j * 0.35 + n) * 2
                    if rng.random() < 0.18:
                        continue
                    ink.char(surface, rng.choice(("-", "=", ".", "/" if side < 0 else "\\")),
                             x, yy, rng.choice(((79, 245, 133), (38, 178, 80), (111, 255, 160))), 8)
                # Short sprays of needles break the regular conical outline.
                for j in range(5):
                    ink.char(surface, "/" if side < 0 else "\\", CX + side * (half + j * 2),
                             y + 7 + j * 2, (35, 183, 82), 8)
        for y in range(BASE, BASE + 17, 6):
            for x in range(CX - 14, CX + 15, 5):
                ink.char(surface, "|", x, y, (95, 66, 39), 9)
        return surface

    def build_tree_glow(self):
        emission = pg.Surface((W, H))
        emission.blit(self.tree, (0, 0))
        emission.fill((110, 160, 110), special_flags=pg.BLEND_RGB_MULT)
        small = pg.transform.smoothscale(emission, (W // 24, H // 24))
        return pg.transform.smoothscale(small, (W, H))

    def ornament(self, surface, x, y, radius, color):
        ink = self.ink
        ink.glow(surface, x, y, radius * 3, color, 0.65)
        pg.draw.circle(surface, tint(color, 0.28), (int(x), int(y)), radius)
        ink.char(surface, "n", x - 3, y - radius - 7, (211, 180, 103), 9)
        for yy in range(-radius, radius + 1, 4):
            for xx in range(-radius, radius + 1, 4):
                if xx * xx + yy * yy > radius * radius:
                    continue
                light = 0.62 + 0.54 * max(0, 1 - math.hypot(xx + radius * 0.3, yy + radius * 0.3) / (radius * 1.6))
                ink.char(surface, self.rng.choice(("o", "=", "-", ":")), x + xx - 2, y + yy - 3,
                         tint(color, light), 8)
        ink.char(surface, "+", x - radius * 0.4, y - radius * 0.6, (255, 239, 203), 8)

    def build_decorations(self):
        surface = pg.Surface((W, H), pg.SRCALPHA)
        rng, ink = self.rng, self.ink
        # Golden swags hang across each tier of the tree.
        for n in range(1, 11):
            u = n / 11.2
            half = self.half_width(u) * 0.91
            for i in range(int(half * 2 / 4) + 1):
                q = i * 4 / (half * 2)
                x = CX - half + q * half * 2
                y = TOP + u * (BASE - TOP) + math.sin(q * math.pi * 3) ** 2 * (7 + u * 11)
                ink.char(surface, "u" if i % 3 else "o", x, y, rng.choice(((220, 177, 68), (255, 219, 116), (163, 135, 55))), 10)
        palette = ((255, 64, 88), (255, 193, 68), (117, 202, 233), (226, 67, 91))
        for row in range(1, 10):
            u = row / 10.3
            half = self.half_width(u) * 0.80
            count = 1 + row // 2
            for n in range(count):
                x = CX + (n - (count - 1) / 2) * half * 1.6 / max(1, count - 1)
                x += rng.uniform(-7, 7)
                y = TOP + u * (BASE - TOP) + rng.uniform(-8, 9)
                self.ornament(surface, x, y, rng.randrange(10, 15 + row // 3), palette[(row + n) % len(palette)])
        # A white-green spiral of fairy lights, independently twinkling.
        for i in range(210):
            u = (i + 2) / 214
            angle = u * TAU * 9.4
            x = CX + math.sin(angle) * self.half_width(u) * 0.94
            y = TOP + u * (BASE - TOP)
            color = rng.choice(((133, 255, 174), (207, 255, 215), (255, 227, 140)))
            self.lamps.append((x, y, color, rng.uniform(0, TAU), math.cos(angle) > -0.25))
        return surface

    def prepare_lamps(self):
        self.lamp_frames = {}
        colors = {lamp[2] for lamp in self.lamps}
        for color in colors:
            frames = []
            for level in range(8):
                power = 0.55 + level * 0.10
                image = pg.Surface((34, 34))
                self.ink.glow(image, 17, 17, 17, color, power)
                self.ink.char(image, "+" if level > 4 else "*", 14, 12, tint(color, min(1, power)), 10)
                frames.append(image)
            self.lamp_frames[color] = frames

    def gift(self, surface, x, bottom, width, height, color, ribbon):
        ink, rng = self.ink, self.rng
        y = bottom - height
        depth = max(8, int(width * 0.17))
        pg.draw.polygon(surface, tint(color, 0.24), ((x, y), (x + width, y), (x + width, bottom), (x, bottom)))
        pg.draw.polygon(surface, tint(color, 0.22), ((x, y), (x + depth, y - depth), (x + width + depth, y - depth), (x + width, y)))
        pg.draw.polygon(surface, tint(color, 0.10), ((x + width, y), (x + width + depth, y - depth), (x + width + depth, bottom - depth), (x + width, bottom)))
        for yy in range(int(y), int(bottom), 6):
            for xx in range(int(x), int(x + width), 5):
                is_ribbon = abs(xx - (x + width * 0.48)) < width * 0.11
                shade = 1.0 + rng.random() * 0.28 if is_ribbon else 0.72 + rng.random() * 0.45
                ink.char(surface, "|" if is_ribbon else rng.choice(("=", "-", ":", "+")), xx, yy,
                         tint(ribbon if is_ribbon else color, shade), 9)
        for yy in range(int(y), int(bottom), 6):
            ink.char(surface, "|", x, yy, tint(color, 1.1), 9)
            ink.char(surface, "|", x + width, yy, tint(color, 0.5), 9)
            ink.char(surface, ":", x + width + depth, yy - depth, tint(color, 0.45), 9)
        for xx in range(int(x), int(x + width), 5):
            ink.char(surface, "=", xx, y - 2, tint(color, 1.05), 9)
            ink.char(surface, "-", xx, bottom, tint(color, 0.8), 9)
        mid = x + width * 0.48
        for direction in (-1, 1):
            for i in range(18):
                a = i / 17 * TAU
                xx = mid + direction * (8 + math.cos(a) * 8)
                yy = y - 10 - depth / 2 + math.sin(a) * 6
                ink.char(surface, ".", xx, yy, ribbon, 9)
        ink.char(surface, "+", mid - 1, y - depth / 2 - 9, (255, 235, 180), 11)

    def build_gifts(self):
        surface = pg.Surface((W, H), pg.SRCALPHA)
        red, gold, ice = (217, 40, 63), (248, 191, 78), (195, 226, 229)
        for args in ((326, 866, 69, 97, red, gold), (409, 893, 74, 83, red, ice),
                     (493, 901, 59, 48, red, gold), (727, 903, 69, 77, red, ice),
                     (805, 898, 86, 109, red, gold), (906, 884, 56, 59, red, ice)):
            x, bottom, width, height, *_ = args
            bounds = pg.Rect(x - 5, bottom - height - width * 0.17 - 28,
                             width * 1.17 + 16, height + width * 0.17 + 42)
            item = pg.Surface((W, H), pg.SRCALPHA)
            self.gift(item, *args)
            sprite = item.subsurface(bounds).copy()
            self.gift_sprites.append((sprite, bounds.topleft))
            surface.blit(sprite, bounds.topleft)
        return surface

    def burst(self, x=None, y=None, launch=True):
        # Keep the central tree clearly visible against the fireworks.
        if x is None:
            x = CX + self.firework_side * self.rng.uniform(365, 440)
            self.firework_side *= -1
        if y is None:
            y = self.rng.uniform(230, 400)
        color = self.rng.choice(FIREWORK_COLORS)
        candidates = [firework for firework in self.firework_pool if firework.color == color]
        firework = next((f for f in candidates if f not in self.fireworks), None)
        if firework is None:
            firework = max(candidates, key=lambda f: f.age)
            self.fireworks.remove(firework)
        firework.reset(x, y, self.rng, launch)
        self.fireworks.append(firework)

    def update(self, dt):
        self.time += dt
        if not self.reduced_motion:
            wind = self.wind + math.sin(self.time * 0.17) * 15
            for flake in self.snow:
                flake.update(dt, self.time, wind)
                flake.rect.x = int(flake.x)
                flake.rect.y = int(flake.y)
        if self.auto_fireworks and self.time >= self.next_firework:
            self.burst()
            # A changing cadence gives the scene a continuing celebration.
            finale = int(self.time) % 34 >= 27
            interval = self.rng.uniform(1.35, 1.85) / (0.65 + self.firework_level * 0.35)
            self.next_firework = self.time + interval * (0.6 if finale else 1)
        for firework in self.fireworks:
            firework.update(dt)
        self.fireworks = [f for f in self.fireworks if f.age < f.duration]

    def build_star(self):
        ink = self.ink
        surface = pg.Surface((180, 180))
        cx, cy = 90, 90
        ink.glow(surface, cx, cy, 89, (255, 186, 55), 1.3)
        ink.glow(surface, cx, cy, 38, (255, 230, 132), 1.5)
        points = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            r = 31 if i % 2 == 0 else 12
            points.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
        pg.draw.polygon(surface, (225, 179, 70), points, 1)
        rows = ("    *    ", "    +    ", " +++*+++ ", "  *+*+*  ", "   ***   ", "  +   +  ")
        for yy, row in enumerate(rows):
            for xx, char in enumerate(row):
                if char != " ":
                    ink.char(surface, char, cx - 25 + xx * 6, cy - 24 + yy * 7, (255, 237, 162), 11)
        for i in range(70):
            a = i * 2.399
            r = 28 + (i % 5) * 5
            ink.char(surface, ".", cx + math.cos(a) * r, cy + math.sin(a) * r, (194, 153, 64), 9)
        return surface

    def build_star_animation(self):
        frames = []
        for i in range(48):
            a = i / 48 * TAU
            frame = self.star_sprite.copy()
            power = 0.85 + 0.15 * math.sin(a)
            frame.fill(tint((255, 255, 255), power), special_flags=pg.BLEND_RGB_MULT)
            for j in range(12):
                angle = a + j * 2.399
                radius = 32 + j % 4 * 6 + math.sin(a * 2 + j) * 5
                x, y = 90 + math.cos(angle) * radius, 90 + math.sin(angle) * radius
                self.ink.char(frame, "+" if j % 3 == 0 else ".", x, y,
                              (255, 242, 180) if j % 3 == 0 else (205, 161, 67), 9)
            # A glint runs along the star's five tips.
            tip = i // 10 % 5
            angle = -math.pi / 2 + tip * TAU / 5
            self.ink.glow(frame, 90 + math.cos(angle) * 29, 90 + math.sin(angle) * 29,
                          13, (255, 235, 150), 1.2)
            frames.append(frame)
        return frames

    def draw(self, surface):
        ready = self.time >= 5.2 or self.reduced_motion
        surface.blit(self.completed if ready else self.background, (0, 0))
        back = self.snow_layers[0]
        snow_fraction = min(1, self.snow_level * 0.45)
        surface.fblits(back[:int(len(back) * snow_fraction)])
        for firework in self.fireworks:
            firework.draw(surface, self.ink)
        reveal = ease(self.time / 2.4) if not self.reduced_motion else 1.0
        cutoff = int(BASE - (BASE - TOP + 8) * reveal)
        if ready:
            for sprite, bounds in self.foliage_blits:
                bounds.x = CX - 255 + self.sway(bounds.centery)
            surface.fblits(self.foliage_blits)
        else:
            area = (0, cutoff, W, H - cutoff)
            surface.blit(self.tree_glow, (0, cutoff), area, special_flags=pg.BLEND_RGB_ADD)
            surface.blit(self.tree, (0, cutoff), area)
            if self.time > 1.4:
                # Decorations light up from the top down, rather than all at once.
                decorated_height = round(ease((self.time - 1.4) / 2.0) * (BASE - TOP + 50))
                surface.blit(self.decorations, (0, TOP - 20), (0, TOP - 20, W, decorated_height))
            for i, (sprite, position) in enumerate(self.gift_sprites):
                progress = ease((self.time - 2.3 - i * 0.36) / 0.65)
                if progress <= 0:
                    continue
                sprite.set_alpha(round(progress * 255))
                surface.blit(sprite, (position[0], position[1] + round((1 - progress) * 25)))
                sprite.set_alpha(255)
        lights = []
        for x, y, color, phase, front in self.lamps:
            if y < cutoff:
                continue
            pulse = math.sin(self.time * 2.2 + phase) * 0.5 + 0.5
            if front:
                lights.append((self.lamp_frames[color][min(7, int(pulse * 8))], (int(x - 17) + (self.sway(y) if ready else 0), int(y - 17))))
        surface.fblits(lights, pg.BLEND_RGB_ADD)
        if self.time > 4.4 or self.reduced_motion:
            star = self.star_frames[int(self.time * 20) % len(self.star_frames)]
            surface.blit(star, (CX - 90 + self.sway(TOP), TOP - 104), special_flags=pg.BLEND_RGB_ADD)
        if ready:
            surface.blit(self.gifts_crop, (305, 730))
        for layer in self.snow_layers[1:]:
            surface.fblits(layer[:int(len(layer) * snow_fraction)])


class _SDLRect(ctypes.Structure):
    _fields_ = [(name, ctypes.c_int) for name in ("x", "y", "w", "h")]


@lru_cache(maxsize=1)
def _sdl_video_api():
    """Use Pygame's own SDL instance, without another dependency."""
    for path in (pg.base.__file__, str(Path(pg.__file__).parent / "SDL2.dll")):
        try:
            library = ctypes.CDLL(path)
            signatures = {
                "SDL_GetWindowFromID": ([ctypes.c_uint32], ctypes.c_void_p),
                "SDL_GetWindowDisplayIndex": ([ctypes.c_void_p], ctypes.c_int),
                "SDL_GetNumVideoDisplays": ([], ctypes.c_int),
                "SDL_GetGlobalMouseState": ([ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)], ctypes.c_uint32),
                "SDL_GetDisplayUsableBounds": ([ctypes.c_int, ctypes.POINTER(_SDLRect)], ctypes.c_int),
                "SDL_GetDisplayBounds": ([ctypes.c_int, ctypes.POINTER(_SDLRect)], ctypes.c_int),
            }
            for name, (arguments, result) in signatures.items():
                function = getattr(library, name)
                function.argtypes, function.restype = arguments, result
            return library
        except (OSError, AttributeError):
            continue
    return None


def display_usable_bounds(window=None, display_index=0):
    """Current display in global SDL coordinates, including negative origins."""
    library = _sdl_video_api()
    if library is None:
        return None
    index = display_index
    if window is not None:
        pointer = library.SDL_GetWindowFromID(window.id)
        if not pointer:
            return None
        index = library.SDL_GetWindowDisplayIndex(pointer)
        if index < 0:
            return None
    bounds = _SDLRect()
    if library.SDL_GetDisplayUsableBounds(index, ctypes.byref(bounds)) < 0:
        if library.SDL_GetDisplayBounds(index, ctypes.byref(bounds)) < 0:
            return None
    return pg.Rect(bounds.x, bounds.y, bounds.w, bounds.h) if bounds.w > 0 and bounds.h > 0 else None


def window_resize_area(bounds):
    return pg.Rect(bounds.x + 16, bounds.y + 40, max(1, bounds.w - 32), max(1, bounds.h - 56))


def startup_display(launch_rect):
    library = _sdl_video_api()
    if library is None:
        return 0, None
    if launch_rect is None:
        x, y = ctypes.c_int(), ctypes.c_int()
        library.SDL_GetGlobalMouseState(ctypes.byref(x), ctypes.byref(y))
        launch_rect = pg.Rect(x.value, y.value, 1, 1)
    else:
        launch_rect = pg.Rect(launch_rect)
    best_index, best_overlap = 0, -1
    for index in range(max(0, library.SDL_GetNumVideoDisplays())):
        bounds = _SDLRect()
        if library.SDL_GetDisplayBounds(index, ctypes.byref(bounds)) < 0:
            continue
        monitor = pg.Rect(bounds.x, bounds.y, bounds.w, bounds.h)
        if monitor.collidepoint(launch_rect.center):
            best_index = index
            break
        overlap = monitor.clip(launch_rect)
        area = overlap.w * overlap.h
        if area > best_overlap:
            best_index, best_overlap = index, area
    return best_index, display_usable_bounds(display_index=best_index)


def parse_size(value):
    try:
        width, height = map(int, value.lower().split("x"))
        if width < 480 or height < 320 or width > 7680 or height > 4320:
            raise ValueError
        return width, height
    except ValueError:
        raise argparse.ArgumentTypeError("Размер должен быть от 480x320 до 7680x4320") from None


class Presenter:
    """Upload one persistent texture; let SDL/Metal scale the window on the GPU."""

    def __init__(self, size, fullscreen=False, software=False, startup_bounds=None, display_index=0):
        self.window = self.renderer = self.texture = None
        self.screen = self.scaled = None
        self.windowed_size = size
        self.fullscreen = fullscreen
        self.backend = "software"
        placement = None
        if startup_bounds is not None:
            placement = pg.Rect((0, 0), size)
            placement.center = window_resize_area(startup_bounds).center
        if not software:
            try:
                from pygame._sdl2.video import Renderer, Texture, Window
                options = {"position": placement.topleft} if placement is not None else {}
                self.window = Window("Winter Night · ASCII Christmas", size=size, resizable=True, **options)
                self.renderer = Renderer(self.window, accelerated=1, vsync=True)
                self.texture = Texture(self.renderer, (W, H), streaming=True, scale_quality=1)
                self.backend = "SDL accelerated"
                if fullscreen:
                    self.window.set_fullscreen(desktop=True)
            except (pg.error, ImportError) as error:
                print(f"GPU-вывод недоступен, используется программный вывод: {error}")
                self.texture = self.renderer = None
                if self.window:
                    self.window.destroy()
                    self.window = None
        if not self.window:
            pg.display.set_caption("Winter Night · ASCII Christmas")
            self.screen = pg.display.set_mode((0, 0) if fullscreen else size,
                                              pg.FULLSCREEN if fullscreen else pg.RESIZABLE,
                                              display=display_index)
            if placement is not None and not fullscreen:
                pg.Window.from_display_module().position = placement.topleft
        self.rect = pg.Rect(0, 0, W, H).fit(pg.Rect((0, 0), self.size))

    def activate(self):
        native = self.window if self.window is not None else pg.Window.from_display_module()
        native.focus()

    @property
    def size(self):
        return self.window.size if self.window else self.screen.get_size()

    @staticmethod
    def fit_window_size(size, bounds=None):
        """Keep the window's aspect ratio and leave room for desktop chrome."""
        if bounds is None:
            bounds = display_usable_bounds()
        if bounds is None:
            bounds = pg.Rect((0, 0), pg.display.get_desktop_sizes()[0])
        area = window_resize_area(bounds)
        scale = min(1, area.w / size[0], area.h / size[1])
        return round(size[0] * scale), round(size[1] * scale)

    def set_window_size(self, size):
        native_window = self.window if self.window is not None else pg.Window.from_display_module()
        # Resolve the monitor before changing size or leaving fullscreen. Never
        # treat desktop coordinates as if every display started at (0, 0).
        bounds = display_usable_bounds(native_window)
        original = pg.Rect(native_window.position, native_window.size)
        target = self.fit_window_size(size, bounds) if bounds is not None else size
        placement = pg.Rect((0, 0), target)
        placement.center = original.center
        if bounds is not None:
            placement.clamp_ip(window_resize_area(bounds))
        if self.fullscreen:
            self.toggle_fullscreen()
        if self.window:
            self.window.size = target
            self.window.position = placement.topleft
        else:
            self.screen = pg.display.set_mode(target, pg.RESIZABLE)
            pg.Window.from_display_module().position = placement.topleft
            self.scaled = None
        self.windowed_size = self.size
        self.rect = pg.Rect(0, 0, W, H).fit(pg.Rect((0, 0), self.size))
        return self.size

    def resize_window(self, factor):
        width, height = self.windowed_size if self.fullscreen else self.size
        # Uniform scaling also works for windows stretched manually to another ratio.
        factor = max(factor, MIN_WINDOW_SIZE[0] / width, MIN_WINDOW_SIZE[1] / height)
        return self.set_window_size((round(width * factor), round(height * factor)))

    def reset_window_size(self):
        return self.set_window_size(DEFAULT_WINDOW_SIZE)

    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        if self.window:
            if self.fullscreen:
                self.windowed_size = self.window.size
                self.window.set_fullscreen(desktop=True)
            else:
                self.window.set_windowed()
                self.window.size = self.windowed_size
        else:
            if self.fullscreen:
                self.windowed_size = self.screen.get_size()
            self.screen = pg.display.set_mode((0, 0) if self.fullscreen else self.windowed_size,
                                              pg.FULLSCREEN if self.fullscreen else pg.RESIZABLE)

    def present(self, canvas):
        self.rect = canvas.get_rect().fit(pg.Rect((0, 0), self.size))
        if self.window:
            self.texture.update(canvas)
            self.renderer.draw_color = (2, 5, 11, 255)
            self.renderer.clear()
            self.texture.draw(dstrect=self.rect)
            self.renderer.present()
        else:
            self.screen.fill((2, 5, 11))
            if self.rect.size == canvas.get_size():
                self.screen.blit(canvas, self.rect)
            elif self.rect.width and self.rect.height:
                # Reuse this allocation until the window actually changes size.
                if self.scaled is None or self.scaled.get_size() != self.rect.size:
                    self.scaled = pg.Surface(self.rect.size)
                pg.transform.smoothscale(canvas, self.rect.size, self.scaled)
                self.screen.blit(self.scaled, self.rect)
            pg.display.flip()

    def screenshot(self, path, canvas):
        path.parent.mkdir(parents=True, exist_ok=True)
        # Export the scene without a GPU readback or desktop capture.
        if self.window:
            image = pg.Surface(self.size)
            image.fill((2, 5, 11))
            image.blit(pg.transform.smoothscale(canvas, self.rect.size), self.rect)
        else:
            image = self.screen
        pg.image.save(image, str(path))
        print(f"Сохранено: {path.resolve()}")

    def close(self):
        if self.window:
            self.texture = self.renderer = None
            self.window.destroy()


def timing_summary(values):
    ordered = sorted(values)
    return {"median_ms": round(statistics.median(ordered), 3),
            "p95_ms": round(ordered[int((len(ordered) - 1) * 0.95)], 3),
            "p99_ms": round(ordered[int((len(ordered) - 1) * 0.99)], 3),
            "max_ms": round(ordered[-1], 3),
            "over_33ms": sum(value > 1000 / 30 for value in values),
            "over_50ms": sum(value > 50 for value in values)}


def control_key(event):
    """Letter shortcuts follow physical keys, including the Russian layout."""
    physical = {pg.KSCAN_A: pg.K_a, pg.KSCAN_H: pg.K_h,
                pg.KSCAN_R: pg.K_r, pg.KSCAN_F: pg.K_f,
                pg.KSCAN_EQUALS: pg.K_EQUALS, pg.KSCAN_MINUS: pg.K_MINUS, pg.KSCAN_0: pg.K_0,
                pg.KSCAN_LEFTBRACKET: pg.K_LEFTBRACKET, pg.KSCAN_RIGHTBRACKET: pg.K_RIGHTBRACKET}
    return physical.get(getattr(event, "scancode", None), event.key)


def main():
    parser = argparse.ArgumentParser(description="Светящаяся ASCII-ёлка, снег и новогодние салюты.")
    parser.add_argument("--size", type=parse_size, help="размер окна (по умолчанию 1280x960, с учётом размера экрана)")
    parser.add_argument("--seed", type=int, default=12, help="seed для воспроизводимой сцены")
    parser.add_argument("--fullscreen", action="store_true", help="полноэкранный режим")
    parser.add_argument("--reduced-motion", action="store_true", help="спокойная сцена без снегопада и автоматических салютов")
    parser.add_argument("--headless", action="store_true", help="рендер без окна")
    parser.add_argument("--frames", type=int, help="закончить после заданного числа кадров (60 кадров = 1 секунда)")
    parser.add_argument("--screenshot", type=Path, help="сохранить последний кадр в PNG")
    parser.add_argument("--software", action="store_true", help="программный вывод вместо GPU")
    parser.add_argument("--benchmark", type=float, help="запустить на N секунд и вывести время кадров")
    parser.add_argument("--snow", type=float, default=1.0, help="плотность снега: от 0 до 2.5")
    parser.add_argument("--fireworks", type=int, choices=range(1, 6), default=2, help="интенсивность салютов: от 1 до 5")
    args = parser.parse_args()
    if args.frames is not None and args.frames < 1:
        parser.error("--frames должен быть положительным")
    if args.benchmark is not None and args.benchmark <= 0:
        parser.error("--benchmark должен быть положительным")
    if not 0 <= args.snow <= MAX_SNOW:
        parser.error("--snow должен быть от 0 до 2.5")
    if args.headless:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        if args.frames is None:
            args.frames = 360
    # Capture the terminal before SDL creates/activates its own application.
    launch_rect = None if args.headless else launcher_window_rect()
    pg.display.init()
    pg.font.init()
    display_index, startup_bounds = (0, None) if args.headless else startup_display(launch_rect)
    requested_size = args.size or DEFAULT_WINDOW_SIZE
    window_size = requested_size if args.headless else Presenter.fit_window_size(requested_size, startup_bounds)
    display = Presenter(window_size, args.fullscreen and not args.headless, args.software or args.headless,
                        startup_bounds=startup_bounds, display_index=display_index)
    # This window has shortcuts, not text fields. Avoid macOS IME/layout work
    # during focus changes; shortcuts use physical scan codes instead.
    pg.key.stop_text_input()
    canvas = pg.Surface((W, H))
    scene = WinterNight(args.seed, args.reduced_motion)
    scene.set_snow(round(args.snow * 4) / 4)
    scene.firework_level = args.fireworks
    clock = pg.time.Clock()
    paused, help_visible, running = False, False, True
    frame = 0
    help_text = "SPACE pause / click burst / A auto / [] bursts / +/- snow / Ctrl/Cmd +/- size / Ctrl/Cmd 0 reset / F full / R replay / H help / ESC"
    def panel(label):
        text = scene.ink.font(12).render(label, True, (173, 195, 209))
        image = pg.Surface((text.get_width() + 32, 32), pg.SRCALPHA)
        image.fill((3, 8, 18, 215))
        image.blit(text, (16, 8))
        return image
    help_panel = panel(help_text)
    paused_panel = panel("PAUSED / SPACE resume / A auto fireworks / H help / ESC exit")
    auto_panels = {True: panel("A / AUTO FIREWORKS ON"), False: panel("A / AUTO FIREWORKS OFF / click to launch")}
    snow_panels = {i / 4: panel(f"SNOW {i}/10 / +/- to change / larger flakes at high levels") for i in range(11)}
    firework_panels = {i: panel(f"FIREWORKS {i}/5 / [ less / ] more / A auto on/off") for i in range(1, 6)}
    status_overlay = None
    status_until = 0.0
    if not args.headless:
        display.activate()
    started = previous = time.perf_counter()
    frame_times, render_times, present_times = [], [], []
    slow_frames = []
    while running:
        # Fixed time steps make exported frames reproducible.
        if not args.frames:
            clock.tick(60)
        now = time.perf_counter()
        elapsed = now - previous
        previous = now
        dt = 1 / 60 if args.frames else min(elapsed, 0.1)
        render_start = time.perf_counter()
        events = pg.event.get()
        for event in events:
            if event.type in (pg.QUIT, pg.WINDOWCLOSE):
                running = False
            elif event.type == pg.KEYDOWN:
                key = control_key(event)
                if getattr(event, "repeat", False) and key in (pg.K_a, pg.K_h, pg.K_r, pg.K_f):
                    continue
                if key == pg.K_ESCAPE:
                    running = False
                elif getattr(event, "mod", 0) & (pg.KMOD_CTRL | pg.KMOD_GUI) and key in (
                    pg.K_PLUS, pg.K_EQUALS, pg.K_KP_PLUS, pg.K_MINUS, pg.K_KP_MINUS, pg.K_0, pg.K_KP_0
                ):
                    if key in (pg.K_0, pg.K_KP_0):
                        width, height = display.reset_window_size()
                    else:
                        increase = key in (pg.K_PLUS, pg.K_EQUALS, pg.K_KP_PLUS)
                        width, height = display.resize_window(1.15 if increase else 1 / 1.15)
                    status_overlay = panel(f"WINDOW {width} x {height} / Ctrl/Cmd +/- size / Ctrl/Cmd 0 reset")
                    status_until = now + 2.5
                elif key == pg.K_SPACE:
                    paused = not paused
                elif key == pg.K_h:
                    help_visible = not help_visible
                elif key == pg.K_r:
                    scene.restart()
                elif key == pg.K_a:
                    scene.toggle_fireworks()
                    status_overlay = auto_panels[scene.auto_fireworks]
                    status_until = now + 2.5
                elif key == pg.K_f and not args.headless:
                    display.toggle_fullscreen()
                elif key in (pg.K_PLUS, pg.K_EQUALS, pg.K_KP_PLUS, pg.K_UP):
                    scene.set_snow(scene.snow_level + 0.25)
                    status_overlay = snow_panels[scene.snow_level]
                    status_until = now + 2.5
                elif key in (pg.K_MINUS, pg.K_KP_MINUS, pg.K_DOWN):
                    scene.set_snow(scene.snow_level - 0.25)
                    status_overlay = snow_panels[scene.snow_level]
                    status_until = now + 2.5
                elif key in (pg.K_LEFTBRACKET, pg.K_RIGHTBRACKET):
                    scene.change_fireworks(1 if key == pg.K_RIGHTBRACKET else -1)
                    status_overlay = firework_panels[scene.firework_level]
                    status_until = now + 2.5
            elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1 and not paused:
                if display.rect.collidepoint(event.pos):
                    x = (event.pos[0] - display.rect.x) * W / display.rect.width
                    y = (event.pos[1] - display.rect.y) * H / display.rect.height
                    scene.burst(x, y, launch=False)
        events_end = time.perf_counter()
        if not paused:
            scene.update(dt)
        scene.draw(canvas)
        overlay = paused_panel if paused else help_panel if help_visible else status_overlay if now < status_until else None
        if overlay:
            canvas.blit(overlay, ((W - overlay.get_width()) // 2, H - 48))
        present_start = time.perf_counter()
        display.present(canvas)
        if args.benchmark:
            render_ms = (present_start - render_start) * 1000
            present_ms = (time.perf_counter() - present_start) * 1000
            frame_times.append(elapsed * 1000)
            render_times.append(render_ms)
            present_times.append(present_ms)
            if (elapsed > 1 / 30 or render_ms > 20) and len(slow_frames) < 100:
                slow_frames.append({"frame": frame, "scene_time": round(scene.time, 3),
                                    "frame_ms": round(elapsed * 1000, 3), "render_ms": round(render_ms, 3),
                                    "events_ms": round((events_end - render_start) * 1000, 3),
                                    "present_ms": round(present_ms, 3),
                                    "events": [pg.event.event_name(event.type) for event in events]})
        frame += 1
        if args.frames and frame >= args.frames:
            running = False
        if args.benchmark and time.perf_counter() - started >= args.benchmark:
            running = False
    if args.screenshot:
        display.screenshot(args.screenshot, canvas)
    if args.benchmark:
        import json
        duration = time.perf_counter() - started
        print(json.dumps({"backend": display.backend, "frames": frame,
                          "seconds": round(duration, 3), "fps": round(frame / duration, 2),
                          "window_size": display.size, "scene_size": [W, H],
                          "startup_display": display_index,
                          "startup_bounds": list(startup_bounds) if startup_bounds is not None else None,
                          "window_position": display.window.position if display.window else pg.display.get_window_position(),
                          "snow": scene.snow_level, "firework_level": scene.firework_level,
                          "frame": timing_summary(frame_times), "render": timing_summary(render_times),
                          "present": timing_summary(present_times), "slow_frames": slow_frames}, ensure_ascii=False))
    display.close()
    pg.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())

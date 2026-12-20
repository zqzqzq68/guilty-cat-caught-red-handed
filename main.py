#!/usr/bin/env python3
"""Caught Red-Handed: The Guilty Cat.

A deterministic, standard-library-only cartoon renderer. It paints one
1024x1024 PNG: an orange cat with airplane ears and enormous sideways
eyes sits on a kitchen counter beside a mug it definitely did not knock
over, one paw raised in protest, the other stained with coffee, a trail
of brown paw prints leading straight back to the culprit.
"""

import math
import os
import struct
import zlib

W = 1024
H = 1024
BUF = bytearray(W * H * 3)

# Palette: warm kitchen cream, tabby orange, coffee brown, teal accents.
CREAM = (250, 238, 214)
WALL_TOP = (253, 243, 222)
WALL_BOT = (243, 214, 170)
WOOD = (176, 116, 66)
WOOD_DARK = (140, 86, 44)
WOOD_LINE = (120, 70, 36)
ORANGE = (238, 138, 52)
ORANGE_DARK = (205, 102, 34)
ORANGE_DEEP = (168, 76, 26)
CAT_CREAM = (255, 232, 196)
PINK = (244, 150, 150)
PINK_DEEP = (226, 106, 118)
INK = (52, 34, 26)
WHITE = (255, 252, 246)
COFFEE = (92, 52, 28)
COFFEE_DARK = (62, 34, 18)
COFFEE_LITE = (150, 94, 52)
TEAL = (38, 138, 140)
TEAL_DARK = (26, 104, 108)
RED = (205, 58, 48)
RED_DARK = (164, 40, 34)
GOLD = (246, 190, 64)
SKY = (168, 216, 238)
LEAF = (86, 160, 92)
SWEAT = (110, 190, 232)


def blend(dst, src, alpha):
    return tuple(int(d + (s - d) * alpha) for d, s in zip(dst, src))


def put(x, y, color, alpha=1.0):
    if 0 <= x < W and 0 <= y < H:
        i = (y * W + x) * 3
        if alpha >= 1.0:
            BUF[i:i + 3] = bytes(color)
        else:
            old = (BUF[i], BUF[i + 1], BUF[i + 2])
            BUF[i:i + 3] = bytes(blend(old, color, alpha))


def span(y, x0, x1, color, alpha=1.0):
    """Fill one horizontal run, clipped to the canvas."""
    if y < 0 or y >= H:
        return
    x0 = max(0, int(math.ceil(x0)))
    x1 = min(W - 1, int(math.floor(x1)))
    if x1 < x0:
        return
    if alpha >= 1.0:
        row = bytes(color) * (x1 - x0 + 1)
        i = (y * W + x0) * 3
        BUF[i:i + len(row)] = row
    else:
        for x in range(x0, x1 + 1):
            put(x, y, color, alpha)


def rect(x0, y0, x1, y1, color, alpha=1.0):
    for y in range(int(y0), int(y1) + 1):
        span(y, x0, x1, color, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=1.0):
    for y in range(int(cy - ry), int(cy + ry) + 1):
        t = (y - cy) / ry
        if abs(t) > 1.0:
            continue
        dx = rx * math.sqrt(1.0 - t * t)
        span(y, cx - dx, cx + dx, color, alpha)


def ring(cx, cy, rx, ry, width, color, a0=0.0, a1=360.0, alpha=1.0):
    """Elliptical arc band between angles a0..a1 degrees (0 = right, CCW
    in math terms but screen y grows downward, so 90 = bottom)."""
    x_lo = int(cx - rx - width)
    x_hi = int(cx + rx + width)
    y_lo = int(cy - ry - width)
    y_hi = int(cy + ry + width)
    for y in range(y_lo, y_hi + 1):
        for x in range(x_lo, x_hi + 1):
            nx = (x - cx) / rx
            ny = (y - cy) / ry
            d = math.sqrt(nx * nx + ny * ny)
            if abs(d - 1.0) * min(rx, ry) > width / 2.0:
                continue
            ang = math.degrees(math.atan2(ny, nx)) % 360.0
            if a0 <= a1:
                inside = a0 <= ang <= a1
            else:
                inside = ang >= a0 or ang <= a1
            if inside:
                put(x, y, color, alpha)


def polygon(points, color, alpha=1.0):
    ys = [p[1] for p in points]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        nodes = []
        n = len(points)
        for i in range(n):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            span(y, nodes[i], nodes[i + 1], color, alpha)


def capsule(x1, y1, x2, y2, radius, color, alpha=1.0):
    """Thick round-capped line segment."""
    x_lo = int(min(x1, x2) - radius - 1)
    x_hi = int(max(x1, x2) + radius + 1)
    y_lo = int(min(y1, y2) - radius - 1)
    y_hi = int(max(y1, y2) + radius + 1)
    dx = x2 - x1
    dy = y2 - y1
    length2 = dx * dx + dy * dy or 1.0
    for y in range(y_lo, y_hi + 1):
        for x in range(x_lo, x_hi + 1):
            t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / length2))
            px = x1 + t * dx
            py = y1 + t * dy
            if (x - px) ** 2 + (y - py) ** 2 <= radius * radius:
                put(x, y, color, alpha)


def curve(points, radius, color, alpha=1.0):
    """Smooth polyline through control points (Catmull-Rom sampling)."""
    pts = [points[0]] + list(points) + [points[-1]]
    samples = []
    for i in range(len(pts) - 3):
        p0, p1, p2, p3 = pts[i:i + 4]
        for step in range(24):
            t = step / 24.0
            t2 = t * t
            t3 = t2 * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t
                       + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                       + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t
                       + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                       + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            samples.append((x, y))
    samples.append(points[-1])
    for (x1, y1), (x2, y2) in zip(samples, samples[1:]):
        capsule(x1, y1, x2, y2, radius, color, alpha)


def outlined_ellipse(cx, cy, rx, ry, fill, outline=INK, edge=5):
    ellipse(cx, cy, rx + edge, ry + edge, outline)
    ellipse(cx, cy, rx, ry, fill)


def outlined_polygon(points, fill, outline=INK, edge=5):
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    grown = []
    for x, y in points:
        vx, vy = x - cx, y - cy
        d = math.hypot(vx, vy) or 1.0
        grown.append((x + vx / d * edge, y + vy / d * edge))
    polygon(grown, outline)
    polygon(points, fill)


# Tiny 5x7 bitmap font for the caption and the wall sign.
FONT = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11100", "10010", "10001", "10001", "10001", "10010", "11100"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "!": ("00100", "00100", "00100", "00100", "00100", "00000", "00100"),
    ".": ("00000", "00000", "00000", "00000", "00000", "00000", "00100"),
    " ": ("00000",) * 7,
}


def text_width(text, scale):
    return len(text) * 6 * scale - scale


def draw_text(text, cx, y, scale, color):
    x = cx - text_width(text, scale) // 2
    for ch in text:
        glyph = FONT.get(ch, FONT[" "])
        for row_i, row in enumerate(glyph):
            for col_i, bit in enumerate(row):
                if bit == "1":
                    rect(x + col_i * scale, y + row_i * scale,
                         x + (col_i + 1) * scale - 1,
                         y + (row_i + 1) * scale - 1, color)
        x += 6 * scale


def paw_print(cx, cy, size, color, alpha=1.0, tilt=0.0):
    """One incriminating coffee paw print."""
    ellipse(cx, cy, size, size * 0.82, color, alpha)
    for dx, dy in ((-1.05, -0.95), (-0.38, -1.25), (0.38, -1.25), (1.05, -0.95)):
        rx = dx * math.cos(tilt) - dy * math.sin(tilt)
        ry = dx * math.sin(tilt) + dy * math.cos(tilt)
        ellipse(cx + rx * size, cy + ry * size, size * 0.34, size * 0.44,
                color, alpha)


def sweat_drop(cx, cy, size):
    polygon([(cx, cy - size * 1.7), (cx - size * 0.72, cy + size * 0.35),
             (cx + size * 0.72, cy + size * 0.35)], SWEAT)
    ellipse(cx, cy + size * 0.4, size * 0.72, size * 0.72, SWEAT)
    ellipse(cx - size * 0.25, cy + size * 0.25, size * 0.2, size * 0.32, WHITE, 0.85)


def background():
    # Wall gradient.
    for y in range(0, 700):
        t = y / 700.0
        span(y, 0, W - 1, blend(WALL_TOP, WALL_BOT, t))
    # Counter top and its front edge.
    rect(0, 700, W - 1, 946, WOOD)
    rect(0, 700, W - 1, 716, blend(WOOD, WHITE, 0.22))
    rect(0, 928, W - 1, 946, WOOD_DARK)
    for y in (762, 826, 890):
        rect(0, y, W - 1, y + 4, WOOD_LINE, 0.55)
    for x, y, ln in ((90, 735, 150), (640, 738, 210), (210, 798, 180),
                     (760, 800, 170), (120, 862, 220), (700, 866, 150)):
        capsule(x, y, x + ln, y, 3, WOOD_LINE, 0.4)

    # Window, top left, morning sun doing its best to look innocent too.
    rect(56, 52, 300, 316, WHITE)
    rect(56, 52, 300, 316, INK, 0.0)
    rect(72, 68, 284, 300, SKY)
    ellipse(238, 118, 34, 34, GOLD)
    ellipse(238, 118, 44, 44, GOLD, 0.25)
    for cx, cy, rx in ((128, 128, 44), (168, 116, 36), (110, 238, 40), (150, 228, 30)):
        ellipse(cx, cy, rx, rx * 0.42, WHITE, 0.92)
    rect(172, 68, 184, 300, WHITE)
    rect(72, 176, 284, 188, WHITE)
    polygon([(56, 316), (300, 316), (322, 340), (34, 340)], WHITE)
    # A small plant on the sill, still upright. For now.
    polygon([(104, 316), (150, 316), (142, 282), (112, 282)], RED)
    for dx, dy in ((-18, -34), (0, -48), (18, -34), (-8, -22), (10, -24)):
        ellipse(127 + dx, 282 + dy, 13, 20, LEAF)

    # Crooked picture frame, top right: a fish, also looking away.
    frame = [(742, 66), (958, 92), (942, 262), (726, 236)]
    outlined_polygon(frame, (255, 246, 226), WOOD_DARK, 7)
    ellipse(834, 162, 62, 34, TEAL)
    polygon([(888, 162), (922, 132), (922, 192)], TEAL_DARK)
    ellipse(806, 152, 7, 7, WHITE)
    ellipse(808, 152, 3.5, 3.5, INK)
    ring(852, 164, 26, 24, 5, TEAL_DARK, 250, 110)
    for cx, cy in ((776, 112), (796, 96), (884, 116)):
        ellipse(cx, cy, 8, 8, SKY, 0.8)

    # The house rule, hanging slightly crooked after the incident.
    sign = [(356, 58), (676, 44), (682, 138), (362, 152)]
    outlined_polygon(sign, WHITE, INK, 5)
    draw_text("NO CATS", 517, 66, 5, RED_DARK)
    draw_text("ON COUNTER!", 517, 108, 4, INK)
    capsule(392, 56, 430, 22, 3, INK)
    capsule(642, 46, 606, 18, 3, INK)
    ellipse(518, 20, 8, 8, INK)


def spill_and_mug():
    # The coffee puddle: a wide glossy blob reaching toward the viewer.
    ellipse(712, 888, 238, 56, COFFEE_DARK, 0.35)
    ellipse(712, 880, 238, 56, COFFEE)
    ellipse(560, 902, 118, 38, COFFEE)
    ellipse(846, 902, 128, 40, COFFEE)
    ellipse(690, 866, 150, 34, COFFEE_LITE, 0.55)
    ellipse(612, 892, 62, 14, WHITE, 0.28)
    ellipse(800, 884, 44, 10, WHITE, 0.22)
    # Drips and splash droplets flung across the counter.
    for cx, cy, r in ((512, 856, 12), (486, 884, 8), (932, 852, 11),
                      (958, 888, 7), (664, 822, 9), (604, 838, 6),
                      (884, 826, 7), (540, 922, 9), (906, 926, 10)):
        ellipse(cx, cy, r, r * 0.62, COFFEE)
    # Paw prints: from the puddle, in a neat line, to one specific cat.
    paw_print(566, 928, 14, COFFEE_DARK, 0.9, tilt=0.5)
    paw_print(486, 934, 13, COFFEE_DARK, 0.75, tilt=0.9)
    paw_print(412, 928, 12, COFFEE_DARK, 0.6, tilt=0.4)

    # Spoon, sugar cubes and beans scattered by the blast.
    capsule(846, 922, 928, 884, 7, (196, 200, 206))
    outlined_ellipse(838, 926, 30, 17, (220, 224, 230), (150, 156, 164), 3)
    for x, y in ((636, 900), (672, 916)):
        outlined_polygon([(x, y), (x + 30, y - 8), (x + 36, y + 20), (x + 6, y + 28)],
                         WHITE, (190, 180, 164), 3)
    for cx, cy in ((470, 876), (948, 812), (650, 928)):
        ellipse(cx, cy, 17, 12, COFFEE_DARK)
        curve([(cx - 13, cy - 4), (cx, cy + 3), (cx + 13, cy - 4)], 3, COFFEE_LITE)

    # The mug itself, on its side, mouth toward the cat. Red, naturally.
    ellipse(786, 852, 150, 30, COFFEE_DARK, 0.3)
    # Handle first so the body overlaps its roots.
    ring(912, 776, 54, 68, 26, RED_DARK, 292, 138)
    ring(912, 776, 54, 68, 17, RED, 292, 138)
    body = [(700, 700), (884, 724), (892, 846), (708, 852)]
    outlined_polygon(body, RED, RED_DARK, 6)
    # Glossy highlight down the mug's flank.
    polygon([(742, 714), (786, 720), (788, 840), (748, 842)], WHITE, 0.28)
    # A white paw emblem on the mug, for maximum irony.
    paw_print(828, 792, 26, WHITE, 0.95)
    # The open mouth: rim, dark coffee inside, one last drip escaping.
    outlined_ellipse(702, 776, 40, 78, RED_DARK, INK, 5)
    ellipse(702, 776, 30, 66, COFFEE_DARK)
    ellipse(694, 742, 16, 30, COFFEE_LITE, 0.8)
    capsule(678, 838, 664, 872, 8, COFFEE)
    ellipse(663, 880, 10, 13, COFFEE)
    # Steam curls rising from the wreckage.
    for x0 in (716, 790, 856):
        curve([(x0, 688), (x0 - 18, 648), (x0 + 16, 612), (x0 - 8, 572)],
              7, WHITE, 0.55)


def cat_tail():
    # Puffed tail curling up behind the body, stripes and all.
    curve([(592, 830), (716, 824), (782, 736), (766, 624), (700, 566)],
          40, ORANGE_DEEP)
    curve([(592, 830), (716, 824), (782, 736), (766, 624), (700, 566)],
          32, ORANGE)
    for x, y in ((752, 776), (780, 688), (744, 600)):
        capsule(x - 26, y + 14, x + 24, y - 18, 11, ORANGE_DARK)
    ellipse(698, 564, 36, 32, ORANGE)
    capsule(676, 548, 720, 580, 10, ORANGE_DARK)


def cat_body():
    ellipse(438, 902, 252, 40, COFFEE_DARK, 0.28)
    # Haunches and torso.
    outlined_ellipse(292, 806, 96, 118, ORANGE, ORANGE_DEEP, 5)
    outlined_ellipse(584, 806, 96, 118, ORANGE, ORANGE_DEEP, 5)
    outlined_ellipse(438, 712, 188, 216, ORANGE, ORANGE_DEEP, 6)
    ellipse(438, 764, 118, 152, CAT_CREAM)
    # Tabby stripes on the shoulders.
    for x, y, dx in ((300, 640, -34), (322, 700, -40), (576, 640, 34), (554, 700, 40)):
        capsule(x, y, x + dx, y + 26, 10, ORANGE_DARK)
    # Feet planted wide, toes splayed.
    for cx in (322, 554):
        outlined_ellipse(cx, 902, 74, 36, ORANGE, ORANGE_DEEP, 5)
        for dx in (-38, -13, 13, 38):
            capsule(cx + dx, 878, cx + dx, 900, 4, ORANGE_DEEP)
    # Raised left arm: the universal sign for "not me".
    capsule(312, 648, 214, 492, 44, ORANGE_DEEP)
    capsule(312, 648, 214, 492, 36, ORANGE)
    outlined_ellipse(204, 462, 56, 64, ORANGE, ORANGE_DEEP, 5)
    ellipse(204, 478, 27, 24, PINK)
    for dx, dy in ((-36, -34), (-13, -46), (13, -46), (36, -34)):
        ellipse(204 + dx, 462 + dy, 12, 16, PINK)
    # Motion arcs around the waving paw.
    ring(204, 462, 92, 100, 7, INK, 150, 235, 0.65)
    ring(204, 462, 122, 132, 7, INK, 160, 225, 0.4)
    # Right arm pressed down into the evidence.
    capsule(566, 656, 612, 838, 44, ORANGE_DEEP)
    capsule(566, 656, 612, 838, 36, ORANGE)
    outlined_ellipse(616, 862, 58, 40, ORANGE, ORANGE_DEEP, 5)
    # Coffee all over that paw. Red-handed, but make it espresso.
    ellipse(630, 866, 44, 30, COFFEE, 0.92)
    ellipse(598, 846, 24, 18, COFFEE, 0.85)
    capsule(648, 888, 650, 916, 7, COFFEE)
    ellipse(651, 924, 9, 12, COFFEE)
    for dx in (-30, -6, 18):
        capsule(616 + dx, 836, 616 + dx, 856, 4, ORANGE_DEEP)


def stained_paw():
    """The right paw, redrawn over the puddle it is planted in."""
    capsule(588, 760, 612, 838, 40, ORANGE_DEEP)
    capsule(588, 760, 612, 838, 32, ORANGE)
    outlined_ellipse(616, 862, 58, 40, ORANGE, ORANGE_DEEP, 5)
    ellipse(630, 866, 44, 30, COFFEE, 0.92)
    ellipse(598, 846, 24, 18, COFFEE, 0.85)
    capsule(648, 888, 650, 916, 7, COFFEE)
    ellipse(651, 924, 9, 12, COFFEE)
    for dx in (-30, -6, 18):
        capsule(616 + dx, 836, 616 + dx, 856, 4, ORANGE_DEEP)


def cat_head():
    # Airplane ears: flattened sideways, the classic guilty silhouette.
    outlined_polygon([(322, 292), (138, 372), (300, 446)], ORANGE, ORANGE_DEEP, 6)
    outlined_polygon([(554, 292), (738, 372), (576, 446)], ORANGE, ORANGE_DEEP, 6)
    polygon([(300, 330), (196, 376), (298, 416)], PINK)
    polygon([(576, 330), (680, 376), (578, 416)], PINK)
    # Head and cheeks.
    outlined_ellipse(438, 430, 196, 178, ORANGE, ORANGE_DEEP, 6)
    ellipse(330, 520, 84, 62, ORANGE)
    ellipse(546, 520, 84, 62, ORANGE)
    # Forehead stripes.
    for x, ln in ((388, 52), (438, 64), (488, 52)):
        capsule(x, 268, x, 268 + ln, 11, ORANGE_DARK)
    for x, y, dx in ((282, 400, -34), (594, 400, 34)):
        capsule(x, y, x + dx, y + 16, 9, ORANGE_DARK)
    # Cream muzzle.
    ellipse(392, 538, 66, 48, CAT_CREAM)
    ellipse(484, 538, 66, 48, CAT_CREAM)
    ellipse(438, 566, 52, 36, CAT_CREAM)
    # Enormous eyes, pupils slid hard toward the mug.
    for cx in (362, 514):
        outlined_ellipse(cx, 436, 58, 74, WHITE, INK, 5)
        ellipse(cx + 26, 462, 27, 36, INK)
        ellipse(cx + 36, 446, 10, 13, WHITE)
        ellipse(cx + 16, 482, 6, 8, WHITE, 0.9)
        # Heavy upper lid pressing down.
        ring(cx, 436, 58, 74, 13, ORANGE_DARK, 195, 345)
    # Eyebrows raised to the ceiling.
    capsule(306, 336, 398, 314, 10, ORANGE_DEEP)
    capsule(478, 314, 570, 336, 10, ORANGE_DEEP)
    # Nose and a tiny open "o" of a mouth.
    polygon([(416, 512), (460, 512), (438, 536)], PINK_DEEP)
    capsule(438, 536, 438, 548, 4, INK)
    outlined_ellipse(438, 574, 21, 26, (122, 44, 44), INK, 4)
    ellipse(438, 588, 13, 10, PINK)
    # Blush, drooping whiskers, nervous sweat.
    ellipse(300, 512, 40, 22, PINK, 0.55)
    ellipse(576, 512, 40, 22, PINK, 0.55)
    for side in (-1, 1):
        for dy, bend in ((-14, 6), (6, 22), (26, 40)):
            x0 = 438 + side * 92
            curve([(x0, 528 + dy), (x0 + side * 84, 534 + dy + bend // 2),
                   (x0 + side * 158, 552 + dy + bend)], 4, INK, 0.75)
    sweat_drop(238, 452, 21)
    sweat_drop(652, 430, 17)
    sweat_drop(612, 330, 14)
    # Collar and bell: the suspect is, technically, a good boy.
    ring(438, 596, 128, 62, 20, TEAL, 18, 162)
    outlined_ellipse(438, 664, 27, 27, GOLD, ORANGE_DEEP, 4)
    capsule(418, 676, 458, 676, 4, ORANGE_DEEP)
    ellipse(438, 686, 6, 6, ORANGE_DEEP)


def caption():
    rect(0, 946, W - 1, H - 1, COFFEE_DARK)
    rect(0, 946, W - 1, 952, GOLD)
    draw_text("IT WAS LIKE THAT WHEN I GOT HERE", 512, 966, 5, CREAM)


def render():
    background()
    cat_tail()
    cat_body()
    # The spill and mug paint over the feet: the cat is standing in it.
    spill_and_mug()
    stained_paw()
    cat_head()
    caption()


def write_png(path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw.extend(BUF[y * stride:(y + 1) * stride])

    def chunk(kind, data):
        out = struct.pack(">I", len(data)) + kind + data
        out += struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        return out

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    render()
    try:
        os.makedirs("/output", exist_ok=True)
        path = "/output/entry.png"
        size = write_png(path)
    except OSError:
        path = os.path.join(os.getcwd(), "entry.png")
        size = write_png(path)
    print("wrote %s (%d bytes, %dx%d)" % (path, size, W, H))


if __name__ == "__main__":
    main()

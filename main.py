"""What cushion? - an editorial cartoon drawn from nothing but arithmetic.

Standard library only, no network, no input, no clock, no randomness: the same
bytes every run. Writes /output/entry.png (or the path given as argument 1).
"""
import math
import os
import struct
import sys
import zlib

SIZE = 1024
SUB = 4  # sub-scanlines per pixel row; horizontal coverage is exact

INK = (33, 24, 38)
WALL = (48, 139, 150)
GLOW = (92, 178, 178)
FLOOR = (28, 68, 88)
RED = (214, 62, 56)
RED_DARK = (164, 38, 48)
RED_LIGHT = (238, 98, 80)
BLUE = (52, 84, 190)
BLUE_DARK = (34, 54, 136)
BLUE_LIGHT = (116, 150, 236)
GOLD = (246, 176, 62)
GOLD_DARK = (228, 144, 44)
GOLD_LIGHT = (255, 214, 130)
WHITE = (255, 255, 252)
SHADE = (196, 214, 228)
PAPER = (255, 246, 224)
BROWN = (110, 58, 28)

canvas = bytearray(bytes(WALL) * (SIZE * SIZE))


# ---------------------------------------------------------------- rasteriser
def fill(polys, color):
    """Anti-aliased non-zero fill of the union of the given polygons."""
    rows = {}
    for poly in polys:
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1]))
        if area < 0:
            poly = poly[::-1]
        for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
            if y0 == y1:
                continue
            wind = 1
            if y0 > y1:
                x0, y0, x1, y1, wind = x1, y1, x0, y0, -1
            first = max(0, math.ceil(y0 * SUB - 0.5))
            last = min(SIZE * SUB - 1, math.ceil(y1 * SUB - 0.5) - 1)
            slope = (x1 - x0) / (y1 - y0)
            for s in range(first, last + 1):
                x = x0 + ((s + 0.5) / SUB - y0) * slope
                rows.setdefault(s, []).append((min(max(x, 0.0), float(SIZE)), wind))
    for y in sorted({s // SUB for s in rows}):
        delta = {}
        for s in range(y * SUB, y * SUB + SUB):
            wind = 0
            for x, w in sorted(rows.get(s, ())):
                before, wind = wind, wind + w
                if before == 0 or wind == 0:
                    sign = (1 if before == 0 else -1) / SUB
                    i = int(x)
                    f = x - i
                    delta[i] = delta.get(i, 0.0) + sign * (1 - f)
                    delta[i + 1] = delta.get(i + 1, 0.0) + sign * f
        xs = sorted(delta)
        cover = 0.0
        for a, b in zip(xs, xs[1:]):
            cover += delta[a]
            b = min(b, SIZE)
            if cover < 0.004 or a >= b:
                continue
            p = (y * SIZE + a) * 3
            if cover > 0.996:
                canvas[p:p + (b - a) * 3] = bytes(color) * (b - a)
            else:
                for q in range(p, p + (b - a) * 3, 3):
                    for c in range(3):
                        canvas[q + c] = round(canvas[q + c] + (color[c] - canvas[q + c]) * cover)


def ellipse(cx, cy, rx, ry=None, turn=0.0):
    ry = rx if ry is None else ry
    n = max(14, int(5 * math.sqrt(max(rx, ry))))
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    out = []
    for i in range(n):
        t = 2 * math.pi * i / n
        x, y = rx * math.cos(t), ry * math.sin(t)
        out.append((cx + x * c - y * s, cy + x * s + y * c))
    return out


def curve(pts, closed=False, steps=10):
    """Catmull-Rom spline through the points."""
    n = len(pts)
    out = []
    for i in range(n if closed else n - 1):
        if closed:
            p = [pts[(i + k) % n] for k in (-1, 0, 1, 2)]
        else:
            p = [pts[min(max(i + k, 0), n - 1)] for k in (-1, 0, 1, 2)]
        for j in range(steps):
            t = j / steps
            out.append(tuple(
                0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                       + (3 * b - a - 3 * c + d) * t ** 3)
                for a, b, c, d in zip(*p)))
    if not closed:
        out.append(pts[-1])
    return out


def stroke(pts, width, color=INK, closed=False, taper=False):
    """Round-jointed line; with taper it swells in the middle like a brush."""
    if closed:
        pts = pts + pts[:1]
    n = len(pts) - 1
    half = [width / 2 * (0.3 + 0.7 * math.sin(math.pi * i / n) if taper else 1)
            for i in range(n + 1)]
    polys = [ellipse(x, y, h) for (x, y), h in zip(pts, half)]
    for (x0, y0), (x1, y1), h0, h1 in zip(pts, pts[1:], half, half[1:]):
        d = math.hypot(x1 - x0, y1 - y0)
        if d:
            nx, ny = (y0 - y1) / d, (x1 - x0) / d
            polys.append([(x0 + nx * h0, y0 + ny * h0), (x1 + nx * h1, y1 + ny * h1),
                          (x1 - nx * h1, y1 - ny * h1), (x0 - nx * h0, y0 - ny * h0)])
    fill(polys, color)


def shape(poly, color, line=8):
    fill([poly], color)
    if line:
        stroke(poly, line, closed=True)


def rounded(x0, y0, x1, y1, r):
    out = []
    for cx, cy, a in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                      (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(9):
            t = math.radians(a + i * 11.25)
            out.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    return out


def cloud(puffs, line=6):
    """Stuffing: ink silhouette, cool shadow, then white pushed to the light."""
    fill([ellipse(x, y, r + line) for x, y, r in puffs], INK)
    fill([ellipse(x, y, r) for x, y, r in puffs], SHADE)
    fill([ellipse(x - r * 0.08, y - r * 0.16, r * 0.86) for x, y, r in puffs], WHITE)


def fur(tips, bulge=0.1):
    """Closed outline (clockwise) of locks: each side bows outwards a little."""
    out = []
    for (x0, y0), (x1, y1) in zip(tips, tips[1:] + tips[:1]):
        dx, dy = x1 - x0, y1 - y0
        for i in range(8):
            t = i / 8
            k = 4 * t * (1 - t) * bulge
            out.append((x0 + dx * t + dy * k, y0 + dy * t - dx * k))
    return out


LUMPS = (
    ((0, 0, 1.0), (1.0, 0.1, 0.62), (-0.85, 0.5, 0.6), (0.3, -0.85, 0.55), (0.35, 0.8, 0.5)),
    ((0, 0, 0.9), (0.9, -0.45, 0.7), (-0.95, 0.1, 0.5), (-0.2, 0.8, 0.62), (1.6, -0.9, 0.34)),
    ((0, 0, 0.8), (-0.8, -0.5, 0.66), (0.75, 0.5, 0.7), (1.4, 0.9, 0.36), (-1.45, -0.9, 0.3)),
)


def tuft(x, y, r, kind=0, turn=0):
    """A torn lump of stuffing, lopsided so it never reads as a sky cloud."""
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))

    def put(u, v):
        return x + r * (u * c - v * s), y + r * (u * s + v * c)

    cloud([put(u, v) + (r * k,) for u, v, k in LUMPS[kind]], 5)


# --------------------------------------------------------------------- scene
def room():
    fill([ellipse(512, 330, 335)], GLOW)
    fill([[(0, 790), (1024, 790), (1024, 1024), (0, 1024)]], FLOOR)
    stroke([(-10, 790), (1034, 790)], 7)


def sofa():
    for x in (120, 904):
        shape([(x - 24, 800), (x + 24, 800), (x + 14, 858), (x - 14, 858)], BROWN)
    shape(rounded(92, 372, 932, 760, 70), RED_DARK, 10)
    shape(rounded(112, 392, 505, 700, 50), RED, 8)
    shape(rounded(519, 392, 912, 700, 50), RED, 8)
    for x in (215, 809):
        stroke(curve([(x - 26, 500), (x, 508), (x + 26, 500)]), 6, RED_DARK)
        fill([ellipse(x, 506, 11)], INK)
        fill([ellipse(x - 1, 504, 7)], RED_LIGHT)
    shape(rounded(100, 715, 924, 826, 22), RED_DARK, 10)
    for x0, x1 in ((158, 342), (682, 866)):
        shape(rounded(x0, 622, x1, 740, 34), BLUE, 9)
        stroke(curve([(x0 + 30, 648), ((x0 + x1) / 2, 641), (x1 - 34, 648)]), 9, BLUE_LIGHT, taper=True)
    for x0, x1 in ((38, 168), (856, 986)):
        shape(rounded(x0, 520, x1, 832, 60), RED, 10)
        stroke(curve([(x0 + 28, 600), (x0 + 36, 560), ((x0 + x1) / 2, 546)]), 9, RED_LIGHT, taper=True)


def cushion_back():
    """Far side of the blast: stuffing welling up behind the dog."""
    cloud([(342, 620, 46), (386, 590, 42), (640, 590, 42), (684, 622, 46), (296, 664, 42), (730, 664, 42),
           (262, 702, 30), (764, 702, 30), (340, 680, 50), (690, 680, 50)])


def spring():
    coil = []
    for i in range(121):
        t = i / 120
        a = t * 5 * 2 * math.pi
        coil.append((296 - 62 * t + 27 * math.cos(a), 650 - 170 * t + 10 * math.sin(a)))
    stroke(coil, 17)
    stroke(coil, 7, SHADE)
    tuft(230, 462, 22, 1, 10)


def cushion_front():
    """Near side: what is left of the front panel."""
    shape([(318, 716), (706, 716), (712, 796), (690, 828), (334, 828), (312, 796)], BLUE, 9)


def flaps():
    """Torn cover peeled outwards, pale lining showing, seam threads snapped."""
    for m in (1, -1):
        def at(pts):
            return [(512 + m * (x - 512), y) for x, y in pts]

        shape(at([(300, 800), (290, 756), (232, 722), (278, 716), (254, 664), (312, 698), (326, 654),
                  (354, 706), (396, 694), (394, 738), (436, 756), (412, 780), (438, 812), (420, 830),
                  (334, 830), (310, 822)]), BLUE, 9)
        fill([at([(296, 746), (262, 726), (292, 724), (276, 690), (316, 714), (328, 682), (348, 722),
                  (382, 712), (382, 744), (412, 758), (388, 768), (340, 750)])], BLUE_LIGHT)
        for x, y in ((386, 786), (398, 808)):
            stroke(at([(x, y), (x + 36, y - 8)]), 5, PAPER)
        stroke(at(curve([(326, 656), (318, 638), (330, 624), (322, 610)])), 5, BLUE_DARK)


def fluff_front():
    cloud([(334, 690, 38), (374, 712, 40), (418, 736, 38), (462, 744, 38), (512, 752, 42), (562, 744, 38),
           (606, 736, 38), (650, 712, 40), (690, 690, 38),
           (486, 796, 40), (540, 796, 40), (512, 832, 44), (458, 848, 40), (568, 848, 42),
           (404, 866, 36), (622, 864, 38), (510, 870, 44), (352, 880, 28), (674, 880, 30)])
    for pts in ([(396, 722), (416, 708), (438, 718)], [(474, 766), (494, 752), (516, 764)],
                [(438, 846), (458, 832), (480, 844)], [(552, 842), (574, 830), (596, 844)],
                [(492, 806), (510, 794), (528, 806)], [(318, 682), (334, 670), (352, 680)],
                [(672, 680), (690, 668), (708, 680)]):
        stroke(curve(pts), 6, SHADE, taper=True)


def tail():
    """Up like a flag: long feathering on the outer edge."""
    shape(fur([(640, 640), (640, 560), (676, 500), (690, 430), (734, 372), (772, 352), (766, 386), (806, 392),
               (784, 424), (822, 446), (790, 468), (818, 504), (780, 514), (796, 556), (752, 556),
               (750, 598), (710, 600), (700, 650)]), GOLD_DARK, 9)
    stroke(curve([(690, 560), (728, 500), (746, 430)]), 8, GOLD, taper=True)


def body():
    shape(fur([(594, 384), (634, 446), (620, 448), (656, 512), (640, 514), (676, 584), (662, 588), (700, 660),
               (700, 750), (512, 780), (324, 750), (324, 660), (362, 588), (348, 584), (384, 514), (368, 512),
               (404, 448), (390, 446), (430, 384)], 0.08), GOLD, 10)
    for side in (-1, 1):
        stroke(curve([(512 + side * 92, 720), (512 + side * 88, 660), (512 + side * 122, 612),
                      (512 + side * 160, 622)]), 8, taper=True)
    # proud chest ruff
    shape(fur([(610, 384), (628, 462), (600, 456), (614, 516), (580, 504), (580, 566), (548, 546), (516, 616),
               (484, 546), (450, 566), (448, 504), (412, 516), (424, 456), (398, 462), (414, 384)], 0.12),
          GOLD_LIGHT, 7)


def legs():
    # planted foreleg
    shape(curve([(544, 560), (610, 540), (618, 620), (608, 690), (632, 728), (616, 758), (570, 764),
                 (528, 754), (522, 722), (546, 690), (540, 620)], True), GOLD, 9)
    for x in (562, 590):
        stroke([(x, 736), (x, 758)], 6)
    # the other paw, hand on heart
    arm = curve([(392, 474), (362, 560), (384, 626), (438, 628), (500, 576), (538, 540),
                 (536, 494), (496, 482), (458, 512), (424, 548), (430, 490)], True)
    shape(arm, GOLD, 9)
    stroke(curve([(508, 494), (520, 500), (526, 510)]), 6)
    stroke(curve([(498, 510), (510, 516), (516, 528)]), 6)


def head():
    turn = math.radians(-6)
    ca, sa = math.cos(turn), math.sin(turn)

    def at(pts):
        return [(512 + (x - 512) * ca - (y - 390) * sa, 390 + (x - 512) * sa + (y - 390) * ca)
                for x, y in pts]

    def mirror(pts):
        return pts + [(1024 - x, y) for x, y in pts[::-1]]

    crown = curve([(384, 262), (398, 192), (444, 148), (512, 134), (580, 148), (626, 192), (640, 262)])
    cheeks = fur([(640, 262), (660, 330), (636, 324), (640, 372), (610, 362), (596, 400), (512, 420),
                  (428, 400), (414, 362), (384, 372), (388, 324), (364, 330), (384, 262)], 0.1)[:-8]
    shape(at(crown + cheeks), GOLD, 10)
    # ears
    ear = fur([(598, 160), (662, 184), (706, 258), (724, 340), (700, 330), (702, 374), (676, 352),
               (664, 384), (646, 336), (636, 262)], 0.12)
    for pts in (ear, [(1024 - x, y) for x, y in ear]):
        shape(at(pts), GOLD_DARK, 10)
    # blaze and muzzle
    fill([at(curve([(512, 170), (534, 220), (540, 300), (484, 300), (490, 220)], True))], GOLD_LIGHT)
    muzzle = curve([(512, 284), (566, 300), (598, 346), (576, 392), (512, 410),
                    (448, 392), (426, 346), (458, 300)], True)
    fill([at(muzzle)], GOLD_LIGHT)
    # the evidence, still hanging from the corner of the mouth
    scrap = at([(566, 366), (604, 356), (640, 392), (628, 408), (646, 432), (616, 430),
                (606, 454), (586, 424), (570, 420)])
    shape(scrap, BLUE, 7)
    stroke(at(curve([(606, 452), (600, 470), (612, 484), (604, 500)])), 5, BLUE_DARK)
    # smug mouth
    stroke(at([(512, 334), (512, 360)]), 8)
    stroke(at(curve([(446, 350), (462, 372), (490, 376), (512, 360), (540, 378),
                     (576, 368), (598, 336)])), 9)
    stroke(at(curve([(588, 330), (600, 332), (607, 342)])), 7)
    # nose
    nose = at(curve([(474, 296), (512, 286), (550, 296), (544, 322), (512, 340), (480, 322)], True))
    fill([nose], INK)
    fill([at(ellipse(496, 302, 12, 6))], SHADE)
    # eyes: heavy lids, pupils sliding away from the question
    for x, lid in ((454, 250), (570, 246)):
        eye = ellipse(x, 252, 33, 32)
        fill([at(eye)], WHITE)
        fill([at(ellipse(x + 15, 252, 17, 21))], BROWN)
        fill([at(ellipse(x + 17, 252, 11, 15))], INK)
        fill([at(ellipse(x + 22, 258, 4.5))], WHITE)
        top = [p for p in eye if p[1] <= lid]
        top.sort()
        fill([at([(x - 36, lid)] + [(a, b - 3) for a, b in top] + [(x + 36, lid)])], GOLD)
        stroke(at(eye), 6, closed=True)
        stroke(at([(x - 37, lid + 1), (x + 37, lid - 1)]), 10)
    # one brow flat, one brow raised
    stroke(at(curve([(424, 208), (450, 198), (484, 210)])), 15, BROWN, taper=True)
    stroke(at(curve([(540, 188), (568, 168), (602, 192)])), 15, BROWN, taper=True)
    # a tuft of proof on the crown
    cloud([(x, y, r) for (x, y), r in zip(at([(512, 128), (480, 138), (546, 138), (502, 104), (532, 108)]),
                                          (25, 19, 20, 19, 16))], 6)


def drift():
    for x, y, r, kind, turn in (
            (92, 128, 22, 0, 20), (226, 218, 27, 1, 200), (322, 84, 16, 2, 30), (70, 372, 19, 1, 80),
            (716, 78, 20, 2, 110), (872, 158, 29, 0, 140), (952, 330, 20, 1, 300), (812, 300, 13, 2, 0),
            (102, 506, 25, 2, 10), (922, 508, 25, 0, 250), (206, 618, 20, 0, 70), (826, 620, 21, 1, 170),
            (104, 876, 26, 1, 180), (232, 872, 18, 2, 60), (806, 872, 22, 0, 30), (934, 880, 25, 2, 150)):
        tuft(x, y, r, kind, turn)
    for x, y, r in ((160, 60, 8), (286, 160, 7), (150, 300, 9), (262, 330, 8), (770, 200, 9), (960, 70, 8),
                    (880, 250, 7), (600, 50, 8), (430, 48, 9), (40, 236, 8), (180, 850, 8), (870, 850, 7)):
        cloud([(x, y, r), (x + r * 0.9, y - r * 0.4, r * 0.6)], 4)
    # cloth confetti
    for x, y, a in ((176, 138, 10), (262, 108, 50), (770, 130, 20), (940, 216, 65), (146, 226, 35),
                    (300, 890, 80), (738, 888, 15), (880, 392, 100), (172, 430, 10)):
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        shape([(x + u * c - v * s, y + u * s + v * c)
               for u, v in ((-18, -10), (2, -15), (19, -5), (6, 2), (10, 13), (-10, 10))], BLUE, 5)


GLYPHS = {
    "W": (40, [[(0, 0), (10, 44), (20, 12), (30, 44), (40, 0)]]),
    "H": (28, [[(0, 0), (0, 44)], [(28, 0), (28, 44)], [(0, 22), (28, 21)]]),
    "A": (32, [[(0, 44), (16, 0), (32, 44)], [(7, 29), (25, 29)]]),
    "T": (30, [[(0, 0), (30, 0)], [(15, 0), (15, 44)]]),
    "C": (30, [curve([(29, 7), (16, 0), (3, 9), (0, 23), (4, 37), (16, 44), (30, 37)])]),
    "U": (28, [curve([(0, 0), (0, 28), (5, 41), (14, 44), (23, 41), (28, 28), (28, 0)])]),
    "S": (26, [curve([(25, 6), (14, 0), (2, 6), (3, 17), (14, 22), (25, 29), (24, 40), (12, 44), (0, 38)])]),
    "I": (0, [[(0, 0), (0, 44)]]),
    "O": (34, [curve([(17, 0), (31, 8), (34, 23), (30, 37), (17, 44), (4, 37), (0, 23), (4, 8)], True) + [(17, 0)]]),
    "N": (29, [[(0, 44), (0, 0), (29, 44), (29, 0)]]),
    "?": (24, [curve([(0, 9), (8, 0), (21, 3), (23, 14), (12, 23), (11, 31)]), [(11, 43), (11, 44)]]),
    "<": (14, [[(5, 0), (1, 12)], [(17, 0), (13, 12)]]),
    ">": (14, [[(1, 0), (-3, 12)], [(13, 0), (9, 12)]]),
    " ": (16, []),
}


def caption(text):
    fill([[(0, 926), (1024, 926), (1024, 1024), (0, 1024)]], PAPER)
    stroke([(-10, 926), (1034, 926)], 9)
    gap = 15
    x = (SIZE - sum(GLYPHS[c][0] + gap for c in text) + gap) / 2
    for c in text:
        width, lines = GLYPHS[c]
        for line in lines:
            stroke([(x + u, 954 + v) for u, v in line], 9)
        x += width + gap


def png():
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    step = SIZE * 3
    raw = b"".join(b"\0" + bytes(canvas[y * step:(y + 1) * step]) for y in range(SIZE))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    room()
    sofa()
    drift()
    cushion_back()
    spring()
    tail()
    body()
    cushion_front()
    fluff_front()
    flaps()
    legs()
    head()
    caption("<WHAT CUSHION?>")
    target = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    with open(target, "wb") as f:
        f.write(png())


if __name__ == "__main__":
    main()

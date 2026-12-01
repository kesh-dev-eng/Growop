#!/usr/bin/env python3
"""Generates everything data-driven for GrowOps:
  - src/main/resources/items.yml              (plugin item definitions, with ItemsAdder ids)
  - src/main/resources/strains.yml            (the strains and their effects)
  - itemsadder/growops/configs/items.yml      (ItemsAdder pack config)
  - itemsadder/growops/models/item/*.json     (true 3D plant models for all stages & strains)
  - itemsadder/growops/textures/item/*.png    (optimized 128px plant atlases + 64px item icons)

Run from the project root:  python tools/generate_items.py
"""
import json
import math
import os
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NS = "growops"
S = 256       # icon drawing canvas
OUT = 64      # item icon output size
ATLAS = 128   # plant atlas output size (4 quadrants of 64x64)
K = 4         # supersample factor for plant atlases

# id, name, colour, grow min, water/min, yield (min,max), seeds (min,max), mutation (chance, strain),
# decay min, needs tent, base quality, effects
STRAINS = [
    ("blue_dream", "Blue Dream", "4F86F7", 25, 3.5, (4, 7), (0, 2), (0.06, "azure_haze"), 28, False, 62,
     ["NIGHT_VISION", "SLOW_FALLING", "REGENERATION"]),
    ("bubba_kush", "Bubba Kush", "6A3F8C", 28, 3.0, (5, 8), (0, 1), (0.05, "og_kush"), 30, False, 64,
     ["RESISTANCE", "SLOWNESS", "SATURATION"]),
    ("super_lemon_haze", "Super Lemon Haze", "D4E157", 22, 3.0, (3, 6), (0, 2), (0.07, "pineapple_express"), 24, False, 60,
     ["SPEED", "HASTE", "JUMP_BOOST"]),
    ("azure_haze", "Azure Haze", "26C6DA", 30, 4.0, (3, 6), (0, 1), (0.05, "blue_dream"), 22, True, 70,
     ["WATER_BREATHING", "DOLPHINS_GRACE", "NIGHT_VISION"]),
    ("whitethorn_rose", "Whitethorn Rose", "F06292", 32, 3.5, (3, 5), (0, 1), (0.04, "purple_haze"), 22, True, 74,
     ["REGENERATION", "ABSORPTION", "HEALTH_BOOST"]),
    ("og_kush", "OG Kush", "4CAF50", 20, 3.0, (3, 6), (0, 2), (0.08, "bubba_kush"), 30, False, 55,
     ["STRENGTH", "RESISTANCE", "HUNGER"]),
    ("panama_red", "Panama Red", "D84315", 26, 3.2, (4, 7), (0, 2), (0.06, "super_lemon_haze"), 26, False, 58,
     ["FIRE_RESISTANCE", "STRENGTH", "SPEED"]),
    ("purple_haze", "Purple Haze", "9C27B0", 30, 4.0, (4, 8), (0, 1), (0.05, "whitethorn_rose"), 20, True, 68,
     ["LEVITATION", "NIGHT_VISION", "NAUSEA"]),
    ("ghost_train_haze", "Ghost Train Haze", "CFD8DC", 35, 4.5, (3, 6), (0, 1), (0.03, "purple_haze"), 18, True, 80,
     ["INVISIBILITY", "SPEED:2", "NIGHT_VISION"]),
    ("pineapple_express", "Pineapple Express", "FFB300", 27, 3.5, (4, 7), (0, 2), (0.06, "panama_red"), 26, False, 63,
     ["LUCK", "HASTE", "JUMP_BOOST"]),
]


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


GREEN = (62, 142, 52)
WHITE = (245, 245, 240)
JR = random.Random(11)


# ---------------------------------------------------------------- optimization & drawing helpers


def save_png(img, path, colors=128):
    """Clean alpha fringes, quantize palette for optimal DEFLATE size, and save standard RGBA PNG."""
    arr = np.array(img)
    alpha = arr[..., 3]
    arr[alpha < 20, 3] = 0
    arr[alpha >= 20, 3] = np.clip(alpha[alpha >= 20], 0, 255)
    cleaned = Image.fromarray(arr, "RGBA")
    qimg = cleaned.quantize(colors=colors, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    out = qimg.convert("RGBA")
    out.save(path, format="PNG", optimize=True, compress_level=9)


def new():
    return Image.new("RGBA", (S, S), (0, 0, 0, 0))


def finish(img):
    a = img.split()[3]
    ol = a.filter(ImageFilter.MaxFilter(7))
    base = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    base.paste(Image.new("RGBA", (S, S), (12, 22, 12, 210)), (0, 0), ol)
    base.alpha_composite(img)
    return base.resize((OUT, OUT), Image.LANCZOS)


def overlay(img, fn):
    layer = new()
    fn(ImageDraw.Draw(layer))
    img.alpha_composite(layer)


def blob(d, cx, cy, rx, ry, dark, light, steps=9):
    for i in range(steps):
        t = i / (steps - 1)
        k = 1 - 0.7 * t
        ox = -rx * 0.25 * t
        oy = -ry * 0.3 * t
        c = lerp(dark, light, t)
        d.ellipse((cx + ox - rx * k, cy + oy - ry * k, cx + ox + rx * k, cy + oy + ry * k), fill=c + (255,))


def shaded_poly(d, pts, dark, light, steps=6):
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    for i in range(steps):
        t = i / (steps - 1)
        k = 1 - 0.55 * t
        c = lerp(dark, light, t)
        d.polygon([(cx + (x - cx) * k - 2 * t, cy + (y - cy) * k - 3 * t) for x, y in pts], fill=c + (255,))


def rrect(d, box, r, dark, light, vertical=True):
    x0, y0, x1, y1 = box
    n = int((y1 - y0) if vertical else (x1 - x0))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, r, fill=255)
    grad = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for i in range(n):
        t = i / max(1, n - 1)
        c = lerp(light, dark, t) + (255,)
        if vertical:
            gd.line((x0, y0 + i, x1, y0 + i), fill=c)
        else:
            gd.line((x0 + i, y0, x0 + i, y1), fill=c)
    return grad, mask


def paste_rrect(img, box, r, dark, light, vertical=True):
    grad, mask = rrect(ImageDraw.Draw(img), box, r, dark, light, vertical)
    img.paste(grad, (0, 0), mask)


def leaflet(d, bx, by, ang, length, width, dark, light, vein_w=1):
    """Serrated lanceolate cannabis leaflet starting at (bx, by) along ang (degrees)."""
    n = 16
    left, right = [], []
    for i in range(n + 1):
        t = i / n
        serration = 1.0 + (0.20 if (1 < i < n - 1 and i % 2 == 1) else 0.0)
        w = width * math.sin(math.pi * (t ** 0.72)) * serration
        left.append((t * length, -w))
        right.append((t * length, w))
    pts = left + right[::-1]
    a = math.radians(ang)
    ca, sa = math.cos(a), math.sin(a)
    j = JR.uniform(0.92, 1.08)
    dark, light = shade(dark, j), shade(light, j)
    rot = [(bx + x * ca - y * sa, by + x * sa + y * ca) for x, y in pts]
    shaded_poly(d, rot, dark, light, steps=7)
    vein = shade(light, 1.15) + (255,)
    for i in range(1, 10):
        t = i / 10
        vx, vy = bx + t * length * ca, by + t * length * sa
        vl = width * math.sin(math.pi * (t ** 0.72)) * 0.85
        for sg in (-1, 1):
            va = a + sg * math.radians(50)
            d.line((vx, vy, vx + vl * math.cos(va), vy + vl * math.sin(va)), fill=vein, width=vein_w)
    d.line((bx, by, bx + length * 0.93 * ca, by + length * 0.93 * sa),
           fill=shade(light, 1.24) + (255,), width=max(1, vein_w + 1))


def fan_leaf(d, cx, cy, size, n, tilt, dark, light, vein_w=1):
    mid = -90 + tilt
    step = 25 if n >= 7 else 30
    for k in range(-(n // 2), n // 2 + 1):
        L = size * (1.0 - 0.14 * abs(k))
        W = size * (0.135 - 0.01 * abs(k))
        leaflet(d, cx, cy, mid + k * step, L, W, dark, light, vein_w=vein_w)


# ---------------------------------------------------------------- 3D plant texture atlas (128x128)


def draw_plant_atlas(color, seed, dead=False):
    """Draws a crisp 4-quadrant 128x128 plant texture atlas (512px supersampled -> 128px):
      Top-Left  [0..64, 0..64]    : 7-finger serrated fan leaf (base at bottom-center, tip up)
      Top-Right [64..128, 0..64]  : Volumetric cola / bud cluster (seamless calyxes, pistils, trichomes)
      Bot-Left  [0..64, 64..128]  : Fibrous stalk / stem texture with node rings
      Bot-Right [64..128, 64..128]: Frosty sugar leaf / young sprout leaf
    """
    AS = 512
    H = 256
    rnd = random.Random(seed)
    img = Image.new("RGBA", (AS, AS), (0, 0, 0, 0))

    leaf_base = (128, 96, 52) if dead else lerp(GREEN, color, 0.28)
    leaf_dark = shade(leaf_base, 0.52)
    leaf_light = shade(leaf_base, 1.24)
    stem_c = (102, 78, 44) if dead else lerp((96, 128, 54), color, 0.12)

    # ---- Quadrant 1 (Top-Left): Fan Leaf ----
    q1 = Image.new("RGBA", (H, H), (0, 0, 0, 0))
    d1 = ImageDraw.Draw(q1)
    # Petiole stalk at bottom-center
    d1.line((128, 254, 128, 212), fill=shade(stem_c, 0.9) + (255,), width=8)
    fan_leaf(d1, 128, 218, 178, 7 if not dead else 5, 0, leaf_dark, leaf_light, vein_w=2)
    # Subtle botanical outline
    ol1 = q1.split()[3].filter(ImageFilter.MaxFilter(5))
    q1_ol = Image.new("RGBA", (H, H), (0, 0, 0, 0))
    q1_ol.paste(Image.new("RGBA", (H, H), (14, 24, 14, 215)), (0, 0), ol1)
    q1_ol.alpha_composite(q1)
    img.paste(q1_ol, (0, 0))

    # ---- Quadrant 2 (Top-Right): Seamless Bud / Cola ----
    q2 = Image.new("RGBA", (H, H), (0, 0, 0, 0))
    d2 = ImageDraw.Draw(q2)
    bud_base = (110, 86, 48) if dead else lerp(GREEN, color, 0.65)
    bud_dark = shade(bud_base, 0.42)
    bud_mid = shade(bud_base, 0.88)
    bud_light = lerp(bud_base, (255, 255, 255), 0.34)
    d2.rectangle((0, 0, H, H), fill=bud_dark + (255,))
    # Dense overlapping calyx bracts tiled cleanly across edges
    for _ in range(130):
        cx = rnd.uniform(0, H)
        cy = rnd.uniform(0, H)
        rx = rnd.uniform(14, 24)
        ry = rnd.uniform(16, 28)
        c0 = lerp(bud_dark, bud_mid, rnd.uniform(0.1, 0.8))
        c1 = lerp(bud_mid, bud_light, rnd.uniform(0.2, 0.9))
        for ox in (-H, 0, H):
            for oy in (-H, 0, H):
                if -35 <= cx + ox <= H + 35 and -35 <= cy + oy <= H + 35:
                    blob(d2, cx + ox, cy + oy, rx, ry, c0, c1, steps=5)
    if not dead:
        # Curling orange/amber pistils
        for _ in range(95):
            px = rnd.uniform(0, H)
            py = rnd.uniform(0, H)
            ang = rnd.uniform(0, 6.28)
            ln = rnd.uniform(10, 20)
            pc = (rnd.randint(220, 250), rnd.randint(115, 155), rnd.randint(25, 55), 255)
            for ox in (-H, 0, H):
                for oy in (-H, 0, H):
                    if -25 <= px + ox <= H + 25 and -25 <= py + oy <= H + 25:
                        mx = px + ox + math.cos(ang) * ln * 0.55 + rnd.uniform(-4, 4)
                        my = py + oy + math.sin(ang) * ln * 0.55 + rnd.uniform(-4, 4)
                        ex = px + ox + math.cos(ang + 0.4) * ln
                        ey = py + oy + math.sin(ang + 0.4) * ln
                        d2.line((px + ox, py + oy, mx, my, ex, ey), fill=pc, width=3)
        # Frosty trichome glints
        for _ in range(160):
            tx = rnd.uniform(0, H)
            ty = rnd.uniform(0, H)
            r = rnd.uniform(1.8, 3.4)
            d2.ellipse((tx - r, ty - r, tx + r, ty + r), fill=(255, 255, 255, 225))
    img.paste(q2, (H, 0))

    # ---- Quadrant 3 (Bottom-Left): Fibrous Stem & Node Rings ----
    q3 = Image.new("RGBA", (H, H), shade(stem_c, 0.72) + (255,))
    d3 = ImageDraw.Draw(q3)
    for x in range(0, H, 8):
        f = 0.75 + 0.35 * math.sin(x / H * math.pi)
        col = shade(stem_c, f * rnd.uniform(0.9, 1.12))
        d3.rectangle((x, 0, x + 7, H), fill=col + (255,))
    # Vertical fibrous striations
    for _ in range(55):
        sx = rnd.randint(0, H - 1)
        sy = rnd.randint(0, H - 60)
        ln = rnd.randint(25, 70)
        fc = shade(stem_c, rnd.uniform(0.55, 1.35)) + (255,)
        d3.line((sx, sy, sx, sy + ln), fill=fc, width=2)
    # Subtle node rings
    for ny in (64, 192):
        d3.rectangle((0, ny - 5, H, ny + 5), fill=shade(stem_c, 0.65) + (255,))
        d3.rectangle((0, ny - 2, H, ny + 1), fill=shade(stem_c, 1.2) + (255,))
    img.paste(q3, (0, H))

    # ---- Quadrant 4 (Bottom-Right): Sugar Leaf / Sprout Leaf ----
    q4 = Image.new("RGBA", (H, H), (0, 0, 0, 0))
    d4 = ImageDraw.Draw(q4)
    d4.line((128, 254, 128, 210), fill=shade(stem_c, 0.95) + (255,), width=7)
    sugar_dark = shade(leaf_base, 0.50)
    sugar_light = lerp(leaf_light, (255, 255, 255), 0.16) if not dead else leaf_light
    fan_leaf(d4, 128, 216, 175, 3, 0, sugar_dark, sugar_light, vein_w=2)
    if not dead:
        # Light frosty trichome specks along sugar leaf edges
        for _ in range(60):
            lx = rnd.gauss(128, 36)
            ly = rnd.uniform(55, 200)
            if q4.getpixel((max(0, min(H - 1, int(lx))), max(0, min(H - 1, int(ly)))))[3] > 180:
                d4.ellipse((lx - 2, ly - 2, lx + 2, ly + 2), fill=(255, 255, 255, 200))
    ol4 = q4.split()[3].filter(ImageFilter.MaxFilter(5))
    q4_ol = Image.new("RGBA", (H, H), (0, 0, 0, 0))
    q4_ol.paste(Image.new("RGBA", (H, H), (14, 24, 14, 210)), (0, 0), ol4)
    q4_ol.alpha_composite(q4)
    img.paste(q4_ol, (H, H))

    return img.resize((ATLAS, ATLAS), Image.LANCZOS)


# ---------------------------------------------------------------- 3D Minecraft JSON model builders

# UV regions inside the 128x128 atlas (0..16 coordinate space)
UV_LEAF = [0.2, 0.2, 7.8, 7.8]
UV_BUD = [8.2, 0.2, 15.8, 7.8]
UV_STEM = [0.2, 8.2, 7.8, 15.8]
UV_SUGAR = [8.2, 8.2, 15.8, 15.8]


def box_elem(f, t, uv, rot=None):
    faces = {}
    for face in ("north", "south", "east", "west", "up", "down"):
        faces[face] = {"uv": uv, "texture": "#plant"}
    el = {"from": [round(v, 3) for v in f], "to": [round(v, 3) for v in t], "faces": faces}
    if rot:
        el["rotation"] = rot
    return el


def leaf_plane(x0, x1, y, z0, z1, uv, rot_face=0, rot=None):
    """Thin double-sided leaf blade on horizontal plane with matched up/down UVs."""
    down_rot = {0: 180, 180: 0, 90: 90, 270: 270}.get(rot_face, 180)
    up_face = {"uv": list(uv), "texture": "#plant"}
    down_face = {"uv": list(uv), "texture": "#plant"}
    if rot_face:
        up_face["rotation"] = rot_face
    if down_rot:
        down_face["rotation"] = down_rot
    el = {
        "from": [round(x0, 3), round(y, 3), round(z0, 3)],
        "to": [round(x1, 3), round(y, 3), round(z1, 3)],
        "shade": False,
        "faces": {"up": up_face, "down": down_face},
    }
    if rot:
        el["rotation"] = rot
    return el


def vertical_fin(x0, y0, z0, x1, y1, z1, uv, rot=None):
    """Double-sided vertical leaf/sugar-leaf fin for buds and crowns."""
    faces = {}
    if abs(z1 - z0) < 0.01:
        faces["north"] = {"uv": uv, "texture": "#plant"}
        faces["south"] = {"uv": uv, "texture": "#plant"}
    else:
        faces["east"] = {"uv": uv, "texture": "#plant"}
        faces["west"] = {"uv": uv, "texture": "#plant"}
    el = {
        "from": [round(x0, 3), round(y0, 3), round(z0, 3)],
        "to": [round(x1, 3), round(y1, 3), round(z1, 3)],
        "shade": False,
        "faces": faces,
    }
    if rot:
        el["rotation"] = rot
    return el


def radial_leaf_tier(y, radius, width, tilt_deg, uv=UV_LEAF, include_diagonals=True):
    """Builds a 3D tier of 4 cardinal arched leaves + optional 4 diagonal leaves."""
    elems = []
    # North (-Z): stem at z=8, tip at z=8-radius
    elems.append(leaf_plane(8 - width, 8 + width, y, 8 - radius, 8, uv, rot_face=0,
                            rot={"origin": [8, y, 8], "axis": "x", "angle": -tilt_deg}))
    # South (+Z): stem at z=8, tip at z=8+radius
    elems.append(leaf_plane(8 - width, 8 + width, y + 0.04, 8, 8 + radius, uv, rot_face=180,
                            rot={"origin": [8, y + 0.04, 8], "axis": "x", "angle": tilt_deg}))
    # East (+X): stem at x=8, tip at x=8+radius
    elems.append(leaf_plane(8, 8 + radius, y + 0.08, 8 - width, 8 + width, uv, rot_face=90,
                            rot={"origin": [8, y + 0.08, 8], "axis": "z", "angle": -tilt_deg}))
    # West (-X): stem at x=8, tip at x=8-radius
    elems.append(leaf_plane(8 - radius, 8, y + 0.12, 8 - width, 8 + width, uv, rot_face=270,
                            rot={"origin": [8, y + 0.12, 8], "axis": "z", "angle": tilt_deg}))

    if include_diagonals:
        # Diagonals sit slightly higher so they form a lush layered spiral canopy without z-fighting
        dy = y + 0.55
        dr = radius * 0.92
        dw = width * 0.92
        # NE & SW along 45 deg Y
        elems.append(leaf_plane(8 - dw, 8 + dw, dy, 8 - dr, 8, uv, rot_face=0,
                                rot={"origin": [8, dy, 8], "axis": "y", "angle": 45}))
        elems.append(leaf_plane(8 - dw, 8 + dw, dy + 0.04, 8, 8 + dr, uv, rot_face=180,
                                rot={"origin": [8, dy + 0.04, 8], "axis": "y", "angle": 45}))
        # NW & SE along -45 deg Y
        elems.append(leaf_plane(8 - dw, 8 + dw, dy + 0.08, 8 - dr, 8, uv, rot_face=0,
                                rot={"origin": [8, dy + 0.08, 8], "axis": "y", "angle": -45}))
        elems.append(leaf_plane(8 - dw, 8 + dw, dy + 0.12, 8, 8 + dr, uv, rot_face=180,
                                rot={"origin": [8, dy + 0.12, 8], "axis": "y", "angle": -45}))
    return elems


def branch_with_bud(y, reach, thick, bud_size):
    """Builds 4 angled 3D side branches with volumetric 3D bud clusters & sugar leaves at tips."""
    elems = []
    # Cardinal angled branches (pitch up 45 deg)
    # North (-Z)
    elems.append(box_elem([8 - thick, y, 8 - reach], [8 + thick, y + thick * 2, 8], UV_STEM,
                          rot={"origin": [8, y, 8], "axis": "x", "angle": 45}))
    # South (+Z)
    elems.append(box_elem([8 - thick, y, 8], [8 + thick, y + thick * 2, 8 + reach], UV_STEM,
                          rot={"origin": [8, y, 8], "axis": "x", "angle": -45}))
    # East (+X)
    elems.append(box_elem([8, y, 8 - thick], [8 + reach, y + thick * 2, 8 + thick], UV_STEM,
                          rot={"origin": [8, y, 8], "axis": "z", "angle": 45}))
    # West (-X)
    elems.append(box_elem([8 - reach, y, 8 - thick], [8, y + thick * 2, 8 + thick], UV_STEM,
                          rot={"origin": [8, y, 8], "axis": "z", "angle": -45}))

    if bud_size > 0:
        # After 45 deg upward pitch, tip sits roughly at offset = reach * 0.707 in X/Z and +reach * 0.707 in Y
        off = reach * 0.72
        by = y + reach * 0.68
        bh = bud_size * 1.45
        for cx, cz in ((8, 8 - off), (8, 8 + off), (8 + off, 8), (8 - off, 8)):
            elems.append(box_elem([cx - bud_size, by, cz - bud_size], [cx + bud_size, by + bh, cz + bud_size], UV_BUD))
            elems.append(box_elem([cx - bud_size * 0.88, by + 0.15, cz - bud_size * 0.88],
                                  [cx + bud_size * 0.88, by + bh + 0.35, cz + bud_size * 0.88], UV_BUD,
                                  rot={"origin": [cx, by, cz], "axis": "y", "angle": 45}))
            # Sugar leaf collar under side cola
            sw = bud_size * 2.1
            elems.append(leaf_plane(cx - sw, cx + sw, by + 0.05, cz - sw, cz + sw, UV_SUGAR,
                                    rot={"origin": [cx, by + 0.05, cz], "axis": "y", "angle": 45}))
    return elems


def main_cola(y_base, radius, height):
    """Volumetric multi-tiered octagonal 3D main cola with protruding sugar leaves."""
    elems = []
    tiers = [
        (0.0, 0.38, 1.00, 0),
        (0.28, 0.66, 0.86, 45),
        (0.56, 0.84, 0.68, 0),
        (0.78, 1.00, 0.45, 45),
    ]
    for f0, f1, rw, ang in tiers:
        r = radius * rw
        y0 = y_base + height * f0
        y1 = y_base + height * f1
        rot = {"origin": [8, y0, 8], "axis": "y", "angle": ang} if ang else None
        elems.append(box_elem([8 - r, y0, 8 - r], [8 + r, y1, 8 + r], UV_BUD, rot=rot))

    # Crossed vertical sugar-leaf/pistil fins sticking out of the main cola
    elems.append(vertical_fin(8 - radius * 1.7, y_base + 0.2, 8, 8 + radius * 1.7, y_base + height * 0.9, 8,
                              UV_SUGAR, rot={"origin": [8, y_base, 8], "axis": "y", "angle": 45}))
    elems.append(vertical_fin(8 - radius * 1.7, y_base + 0.2, 8, 8 + radius * 1.7, y_base + height * 0.9, 8,
                              UV_SUGAR, rot={"origin": [8, y_base, 8], "axis": "y", "angle": -45}))
    return elems


def build_plant_model(stage, tex_name, dead=False):
    elements = []
    if dead:
        # Crooked dried stem + drooping withered leaves
        elements.append(box_elem([7.35, 0, 7.35], [8.65, 7.5, 8.65], UV_STEM))
        elements.append(box_elem([7.5, 7.0, 7.5], [8.5, 14.5, 8.5], UV_STEM,
                                 rot={"origin": [8, 7.2, 8], "axis": "x", "angle": 22.5}))
        elements.extend(radial_leaf_tier(5.5, 5.2, 3.0, 45, UV_LEAF, include_diagonals=False))
        elements.extend(radial_leaf_tier(10.0, 4.4, 2.5, 45, UV_SUGAR, include_diagonals=False))
    elif stage == 0:
        # Seedling: thin 3D stem + 2 opposing cotyledons + 2 small upper sprout leaves
        elements.append(box_elem([7.45, 0, 7.45], [8.55, 11.0, 8.55], UV_STEM))
        elements.append(leaf_plane(5.2, 10.8, 9.5, 2.5, 8, UV_SUGAR, rot_face=0,
                                   rot={"origin": [8, 9.5, 8], "axis": "x", "angle": 22.5}))
        elements.append(leaf_plane(5.2, 10.8, 9.55, 8, 13.5, UV_SUGAR, rot_face=180,
                                   rot={"origin": [8, 9.55, 8], "axis": "x", "angle": -22.5}))
        elements.append(vertical_fin(5.5, 10.2, 8, 10.5, 16.0, 8, UV_SUGAR,
                                     rot={"origin": [8, 10.2, 8], "axis": "y", "angle": 45}))
    elif stage == 1:
        # Sprout: sturdy stem, node ring, 2 tiers of radial 3D fan leaves + crown sprout
        elements.append(box_elem([7.3, 0, 7.3], [8.7, 14.5, 8.7], UV_STEM))
        elements.append(box_elem([7.05, 6.8, 7.05], [8.95, 7.4, 8.95], UV_STEM))
        elements.extend(radial_leaf_tier(7.0, 5.8, 3.2, -22.5, UV_LEAF, include_diagonals=False))
        elements.extend(radial_leaf_tier(12.2, 5.2, 2.8, -22.5, UV_SUGAR, include_diagonals=True))
        elements.append(vertical_fin(5.8, 12.8, 8, 10.2, 16.0, 8, UV_SUGAR,
                                     rot={"origin": [8, 12.8, 8], "axis": "y", "angle": 45}))
        elements.append(vertical_fin(5.8, 12.8, 8, 10.2, 16.0, 8, UV_SUGAR,
                                     rot={"origin": [8, 12.8, 8], "axis": "y", "angle": -45}))
    elif stage == 2:
        # Young Plant: tapered 3D trunk, side branches, 3 lush radial tiers
        elements.append(box_elem([7.15, 0, 7.15], [8.85, 8.5, 8.85], UV_STEM))
        elements.append(box_elem([7.4, 8.5, 7.4], [8.6, 15.2, 8.6], UV_STEM))
        elements.extend(branch_with_bud(6.5, 3.6, 0.38, 0))
        elements.extend(radial_leaf_tier(4.8, 6.8, 3.8, -22.5, UV_LEAF, include_diagonals=True))
        elements.extend(radial_leaf_tier(9.2, 6.4, 3.5, -22.5, UV_LEAF, include_diagonals=True))
        elements.extend(radial_leaf_tier(13.2, 4.8, 2.7, -22.5, UV_SUGAR, include_diagonals=True))
        elements.append(vertical_fin(5.8, 13.0, 8, 10.2, 16.0, 8, UV_SUGAR,
                                     rot={"origin": [8, 13.0, 8], "axis": "y", "angle": 45}))
    elif stage == 3:
        # Growing Plant: thick stalk, node collars, 2 tiers of branches with small budlets, 4 leaf tiers
        elements.append(box_elem([7.0, 0, 7.0], [9.0, 7.5, 9.0], UV_STEM))
        elements.append(box_elem([7.3, 7.5, 7.3], [8.7, 15.2, 8.7], UV_STEM))
        elements.append(box_elem([6.8, 4.2, 6.8], [9.2, 4.8, 9.2], UV_STEM))
        elements.append(box_elem([7.0, 9.2, 7.0], [9.0, 9.8, 9.0], UV_STEM))
        elements.extend(branch_with_bud(5.2, 4.5, 0.36, 0.65))
        elements.extend(branch_with_bud(9.8, 3.6, 0.30, 0.70))
        elements.extend(radial_leaf_tier(3.8, 7.8, 4.4, -22.5, UV_LEAF, include_diagonals=True))
        elements.extend(radial_leaf_tier(7.6, 7.4, 4.1, -22.5, UV_LEAF, include_diagonals=True))
        elements.extend(radial_leaf_tier(11.4, 5.8, 3.3, -22.5, UV_LEAF, include_diagonals=True))
        elements.extend(main_cola(13.0, 1.05, 3.0))
    else:
        # Stage 4: Flowering 4-block-tall giant 3D plant with thick trunk, branches, radial canopy, 8 side colas & tall main cola
        elements.append(box_elem([6.9, 0, 6.9], [9.1, 6.8, 9.1], UV_STEM))
        elements.append(box_elem([7.2, 6.8, 7.2], [8.8, 12.2, 8.8], UV_STEM))
        elements.append(box_elem([7.45, 12.2, 7.45], [8.55, 15.5, 8.55], UV_STEM))
        for ny, nr in ((3.6, 2.35), (7.2, 2.15), (10.6, 1.95)):
            elements.append(box_elem([8 - nr * 0.52, ny, 8 - nr * 0.52], [8 + nr * 0.52, ny + 0.55, 8 + nr * 0.52], UV_STEM))

        elements.extend(branch_with_bud(4.5, 5.2, 0.38, 0.95))
        elements.extend(branch_with_bud(8.4, 4.0, 0.32, 0.90))
        elements.extend(radial_leaf_tier(3.4, 8.5, 4.8, -22.5, UV_LEAF, include_diagonals=True))
        elements.extend(radial_leaf_tier(7.0, 8.0, 4.4, -22.5, UV_LEAF, include_diagonals=True))
        elements.extend(radial_leaf_tier(10.4, 6.2, 3.5, -22.5, UV_LEAF, include_diagonals=True))
        elements.extend(radial_leaf_tier(12.8, 4.4, 2.4, -22.5, UV_SUGAR, include_diagonals=False))
        elements.extend(main_cola(11.6, 1.55, 4.4))

    return {
        "credit": "GrowOps 3D Plant",
        "textures": {
            "plant": f"{NS}:item/{tex_name}",
            "particle": f"{NS}:item/{tex_name}",
        },
        "elements": elements,
        "display": {
            "thirdperson_righthand": {"rotation": [0, 45, 0], "translation": [0, 2, 0], "scale": [0.35, 0.35, 0.35]},
            "firstperson_righthand": {"rotation": [0, 45, 0], "translation": [0, 2, 0], "scale": [0.4, 0.4, 0.4]},
            "ground": {"translation": [0, 3, 0], "scale": [0.4, 0.4, 0.4]},
            "gui": {"rotation": [22, 45, 0], "translation": [0, -1, 0], "scale": [0.65, 0.65, 0.65]},
            "fixed": {"rotation": [0, 0, 0], "translation": [0, 0, 0], "scale": [1, 1, 1]},
        },
    }


# ---------------------------------------------------------------- 64px item icons


def bud(color, seed, scale=1.0, cx=128, cy=140, tilt=0):
    img = new()
    d = ImageDraw.Draw(img)
    rnd = random.Random(seed)
    dark, light = shade(color, 0.55), lerp(color, (255, 255, 255), 0.28)
    pts = []
    for i in range(12):
        t = i / 11
        r = (30 - 14 * abs(t - 0.4) * 2) * scale
        y = cy + 70 * scale - 150 * scale * t
        pts += [(cx - r * 0.5 + rnd.uniform(-5, 5), y), (cx + r * 0.5 + rnd.uniform(-5, 5), y), (cx + rnd.uniform(-4, 4), y + 4)]
    for x, y in sorted(pts, key=lambda p: p[1], reverse=True):
        blob(d, x, y, 17 * scale, 20 * scale, dark, light, 6)
    leaflet(d, cx - 6 * scale, cy + 60 * scale, 200, 46 * scale, 9 * scale, shade(GREEN, 0.5), shade(GREEN, 1.1))
    for _ in range(46):
        x, y = cx + rnd.uniform(-34, 34) * scale, cy + rnd.uniform(-70, 65) * scale
        a = rnd.uniform(0, 6.28)
        d.line((x, y, x + math.cos(a) * 12, y + math.sin(a) * 12), fill=(235, 125, 35, 255), width=2)
    for _ in range(80):
        x, y = cx + rnd.uniform(-34, 34) * scale, cy + rnd.uniform(-72, 66) * scale
        d.ellipse((x - 1.6, y - 1.6, x + 1.6, y + 1.6), fill=(255, 255, 255, 235))
    if tilt:
        img = img.rotate(tilt, resample=Image.BICUBIC, center=(cx, cy))
    return img


def img_bud(color, seed):
    return finish(bud(color, seed, 1.0, tilt=-12))


def img_ground(color, seed):
    img = new()
    d = ImageDraw.Draw(img)
    rnd = random.Random(seed)
    dark, light = shade(color, 0.45), lerp(color, (255, 255, 255), 0.1)
    for _ in range(900):
        px = rnd.gauss(128, 40)
        py = 190 - abs(rnd.gauss(0, 30)) * (1 - abs(px - 128) / 120) * 1.4 + rnd.uniform(0, 36)
        if abs(px - 128) > 85:
            continue
        r = rnd.uniform(2.5, 6)
        c = lerp(dark, light, rnd.random())
        d.polygon([(px + rnd.uniform(-r, r), py + rnd.uniform(-r, r)) for _ in range(5)], fill=c + (255,))
    for _ in range(18):
        px, py = rnd.gauss(128, 30), 190 + rnd.uniform(-20, 10)
        d.line((px, py, px + rnd.uniform(-10, 10), py + rnd.uniform(-8, 0)), fill=(110, 90, 50, 255), width=2)
    return finish(img)


def bag_shape(img, tint=(255, 255, 255)):
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle((52, 60, 204, 230), 12, fill=tint + (70,), outline=(235, 240, 245, 210), width=4)
    d.rectangle((52, 60, 204, 82), fill=(230, 235, 240, 140))
    d.line((56, 74, 200, 74), fill=(120, 190, 120, 255), width=4)
    d.line((52, 232, 204, 232), fill=(235, 240, 245, 200), width=3)


def img_bag_empty():
    img = new()
    bag_shape(img)
    return finish(img)


def img_weed_bag(color, seed):
    img = new()
    bag_shape(img)
    b = bud(color, seed, 0.7, cx=128, cy=170)
    img.alpha_composite(b)
    def front(f):
        f.rounded_rectangle((52, 60, 204, 230), 12, fill=(255, 255, 255, 36), outline=(235, 240, 245, 210), width=4)
        f.rectangle((92, 98, 164, 126), fill=(250, 250, 245, 235), outline=(60, 60, 60, 255), width=2)
        f.rectangle((92, 98, 164, 108), fill=color + (255,))
    overlay(img, front)
    return finish(img)


def img_joint(color, lit=False):
    img = new()
    d = ImageDraw.Draw(img, "RGBA")
    a = math.radians(-38)
    ca, sa = math.cos(a), math.sin(a)

    def tr(x, y):
        return (60 + x * ca - y * sa, 210 + x * sa + y * ca)
    L = 190
    paper = lerp(WHITE, color, 0.10)
    shaded_poly(d, [tr(0, -4), tr(L, -13), tr(L, 13), tr(0, 4)], shade(paper, 0.78), paper, 7)
    shaded_poly(d, [tr(0, -4), tr(34, -5), tr(34, 5), tr(0, 4)], (150, 110, 70), (200, 160, 110), 4)
    d.line((*tr(36, 2), *tr(L - 8, 9)), fill=(200, 200, 195, 255), width=2)
    for t in (60, 95, 130, 160):
        d.line((*tr(t, -7 - t * 0.02), *tr(t + 4, 5)), fill=(210, 210, 205, 200), width=2)
    if lit:
        d.polygon([tr(L - 4, -13), tr(L + 10, -12), tr(L + 10, 12), tr(L - 4, 13)], fill=(95, 92, 90, 255))
        d.polygon([tr(L + 8, -12), tr(L + 18, -8), tr(L + 18, 8), tr(L + 8, 12)], fill=(210, 60, 20, 255))
        ex, ey = tr(L + 16, 0)
        d.ellipse((ex - 9, ey - 9, ex + 9, ey + 9), fill=(255, 150, 40, 255))
        d.ellipse((ex - 4, ey - 4, ex + 4, ey + 4), fill=(255, 235, 150, 255))

        def smoke(f):
            for i in range(6):
                f.ellipse((ex + 6 + i * 3 - 7 - i, ey - 24 - i * 14 - 7 - i, ex + 6 + i * 3 + 7 + i, ey - 24 - i * 14 + 7 + i),
                          fill=(215, 215, 220, 130 - i * 18))
        overlay(img, smoke)
    else:
        d.polygon([tr(L, -13), tr(L + 22, -3), tr(L + 22, 3), tr(L, 13)], fill=shade(paper, 0.92) + (255,))
        d.line((*tr(L + 4, -12), *tr(L + 20, 0)), fill=(200, 200, 195, 255), width=2)
    return finish(img)


def img_brick(color, seed):
    img = new()
    d = ImageDraw.Draw(img)
    rnd = random.Random(seed)
    top = [(40, 100), (150, 80), (222, 100), (112, 124)]
    front = [(40, 100), (112, 124), (112, 200), (40, 176)]
    side = [(112, 124), (222, 100), (222, 176), (112, 200)]
    dark = shade(color, 0.4)
    shaded_poly(d, top, shade(color, 0.7), lerp(color, (255, 255, 255), 0.1), 4)
    shaded_poly(d, front, shade(dark, 0.9), shade(dark, 1.3), 4)
    shaded_poly(d, side, shade(dark, 0.7), shade(dark, 1.1), 4)
    for _ in range(260):
        x, y = rnd.uniform(60, 200), rnd.uniform(90, 120)
        d.point((x, y), fill=lerp(dark, color, rnd.random()) + (255,))
        d.ellipse((x - 2, y - 1, x + 2, y + 1), fill=lerp(dark, color, rnd.random()) + (255,))
    overlay(img, lambda f: (f.polygon(front, fill=(200, 220, 230, 40)), f.polygon(side, fill=(200, 220, 230, 30))))
    d.polygon([(100, 118), (130, 111), (130, 190), (100, 196)], fill=(150, 105, 55, 235))
    d.polygon([(170, 112), (200, 106), (200, 168), (170, 176)], fill=(150, 105, 55, 235))
    return finish(img)


def img_rolling_paper():
    img = new()
    d = ImageDraw.Draw(img)
    paint = rrect(d, (70, 70, 186, 196), 8, (205, 200, 185), (250, 248, 238))
    img.paste(paint[0], (0, 0), paint[1])
    d.rectangle((70, 70, 186, 96), fill=(60, 140, 200, 255))
    d.rectangle((70, 150, 186, 160), fill=(230, 120, 40, 255))
    for yy in range(108, 142, 8):
        d.line((88, yy, 168, yy), fill=(150, 150, 150, 255), width=3)
    d.polygon([(186, 70), (206, 82), (206, 190), (186, 196)], fill=(215, 210, 195, 255))
    return finish(img)


def img_joint_box():
    img = new()
    d = ImageDraw.Draw(img)
    for x, ang in ((98, -14), (122, -4), (146, 6), (170, 16)):
        a = math.radians(ang - 90)
        x0, y0 = x, 118
        x1, y1 = x0 + math.cos(a) * 60, y0 + math.sin(a) * 60
        d.line((x0, y0, x1, y1), fill=(240, 238, 228, 255), width=11)
        d.line((x0 - 3, y0 - 2, x1 - 3, y1 - 2), fill=(255, 255, 250, 255), width=3)
        d.ellipse((x1 - 6, y1 - 6, x1 + 6, y1 + 6), fill=(225, 222, 210, 255))
    paste_rrect(img, (44, 112, 212, 222), 10, (24, 70, 44), (52, 130, 84))
    d.rectangle((44, 112, 212, 126), fill=(18, 52, 34, 255))
    d.rectangle((44, 124, 212, 128), fill=(214, 176, 70, 255))
    d.rectangle((44, 206, 212, 210), fill=(214, 176, 70, 255))
    d.rounded_rectangle((100, 146, 156, 190), 8, outline=(214, 176, 70, 255), width=4)
    fan_leaf(d, 128, 186, 22, 5, 0, (214, 176, 70), (240, 210, 110))
    d.ellipse((120, 128, 136, 144), fill=(214, 176, 70, 255))
    return finish(img)


def img_lighter():
    img = new()
    d = ImageDraw.Draw(img)
    paste_rrect(img, (92, 96, 164, 226), 12, (130, 20, 20), (235, 60, 50))
    paste_rrect(img, (92, 68, 164, 108), 6, (110, 110, 118), (225, 228, 235))
    d.rectangle((110, 52, 146, 68), fill=(90, 90, 96, 255))
    d.polygon([(120, 52), (128, 22), (138, 52)], fill=(255, 160, 40, 255))
    d.polygon([(125, 52), (129, 34), (134, 52)], fill=(255, 235, 140, 255))
    d.rectangle((108, 150, 148, 170), fill=(255, 255, 255, 210))
    return finish(img)


def img_seed(color, seed):
    img = new()
    d = ImageDraw.Draw(img)
    paste_rrect(img, (44, 70, 160, 224), 6, (190, 175, 140), (245, 235, 205))
    d.rectangle((44, 70, 160, 110), fill=color + (255,))
    fan_leaf(d, 102, 190, 36, 5, 0, shade(GREEN, 0.6), shade(GREEN, 1.1))
    d.polygon([(44, 70), (160, 70), (152, 58), (52, 58)], fill=shade(color, 0.7) + (255,))
    for sx, sy in ((190, 190), (214, 214), (196, 228)):
        blob(d, sx, sy, 17, 11, (90, 65, 35), (170, 135, 90), 6)
        d.line((sx - 12, sy - 2, sx + 12, sy + 2), fill=(60, 45, 25, 255), width=2)
    return finish(img)


def img_fert(label, kind):
    img = new()
    d = ImageDraw.Draw(img)
    paste_rrect(img, (62, 58, 194, 226), 10, (200, 195, 180), (245, 240, 225))
    d.rectangle((62, 58, 194, 78), fill=(180, 175, 160, 255))
    d.rectangle((62, 112, 194, 186), fill=label + (255,))
    d.ellipse((104, 126, 152, 172), fill=(255, 255, 255, 230))
    if kind == "yield":
        d.polygon([(128, 128), (134, 142), (150, 144), (138, 154), (142, 170), (128, 160), (114, 170), (118, 154), (106, 144), (122, 142)], fill=label + (255,))
    elif kind == "speed":
        d.polygon([(134, 128), (116, 152), (128, 152), (122, 172), (144, 144), (130, 144)], fill=label + (255,))
    else:
        d.polygon([(128, 130), (146, 142), (146, 160), (128, 172), (110, 160), (110, 142)], fill=label + (255,))
    return finish(img)


def img_pesticide():
    img = new()
    d = ImageDraw.Draw(img)
    paste_rrect(img, (82, 100, 168, 228), 14, (150, 30, 30), (230, 80, 70))
    d.rectangle((92, 140, 158, 196), fill=(250, 245, 235, 255))
    d.ellipse((111, 150, 139, 178), fill=(30, 30, 30, 255))
    for a in range(0, 360, 60):
        d.line((125, 164, 125 + math.cos(math.radians(a)) * 22, 164 + math.sin(math.radians(a)) * 22), fill=(30, 30, 30, 255), width=3)
    paste_rrect(img, (100, 70, 150, 106), 6, (200, 200, 205), (250, 250, 255))
    d.polygon([(150, 76), (206, 70), (206, 88), (150, 92)], fill=(235, 235, 240, 255))
    d.polygon([(150, 100), (178, 112), (170, 132), (150, 120)], fill=(30, 30, 35, 255))
    return finish(img)


def img_watering_can():
    img = new()
    d = ImageDraw.Draw(img)
    paste_rrect(img, (66, 100, 170, 214), 12, (40, 100, 170), (110, 170, 230))
    d.polygon([(170, 124), (226, 70), (236, 82), (176, 160)], fill=(70, 130, 200, 255))
    d.rounded_rectangle((218, 56, 244, 88), 6, fill=(150, 195, 240, 255))
    d.arc((46, 90, 118, 190), 90, 270, fill=(30, 80, 140, 255), width=12)
    d.ellipse((72, 90, 164, 114), fill=(20, 60, 110, 255))
    d.ellipse((80, 94, 156, 110), fill=(80, 150, 220, 255))
    return finish(img)


def img_pot():
    img = new()
    d = ImageDraw.Draw(img)
    d.polygon([(52, 108), (204, 108), (184, 226), (72, 226)], fill=(176, 92, 54, 255))
    paste = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    paste_rrect(paste, (44, 84, 212, 122), 8, (150, 75, 42), (214, 126, 84))
    img.alpha_composite(paste)
    d.ellipse((58, 86, 198, 106), fill=(60, 40, 25, 255))
    return finish(img)


def img_tent():
    img = new()
    d = ImageDraw.Draw(img)
    paste_rrect(img, (50, 40, 206, 228), 8, (14, 14, 16), (52, 54, 58))
    d.rectangle((74, 70, 182, 206), fill=(185, 190, 196, 255), outline=(30, 30, 30, 255), width=4)
    d.line((128, 70, 128, 206), fill=(60, 60, 62, 255), width=4)
    for yy in range(80, 200, 14):
        d.line((124, yy, 132, yy), fill=(200, 200, 200, 255), width=3)
    d.rectangle((60, 48, 196, 60), fill=(20, 20, 22, 255))
    for xx in (80, 100, 120, 140, 160):
        d.rectangle((xx, 50, xx + 12, 56), fill=(90, 90, 94, 255))
    return finish(img)


def img_waterer():
    img = new()
    d = ImageDraw.Draw(img)
    paste_rrect(img, (62, 86, 194, 218), 14, (36, 96, 170), (100, 170, 235))
    d.rectangle((108, 60, 148, 90), fill=(160, 160, 168, 255))
    d.rectangle((120, 40, 136, 62), fill=(120, 120, 128, 255))
    d.rectangle((70, 150, 186, 164), fill=(25, 70, 125, 255))
    d.line((194, 190, 224, 190), fill=(150, 150, 158, 255), width=10)
    d.ellipse((218, 184, 232, 206), fill=(120, 200, 255, 255))
    return finish(img)


def img_table():
    img = new()
    d = ImageDraw.Draw(img)
    paste_rrect(img, (30, 110, 226, 138), 6, (110, 72, 36), (190, 140, 84))
    for xx in (46, 194):
        paste_rrect(img, (xx, 138, xx + 16, 226), 3, (90, 58, 28), (150, 105, 60))
    paste_rrect(img, (54, 82, 114, 112), 8, (150, 150, 158), (230, 232, 238))
    d.ellipse((66, 68, 102, 84), fill=(90, 90, 98, 255))
    paste_rrect(img, (132, 90, 200, 112), 4, (24, 26, 30), (70, 72, 78))
    d.rectangle((142, 96, 176, 106), fill=(120, 220, 130, 255))
    return finish(img)


def img_press():
    img = new()
    d = ImageDraw.Draw(img)
    paste_rrect(img, (46, 200, 210, 230), 6, (60, 62, 68), (140, 144, 152))
    d.rectangle((70, 70, 90, 204), fill=(100, 104, 112, 255))
    d.rectangle((166, 70, 186, 204), fill=(100, 104, 112, 255))
    paste_rrect(img, (62, 52, 194, 80), 6, (70, 72, 78), (150, 154, 162))
    d.rectangle((118, 80, 138, 150), fill=(170, 172, 180, 255))
    paste_rrect(img, (92, 150, 164, 168), 4, (90, 92, 98), (190, 194, 200))
    d.rectangle((40, 58, 74, 68), fill=(200, 60, 40, 255))
    return finish(img)


def img_lockup():
    img = new()
    d = ImageDraw.Draw(img)
    paste_rrect(img, (40, 80, 216, 220), 8, (40, 44, 50), (110, 116, 126))
    d.rectangle((40, 140, 216, 150), fill=(30, 32, 36, 255))
    for xx in (56, 190):
        d.rectangle((xx, 84, xx + 8, 216), fill=(70, 74, 82, 255))
    d.rounded_rectangle((108, 120, 148, 170), 6, fill=(220, 180, 50, 255), outline=(120, 90, 20, 255), width=3)
    d.arc((112, 92, 144, 134), 180, 360, fill=(190, 192, 198, 255), width=8)
    d.ellipse((122, 138, 134, 150), fill=(60, 40, 10, 255))
    return finish(img)


# ---------------------------------------------------------------- item table

BASE_ITEMS = [
    ("pot", "<green>Grow Pot", "FLOWER_POT", ["<gray>Place it, then plant a seed."], lambda: img_pot()),
    ("tent", "<green>Grow Tent", "GREEN_STAINED_GLASS", ["<gray>Pots nearby grow in optimal conditions."], lambda: img_tent()),
    ("waterer", "<aqua>Auto-Waterer", "CAULDRON", ["<gray>Waters pots around it.", "<gray>Fill it with water buckets."], lambda: img_waterer()),
    ("processing_table", "<gold>Processing Table", "SMITHING_TABLE", ["<gray>Bag, grind and roll."], lambda: img_table()),
    ("press", "<gray>Weed Press", "STONECUTTER", ["<gray>Presses ground weed into bricks."], lambda: img_press()),
    ("lockup", "<dark_gray>Secret Lockup", "BARREL", ["<gray>Sneak + right-click to open."], lambda: img_lockup()),
    ("watering_can", "<aqua>Watering Can", "BUCKET", ["<gray>Right-click water to refill."], lambda: img_watering_can()),
    ("fertilizer_yield", "<yellow>Yield Fertilizer", "BONE_MEAL", ["<gray>Apply early. More buds."], lambda: img_fert((230, 180, 40), "yield")),
    ("fertilizer_speed", "<aqua>Speed Fertilizer", "BONE_MEAL", ["<gray>Apply early. Faster growth."], lambda: img_fert((60, 170, 220), "speed")),
    ("fertilizer_resist", "<green>Resist Fertilizer", "BONE_MEAL", ["<gray>Apply early. Fewer pests."], lambda: img_fert((70, 170, 80), "resist")),
    ("pesticide", "<red>Pesticide Spray", "POTION", ["<gray>Cures an infestation."], lambda: img_pesticide()),
    ("rolling_paper", "<white>Rolling Paper", "PAPER", [], lambda: img_rolling_paper()),
    ("joint_box", "<gold>Joint Box", "CHEST", ["<gray>Holds up to 64 joints.", "<gray>Right-click to open.", "<gray>Sneak + right-click to take one out."], lambda: img_joint_box()),
    ("lighter", "<red>Lighter", "FLINT", ["<gray>Needed to light a joint."], lambda: img_lighter()),
    ("bag_empty", "<white>Empty Bag", "PAPER", [], lambda: img_bag_empty()),
]
PRODUCTS = [
    ("bud", "<green>Bud", "GREEN_DYE", img_bud),
    ("weed_bag", "<green>Bagged Weed", "SUGAR", img_weed_bag),
    ("ground", "<dark_green>Ground Weed", "LIME_DYE", img_ground),
    ("joint", "<green>Joint", "STICK", lambda c, s: img_joint(c)),
    ("joint_lit", "<gold>Lit Joint", "BLAZE_ROD", lambda c, s: img_joint(c, True)),
    ("brick", "<dark_green>Weed Brick", "MOSS_BLOCK", img_brick),
]
STAGE_NAMES = ["Seedling", "Sprout", "Young Plant", "Growing Plant", "Flowering Plant"]
STAGE_MATS = ["WHEAT_SEEDS", "SHORT_GRASS", "FERN", "LARGE_FERN", "SWEET_BERRY_BUSH"]


def q(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def plain(name):
    out = name
    while "<" in out:
        i = out.index("<")
        j = out.index(">", i)
        out = out[:i] + out[j + 1:]
    return out


def main():
    tex = os.path.join(ROOT, "itemsadder", NS, "textures", "item")
    mdl = os.path.join(ROOT, "itemsadder", NS, "models", "item")
    cfg = os.path.join(ROOT, "itemsadder", NS, "configs")
    os.makedirs(tex, exist_ok=True)
    os.makedirs(mdl, exist_ok=True)
    os.makedirs(cfg, exist_ok=True)
    for f in os.listdir(tex):
        if f.endswith(".png"):
            os.remove(os.path.join(tex, f))
    for f in os.listdir(mdl):
        if f.endswith(".json"):
            os.remove(os.path.join(mdl, f))

    items = []        # key, name, material, lore, base, model_path, image (for 2D items)
    models = {}       # model_name -> dict
    atlases = {}      # tex_name -> PIL.Image

    for key, name, mat, lore, fn in BASE_ITEMS:
        items.append((key, name, mat, lore, None, None, fn()))
    for key, name, mat, fn in PRODUCTS:
        items.append((key, name, mat, [], None, None, fn(GREEN, 1)))

    # Plant atlases + 3D models (generic, dead, and per-strain)
    atlases["plant_tex"] = draw_plant_atlas(GREEN, 1)
    atlases["plant_tex_dead"] = draw_plant_atlas(GREEN, 2, dead=True)

    items.append(("plant_dead", "<dark_gray>Withered Plant", "DEAD_BUSH", [], None, "item/plant_dead", None))
    models["plant_dead"] = build_plant_model(0, "plant_tex_dead", dead=True)

    for i in range(5):
        k = f"plant_stage_{i}"
        items.append((k, f"<green>{STAGE_NAMES[i]}", STAGE_MATS[i], [], None, f"item/{k}", None))
        models[k] = build_plant_model(i, "plant_tex")

    strain_stage_keys = {}
    for sid, sname, col, *_rest in STRAINS:
        c = rgb(col)
        seed = sum(ord(ch) for ch in sid)
        items.append((f"seed_{sid}", f"<white>{sname} Seeds", "WHEAT_SEEDS", ["<gray>Plant in a grow pot."], None, None, img_seed(c, seed)))
        for key, name, mat, fn in PRODUCTS:
            items.append((f"{key}_{sid}", name, mat, [], key, None, fn(c, seed)))

        tex_name = f"plant_tex_{sid}"
        atlases[tex_name] = draw_plant_atlas(c, seed)
        keys = []
        for i in range(5):
            k = f"plant_{sid}_stage_{i}"
            keys.append(k)
            items.append((k, f"<green>{sname} {STAGE_NAMES[i]}", STAGE_MATS[i], [], f"plant_stage_{i}", f"item/{k}", None))
            models[k] = build_plant_model(i, tex_name)
        strain_stage_keys[sid] = keys

    for tex_name, img in atlases.items():
        save_png(img, os.path.join(tex, tex_name + ".png"), colors=128)
    for mdl_name, data in models.items():
        with open(os.path.join(mdl, mdl_name + ".json"), "w", encoding="utf-8") as f:
            json.dump(data, f, separators=(",", ":"))

    plugin = [
        "# Logical item keys used by GrowOps.",
        "# 'itemsadder' = the ItemsAdder id (namespace:id). If ItemsAdder is missing or the id does not exist,",
        "# the plugin falls back to 'material' with the name and lore below.",
        "# 'base' marks a visual variant (per-strain model) of another item. Change any 'itemsadder' value",
        "# to point at your own ItemsAdder items.",
        "items:",
    ]
    ia = ["info:", f"  namespace: {NS}", "items:"]
    for key, name, mat, lore, base, model_path, image in items:
        plugin += [f"  {key}:", f"    itemsadder: {q(NS + ':' + key)}", f"    material: {mat}", f"    name: {q(name)}"]
        if base:
            plugin.append(f"    base: {base}")
        if lore:
            plugin.append("    lore:")
            plugin += [f"      - {q(l)}" for l in lore]

        if model_path:
            ia += [f"  {key}:", f"    display_name: {q(plain(name))}", "    resource:", "      material: PAPER",
                   "      generate: false", f"      model_path: {model_path}"]
        else:
            ia += [f"  {key}:", f"    display_name: {q(plain(name))}", "    resource:", "      material: PAPER",
                   "      generate: true", "      textures:", f"        - item/{key}.png"]
            save_png(image, os.path.join(tex, key + ".png"), colors=96)

    res = os.path.join(ROOT, "src", "main", "resources")
    with open(os.path.join(res, "items.yml"), "w", encoding="utf-8") as f:
        f.write("\n".join(plugin) + "\n")
    with open(os.path.join(cfg, "items.yml"), "w", encoding="utf-8") as f:
        f.write("\n".join(ia) + "\n")

    sy = [
        "# Each strain automatically gets a seed item \"seed_<id>\" and per-strain bud/bag/ground/joint/brick/plant models.",
        "# effects: potion effects given when a joint of this strain is smoked. Format NAME or NAME:level.",
        "#   Duration = joint.duration-seconds x quality (see config.yml). Optional third part caps seconds: NAME:level:maxSeconds",
        "# stage-items: the 5 plant models (seed ... flowering). Remove the line to use the generic plant models.",
        "strains:",
    ]
    for sid, sname, col, grow, water, yld, sds, mut, decay, opt, qual, eff in STRAINS:
        sy += [
            f"  {sid}:",
            f"    name: {q(sname)}",
            f"    color: {q(col)}",
            f"    grow-minutes: {grow}",
            f"    water-per-minute: {water}",
            f"    yield: {{ min: {yld[0]}, max: {yld[1]} }}",
            f"    seeds: {{ min: {sds[0]}, max: {sds[1]} }}",
            f"    mutation: {{ chance: {mut[0]}, strain: {mut[1]} }}",
            f"    decay-minutes: {decay}",
            f"    requires-optimal: {'true' if opt else 'false'}",
            f"    base-quality: {qual}",
            "    effects: [" + ", ".join(q(e) for e in eff) + "]",
            "    stage-items: [" + ", ".join(strain_stage_keys[sid]) + "]",
        ]
    with open(os.path.join(res, "strains.yml"), "w", encoding="utf-8") as f:
        f.write("\n".join(sy) + "\n")
    print(f"{len(items)} items, {len(models)} 3D models, {len(atlases)} plant atlases, {len(STRAINS)} strains written")


if __name__ == "__main__":
    main()

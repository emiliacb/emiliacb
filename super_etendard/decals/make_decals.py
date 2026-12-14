#!/usr/bin/env python3
"""Markings for the Argentine Navy (COAN) Super Etendard, drawn procedurally.

All markings are ASSUMED layouts (no reference photos could be fetched):
roundel = celeste / white / celeste with a dark anchor (naval aviation),
"ARMADA" on the rear fuselage, serial 3-A-202, fin flash, ejection triangle.
Colours are sRGB; Jolteon decals sample the PNG as straight-alpha sRGB.
"""
import math
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
CELESTE = (116, 172, 223, 255)    # #74ACDF Argentine sky blue
WHITE = (236, 236, 230, 255)
BLACK = (18, 18, 20, 255)
NAVY = (22, 30, 58, 255)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SS = 4   # supersample then downscale for clean edges


def save(img, name, size):
    img = img.resize(size, Image.LANCZOS)
    img.save(os.path.join(HERE, name))


def roundel():
    n = 512 * SS
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = n / 2
    for r, col in ((0.495, CELESTE), (0.335, WHITE), (0.170, CELESTE)):
        d.ellipse([c - r * n, c - r * n, c + r * n, c + r * n], fill=col)
    # anchor (simple naval anchor silhouette) across the white ring
    w = 0.028 * n
    d.rectangle([c - w / 2, c - 0.29 * n, c + w / 2, c + 0.25 * n], fill=NAVY)         # shank
    d.rectangle([c - 0.12 * n, c - 0.22 * n, c + 0.12 * n, c - 0.22 * n + w], fill=NAVY)  # stock
    rr = 0.045 * n
    d.ellipse([c - rr, c - 0.335 * n, c + rr, c - 0.335 * n + 2 * rr], outline=NAVY, width=int(w * 0.8))
    d.arc([c - 0.24 * n, c - 0.02 * n, c + 0.24 * n, c + 0.27 * n], 20, 160, fill=NAVY, width=int(w))
    for s in (-1, 1):   # flukes
        x = c + s * 0.225 * n
        y = c + 0.165 * n
        d.polygon([(x, y - 0.06 * n), (x - s * 0.04 * n, y + 0.01 * n), (x + s * 0.035 * n, y - 0.01 * n)], fill=NAVY)
    save(im, "roundel.png", (512, 512))


def text(name, s, size, col=BLACK, pad=0.06):
    w, h = size
    im = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    fs = int(h * SS * 0.86)
    font = ImageFont.truetype(FONT, fs)
    while True:
        bb = d.textbbox((0, 0), s, font=font)
        if bb[2] - bb[0] <= w * SS * (1 - 2 * pad) and bb[3] - bb[1] <= h * SS * 0.88:
            break
        fs = int(fs * 0.95)
        font = ImageFont.truetype(FONT, fs)
    bb = d.textbbox((0, 0), s, font=font)
    x = (w * SS - (bb[2] - bb[0])) / 2 - bb[0]
    y = (h * SS - (bb[3] - bb[1])) / 2 - bb[1]
    d.text((x, y), s, font=font, fill=col)
    save(im, name, size)


def fin_flash():
    w, h = 512, 320
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, col in enumerate((CELESTE, WHITE, CELESTE)):
        d.rectangle([0, i * h / 3, w, (i + 1) * h / 3], fill=col)
    im.save(os.path.join(HERE, "finflash.png"))


def triangle():
    n = 256 * SS
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pts = [(n / 2, 0.06 * n), (0.95 * n, 0.90 * n), (0.05 * n, 0.90 * n)]
    d.polygon(pts, fill=(200, 30, 26, 255))
    inner = [(n / 2, 0.30 * n), (0.77 * n, 0.80 * n), (0.23 * n, 0.80 * n)]
    d.polygon(inner, fill=WHITE)
    save(im, "eject.png", (256, 256))


if __name__ == "__main__":
    roundel()
    text("armada.png", "ARMADA", (1024, 192))
    text("serial.png", "3-A-202", (768, 160))
    fin_flash()
    triangle()
    print("decals written to", HERE)

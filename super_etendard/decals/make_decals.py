#!/usr/bin/env python3
"""Markings for the Argentine Navy (COAN) Super Etendard, drawn procedurally.

Layout and colours follow the photos of 3-A-209 (refs/user/user_photo_3.png,
user_photo_5.png): white "09" behind the radome, white "3-A-209" above the wing
root, white "ARMADA" on the rear fuselage, celeste/white/celeste bands on the
fin tip, small "0759" on the fin, white anchor on the upper wings, red
ejection-warning triangle. Fonts and exact sizes are approximations.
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


def text(name, s, size, col=BLACK, pad=0.06, squeeze=0.78):
    """text drawn wide then squeezed horizontally: the photos show a condensed face."""
    w0, h = size
    w = int(w0 / squeeze)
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
    save(im, name, (w0, h))


def fin_flash():
    w, h = 512, 320
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, col in enumerate((CELESTE, WHITE, CELESTE)):
        d.rectangle([0, i * h / 3, w, (i + 1) * h / 3], fill=col)
    im.save(os.path.join(HERE, "finflash.png"))


def anchor():
    """white naval anchor (no roundel), as painted on the upper wings of 3-A-209 (user_photo_5, c01)."""
    n = 512 * SS
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = n / 2
    w = 0.05 * n
    d.rectangle([c - w / 2, c - 0.36 * n, c + w / 2, c + 0.34 * n], fill=WHITE)            # shank
    d.rectangle([c - 0.20 * n, c - 0.26 * n, c + 0.20 * n, c - 0.26 * n + w], fill=WHITE)  # stock
    rr = 0.07 * n
    d.ellipse([c - rr, c - 0.48 * n, c + rr, c - 0.48 * n + 2 * rr], outline=WHITE, width=int(w * 0.8))
    d.arc([c - 0.38 * n, c - 0.10 * n, c + 0.38 * n, c + 0.38 * n], 15, 165, fill=WHITE, width=int(w))
    for s in (-1, 1):   # flukes
        x = c + s * 0.36 * n
        y = c + 0.20 * n
        d.polygon([(x, y - 0.10 * n), (x - s * 0.07 * n, y + 0.02 * n), (x + s * 0.06 * n, y - 0.02 * n)], fill=WHITE)
    save(im, "anchor.png", (512, 512))


def lip():
    """solid red for the painted intake lips (red edge in user_photo_4 and aw_photo_02)."""
    Image.new("RGBA", (64, 64), (176, 28, 30, 255)).save(os.path.join(HERE, "lip.png"))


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
    anchor()
    text("armada.png", "ARMADA", (1024, 192), col=WHITE)
    text("serial.png", "3-A-209", (768, 160), col=WHITE)
    text("modex.png", "09", (320, 256), col=WHITE)
    text("finserial.png", "0759", (512, 160), col=WHITE)
    fin_flash()
    triangle()
    lip()
    print("decals written to", HERE)

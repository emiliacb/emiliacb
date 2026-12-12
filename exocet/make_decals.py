#!/usr/bin/env python3
"""Stencil decals (RGBA PNG, transparent background) for the Exocet renders.
Text only, plain fonts: the stencils seen on AM39 rounds in photographs."""
import os
import sys

from PIL import Image, ImageDraw, ImageFont, ImageFilter

out = sys.argv[1] if len(sys.argv) > 1 else "decals"
os.makedirs(out, exist_ok=True)
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"


def stencil(name, lines, font, size, color, w, h, spacing=1.15, condense=0.82, rough=True):
    big = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    f = ImageFont.truetype(font, size * 2)
    total = len(lines) * size * 2 * spacing
    y = (h * 2 - total) / 2
    for ln in lines:
        tw = d.textlength(ln, font=f)
        layer = Image.new("RGBA", (int(tw) + 8, int(size * 2 * 1.3)), (0, 0, 0, 0))
        ImageDraw.Draw(layer).text((4, 0), ln, font=f, fill=color + (255,))
        layer = layer.resize((max(1, int(layer.width * condense)), layer.height), Image.LANCZOS)
        big.alpha_composite(layer, (int((w * 2 - layer.width) / 2), int(y)))
        y += size * 2 * spacing
    img = big.resize((w, h), Image.LANCZOS)
    if rough:  # slightly worn paint edge
        a = img.getchannel("A").filter(ImageFilter.GaussianBlur(0.6))
        img.putalpha(a.point(lambda v: 0 if v < 40 else min(255, int(v * 1.08))))
    img.save(os.path.join(out, name))


INK = (16, 16, 18)
stencil("exocet_am39.png", ["EXOCET  AM 39"], BOLD, 150, INK, 2048, 256)
stencil("maker.png", ["aerospatiale"], BOLD, 160, (20, 34, 78), 2048, 256, condense=0.95)
stencil("data_block.png", ["AM39  B1  M2", "MSEP  N° 3"], MONO, 70, INK, 1024, 256)
stencil("hoist.png", ["▲ LEVAGE ▲"], BOLD, 90, INK, 1024, 160)
print("decals ->", out)

#!/usr/bin/env python3
"""Procedural studio HDRI (equirectangular, Radiance RGBE with RLE).  Dark room + feathered
softboxes: the polished facets of the moka reflect distinct bright/dark bands instead of a
uniform white dome.   Usage: make_env.py out.hdr [--preview out.png]
"""
import math
import sys

import numpy as np

W, H = 2048, 1024


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def box(psi, el, daz, delt, L, color, feather):
    """Feathered rectangular emitter. psi = VIEWER azimuth in degrees: 0 = camera side (-Y),
    +90 = toward +X, 180 = behind the subject.  Jolteon samples the equirect with
    u = atan2(d.y, d.x)/(2 pi) (+rot), so world azimuth alpha = 360*u and psi = alpha + 90."""
    u = (np.arange(W) + 0.5) / W * 360.0 + 90.0           # psi of every column
    v = 90.0 - (np.arange(H) + 0.5) / H * 180.0           # elevation +90 (top) .. -90
    U, V = np.meshgrid(u, v)
    dU = (U - psi + 180.0) % 360.0 - 180.0
    dV = V - el
    mx = 1.0 - smoothstep(daz * (1 - feather), daz, np.abs(dU))
    my = 1.0 - smoothstep(delt * (1 - feather), delt, np.abs(dV))
    m = (mx * my).astype(np.float32)
    return m[..., None] * (L * np.array(color, np.float32))[None, None, :]


GENERIC = [
    (-20, 62, 44, 24, 16.0, (1.00, 0.97, 0.92), 0.60),    # big overhead key softbox
    (-68, 18, 12, 28, 12.0, (0.86, 0.93, 1.00), 0.75),     # tall cool strip, camera-left
    (38, 18, 11, 28, 10.0, (1.00, 0.95, 0.88), 0.75),      # tall warm strip, camera-right front
    (130, 18, 12, 28, 9.0, (1.00, 0.95, 0.88), 0.75),      # tall warm strip, camera-right back (outside the frame)
    (-138, 18, 12, 28, 8.0, (0.92, 0.96, 1.00), 0.75),    # tall cool strip, back-left (outside the frame)
    (0, 4, 36, 5, 0.45, (1.0, 0.97, 0.94), 0.6),          # low frontal fill card (dim)
]


STRIP_EL, STRIP_HH = 18, 28      # vertical centre / half-height of the facet strips (deg)
# big dim box behind the subject: the flat lid top reflects it (el = camera elevation, psi = 180).
# Never visible in the frame because every camera here looks DOWN (frame is all below the horizon).
BACK_GLOW = (180, 26, 55, 14, 1.8, (1.0, 0.96, 0.90), 0.85)


def facet_rig(az_cam, plan, key=16.0):
    """Lights derived from the pot's facet geometry (camera-relative env).

    The pot is an octagonal prism with flats facing +-X/+-Y.  For a camera at viewer azimuth
    az_cam the visible flats have camera-relative normal azimuth  psi_n = 45k + 90 - az_cam
    and each reflects the environment at psi_r = 2*psi_n (flat mirror: the reflected direction
    is twice the normal's angle from the view axis).  `plan` lists, left to right, one
    (level, offset_deg, half_width_deg, tint) per visible flat: a vertical strip softbox is
    centred at psi_r + offset so the flat's reflection sits on the strip's soft edge and the
    flat shows a falloff instead of a flat tone.  The strip is skipped where level == 0.
    """
    vis = []
    for k in range(-8, 9):
        pn = (45 * k + 90 - az_cam + 180) % 360 - 180
        if abs(pn) < 84 and all(abs(pn - q) > 1 for q in vis):
            vis.append(pn)
    vis.sort()
    boxes = [(-20, 62, 44, 24, key, (1.00, 0.97, 0.92), 0.60),      # overhead key (lid, tapered facets)
             (0, 4, 36, 5, 0.35, (1.0, 0.97, 0.94), 0.6),
             BACK_GLOW]
    desc = []
    for pn, (lv, off, hw, tint) in zip(vis, plan):
        psi = ((2 * pn + off + 180) % 360) - 180
        desc.append((round(pn), round(2 * pn), lv))
        if lv > 0:
            boxes.append((psi, STRIP_EL, hw, STRIP_HH, lv, tint, 0.85))
    return boxes, desc


def cup_rig():
    """Dark-field glass rig: two tall strips BEHIND the cup (their reflection at the grazing silhouette
    gives the bright edge lines), a top box for the crema and rim, two faint side fills."""
    return [(-20, 62, 40, 22, 9.0, (1.00, 0.97, 0.92), 0.60),
            (142, 20, 9, 26, 14.0, (1.00, 0.95, 0.88), 0.70),
            (-142, 20, 9, 26, 14.0, (0.88, 0.94, 1.00), 0.70),
            (-72, 14, 8, 30, 4.0, (0.88, 0.94, 1.00), 0.80),
            (62, 14, 8, 30, 4.0, (1.00, 0.95, 0.88), 0.80)]


def build(boxes=None):
    boxes = GENERIC if boxes is None else boxes
    u = (np.arange(W) + 0.5) / W
    v = (np.arange(H) + 0.5) / H
    V = np.meshgrid(u, v)[1]
    el = 90.0 - V * 180.0
    # dim, slightly warm room: brighter near the horizon, darker overhead and below
    base = 0.014 + 0.030 * np.exp(-((el + 4) / 20.0) ** 2) + 0.006 * np.clip(el, 0, 90) / 90
    img = (base[..., None] * np.array([1.0, 0.93, 0.84], np.float32)[None, None, :]).astype(np.float32)
    for psi, e, daz, dh, L, col, f in boxes:
        img += box(psi, e, daz, dh, L, col, f)
    return img


# ---------------------------------------------------------------------------------------------
# Video set: soft graded backdrop (the floor of the video set is a shadow catcher, so the camera sees
# this map's lower hemisphere through it) + softboxes only on the camera side / far sides.
# Everything is camera-relative (psi = 0 is the camera side), the .jolt rotates the map with the camera.
def glow(psi, el, spsi, sel, L, color):
    """Smooth gaussian blob (no edges): backdrop light behind the subject."""
    u = (np.arange(W) + 0.5) / W * 360.0 + 90.0
    v = 90.0 - (np.arange(H) + 0.5) / H * 180.0
    U, V = np.meshgrid(u, v)
    dU = (U - psi + 180.0) % 360.0 - 180.0
    g = np.exp(-0.5 * ((dU / spsi) ** 2 + ((V - el) / sel) ** 2)).astype(np.float32)
    return g[..., None] * (L * np.array(color, np.float32))[None, None, :]


VIDEO_BOXES = [
    # (psi, el, half-width, half-height, level, tint, feather).  The ring of vertical strips comes from a random search
    # (see README, "Video lighting"): over the whole camera orbit (az -38..-8 deg) the four visible flats of the octagon
    # (reflection directions spaced 90 deg apart) always see at least one strip >= 6 and one gap <= 1, graded in between.
    # No strip reaches the camera's field of view (|psi| > 156 stays free) so none shows in the backdrop.
    (-20, 62, 44, 24, 8.0, (1.00, 0.97, 0.92), 0.60),       # big overhead key (soft shadows; low enough not to blow the cast interiors)
    (180, 18, 60, 16, 1.4, (1.00, 0.96, 0.90), 0.85),       # dim glow behind: the flat lid top / rims reflect it instead of black
    (-117.6, 20, 13.2, 30, 14.0, (1.00, 0.95, 0.88), 0.60),   # rim behind-left, warm
    (-140.8, 20, 14.7, 30, 10.0, (0.90, 0.95, 1.00), 0.60),   # rim behind-left, cool
    (-58.1, 20, 13.0, 30, 5.0, (0.86, 0.93, 1.00), 0.75),     # camera-left
    (-48.6, 20, 8.4, 30, 5.0, (0.92, 0.96, 1.00), 0.75),
    (-10.3, 20, 13.5, 30, 10.0, (1.00, 0.97, 0.94), 0.75),    # frontal, behind the camera
    (-8.8, 12, 5.4, 22, 1.5, (1.00, 0.97, 0.94), 0.60),
    (118.5, 20, 15.9, 30, 14.0, (1.00, 0.95, 0.88), 0.75),    # rim behind-right, warm
]


def build_video(glow_level=0.085, glow_el=-13.0, floor_level=0.007):
    """Dim studio + graded backdrop glow behind the subject (psi = 180).  Lower hemisphere carries the
    backdrop gradient that the shadow-catcher floor displays."""
    u = (np.arange(W) + 0.5) / W
    v = (np.arange(H) + 0.5) / H
    V = np.meshgrid(u, v)[1]
    el = 90.0 - V * 180.0
    base = floor_level + 0.030 * np.exp(-((el + 4) / 20.0) ** 2) + 0.006 * np.clip(el, 0, 90) / 90
    img = (base[..., None] * np.array([1.0, 0.95, 0.88], np.float32)[None, None, :]).astype(np.float32)
    img += glow(180, glow_el, 26, 11, glow_level, (1.0, 0.96, 0.90))
    for psi, e, daz, dh, L, col, f in VIDEO_BOXES:
        img += box(psi, e, daz, dh, L, col, f)
    return img


def rgbe(img):
    m = img.max(axis=2)
    out = np.zeros((img.shape[0], img.shape[1], 4), np.uint8)
    ok = m > 1e-32
    mant, ex = np.frexp(m[ok])
    scale = mant * 256.0 / m[ok]
    out[..., :3][ok] = np.clip(img[ok] * scale[:, None], 0, 255).astype(np.uint8)
    out[..., 3][ok] = (ex + 128).astype(np.uint8)
    return out


def rle_scanline(row):
    """row: (W,4) uint8 -> new-style RLE bytes."""
    w = row.shape[0]
    b = bytearray([2, 2, (w >> 8) & 0xFF, w & 0xFF])
    for c in range(4):
        ch = row[:, c]
        i = 0
        while i < w:
            run = 1
            while i + run < w and ch[i + run] == ch[i] and run < 127:
                run += 1
            if run >= 4:
                b += bytes([128 + run, int(ch[i])])
                i += run
            else:
                j = i
                lit = []
                while j < w and len(lit) < 128:
                    r = 1
                    while j + r < w and ch[j + r] == ch[j] and r < 127:
                        r += 1
                    if r >= 4:
                        break
                    lit.append(int(ch[j]))
                    j += 1
                if not lit:
                    lit = [int(ch[i])]
                    j = i + 1
                b += bytes([len(lit)]) + bytes(lit)
                i = j
    return bytes(b)


def write_hdr(path, img):
    data = rgbe(img)
    with open(path, "wb") as f:
        f.write(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n")
        f.write(f"-Y {img.shape[0]} +X {img.shape[1]}\n".encode())
        for y in range(img.shape[0]):
            f.write(rle_scanline(data[y]))


if __name__ == "__main__":
    out = sys.argv[1]
    img = build()   # generic studio; per-shot facet rigs are made by make_shot.py
    write_hdr(out, img)
    if "--preview" in sys.argv:
        from PIL import Image
        pv = img / (1.0 + img)
        pv = np.clip(pv ** (1 / 2.2), 0, 1)
        Image.fromarray((pv * 255).astype(np.uint8)).resize((1024, 512)).save(sys.argv[sys.argv.index("--preview") + 1])
    print(f"wrote {out}  max={img.max():.1f}  mean={img.mean():.3f}")

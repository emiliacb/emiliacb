#!/usr/bin/env python3
"""Generates webcam.sculta: a detailed (AAA hero asset) USB webcam for Sculta.

Units: mm, Z-up, the lens looks toward -Y. Run: python3 gen_webcam.py > webcam.sculta
"""
from math import cos, sin, pi, radians

# ---------------- parameters ----------------
W, H, D = 94.0, 30.0, 27.0      # head width, height, depth
ZC = 62.0                        # head centre height
YF, YB = -D / 2, D / 2           # front / back planes of the head
YH, ZH = 2.0, 43.0               # tilt-hinge axis (parallel to X)
CW = 34.0                        # clip width (X)
FLAP_DEG = 25.0                  # back flap angle from vertical
RUB = 1.0                        # rubber pad thickness (ground at z=0)


def f(v):
    return f"{v:.3f}".rstrip("0").rstrip(".") if abs(v) > 1e-9 else "0"


def pts(seq):
    return "[" + ", ".join(f"({f(a)}, {f(b)})" for a, b in seq) + "]"


def pts3(seq):
    return "[" + ", ".join(f"({f(a)}, {f(b)}, {f(c)})" for a, b, c in seq) + "]"


def arc(cx, cy, r, a0, a1, n):
    return [(cx + r * cos(radians(a0 + (a1 - a0) * i / n)),
             cy + r * sin(radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def stadium(w, h, n=40):
    r = h / 2
    right = arc(w / 2 - r, 0, r, -90, 90, n)
    left = arc(-(w / 2 - r), 0, r, 90, 270, n)
    return right + left


def rrect(w, h, r, n=8):
    """Rounded rectangle centred at origin, CCW."""
    hw, hh = w / 2 - r, h / 2 - r
    return (arc(hw, -hh, r, -90, 0, n)[:] + arc(hw, hh, r, 0, 90, n)
            + arc(-hw, hh, r, 90, 180, n) + arc(-hw, -hh, r, 180, 270, n))


def loft_y(sections, y_back):
    """Loft of (depth_from_back, profile) sections, laid along -Y from y_back."""
    body = ", ".join(f"({f(z)}, {pts(p)})" for z, p in sections)
    return f"loft([{body}], segs=96) | rot(90, 0, 0) | move(0, {f(y_back)}, {f(ZC)})"


YZ = "rot(90, 0, 0) | rot(0, 0, 90)"   # maps extrude2d (u, v, w) -> (x=w, y=u, z=v)

out = []
w = out.append
w('units("mm")')
w("smooth(40)")
w("# ======================= HEAD (tilts about the hinge) =======================")

# ---- rear housing: soft-touch shell, tapered rounded back ----
seam_y = -10.7
hs = [(0, stadium(80, 20)), (1.2, stadium(85, 24.5)), (3, stadium(89.5, 27.6)),
      (6, stadium(92.6, 29.4)), (10, stadium(93.8, 29.95)), (14, stadium(W, H)),
      (YB - seam_y, stadium(W, H))]
lug = []
for sx in (-1, 1):
    lug.append(f"cyl(5.2, 6, axis=x, segs=48, at=({f(sx * 18.6)}, {f(YH)}, {f(ZH)}))")
    lug.append(f"box(6, 10.4, {f(ZC - H / 2 + 0.6 - ZH)}, at=({f(sx * 18.6)}, {f(YH)}, "
               f"{f((ZH + ZC - H / 2 + 0.6) / 2)}))")
w("_lugs = union([" + ", ".join(lug) + "])")
w("_vents = box(1.4, 3, 11, at=" + pts3([(-12 + 4 * i, YB, ZC + 1.5) for i in range(7)]) + ")")
w("housing = " + loft_y(hs, YB))
w(f"  | add(_lugs) | cut(_vents) | cut(cyl(8.75, 6, axis=y, segs=128, at=(0, {f(YF + 0.5)}, {f(ZC)})))")
w('  | mat("soft_touch_charcoal", color=(0.072, 0.074, 0.08), roughness=0.62)')

# ---- seam (shadow gap between housing and bezel) ----
w("seam = " + loft_y([(0, stadium(92.9, 28.9)), (1.0, stadium(92.9, 28.9))], seam_y + 0.3))
w(f"  | cut(cyl(10.75, 4, axis=y, segs=128, at=(0, {f(seam_y)}, {f(ZC)})))")
w('  | mat("seam_black", color=(0.01, 0.01, 0.012), roughness=0.9)')

# ---- glossy bezel ----
bz_back = -11.0
bz = [(0, stadium(W, H)), (1.7, stadium(W, H)), (2.05, stadium(93.75, 29.75)),
      (2.3, stadium(93.3, 29.3)), (2.45, stadium(92.7, 28.7)), (YF * -1 + bz_back, stadium(92.2, 28.2))]
# make the last section land exactly on YF
bz[-1] = (bz_back - YF, stadium(92.2, 28.2))
GLASS_W, GLASS_H = 87.0, 23.6
mic = []
for i in range(40):
    sx = -1 if i < 20 else 1
    j = i % 20
    r, c = j // 5, j % 5
    mic.append((sx * (32.6 + 1.5 * c + 0.75 * (r % 2)), ZC - 2.25 + 1.5 * r))
w("_pocket = extrude2d(" + pts(stadium(GLASS_W, GLASS_H)) + ", 0, 2) | rot(90, 0, 0) | move(0, "
  + f(YF + 0.6) + ", " + f(ZC) + ")")
w(f"_lens_bore = cyl(10.75, 6, axis=y, segs=128, at=(0, {f(YF)}, {f(ZC)}))")
w("_mic = cyl(0.42, 3, axis=y, segs=12)")
w("_mic_at = " + pts3([(x, YF, z) for x, z in mic]))
w("bezel = " + loft_y(bz, bz_back))
w("  | cut(_pocket) | cut(_lens_bore) | cut(_mic, at=_mic_at)")
w('  | mat("piano_black", color=(0.018, 0.018, 0.02), roughness=0.1)')

# ---- cover glass ----
w("glass = extrude2d(" + pts(stadium(GLASS_W - 0.4, GLASS_H - 0.4)) + ", 0, 0.55) | rot(90, 0, 0) | move(0, "
  + f(YF + 0.6) + ", " + f(ZC) + ")")
w(f"  | cut(_lens_bore) | cut(_mic, at=_mic_at)")
w(f"  | cut(cyl(0.9, 3, axis=y, segs=24, at=[(17.5, {f(YF)}, {f(ZC)}), (-17.5, {f(YF)}, {f(ZC)})]))")
w('  | mat("cover_glass", color=(0.01, 0.011, 0.014), roughness=0.03)')

# ---- lens stack (revolved about the optical axis) ----
LENS = f"rot(90, 0, 0) | move(0, {f(YF)}, {f(ZC)})"
# revolve() closes profiles to the axis, so rings are an outer solid minus an inner solid
trim_o = [(0, -3), (10.6, -3), (10.6, 0.3), (10.35, 0.75), (9.95, 0.95), (0, 0.95)]
trim_i = [(0, -3.5), (8.6, -3.5), (8.6, 0.25), (9.3, 1.4), (0, 1.4)]
baffle_o = [(0, -5.4), (8.7, -5.4), (8.7, 0.15), (0, 0.15)]
baffle_i = [(0, -6), (5.7, -6), (5.7, -0.85), (6.4, -0.5), (8.0, 0.05), (8.45, 0.6), (0, 0.6)]
element = [(0, -2.0), (5.75, -2.0), (5.75, -0.8)] + [
    (5.6 * cos(radians(a)), -0.8 + 0.62 * sin(radians(a))) for a in range(10, 91, 10)]
element[-1] = (0, element[-1][1])
aperture = [(0, -5.3), (5.7, -5.3), (5.7, -4.4), (1.9, -4.7), (0, -4.7)]
w("lens_trim = revolve(" + pts(trim_o) + ", segs=128) | cut(revolve(" + pts(trim_i) + ", segs=128)) | " + LENS)
w('  | mat("anodized_alu", color=(0.78, 0.79, 0.81), metallic=1.0, roughness=0.26)')
w("lens_baffle = revolve(" + pts(baffle_o) + ", segs=128) | cut(revolve(" + pts(baffle_i) + ", segs=128)) | " + LENS)
w('  | mat("baffle_black", color=(0.012, 0.012, 0.014), roughness=0.85)')
w("lens_aperture = revolve(" + pts(aperture) + ", segs=96) | cut(cyl(1.9, 20, segs=96)) | " + LENS)
w('  | mat("aperture_black", color=(0.02, 0.02, 0.022), metallic=0.4, roughness=0.5)')
w(f"lens_sensor = sphere(1.7, segs=48, at=(0, {f(YF + 6.0)}, {f(ZC)}))")
w('  | mat("sensor_coat", color=(0.16, 0.08, 0.32), metallic=0.9, roughness=0.08)')
w("lens_element = revolve(" + pts(element) + ", segs=128) | " + LENS)
w('  | mat("lens_glass", color=(0.92, 0.95, 1.0), roughness=0.0, transmission=1.0, ior=1.52)')

# ---- LED + ambient-light sensor ----
w(f"led = cyl(0.85, 0.5, axis=y, segs=32, at=(17.5, {f(YF + 0.45)}, {f(ZC)}))")
w('  | mat("led_white", color=(0.85, 1.0, 0.9), emissive=(0.35, 1.0, 0.55), emissive_strength=6.0)')
w(f"als = cyl(0.85, 0.5, axis=y, segs=32, at=(-17.5, {f(YF + 0.45)}, {f(ZC)}))")
w('  | mat("als_tint", color=(0.04, 0.02, 0.03), metallic=0.3, roughness=0.05)')

# ---- printed legends on the glass ----
w(f'legend_r = text3d("FHD 1080P", height=1.5, depth=0.06) | rot(90, 0, 0) | align(x, center, 26) '
  f'| align(z, center, {f(ZC)}) | align(y, max, {f(YF + 0.06)})')
w('  | mat("silkscreen", color=(0.78, 0.79, 0.8), roughness=0.55)')
w(f'legend_l = text3d("AUTOFOCUS", height=1.2, depth=0.06) | rot(90, 0, 0) | align(x, center, -25.5) '
  f'| align(z, center, {f(ZC)}) | align(y, max, {f(YF + 0.06)})')
w('  | mat("silkscreen", color=(0.78, 0.79, 0.8), roughness=0.55)')

# ---- privacy shutter (slides down over the lens) ----
top = ZC + H / 2
sh_top = rrect(22, 6.6, 1.4)
w("shutter = union([")
w(f"    extrude2d({pts(sh_top)}, 0, 1.0) | bevel(top_rim, 0.35, segs=3) | move(0, {f(YF + 3.0)}, {f(top - 0.15)}),")
w(f"    box(22, 1.1, 3.6, at=(0, {f(YF - 0.5)}, {f(top - 0.9)})) | bevel(vertical, 0.5, segs=3)])")
w("  | add(box(0.6, 3.6, 0.6, at=" + pts3([(-2.4 + 1.2 * k, YF + 3.2, top + 0.9) for k in range(5)]) + "))")
w('  | mat("shutter_satin", color=(0.035, 0.036, 0.04), roughness=0.38)')

# ---- strain relief out of the back ----
sr = [(0, 0), (3.6, 0), (3.6, 1.2), (3.25, 2.0), (2.8, 3.6), (2.95, 4.0), (2.7, 4.4), (2.6, 5.8),
      (2.75, 6.2), (2.5, 6.6), (2.4, 8.0), (2.5, 8.4), (2.3, 8.8), (2.15, 11.0), (0, 11.0)]
w("strain_relief = revolve(" + pts(sr) + ", segs=48) | rot(-90, 0, 0) | move(0, "
  + f(YB - 0.4) + ", " + f(ZC - 3) + ")")
w('  | mat("tpe_black", color=(0.03, 0.03, 0.032), roughness=0.8)')

# ---- hinge-pin end caps with hex sockets ----
GUN = 'mat("gunmetal", color=(0.42, 0.43, 0.45), metallic=1.0, roughness=0.32)'
for name, sx in (("pin_cap_l", -1), ("pin_cap_r", 1)):
    w(f"{name} = cyl(3.4, 0.7, axis=x, segs=48, at=({f(sx * 21.85)}, {f(YH)}, {f(ZH)}))"
      f" | cut(cyl(1.25, 1.2, axis=x, segs=6, at=({f(sx * 22.2)}, {f(YH)}, {f(ZH)}))) | {GUN}")

w("# ======================= MOUNT (monitor clip / desk stand) =======================")
# ---- hinge barrel + cradle ----
w(f"_groove = torus(5.2, 0.32, segs=64, rings=12) | rot(0, 90, 0)")
w(f"barrel = cyl(5.2, 31, axis=x, segs=96, at=(0, {f(YH)}, {f(ZH)}))")
w(f"  | add(box(28, 9, 5, at=(0, {f(YH)}, {f(ZH - 3.2)})))")
w(f"  | cut(_groove, at=[({f(-12.5)}, {f(YH)}, {f(ZH)}), (12.5, {f(YH)}, {f(ZH)})])")
w('  | mat("mount_satin", color=(0.055, 0.056, 0.06), roughness=0.5)')

# ---- L-shaped clip body (top pad + front lip), YZ profile ----
lip_y0, lip_y1 = -13.2, -9.6
pad_z0, pad_z1 = 34.0, 39.5
k_r = (pad_z1 - pad_z0) / 2
KY, KZ = 16.0 - k_r, (pad_z0 + pad_z1) / 2          # knuckle axis of the back flap
prof = [(lip_y0, RUB + 0.8), (lip_y0 + 0.8, RUB), (lip_y1 - 0.8, RUB), (lip_y1, RUB + 0.8)]
prof += arc(lip_y1 + 1.5, pad_z0 - 1.5, 1.5, 180, 90, 6)[0:]          # inner fillet
prof += arc(KY, KZ, k_r, -90, 90, 16)                                  # back knuckle end
prof += arc(lip_y0 + 4, pad_z1 - 4, 4, 90, 180, 12)                    # outer front corner
w("_clip_prof = " + pts(prof))
w(f"clip = extrude2d(_clip_prof, {f(-CW / 2)}, {f(CW / 2)}) | bevel(top_rim, 0.9, segs=3) "
  f"| bevel(bottom_rim, 0.9, segs=3) | {YZ}")
# relief for the flap knuckles + pin hole + 1/4"-20 tripod insert pocket
w(f"  | cut(cyl(3.05, 6.4, axis=x, segs=64, at=[(-6, {f(KY)}, {f(KZ)}), (6, {f(KY)}, {f(KZ)})]))")
w(f"  | cut(cyl(0.8, 40, axis=x, segs=24, at=(0, {f(KY)}, {f(KZ)})))")
w(f"  | cut(cyl(3.6, 6, segs=64, at=(0, {f(YH)}, {f(pad_z0)})))")
w(f"  | cut(extrude2d({pts(rrect(26, 24, 3.0))}, 0, 2) | rot(90, 0, 0) | move(0, {f(lip_y0 + 0.45)}, 17))")
w('  | mat("mount_satin", color=(0.055, 0.056, 0.06), roughness=0.5)')

w(f"tripod_insert = pipe(3.6, 2.85, 2.6, segs=64) | move(0, {f(YH)}, {f(pad_z0 + 1.3 - 0.0)})")
w('  | mat("brass", color=(0.80, 0.62, 0.30), metallic=1.0, roughness=0.3)')

# ---- back flap (kick-stand), hinged on the knuckle ----
a = radians(FLAP_DEG)
d = (sin(a), -cos(a))          # down-back along the flap
n = (cos(a), sin(a))           # flap normal
t = 2.1                         # half thickness
s0 = 3.05
foot_z = RUB
# distance along d to reach foot_z for each offset edge
def edge(off):
    oy, oz = KY + n[0] * off, KZ + n[1] * off
    s_end = (oz - foot_z) / cos(a)
    return (oy + d[0] * s0, oz + d[1] * s0), (oy + d[0] * s_end, foot_z)
(a0, a1), (b0, b1) = edge(-t), edge(t)
flap_prof = [a0, a1, b1, b0]
# round the top end of the slab
flap_prof = [a1, b1, b0] + [(KY + d[0] * s0 + (n[0] * cos(radians(th)) - d[0] * sin(radians(th))) * t,
                             KZ + d[1] * s0 + (n[1] * cos(radians(th)) - d[1] * sin(radians(th))) * t)
                            for th in range(15, 180, 15)] + [a0]
w("_flap_prof = " + pts(flap_prof))
w(f"flap = extrude2d(_flap_prof, {f(-CW / 2)}, {f(CW / 2)}) | bevel(top_rim, 0.9, segs=3) "
  f"| bevel(bottom_rim, 0.9, segs=3) | {YZ}")
tw = t - 0.25                   # web slightly thinner than the slab: no coplanar booleans
web = [(KY + n[0] * -tw, KZ + n[1] * -tw), (KY + n[0] * -tw + d[0] * (s0 + 1.5), KZ + n[1] * -tw + d[1] * (s0 + 1.5)),
       (KY + n[0] * tw + d[0] * (s0 + 1.5), KZ + n[1] * tw + d[1] * (s0 + 1.5)), (KY + n[0] * tw, KZ + n[1] * tw)]
webs = [f"extrude2d({pts(web)}, {f(x0)}, {f(x0 + 5.6)})" for x0 in (-8.8, 3.2)]
knuck = [f"cyl(2.75, 5.6, axis=x, segs=64, at=({f(x0 + 2.8)}, {f(KY)}, {f(KZ)}))" for x0 in (-8.8, 3.2)]
w("  | add(union([" + ", ".join(webs) + f"]) | {YZ})")
w("  | add(union([" + ", ".join(knuck) + "]))")
w(f"  | cut(cyl(0.8, 40, axis=x, segs=24, at=(0, {f(KY)}, {f(KZ)})))")
w('  | mat("mount_satin", color=(0.055, 0.056, 0.06), roughness=0.5)')

w(f"flap_pin = cyl(0.8, {f(CW + 0.6)}, axis=x, segs=24, at=(0, {f(KY)}, {f(KZ)}))")
w('  | mat("gunmetal", color=(0.42, 0.43, 0.45), metallic=1.0, roughness=0.32)')

# ---- rubber pads ----
foot_c = ((a1[0] + b1[0]) / 2)
foot_w = abs(b1[0] - a1[0])
RUBBER = 'mat("rubber", color=(0.025, 0.025, 0.027), roughness=0.95)'
w(f"rubber_lip = box({f(CW - 2)}, {f(lip_y1 - lip_y0 - 0.6)}, {f(RUB + 0.2)}, z0=0, at=(0, {f((lip_y0 + lip_y1) / 2)}, 0)) | {RUBBER}")
w(f"rubber_foot = box({f(CW - 2)}, {f(foot_w - 0.4)}, {f(RUB + 0.2)}, z0=0, at=(0, {f(foot_c)}, 0)) | {RUBBER}")
w(f"rubber_grip = box({f(CW - 4)}, 0.9, 18, at=(0, {f(lip_y1 + 0.3)}, 17)) | bevel(vertical, 0.4) | {RUBBER}")

w("# ======================= CABLE + USB-C PLUG =======================")
cy0 = YB - 0.4 + 10.8
ctrl = [(0, cy0, ZC - 3), (0, cy0 + 8, ZC - 3.2), (0, cy0 + 17, ZC - 8), (1.5, 50, 36), (3, 52, 14),
        (5, 55, 1.75), (10, 64, 1.75), (20, 74, 1.75), (30, 86, 1.75), (30, 96, 1.75), (30, 104, 1.75)]
w(f"cable = tube(nurbs({pts3(ctrl)}, degree=3, segs=96), r=1.75)")
w('  | mat("cable_matte", color=(0.03, 0.03, 0.032), roughness=0.72)')
PY = 103.5
w(f"plug = box(11, 24, 6.4) | bevel(all, 2.2, segs=4) | move(30, {f(PY + 12)}, 3.2)")
w(f"  | cut([box(13, 0.5, 0.5, at=(30, {f(PY + 15 + 1.6 * i)}, 6.4)) for i in range(4)])")
w('  | mat("tpe_black", color=(0.03, 0.03, 0.032), roughness=0.8)')
usb = stadium(8.3, 2.5, 12)
usb_in = stadium(7.3, 1.6, 12)
w(f"usb_c = extrude2d({pts(usb)}, 0, 6.6, holes=[{pts(usb_in)}]) | rot(-90, 0, 0) | move(30, {f(PY + 23.6)}, 3.2)")
w('  | mat("nickel", color=(0.78, 0.78, 0.76), metallic=1.0, roughness=0.18)')
w(f"usb_c_tongue = box(5.6, 5.6, 0.6, at=(30, {f(PY + 23.6 + 3.6)}, 3.2))")
w('  | mat("pcb_black", color=(0.02, 0.02, 0.025), roughness=0.4)')

# ---- engine metadata: UVs, hierarchy, pivots (head tilts about the hinge axis) ----
HEAD = ["housing", "seam", "bezel", "glass", "lens_trim", "lens_baffle", "lens_aperture", "lens_sensor",
        "lens_element", "led", "als", "legend_r", "legend_l", "shutter", "strain_relief"]
MOUNT = ["barrel", "pin_cap_l", "pin_cap_r", "clip", "tripod_insert", "flap", "flap_pin",
         "rubber_lip", "rubber_foot", "rubber_grip"]
CABLE = ["cable", "plug", "usb_c", "usb_c_tongue"]
UV = ["housing", "bezel", "glass", "shutter", "clip", "flap", "barrel", "plug", "cable", "strain_relief"]
w("# ======================= ENGINE METADATA =======================")
for name in UV:
    w(f"{name} = {name} | unwrap(angle=50, margin=0.004)")
w("lens_trim = lens_trim | tangents(mode=\"radial\")")
for name in HEAD:
    w(f'{name} = {name} | group("webcam/head") | pivot(({f(0)}, {f(YH)}, {f(ZH)}))')
for name in MOUNT:
    w(f'{name} = {name} | group("webcam/mount") | pivot("base")')
for name in CABLE:
    w(f'{name} = {name} | group("webcam/cable")')

print("\n".join(out))

#!/usr/bin/env python3
"""Super Etendard generator: params.py + materials.py -> super_etendard.sculta

Built as manufactured: radome / fuselage seam, open cockpit with tub, seat and
panel, framed acrylic canopy, D-intakes with splitter plates and open ducts,
slotted wing (droop LE, box, double-slotted flap, aileron, fold joint,
dogtooth), cruciform tail with acorn fairing and rudder/elevators, open jet
pipe, parked undercarriage, tail hook, antennas and lights.

Usage: gen_super_etendard.py [--out FILE] [--level]
"""
import math
import sys

import numpy as np

import params as P
from materials import sculta as M

OUT = "super_etendard.sculta"
if "--out" in sys.argv:
    OUT = sys.argv[sys.argv.index("--out") + 1]
if "--level" in sys.argv:   # reference-matching variant: body frame, no static pitch
    P.PITCH = 0.0
    P._A = 0.0
# --gear-up (matching only, with --level): the in-flight pose of the photos taken with the
# gear retracted - no undercarriage, nose-gear bay closed flush (doors shut)
GEAR_UP = "--gear-up" in sys.argv
FOLDED = "--folded" in sys.argv     # r4d: outer wings folded up (parked 3-A-204, commons/c13)
CLEAN = "--clean" in sys.argv       # r4d: no pylons / drop tanks (parked 3-A-204)

L = []          # emitted lines
PARTS = []      # (name, material(s)) for the README / audit


def emit(s):
    L.append(s)


def f(v):
    return f"{v:.6f}".rstrip("0").rstrip(".") if abs(v) > 1e-9 else "0"


def pts2(ps):
    return "[" + ", ".join(f"({f(a)}, {f(b)})" for a, b in ps) + "]"


def pts3(ps):
    return "[" + ", ".join(f"({f(a)}, {f(b)}, {f(c)})" for a, b, c in ps) + "]"


def ccw(poly):
    a = 0.0
    for i in range(len(poly)):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % len(poly)]
        a += x0 * y1 - x1 * y0
    return poly if a > 0 else poly[::-1]


def pose():
    """level body frame -> static attitude: nose-up PITCH about the main axle."""
    return (f"move({f(-P.MAIN_X)}, 0, {f(-P.MAIN_R)}) | rot(0, {f(P.PITCH)}, 0)"
            f" | move({f(P.MAIN_X)}, 0, {f(P.MAIN_R)})")


def part(name, expr, mats):
    emit(f"{name} = {expr}\n  | {pose()}")
    PARTS.append((name, mats))


# --------------------------------------------------------------- interpolation
def pchip(xs, ys):
    xs = np.asarray(xs, float)
    ys = np.asarray(ys, float)
    h = np.diff(xs)
    d = np.diff(ys) / h
    m = np.zeros_like(ys)
    for k in range(1, len(xs) - 1):
        if d[k - 1] * d[k] <= 0:
            m[k] = 0
        else:
            w1 = 2 * h[k] + h[k - 1]
            w2 = h[k] + 2 * h[k - 1]
            m[k] = (w1 + w2) / (w1 / d[k - 1] + w2 / d[k])
    m[0], m[-1] = d[0], d[-1]

    def ev(x):
        x = min(max(x, xs[0]), xs[-1])
        k = min(np.searchsorted(xs, x) - 1, len(xs) - 2)
        k = max(k, 0)
        t = (x - xs[k]) / h[k]
        h00 = 2 * t**3 - 3 * t**2 + 1
        h10 = t**3 - 2 * t**2 + t
        h01 = -2 * t**3 + 3 * t**2
        h11 = t**3 - t**2
        return float(h00 * ys[k] + h10 * h[k] * m[k] + h01 * ys[k + 1] + h11 * h[k] * m[k + 1])
    return ev


FX = [s[0] for s in P.FUS]
FW, FZT, FZB, FZW, FN = (pchip(FX, [s[i] for s in P.FUS]) for i in range(1, 6))
SX = [s[0] for s in P.SPINE]
SE = pchip(SX, [s[1] for s in P.SPINE])
SS = pchip(SX, [s[2] for s in P.SPINE])
CX = [c[0] for c in P.CANOPY]
CH = pchip(CX, [c[1] for c in P.CANOPY])
Z0 = P.FRL
GUN_Z, GUN_Y = 0.47, 0.39                     # gun trough axis below FRL / off centre [A]
NGB_X0, NGB_X1 = P.NOSE_X - 0.62, P.NOSE_X + 0.30   # nose-gear bay [A]
NGB_W, NGB_TOP = 0.38, -0.38                  # bay width, ceiling (FRL)  [A]
DX = P.CK_DX                                  # cockpit furniture shift vs revision 1


def spine(x):
    if x < SX[0] or x > SX[-1]:
        return 0.0, 0.3
    return max(SE(x), 0.0), SS(x)


def fus_point(x, th):
    w, zt, zb, zw, n = FW(x), FZT(x), FZB(x), FZW(x), FN(x)
    c, s = math.cos(th), math.sin(th)
    y = w * math.copysign(abs(c) ** (2 / n), c)
    if s >= 0:
        z = zw + (zt - zw) * abs(s) ** (2 / n)
        e, sp = spine(x)
        if e > 0:
            z += e * max(0.0, 1 - (y / sp) ** 2) ** 1.5
    else:
        z = zw - (zw - zb) * abs(s) ** (2 / n)
    return y, z + Z0


def fus_halfwidth(x, zabs):
    """half width of the base fuselage section at absolute height zabs."""
    w, zt, zb, zw, n = FW(x), FZT(x), FZB(x), FZW(x), FN(x)
    zr = zabs - Z0
    h = (zt - zw) if zr >= zw else (zw - zb)
    u = min(abs(zr - zw) / h, 0.999999)
    return w * (1 - u ** n) ** (1 / n)


def fus_top_z(x, y):
    w, zt, zw, n = FW(x), FZT(x), FZW(x), FN(x)
    u = min(abs(y) / w, 0.999999)
    z = zw + (zt - zw) * (1 - u ** n) ** (1 / n)
    e, sp = spine(x)
    if e > 0:
        z += e * max(0.0, 1 - (y / sp) ** 2) ** 1.5
    return z + Z0


NF = 72


def fus_section(x):
    pts = [fus_point(x, 2 * math.pi * i / NF) for i in range(NF)]
    return ccw([(-z, y) for y, z in pts])       # loft frame for rot(0,90,0)


def stations(x0, x1, step, keys=()):
    xs = list(np.arange(x0, x1, step)) + [x0, x1] + [k for k in keys if x0 < k < x1]
    xs = sorted({round(float(v), 6) for v in xs})
    out = []
    for v in xs:          # drop near-duplicates (< 2 mm apart), keep the ends exact
        if out and v - out[-1] < 0.002 and v != x1:
            continue
        if out and v == x1 and v - out[-1] < 0.002:
            out[-1] = v
            continue
        out.append(v)
    return out


def xloft(secs):
    """secs: [(x, [(sx,sy)...])] lofted along +X (loft z -> world x)."""
    return "loft([" + ", ".join(f"({f(x)}, {pts2(p)})" for x, p in secs) + "]) | rot(0, 90, 0)"


def hdr():
    emit("# Super Etendard - GENERATED by gen_super_etendard.py, do not edit")
    emit("# station frame: nose at x=0 pointing -X, +Y starboard, z=0 ground")
    emit("smooth(38)")


# ------------------------------------------------------------------ fuselage
def intake_fade(t):
    """intake stand-off along the trunk: the duct fairing keeps most of its width
    back to the wing root (plan view of the 3-view), then blends into the side."""
    t = min(max(t, 0.0), 1.0)
    if t < 0.55:
        return 1.0 - 0.40 * t
    u = (t - 0.55) / 0.45
    return (1.0 - 0.40 * 0.55) * (1 - u * u * (3 - 2 * u))


def fuselage():
    keys = FX + SX
    nose = [(x, fus_section(x)) for x in
            sorted(set(stations(0.0, 0.25, 0.02) + stations(0.25, P.RADOME_END, 0.05)))]
    part("radome", f"{xloft(nose)}\n  | {M('se_radome')}", ["se_radome"])

    body = [(x, fus_section(x)) for x in stations(P.RADOME_END + 0.0015, P.FUS_END, 0.11, keys)]
    emit(f"_body = {xloft(body)}")

    # ---- D intakes (starboard; port mirrored by y -> -y) ---------------------
    # r4: the lip is the WIDEST point of the cowl (photos: a thin red-lined lip round a
    # black D opening, the cowl narrowing behind it). The stand-off is measured from the
    # fuselage max half-width AT THE LIP (constant), not from the local half-width, which
    # grows aft and used to make the cowl bulge out behind a recessed lip.
    y_lip = float(FW(P.INT_X0)) + P.INT_OUT

    def intake_sec(x, side, inner_gap, shrink, closed_inner=True):
        # r5: a TRUE D. The flat inboard side is the splitter plane (fuselage side + bleed
        # gap) and the outer lip is a half-superellipse bulging out FROM that plane, so the
        # lip curves back to the splitter at its top and bottom (parked, landing, ara crops).
        # r4f built the half-ellipse from a centre deep inside the fuselage: only its flat
        # apex stood outside the skin and the mouth read as a flat-sided slot.
        t = (x - P.INT_X0) / (P.INT_X1 - P.INT_X0)
        t = min(max(t, 0.0), 1.0)
        z0 = P.INT_Z0 + (0.10 * t ** 1.3)
        z1 = P.INT_Z1 - (0.22 * t ** 1.3)
        zc = (z0 + z1) / 2 + Z0
        B = (z1 - z0) / 2 - shrink
        ymid = fus_halfwidth(x, zc)
        y_s = ymid + P.SPLITTER_GAP                       # splitter plane
        off0 = y_lip - (fus_halfwidth(P.INT_X0, (P.INT_Z0 + P.INT_Z1) / 2 + Z0) + P.SPLITTER_GAP)
        y_out = y_s + off0 * intake_fade(t) - shrink
        if inner_gap is None:
            # cowl solid: from the splitter plane at the lip, widening inboard into the
            # fuselage behind it (the bleed-gap diverter wedge)
            deep = min(fus_halfwidth(x, z0 + Z0), fus_halfwidth(x, z1 + Z0)) - 0.05
            # r5b: the bleed slot behind the splitter stays open (dark) for 0.25 m, then the
            # wedge closes it by 0.70 m (landing photo: a dark slot the full height of the lip)
            k = min(max((x - P.INT_X0 - 0.25) / 0.45, 0.0), 1.0)
            y_in = (y_s - 0.010) + (deep - (y_s - 0.010)) * (k * k * (3 - 2 * k))
            y_d = y_s - 0.010
        else:
            y_in = y_s + inner_gap - P.SPLITTER_GAP
            y_d = y_in
        A = max(y_out - y_d, 0.01)
        n = 2.6   # r5c: fuller D (top corner at the splitter nearly square, landing drawing); D section: flat inboard (splitter), near-semicircular outer lip (photos)
        pts = []
        for i in range(25):
            th = -math.pi / 2 + math.pi * i / 24
            c, s = math.cos(th), math.sin(th)
            pts.append((y_d + A * c ** (2 / n), zc + B * math.copysign(abs(s) ** (2 / n), s)))
        pts = [(y_in, zc + B)] + pts[::-1] + [(y_in, zc - B)]
        pts = pts[1:-1] if not closed_inner else pts
        return [(-z, side * y) for y, z in pts]

    for side, tag in ((1, "R"), (-1, "L")):
        secs = [(x, ccw(intake_sec(x, side, None, 0.0)))
                for x in stations(P.INT_X0, P.INT_X1, 0.12)]
        emit(f"_intake_{tag} = {xloft(secs)}")
        # duct: opening between the splitter plane and the lip, turning inboard
        dsecs = []
        xd1 = P.DUCT_X1     # blind end ahead of the wing-root box
        for x in stations(P.INT_X0 - 0.10, xd1, 0.10):
            xe = max(x, P.INT_X0)
            s = intake_sec(xe, side, P.SPLITTER_GAP + 0.003, P.INT_LIP_T)
            # r5c: the mouth keeps its full D for 0.35 m behind the lip before the duct
            # shrinks and turns inboard (landing drawing: the mouth is open to its top corner)
            k = max(0.0, (x - P.INT_X0 - 0.35) / (xd1 - P.INT_X0 - 0.35))
            yz = [(side * sy, -sx) for sx, sy in s]           # back to (|y|, z)
            yc = sum(p[0] for p in yz) / len(yz)
            zc = sum(p[1] for p in yz) / len(yz)
            sc = 1 - 0.40 * k
            yz = [(yc + (y - yc) * sc - 0.28 * k ** 1.2, zc + (z - zc) * sc + 0.04 * k) for y, z in yz]
            dsecs.append((x, ccw([(-z, side * y) for y, z in yz])))
        emit(f"_duct_{tag} = {xloft(dsecs)} | {M('se_duct')}")
        # splitter plate: 6 mm sheet standing off the fuselage, ahead of the lip
        zc0 = (P.INT_Z0 + P.INT_Z1) / 2 + Z0
        yw = fus_halfwidth(P.INT_X0, zc0) + P.SPLITTER_GAP
        x0, x1 = P.INT_X0 - P.SPLITTER_LEN, P.INT_X0 + 0.03
        zlo, zhi = P.INT_Z0 + Z0 - 0.01, P.INT_Z1 + Z0 + 0.01
        poly = [(x0 + 0.10, zlo), (x1, zlo), (x1, zhi), (x0 + 0.05, zhi), (x0, zhi - 0.06),
                (x0, zlo + 0.12)]
        if side > 0:   # rot(-90,0,0): (px,py,h) -> (px, h, -py)
            pp = ccw([(px, -pz) for px, pz in poly])
            emit(f"_split_{tag} = extrude2d({pts2(pp)}, {f(yw - 0.006)}, {f(yw)}) | rot(-90, 0, 0)")
        else:          # rot(90,0,0): (px,py,h) -> (px, -h, py)
            pp = ccw([(px, pz) for px, pz in poly])
            emit(f"_split_{tag} = extrude2d({pts2(pp)}, {f(yw - 0.006)}, {f(yw)}) | rot(90, 0, 0)")

    # ---- cockpit openings ------------------------------------------------------
    sill = Z0 + P.SILL_Z
    emit(f"_ck_open = box({f(P.CK_X1 - P.CK_X0)}, 1.4, 1.0, at=({f((P.CK_X0 + P.CK_X1) / 2)}, 0, {f(sill + 0.5)})) | {M('se_cockpit_grey')}")
    tz0 = Z0 - 0.30
    # tub in two steps: under the windscreen the fuselage is only ~0.22 m wide at the
    # sill (r3 slimmer nose), so the front part is narrower to stay inside the skin
    steps = [(P.CK_TUB_X0, 2.12, 0.36), (2.11, 2.66, 0.50), (2.65, P.CK_TUB_X1, 0.62)]   # (x0, x1, width)
    for i, (a, b, w) in enumerate(steps):
        emit(f"_ck_tub_{i} = box({f(b - a)}, {f(w)}, {f(sill + 0.1 - tz0)}, at=({f((a + b) / 2)}, 0, {f((sill + 0.1 + tz0) / 2)})) | {M('se_cockpit_grey')}")
    emit("_ck_tub = _ck_tub_0 | add(_ck_tub_1) | add(_ck_tub_2)")
    # ---- jet pipe bore ---------------------------------------------------------
    nz = Z0 + P.NOZZLE_Z
    emit(f"_bore = cyl({f(P.NOZZLE_R + 0.004)}, 1.2, segs=96, axis=x, at=({f(P.FUS_END - 0.45)}, 0, {f(nz)})) | {M('se_soot')}")
    # ---- gun troughs (2 x DEFA 552 under the intakes) ---------------------------
    gz = Z0 - GUN_Z
    emit(f"_guns = cyl(0.042, 0.9, segs=24, axis=x, at=[({f(P.GUN_X - 0.25)}, {f(GUN_Y)}, {f(gz)}), ({f(P.GUN_X - 0.25)}, {f(-GUN_Y)}, {f(gz)})]) | {M('se_soot')}")
    # ---- nose-gear bay -----------------------------------------------------------
    emit(f"_ngbay = box({f(NGB_X1 - NGB_X0)}, {f(NGB_W)}, 0.40, at=({f((NGB_X0 + NGB_X1) / 2)}, 0, {f(Z0 + NGB_TOP - 0.20)})) | {M('se_paint_white')}")

    expr = (f"_body | add(_intake_R) | add(_intake_L) | add(_split_R) | add(_split_L)\n"
            f"  | {M('se_paint_grey')}\n"
            f"  | cut(_duct_R) | cut(_duct_L) | cut(_ck_open) | cut(_ck_tub) | cut(_bore) | cut(_guns)" + ("" if GEAR_UP else " | cut(_ngbay)") + "")
    part("fuselage", expr, ["se_paint_grey", "se_paint_white", "se_duct", "se_cockpit_grey", "se_soot"])


# -------------------------------------------------------------- canopy & cockpit
def canopy_sec(x, off, zbot, extend_down=0.0, n=2.25, m=40):
    sill = Z0 + P.SILL_Z
    a = fus_halfwidth(x, sill) + off
    h = CH(x) + off
    # parameter range so that the superellipse starts at zbot
    u = max(min((zbot - sill) / h, 0.999), 0.0)
    th0 = math.asin(u ** (n / 2))
    pts = []
    for i in range(m + 1):
        th = th0 + (math.pi - 2 * th0) * i / m
        c, s = math.cos(th), math.sin(th)
        pts.append((a * math.copysign(abs(c) ** (2 / n), c), sill + h * abs(s) ** (2 / n)))
    if extend_down:
        pts = [(pts[0][0], zbot - extend_down)] + pts + [(pts[-1][0], zbot - extend_down)]
    return pts


def ws_n(x):
    """r4f: windscreen section exponent: a flat front panel with flat side panels at the
    base (boxy superellipse, n = 5) easing into the round canopy section (2.25) at the bow."""
    t = (x - P.CANOPY[0][0]) / (P.WS_BOW_X - P.CANOPY[0][0])
    t = min(max(t, 0.0), 1.0)
    return 5.0 + (2.25 - 5.0) * t ** 1.5


def band_sec(x, o_out, o_in, zbot):
    outer = canopy_sec(x, o_out, zbot)
    inner = canopy_sec(x, o_in, zbot)
    return outer + inner[::-1]


def yz_to_loft(pts):
    return ccw([(-z, y) for y, z in pts])


def canopy():
    sill = Z0 + P.SILL_Z
    T = P.CANOPY_GLASS_T
    zb = sill + 0.0265
    g = M("se_glass")
    for name, x0, x1 in (("windscreen", P.CANOPY[0][0], P.WS_BOW_X - 0.0205),
                         ("canopy_glass", P.WS_BOW_X + 0.0205, P.CANOPY_GLASS_X1 - 0.0005)):
        nx = ws_n if name == "windscreen" else (lambda x: 2.25)
        outer = [(x, yz_to_loft(canopy_sec(x, 0.0, zb, n=nx(x)))) for x in stations(x0, x1, 0.035)]
        inner = [(x, yz_to_loft(canopy_sec(x, -T, zb, extend_down=0.08, n=nx(x))))
                 for x in stations(x0 + T, x1 - T, 0.035)]
        emit(f"_{name}_in = {xloft(inner)}")
        part(name, f"{xloft(outer)}\n  | {g} | cut(_{name}_in)", ["se_glass"])
    # r4f: windscreen corner posts (flat front panel + two side panels, photos ara, parked,
    # landing, underside): a 20 x 14 mm frame along each panel corner, 1.5 mm off the glass
    for side, tag in ((1, "R"), (-1, "L")):
        secs = []
        for x in stations(P.CANOPY[0][0] + 0.02, P.WS_BOW_X - 0.022, 0.035):
            n = ws_n(x)
            a = fus_halfwidth(x, sill); h = CH(x)
            # the front panel is a trapezoid narrowing upward: the posts run from 85 % of
            # the half-width at the base to 55 % at the bow (photos: frames converge upward)
            t = (x - P.CANOPY[0][0]) / (P.WS_BOW_X - P.CANOPY[0][0])
            yc = a * (0.85 - 0.30 * t)
            zr = h * max(1 - (yc / a) ** n, 1e-6) ** (1 / n)
            gy, gz = (yc / a) ** (n - 1) / a, (zr / h) ** (n - 1) / h
            gl = math.hypot(gy, gz); ny, nz_ = gy / gl, gz / gl
            ty, tz = -nz_, ny                       # along the section, tangent
            q = []
            for dn, dt in ((0.0015, -0.010), (0.0155, -0.010), (0.0155, 0.010), (0.0015, 0.010)):
                q.append((side * (yc + dn * ny + dt * ty), sill + zr + dn * nz_ + dt * tz))
            if side < 0:
                q = q[::-1]
            secs.append((x, ccw([(-z, y) for y, z in q])))
        part(f"windscreen_post_{tag}", f"{xloft(secs)} | {M('se_paint_grey')}", ["se_paint_grey"])
    # frames: windscreen arch and canopy rear arch (painted aluminium)
    for nm, x0, x1 in (("canopy_bow", P.WS_BOW_X - 0.02, P.WS_BOW_X + 0.02),
                       ("canopy_rear_frame", P.CANOPY_GLASS_X1, P.CANOPY_GLASS_X1 + 0.022)):
        secs = [(x, yz_to_loft(band_sec(x, 0.006, -T - 0.012, zb))) for x in stations(x0, x1, 0.02)]
        part(nm, f"{xloft(secs)} | {M('se_paint_grey')}", ["se_paint_grey"])
    # opaque aft fairing of the canopy
    xa0 = P.CANOPY_GLASS_X1 + 0.0225
    secs = [(x, yz_to_loft(canopy_sec(x, 0.0, zb))) for x in stations(xa0, P.CK_X1, 0.04)]
    part("canopy_aft_fairing", f"{xloft(secs)} | {M('se_paint_grey')}", ["se_paint_grey"])
    # sill rails (both sides)
    for side, tag in ((1, "R"), (-1, "L")):
        secs = []
        for x in stations(P.CK_X0 + 0.001, P.CK_X1, 0.06):
            ys = fus_halfwidth(x, sill)
            q = [(ys + 0.006, sill + 0.0005), (ys + 0.006, sill + 0.026),
                 (ys - 0.035, sill + 0.026), (ys - 0.035, sill + 0.0005)]
            secs.append((x, yz_to_loft([(side * y, z) for y, z in q])))
        part(f"canopy_sill_{tag}", f"{xloft(secs)} | {M('se_paint_grey')}", ["se_paint_grey"])

    # ---- cockpit contents ----------------------------------------------------
    fz = Z0 - 0.30   # tub floor
    part("ck_panel", f"box(0.05, 0.48, 0.296, at=({f(3.36 + DX)}, 0, {f(Z0 + 0.149)})) | {M('se_panel_black')}",
         ["se_panel_black"])
    # instrument dials: bezels on the aft face of the panel, glass faces
    dials = [(-0.18, 0.22), (-0.06, 0.22), (0.06, 0.22), (0.18, 0.22), (-0.12, 0.10), (0.0, 0.10), (0.12, 0.10),
             (-0.195, 0.06), (0.195, 0.06)]
    xb = 3.385 + DX
    # instanced (inst copies take the prototype's material - modeling-with-sculta)
    emit(f"_bezel = cyl(0.042, 0.02, segs=32, axis=x, at=({f(xb + 0.009)}, 0, {f(Z0)})) | {M('se_cockpit_grey')} | {pose()}")
    emit(f"_dial = cyl(0.034, 0.004, segs=32, axis=x, at=({f(xb + 0.0205)}, 0, {f(Z0)})) | {M('se_lens_clear')} | {pose()}")
    offs = [P.dir_world((0, dy, dz)) for dy, dz in dials]
    for proto, nm, mt in (("_bezel", "ck_dial_bezels", "se_cockpit_grey"), ("_dial", "ck_dial_faces", "se_lens_clear")):
        emit(f"{nm} = inst({proto}, at=[{', '.join(f'({f(a)}, {f(b)}, {f(c)})' for a, b, c in offs)}])")
        # Sculta names instance nodes <proto>_<i>; record those for the GLB gate
        PARTS.extend((f"{proto[1:]}_{i}", [mt]) for i in range(len(dials)))
    part("ck_coaming", f"box(0.20, 0.40, 0.05, at=({f(3.33 + DX)}, 0, {f(Z0 + 0.325)}))"
         f" | bevel(all, 0.012) | {M('se_panel_black')}", ["se_panel_black"])
    part("ck_hud", f"box(0.006, 0.13, 0.11, at=({f(3.30 + DX)}, 0, {f(Z0 + 0.41)}), rot=(0, -18, 0)) | {M('se_glass')}",
         ["se_glass"])
    part("ck_hud_base", f"box(0.10, 0.15, 0.05, at=({f(3.30 + DX)}, 0, {f(Z0 + 0.375)})) | {M('se_panel_black')}",
         ["se_panel_black"])
    for tag, sy in (("R", 1), ("L", -1)):
        part(f"ck_console_{tag}", f"box(1.05, 0.10, 0.30, at=({f(4.10 + DX)}, {f(sy * 0.285)}, {f(fz + 0.152)})) | bevel(all, 0.008)"
             f" | {M('se_panel_black')}", ["se_panel_black"])
    sx = 4.55 + DX
    part("seat_frame", f"union([box(0.10, 0.44, 0.92, at=({f(sx + 0.24)}, 0, {f(fz + 0.48)})),"
         f" box(0.42, 0.46, 0.20, at=({f(sx)}, 0, {f(fz + 0.125)})),"
         f" box(0.26, 0.40, 0.22, at=({f(sx + 0.20)}, 0, {f(fz + 0.98)}))])"
         f" | bevel(all, 0.015) | {M('se_cockpit_grey')}", ["se_cockpit_grey"])
    part("seat_cushion_pan", f"box(0.40, 0.40, 0.07, at=({f(sx - 0.01)}, 0, {f(fz + 0.262)})) | bevel(all, 0.02)"
         f" | {M('se_cushion')}", ["se_cushion"])
    part("seat_cushion_back", f"box(0.06, 0.38, 0.55, at=({f(sx + 0.155)}, 0, {f(fz + 0.58)})) | bevel(all, 0.02)"
         f" | {M('se_cushion')}", ["se_cushion"])
    hx, hz = sx + 0.06, fz + 1.05
    part("seat_handle", f"tube({pts3([(hx + 0.02, -0.10, hz - 0.02), (hx - 0.02, -0.09, hz + 0.05), (hx - 0.03, 0, hz + 0.07), (hx - 0.02, 0.09, hz + 0.05), (hx + 0.02, 0.10, hz - 0.02)])}, r=0.011)"
         f" | {M('se_handle_yellow')}", ["se_handle_yellow"])
    part("ck_stick", f"union([cyl(0.014, 0.42, at=({f(3.95 + DX)}, 0, {f(fz + 0.212)})), cyl(0.022, 0.12, at=({f(3.95 + DX)}, 0, {f(fz + 0.46)}))])"
         f" | {M('se_panel_black')}", ["se_panel_black"])


# ------------------------------------------------------------------ airfoils
def naca_half(xc, tc):
    xc = min(max(xc, 0.0), 1.0)
    return 5 * tc * (0.2969 * math.sqrt(xc) - 0.1260 * xc - 0.3516 * xc**2
                     + 0.2843 * xc**3 - 0.1036 * xc**4) + 0.0008 * xc


def piece_xz(le_af, c_af, tc, x_from, x_to, zc, nose="flat", m=22, tscale=1.0, tmin=0.0012):
    """closed polygon (x, z) of the chordwise strip [x_from, x_to] (absolute x)."""
    def ht(x):
        return max(naca_half((x - le_af) / c_af, tc) * c_af * tscale, tmin)
    xs = []
    for i in range(m + 1):     # cosine spacing toward LE of the airfoil
        u = 0.5 * (1 - math.cos(math.pi * i / m))
        xs.append(x_from + (x_to - x_from) * u)
    up = [(x, zc + ht(x)) for x in xs]
    lo = [(x, zc - ht(x)) for x in xs[::-1]]
    poly = up + lo
    if nose == "round":
        r = ht(x_from)
        arc = [(x_from - r * math.sin(math.pi * k / 10), zc - r * math.cos(math.pi * k / 10))
               for k in range(1, 10)]
        poly = up + lo + arc   # lo ends at x_from bottom; arc goes round the front to top
    if x_from <= le_af + 1e-9:
        poly = up[1:] + lo[:-1] + [(le_af, zc)]
    return poly


def span_loft(sections, side):
    """sections: [(y, [(x,z)...])] for y>=0 ; side +1 starboard / -1 port."""
    out = []
    for y, poly in sections:
        if side > 0:   # rot(-90,0,0): (sx,sy,h) -> (sx, h, -sy)
            out.append((y, ccw([(x, -z) for x, z in poly])))
        else:          # rot(90,0,0): (sx,sy,h) -> (sx, -h, sy)
            out.append((y, ccw([(x, z) for x, z in poly])))
    rot = "rot(-90, 0, 0)" if side > 0 else "rot(90, 0, 0)"
    return "loft([" + ", ".join(f"({f(y)}, {pts2(p)})" for y, p in out) + f"]) | {rot}"


# --------------------------------------------------------------------- wing
def w_le(y):
    return P.W_ROOT_LE + y * (P.W_TIP_LE - P.W_ROOT_LE) / P.W_SEMI


def w_c(y):
    return P.W_ROOT_C + (P.W_TIP_C - P.W_ROOT_C) * y / P.W_SEMI


def w_tc(y):
    return P.W_TC_ROOT + (P.W_TC_TIP - P.W_TC_ROOT) * y / P.W_SEMI


def w_z(y):
    return Z0 + P.WING_Z + y * math.tan(math.radians(P.W_DIHEDRAL))


def wing_piece(y0, y1, frac0, frac1, nose="flat", dogtooth=False, frac1_at=None, tip=False,
               gap_front=0.0, gap_back=0.0, m=22):
    """strip between chord fractions of the BASE chord; frac1_at=[(y, frac1)] overrides."""
    secs = []
    ys = [y0, y1]
    if frac1_at:
        ys = sorted(set(ys + [y for y, _ in frac1_at]))
    if tip:
        ys = ys + [y1 + 0.012, y1 + 0.022]
    for y in ys:
        le, c = w_le(y), w_c(y)
        le_af, c_af = (le - P.W_DT_EXT, c + P.W_DT_EXT) if dogtooth else (le, c)
        fr1 = frac1
        if frac1_at:
            for yy, ff in frac1_at:
                if abs(yy - y) < 1e-9:
                    fr1 = ff
        x_from = (le_af if frac0 is None else le + frac0 * c) + gap_front
        x_to = le + fr1 * c - gap_back
        ts = 1.0
        if tip and y > y1:
            ts = 0.62 if y < y1 + 0.015 else 0.25
        secs.append((y, piece_xz(le_af, c_af, w_tc(y), x_from, x_to, w_z(y), nose=nose, m=m,
                                 tscale=ts)))
    return secs


def fold(expr, side):
    """outer panel folded up about the hinge line (x axis at y = +-W_FOLD_Y, chord plane)."""
    if not FOLDED:
        return expr
    yF, zh = P.W_FOLD_Y, w_z(P.W_FOLD_Y) + P.W_FOLD_HZ
    return (f"{expr} | move(0, {f(-side * yF)}, {f(-zh)}) | rot({f(side * P.W_FOLD_DEG)}, 0, 0)"
            f" | move(0, {f(side * yF)}, {f(zh)})")


def wing(side, tag):
    g = P.W_GAP
    yF = P.W_FOLD_Y
    sl = P.SLAT_F
    pg = M("se_paint_grey")
    # droop leading edge (slats) -------------------------------------------------
    s1 = span_loft(wing_piece(0.30, P.W_DT_Y - 0.005, None, sl), side)
    s2 = span_loft(wing_piece(P.W_DT_Y + 0.005, yF - 0.005, None, sl, dogtooth=True), side)
    part(f"wing_slat_in_{tag}", f"{s1} | {pg}", ["se_paint_grey"])
    part(f"wing_slat_dt_{tag}", f"{s2} | {pg}", ["se_paint_grey"])
    s3 = span_loft(wing_piece(yF + 0.005, P.W_SEMI - 0.030, None, sl, dogtooth=True), side)
    part(f"wing_slat_out_{tag}", fold(f"{s3} | {pg}", side), ["se_paint_grey"])
    # inner wing box (root buried in the fuselage) -------------------------------
    r_fl = naca_half(P.FLAP_F, P.W_TC_ROOT)   # flap nose radius / chord (approx)
    box_te = P.FLAP_F - r_fl - 0.006
    fa = [(0.30, 1.0), (P.FLAP_Y[0] - 0.006, 1.0), (P.FLAP_Y[0] - 0.004, box_te),
          (P.AIL_Y[1] + 0.004, box_te), (P.AIL_Y[1] + 0.006, 1.0), (yF - 0.005, 1.0)]
    secs = wing_piece(0.30, yF - 0.005, sl, 1.0, frac1_at=fa, gap_front=g)
    part(f"wing_in_{tag}", f"{span_loft(secs, side)} | {pg}", ["se_paint_grey"])
    # outer folding panel ----------------------------------------------------------
    secs = wing_piece(yF + 0.005, P.W_SEMI - 0.030, sl, 1.0, gap_front=g)
    part(f"wing_out_{tag}", fold(f"{span_loft(secs, side)} | {pg}", side), ["se_paint_grey"])
    # tip cap with nav light ------------------------------------------------------
    secs = wing_piece(P.W_SEMI - 0.026, P.W_SEMI - 0.024, None, 1.0, tip=True, dogtooth=True)
    part(f"wing_tip_{tag}", fold(f"{span_loft(secs, side)} | {pg}", side), ["se_paint_grey"])
    yl = P.W_SEMI - 0.004
    xl = w_le(yl) - P.W_DT_EXT + 0.32
    lens = "se_lens_green" if side > 0 else "se_lens_red"
    part(f"navlight_{tag}", fold(f"sphere(0.05, segs=24) | scale(2.4, 0.7, 0.55) | move({f(xl)}, {f(side * yl)}, {f(w_z(yl))})"
         f" | {M(lens)}", side), [lens])
    # flap and aileron (rounded noses in the cove) -------------------------------------
    secs = wing_piece(P.FLAP_Y[0], P.FLAP_Y[1], P.FLAP_F, 1.0, nose="round")
    part(f"flap_{tag}", f"{span_loft(secs, side)} | {pg}", ["se_paint_grey"])
    secs = wing_piece(P.AIL_Y[0], P.AIL_Y[1], P.FLAP_F, 1.0, nose="round")
    part(f"aileron_{tag}", f"{span_loft(secs, side)} | {pg}", ["se_paint_grey"])
    if CLEAN:
        return
    # pylon ---------------------------------------------------------------------------
    yp = P.PYLON_Y
    le = w_le(yp)
    c = w_c(yp)
    x0, x1 = le + 0.05 * c, le + 0.45 * c
    zlow = w_z(yp) + P.TANK_DZ + P.TANK_R - 0.08      # foot sunk into the drop tank (also at its tapering rear)
    ztop = w_z(yp) - 0.01
    def pyl(zz, inset):
        pts = []
        for i in range(13):
            u = i / 12
            xx = x0 + inset + (x1 - x0 - 2 * inset) * u
            pts.append((xx, 0.035 * math.sin(math.pi * u) ** 0.6 + 0.004))
        pts += [(x, -y) for x, y in pts[::-1]]
        return ccw([(x, side * yp + y) for x, y in pts])
    part(f"pylon_{tag}", f"loft([({f(zlow)}, {pts2(pyl(zlow, 0.10))}), ({f(zlow + 0.06)}, {pts2(pyl(zlow + 0.06, 0.0))}),"
         f" ({f(ztop)}, {pts2(pyl(ztop, 0.0))})]) | {pg}", ["se_paint_grey"])
    # drop tank (r4) [P: c09 top view, user_photo_3/4/5, landing photo]: ogive nose,
    # parallel middle, long tapered tail; axis parallel to the fuselage datum
    L_, R_ = P.TANK_L, P.TANK_R
    prof = []
    n = 40
    for i in range(n + 1):
        u = L_ * i / n
        if u < 1.30:
            rr = R_ * math.sqrt(max(1 - ((1.30 - u) / 1.30) ** 2, 0.0)) ** 0.85
        elif u > L_ - 1.60:
            t = (u - (L_ - 1.60)) / 1.60
            rr = R_ * (1 - 0.82 * t ** 1.6)
        else:
            rr = R_
        prof.append((max(rr, 0.0005) if 0 < i < n else 0.0005, u))
    tz = w_z(yp) + P.TANK_DZ
    part(f"tank_{tag}", f"revolve({pts2([(0, 0)] + prof + [(0, L_)])}, segs=48) | rot(0, 90, 0)"
         f" | move({f(P.TANK_X0)}, {f(side * yp)}, {f(tz)}) | {pg}", ["se_paint_grey"])


# ------------------------------------------------------------------ tail
def fin():
    zr = Z0 + P.FIN_FILLET[0][0]    # root buried in the spine, above the jet-pipe bore
    zt = Z0 + P.FIN_TIP_Z
    le_pts = [(Z0 + zz, xx) for zz, xx in P.FIN_FILLET]
    slope = (P.FIN_TIP_LE - P.FIN_ROOT_LE) / (P.FIN_TIP_Z - P.FIN_ROOT_Z)

    def le(z):
        zr_ = z - Z0
        main = P.FIN_ROOT_LE + (zr_ - P.FIN_ROOT_Z) * slope
        if z <= le_pts[-1][0]:
            for (za, xa), (zb_, xb) in zip(le_pts, le_pts[1:]):
                if za <= z <= zb_:
                    return min(xa + (xb - xa) * (z - za) / (zb_ - za), main)
            return le_pts[0][1]
        return main

    te0 = P.FIN_ROOT_TE
    te1 = P.FIN_TIP_LE + P.FIN_TIP_C

    def te(z):
        return te0 + (te1 - te0) * (z - Z0 - P.FIN_ROOT_Z) / (P.FIN_TIP_Z - P.FIN_ROOT_Z)

    def sec(z, fr_from, fr_to, nose="flat", tscale=1.0):
        a, b = le(z), te(z)
        c = b - a
        tc = min(P.FIN_TC, 0.16 / c)
        x_from = a if fr_from is None else a + fr_from * c
        poly = piece_xz(a, c, tc, x_from, a + fr_to * c, 0.0, nose=nose, tscale=tscale)
        return ccw([(x, y) for x, y in poly])   # (x, y) section, loft along world z

    # r4c: the tip is cut on a line that rises aft by FIN_TIP_RISE (photos: the TE top corner
    # stands higher than the LE top corner); the loft runs up to the higher corner and the
    # wedge above the tilted line is cut away
    rise = P.FIN_TIP_RISE
    zt_hi = zt + rise
    tilt = math.atan2(rise, te(zt_hi) - le(zt))
    zr0, zr1 = Z0 + P.TP_Z + 0.14, zt - 0.10
    rf = P.RUDDER_F
    rte = rf - 0.006 / 1.6 - naca_half(rf, P.FIN_TC) - 0.004
    zs = sorted(set([zz for zz, _ in le_pts] + [Z0 + P.FIN_ROOT_Z + 0.25, zr0 - 0.006, zr0 - 0.004,
                     zr1 + 0.004, zr1 + 0.006, zt, zt_hi]))
    secs = []
    for z in zs:
        fr_to = rte if (zr0 - 0.005 < z < zr1 + 0.005) else 1.0
        secs.append((z, sec(z, None, fr_to)))
    loft = "loft([" + ", ".join(f"({f(z)}, {pts2(p)})" for z, p in secs) + "])"
    # acorn fairing at the tailplane junction (body of revolution along x)
    ax0, ax1, ar = P.TP_ROOT_LE - 0.30, te(Z0 + P.TP_Z) + 0.22, 0.105
    prof = []
    for i in range(21):
        u = i / 20
        prof.append((max(ar * (math.sin(math.pi * min(u / 0.35, 1) / 2) ** 0.8) * (1 - max(0, (u - 0.6) / 0.4) ** 2) ** 0.6, 0.0005),
                     ax0 + (ax1 - ax0) * u))
    rev = f"revolve({pts2([(0, ax0)] + prof + [(0, ax1)])}, segs=48) | rot(0, 90, 0) | move(0, 0, {f(Z0 + P.TP_Z)})"
    xc, zc = le(zt), zt
    wedge = (f"box(4.0, 1.0, 2.0) | move(2.0 - 0.3, 0, 1.0) | rot(0, {f(-math.degrees(tilt))}, 0)"
             f" | move({f(xc)}, 0, {f(zc)})")
    part("fin", f"{loft} | cut({wedge}) | add({rev})\n  | {M('se_paint_grey')}", ["se_paint_grey"])
    # rudder
    rs = [(z, sec(z, rf, 1.0, nose="round")) for z in (zr0, zr1)]
    part("rudder", "loft([" + ", ".join(f"({f(z)}, {pts2(p)})" for z, p in rs) + f"]) | {M('se_paint_grey')}",
         ["se_paint_grey"])
    # fin-tip antenna fairing (dielectric) + tail light
    tx0, tx1, tr = le(zt) - 0.05, te(zt) + 0.06, 0.062
    prof = [(tr * math.sin(math.pi * min(i / 20 / 0.3, 1) / 2) ** 0.7 * (1 - max(0, (i / 20 - 0.75) / 0.25) ** 2) ** 0.5 + 0.0005,
             tx0 + (tx1 - tx0) * i / 20) for i in range(21)]
    # fairing along the tilted tip: built level at the LE corner, then turned about it
    tx1 = tx0 + (te(zt_hi) + 0.06 - tx0) / math.cos(tilt)
    prof = [(tr * math.sin(math.pi * min(i / 20 / 0.3, 1) / 2) ** 0.7 * (1 - max(0, (i / 20 - 0.75) / 0.25) ** 2) ** 0.5 + 0.0005,
             tx0 + (tx1 - tx0) * i / 20) for i in range(21)]
    part("fin_tip_fairing", f"revolve({pts2([(0, tx0)] + prof + [(0, tx1)])}, segs=40) | rot(0, 90, 0)"
         f" | move({f(-xc)}, 0, 0) | rot(0, {f(-math.degrees(tilt))}, 0) | move({f(xc)}, 0, {f(zt - 0.005)}) | {M('se_paint_grey')}",
         ["se_paint_grey"])
    return le, te


def tailplane(side, tag):
    zc = Z0 + P.TP_Z
    sw = math.tan(math.radians(P.TP_LE_SWEEP))

    def le(y):
        return P.TP_ROOT_LE + y * sw

    def c(y):
        return P.TP_ROOT_C + (P.TP_TIP_C - P.TP_ROOT_C) * y / P.TP_SEMI

    ef = P.ELEV_F
    ete = ef - 0.002 - naca_half(ef, P.TP_TC) - 0.004
    ye0, ye1 = 0.20, P.TP_SEMI - 0.04
    ys = [0.0, ye0 - 0.006, ye0 - 0.004, ye1 + 0.004, ye1 + 0.006, P.TP_SEMI - 0.01, P.TP_SEMI, P.TP_SEMI + 0.012]
    secs = []
    for y in ys:
        a, cc = le(y), c(y)
        fr_to = ete if ye0 - 0.005 < y < ye1 + 0.005 else 1.0
        ts = 1.0 if y <= P.TP_SEMI else 0.35
        secs.append((y, piece_xz(a, cc, P.TP_TC, a, a + fr_to * cc, zc, tscale=ts)))
    part(f"tailplane_{tag}", f"{span_loft(secs, side)} | {M('se_paint_grey')}", ["se_paint_grey"])
    secs = [(y, piece_xz(le(y), c(y), P.TP_TC, le(y) + ef * c(y), le(y) + c(y), zc, nose="round"))
            for y in (ye0, ye1)]
    part(f"elevator_{tag}", f"{span_loft(secs, side)} | {M('se_paint_grey')}", ["se_paint_grey"])


# ------------------------------------------------------------------ engine
def engine():
    nz = Z0 + P.NOZZLE_Z
    r = P.NOZZLE_R
    # convergent nozzle ring: lips 2 cm proud of the tail, 1 mm clear of the bore
    # r4f: the pipe runs PIPE_EXT past the skin and converges slightly (photos: a separate
    # dark tube standing out of the rear fuselage, not a flush ring)
    x0, xs, x1 = P.FUS_END - 0.60, P.FUS_END, P.FUS_END + P.PIPE_EXT
    rt = r - 0.025                     # exit outer radius (convergent)
    outer = [(0, x0), (r - 0.001, x0), (r - 0.001, xs), (rt, x1 - 0.004), (rt - 0.006, x1 + 0.012), (0, x1 + 0.012)]
    bore = [(0, x0 - 0.1), (r - 0.022, x0 - 0.1), (r - 0.022, xs), (rt - 0.018, x1 - 0.03), (rt - 0.010, x1 + 0.03), (0, x1 + 0.03)]
    part("nozzle", f"revolve({pts2(outer)}, segs=96) | {M('se_nozzle')} | cut(revolve({pts2(bore)}, segs=96))"
         f" | rot(0, 90, 0) | move(0, 0, {f(nz)})", ["se_nozzle"])
    # turbine exhaust cone + flame-holder ring (soot)
    e = P.FUS_END - 13.90 + 0.5 * P.PIPE_EXT   # revision-1 cone stations, re-anchored on the pipe exit (r4f: half of the extension, deeper in the pipe)
    cone = [(0, 13.05 + e), (0.20, 13.05 + e), (0.20, 13.20 + e), (0.12, 13.50 + e), (0.04, 13.66 + e), (0, 13.68 + e)]
    part("exhaust_cone", f"revolve({pts2(cone)}, segs=64) | rot(0, 90, 0) | move(0, 0, {f(nz)}) | {M('se_soot')}",
         ["se_soot"])


# ------------------------------------------------------------------ undercarriage
def wheel(name, x, y, R, W, hub_mat, zc=None):
    """tyre with three tread grooves + hub. Revolved about z then laid on the y axis."""
    zc = R if zc is None else zc
    ri = R * 0.58
    hw = W / 2
    k = 0.03 * R
    q = W / 0.19      # shoulder / groove offsets scale with the tyre width
    prof = [(ri, -hw + 0.01), (R - 0.35 * W, -hw), (R - k * 2, -hw + 0.012 * q),
            (R - 0.002, -hw + 0.035 * q), (R, -hw + 0.05 * q)]
    # tread with three circumferential grooves
    th = hw - 0.05 * q
    gw = 0.0035 * q
    for g in (-th / 2.2, 0.0, th / 2.2):
        prof += [(R, g - gw - 0.001 * q), (R - 0.006, g - gw), (R - 0.006, g + gw), (R, g + gw + 0.001 * q)]
    prof += [(R, hw - 0.05 * q), (R - 0.002, hw - 0.035 * q), (R - k * 2, hw - 0.012 * q), (R - 0.35 * W, hw), (ri, hw - 0.01)]
    emit(f"_tyre_{name} = revolve({pts2([(0, -hw + 0.01)] + prof + [(0, hw - 0.01)])}, segs=96)"
         f" | {M('se_tyre')} | cut(cyl({f(ri - 0.0005)}, {f(W + 0.1)}, segs=96))")
    part(f"tyre_{name}", f"_tyre_{name} | rot(90, 0, 0) | move({f(x)}, {f(y)}, {f(zc)})", ["se_tyre"])
    hub = [(0, -hw + 0.005), (ri * 0.35, -hw + 0.005), (ri * 0.55, -hw + 0.03), (ri + 0.001, -hw + 0.02),
           (ri + 0.001, hw - 0.02), (ri * 0.55, hw - 0.03), (ri * 0.35, hw - 0.005), (0, hw - 0.005)]
    part(f"hub_{name}", f"revolve({pts2(hub)}, segs=64) | rot(90, 0, 0) | move({f(x)}, {f(y)}, {f(zc)})"
         f" | {M(hub_mat)}", [hub_mat])


def undercarriage():
    wht = "se_paint_white"
    # ---- main gear ----------------------------------------------------------
    for side, tag in ((1, "R"), (-1, "L")):
        x, yw, R = P.MAIN_X, side * P.MAIN_Y, P.MAIN_R
        wheel(f"main_{tag}", x, yw, R, P.MAIN_W, wht)
        yl = side * (P.MAIN_Y - 0.22)
        # wing underside height at the leg
        le, c = w_le(abs(yl)), w_c(abs(yl))
        zwing = w_z(abs(yl)) - naca_half((x - le) / c, w_tc(abs(yl))) * c
        ztop = zwing + 0.03
        zp = R + 0.20     # bottom of the outer cylinder
        part(f"mlg_strut_{tag}", f"union([cyl(0.062, {f(ztop - zp)}, segs=32, at=({f(x)}, {f(yl)}, {f((ztop + zp) / 2)})),"
             f" cyl(0.075, 0.05, segs=32, at=({f(x)}, {f(yl)}, {f(zp + 0.025)}))]) | {M(wht)}", [wht])
        part(f"mlg_piston_{tag}", f"cyl(0.046, 0.20, segs=32, at=({f(x)}, {f(yl)}, {f(R + 0.10)})) | {M('se_chrome')}",
             ["se_chrome"])
        ya0 = yl - side * 0.04
        ya1 = yw - side * (P.MAIN_W / 2 - 0.04)
        part(f"mlg_axle_{tag}", f"union([cyl(0.040, {f(abs(ya1 - ya0))}, segs=32, axis=y, at=({f(x)}, {f((ya0 + ya1) / 2)}, {f(R)})),"
             f" box(0.12, 0.10, 0.10, at=({f(x)}, {f(yl)}, {f(R + 0.01)}))]) | bevel(sharp, 0.01) | {M(wht)}", [wht])
        # torque links (front of the leg)
        part(f"mlg_links_{tag}", f"union([tube({pts3([(x - 0.07, yl, zp + 0.02), (x - 0.17, yl, zp - 0.06), (x - 0.07, yl, R + 0.04)])}, r=0.014)])"
             f" | {M(wht)}", [wht])
        # side brace to the fuselage belly
        xb = x + 0.05
        part(f"mlg_brace_{tag}", f"tube({pts3([(x, yl, ztop - 0.18), (xb, side * 0.36, Z0 - 0.45)])}, r=0.026) | {M(wht)}", [wht])
        # leg door (outboard of the strut, clear of the tyre)
        dy = yl + side * 0.085
        poly = [(x - 0.30, zp + 0.12), (x + 0.28, zp + 0.12), (x + 0.26, ztop - 0.02), (x - 0.26, ztop - 0.02)]
        ex = f"extrude2d({pts2(ccw([(px, -pz) for px, pz in poly]) if side > 0 else ccw([(px, pz) for px, pz in poly]))}, {f(abs(dy) - 0.004)}, {f(abs(dy) + 0.004)})"
        part(f"mlg_door_{tag}", f"{ex} | {'rot(-90, 0, 0)' if side > 0 else 'rot(90, 0, 0)'} | {M('se_paint_grey')}",
             ["se_paint_grey"])
    # ---- nose gear: twin wheels on a trailing link (photos refs/da_DA00018383_Si.jpg,
    # refs/da_DA00019997_Si.jpg); long leg because the aircraft sits nose-high ---------
    x, R, W, zc = P.NOSE_X, P.NOSE_R, P.NOSE_W, P.NOSE_ZC
    hy = P.NOSE_TRACK / 2
    wheel("nose_R", x, hy, R, W, wht, zc=zc)
    wheel("nose_L", x, -hy, R, W, wht, zc=zc)
    ceil = Z0 + NGB_TOP + 0.02      # 2 cm into the bay ceiling
    xs = x - P.NOSE_LINK             # leg axis, ahead of the axle (trailing link) r4
    zk = zc + 0.11                   # trailing-link pivot (knuckle)
    zp = zk + 0.34                   # bottom of the outer cylinder
    part("nlg_strut", f"union([cyl(0.058, {f(ceil - zp)}, segs=32, at=({f(xs)}, 0, {f((ceil + zp) / 2)})),"
         f" cyl(0.070, 0.05, segs=32, at=({f(xs)}, 0, {f(zp + 0.025)})),"
         f" cyl(0.042, 0.34, segs=24, axis=y, at=({f(xs)}, 0, {f(zp + 0.16)}))]) | {M(wht)}", [wht])
    part("nlg_piston", f"cyl(0.042, {f(zp - zk + 0.02)}, segs=32, at=({f(xs)}, 0, {f((zp + zk) / 2)})) | {M('se_chrome')}",
         ["se_chrome"])
    # knuckle + trailing arm to the axle, and the axle carrying both wheels
    ax_in = hy - W / 2 + 0.006
    part("nlg_link", f"union([box(0.12, 0.10, 0.09, at=({f(xs)}, 0, {f(zk)})),"
         f" tube({pts3([(xs, 0, zk), (x, 0, zc)])}, r=0.034),"
         f" cyl(0.030, {f(2 * ax_in + 0.04)}, segs=24, axis=y, at=({f(x)}, 0, {f(zc)}))]) | bevel(sharp, 0.006)"
         f" | {M(wht)}", [wht])
    # shock-strut / catapult cross tube from the leg to the arm (behind the leg)
    part("nlg_shock", f"tube({pts3([(xs + 0.05, 0, zp + 0.06), (x - 0.06, 0, zc + 0.05)])}, r=0.024) | {M(wht)}", [wht])
    # nose-gear doors, hanging open on each side of the bay
    zd0, zd1 = Z0 + NGB_TOP - 0.50, Z0 + NGB_TOP - 0.10
    for side in (1, -1):
        dy = side * (NGB_W / 2 + 0.012)
        poly = [(NGB_X0 + 0.04, zd0 + 0.06), (NGB_X1 - 0.04, zd0), (NGB_X1 - 0.04, zd1), (NGB_X0 + 0.04, zd1)]
        if side > 0:
            ex = f"extrude2d({pts2(ccw([(px, -pz) for px, pz in poly]))}, {f(dy - 0.004)}, {f(dy + 0.004)}) | rot(-90, 0, 0)"
        else:
            ex = f"extrude2d({pts2(ccw([(px, pz) for px, pz in poly]))}, {f(-dy - 0.004)}, {f(-dy + 0.004)}) | rot(90, 0, 0)"
        part(f"nlg_door_{'R' if side > 0 else 'L'}", f"{ex} | {M('se_paint_grey')}", ["se_paint_grey"])


# ------------------------------------------------------------------ details
def details(fin_le, fin_te):
    # radome tip: lightning-protection cap (the Super Etendard has no nose boom) [P]
    part("radome_tip", f"sphere(0.016, segs=24) | move(0.008, 0, {f(Z0 + P.FUS[0][4])}) | {M('se_steel')}", ["se_steel"])
    # chin pitot, ahead of the nose-gear bay [P: refs/da_DA00019997_Si.jpg]
    zc_ = Z0 + FZB(1.15) + 0.01
    part("pitot", f"union([tube({pts3([(1.20, 0.10, zc_ + 0.02), (1.17, 0.10, zc_ - 0.10), (1.02, 0.10, zc_ - 0.12)])}, r=0.009),"
         f" cyl(0.006, 0.05, segs=24, axis=x, at=(0.995, 0.10, {f(zc_ - 0.12)}))]) | {M('se_steel')}", ["se_steel"])
    # refuelling probe housing (r4): a horizontal tube on the nose top, its rounded front
    # overhanging the radome base, carried on a narrow web faired into the skin; the probe
    # nozzle shows as a dark cap at the front [P: sem_04, user_photo_4, landing photo]
    x0, x1 = P.PROBE
    zf, zr = Z0 + P.PROBE_Z[0], Z0 + P.PROBE_Z[1]
    tilt = math.degrees(math.atan2(zr - zf, x1 - x0))      # rear end higher

    def za(u):
        return zf + (zr - zf) * (u - x0) / (x1 - x0)
    r = P.PROBE_R
    n = 20
    L_ = math.hypot(x1 - x0, zr - zf)
    prof = []
    for i in range(n + 1):           # hemispherical front, constant tube, tapered tail
        u = L_ * i / n
        if u < r:
            rr = math.sqrt(max(r * r - (r - u) ** 2, 0.0))
        elif u > L_ - 0.35:
            rr = r * (1 - 0.55 * ((u - (L_ - 0.35)) / 0.35) ** 2)
        else:
            rr = r
        prof.append((max(rr, 0.0005) if 0 < i < n else 0.0005, u))
    # full-width fairing under the tube, blending into the nose top (no visible neck)
    web = []
    for u in stations(x0 + 0.10, x1, 0.10):
        zt = fus_top_z(u, 0.0)
        zlo, zhi = zt - 0.06, za(u)
        if zhi < zlo + 0.02:
            zhi = zlo + 0.02
        web.append((u, ccw([(-zlo, -r * 0.75), (-zlo, r * 0.75), (-zhi, r * 0.45), (-zhi, -r * 0.45)])))   # r5: slim web, the tube stands clear (parked crop)
    tube = (f"revolve({pts2([(0, 0)] + prof + [(0, L_)])}, segs=48) | rot(0, 90, 0) | rot(0, {f(-tilt)}, 0)"
            f" | move({f(x0)}, 0, {f(zf)})")
    part("probe_fairing", f"union([{tube}, {xloft(web)}]) | {M('se_paint_grey')}", ["se_paint_grey"])
    za = zf
    part("probe_tip", f"sphere({f(r * 0.45)}, segs=32) | scale(0.5, 1, 1) | move({f(x0 + 0.014)}, 0, {f(za + 0.001)})"
         f" | {M('se_paint_black')}", ["se_paint_black"])
    # radome base ring (bare metal band, visible in every close photo) r4
    ring = []
    for u in (P.RADOME_END - 0.004, P.RADOME_END + 0.004, P.RADOME_END + 0.014, P.RADOME_END + 0.022):
        pts = [fus_point(u, 2 * math.pi * i / NF) for i in range(NF)]
        zw = FZW(u) + Z0
        g = 0.0015 if 0.0 < u - P.RADOME_END < 0.018 else -0.002   # r5: flush seam band (no bright raised ring in parked, landing, ara)
        sec = []
        for y, z in pts:
            d = math.hypot(y, z - zw)
            sec.append((y * (1 + g / d), zw + (z - zw) * (1 + g / d)))
        ring.append((u, ccw([(-z, y) for y, z in sec])))
    part("radome_ring", f"{xloft(ring)} | {M('se_steel')}", ["se_steel"])
    # gun muzzles inside their troughs
    gz = Z0 - GUN_Z
    for tag, sy in (("R", 1), ("L", -1)):
        part(f"gun_muzzle_{tag}", f"pipe(0.022, 0.014, 0.18) | rot(0, 90, 0) | move({f(P.GUN_X - 0.15)}, {f(sy * GUN_Y)}, {f(gz)})"
             f" | {M('se_soot')}", ["se_soot"])
    # stowed tail hook (white with a black point)
    hx0, hx1 = P.HOOK_X
    zb0 = Z0 + FZB(hx0) - 0.02
    zb1 = Z0 + FZB(hx1) - 0.06
    part("tail_hook", f"tube({pts3([(hx0, 0, zb0 + 0.06), (hx0 + 0.4, 0, zb0 - 0.01), (hx1 - 0.15, 0, zb1 + 0.01)])}, r=0.032)"
         f" | {M('se_paint_white')}", ["se_paint_white"])
    part("tail_hook_point", f"tube({pts3([(hx1 - 0.16, 0, zb1 + 0.012), (hx1, 0, zb1 - 0.005), (hx1 + 0.05, 0, zb1 + 0.04)])}, r=0.036)"
         f" | {M('se_paint_black')}", ["se_paint_black"])
    # blade antennas (spine and belly)
    def blade(name, x, ybase, zbase, h, ln, up=True):
        s = 1 if up else -1
        poly = [(x, 0), (x + ln, 0), (x + ln * 0.85, s * h), (x + ln * 0.55, s * h)]
        pz = [(px, zbase + pz_) for px, pz_ in poly]
        pp = ccw([(px, -pzz) for px, pzz in pz])
        return f"extrude2d({pts2(pp)}, {f(ybase - 0.006)}, {f(ybase + 0.006)}) | rot(-90, 0, 0)"
    x_sp = 6.3
    z_sp = fus_point(x_sp, math.pi / 2)[1] - 0.01
    x_bl = 9.6
    z_bl = fus_point(x_bl, -math.pi / 2)[1] + 0.01
    part("antenna_top", f"{blade('a', x_sp, 0, z_sp, 0.16, 0.30)} | {M('se_paint_black')}", ["se_paint_black"])
    part("antenna_belly", f"{blade('b', x_bl, 0, z_bl, 0.13, 0.26, up=False)} | {M('se_paint_black')}", ["se_paint_black"])
    # anti-collision beacon on the spine and tail light under the fin fairing
    xb = 5.4
    zbk = fus_point(xb, math.pi / 2)[1]
    part("beacon", f"sphere(0.06, segs=24) | scale(1.6, 1, 0.7) | move({f(xb)}, 0, {f(zbk)}) | {M('se_lens_red')}",
         ["se_lens_red"])
    zt = Z0 + P.FIN_TIP_Z - 0.005
    part("tail_light", f"sphere(0.03, segs=16) | scale(1.5, 1, 1) | move({f(fin_te(zt) + 0.045)}, 0, {f(zt)}) | {M('se_lens_clear')}",
         ["se_lens_clear"])


def main():
    hdr()
    fuselage()
    canopy()
    for s, t in ((1, "R"), (-1, "L")):
        wing(s, t)
    fle, fte = fin()
    for s, t in ((1, "R"), (-1, "L")):
        tailplane(s, t)
    engine()
    if not GEAR_UP:
        undercarriage()
    details(fle, fte)
    open(OUT, "w").write("\n".join(L) + "\n")
    with open(OUT.replace(".sculta", ".parts.txt"), "w") as fh:
        for n, ms in PARTS:
            fh.write(f"{n}\t{','.join(ms)}\n")
    print(f"wrote {OUT}: {len(PARTS)} parts, {sum(len(l) for l in L) / 1024:.0f} KiB")


if __name__ == "__main__":
    main()

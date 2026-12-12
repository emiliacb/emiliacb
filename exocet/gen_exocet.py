#!/usr/bin/env python3
"""Parametric generator for an exterior scale model of the Exocet AM39.

Exterior skin only, built like a plastic model kit: every section of the
airframe, every flying surface and every bolt-on fitting is its own part.
Nothing inside the skin is modelled.

Dimensions come from public data (length 4.69 m, body diameter 0.35 m,
span about 1.1 m) and were proportioned against photographs of the
missile (Argentine Navy Super Etendard 3-A-202 carriage, a museum display
round and an AM39 under a Rafale at Le Bourget).

Frame: Z-up, millimetres. Missile axis along +X, tail base at x=0, nose
tip at x=4690. Roll angle phi is measured from +Z towards +Y.
Suspension lugs on top (phi=0), cable raceway on the port side
(phi=270), wings and tail fins in line, in an X at 45/135/225/315.

Usage:
  python3 gen_exocet.py              > exocet.sculta
  python3 gen_exocet.py --exploded   > exocet_exploded.sculta
  python3 gen_exocet.py --game       > out/exocet_game.sculta   (solid exterior, no internals)
"""
import math
import sys

EXPLODED = "--exploded" in sys.argv
GAME = "--game" in sys.argv          # solid exterior only (game collider / LOD input)

# ---------------------------------------------------------------- dimensions
L = 4690.0           # overall length
R = 175.0            # body radius (350 mm)
CH = 1.6             # joint chamfer, gives the visible seam between sections

# Section joints along x (tail base -> nose)
J = {
    "aft_closure":      (0.0, 120.0),
    "tail_section":     (120.0, 820.0),
    "motor_section":    (820.0, 1650.0),
    "center_section":   (1650.0, 2700.0),
    "guidance_section": (2700.0, 3970.0),
    "seeker_band":      (3970.0, 4190.0),
    "radome":           (4190.0, L),
}

# Wing (cropped delta, swept leading edge, slightly forward-swept trailing edge)
W_ROOT = (1120.0, 2300.0)     # (TE, LE) at the body surface
W_TIP = (1500.0, 1620.0)      # (TE, LE) at the tip
W_SPAN = 375.0                # from the body surface -> 1.10 m tip to tip
W_T = (22.0, 7.0)             # thickness root / tip

# Tail control fins, in line with the wings
F_ROOT = (90.0, 335.0)
F_TIP = (215.0, 265.0)
F_SPAN = 200.0
F_T = (12.0, 4.0)
F_HINGE_X = 215.0

WING_PHI = [45.0, 135.0, 225.0, 315.0]
LUG_X = [1769.0, 2531.0]       # 30 in (762 mm) heavy-store lug spacing
UMB_X = 2150.0
RACEWAY = (430.0, 3880.0)

# Exploded-view offsets (dx along the axis, radial push for surfaces)
EX = {
    "aft_closure": -520.0, "tail_section": -260.0, "motor_section": 0.0,
    "center_section": 260.0, "guidance_section": 520.0,
    "seeker_band": 780.0, "radome": 1040.0,
}
EX_WING_R, EX_FIN_R = 330.0, 260.0
EX_LUG_Z, EX_UMB_Z, EX_PAD_Z = 260.0, 200.0, 150.0
EX_RACE_R, EX_STRAP_R, EX_ANT_R = 260.0, 380.0, 230.0
EX_NOZ_DX = -420.0


def ex(name):
    return EX[name] if EXPLODED else 0.0


def f(v):
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def pts(seq):
    return "[" + ", ".join(f"({f(a)}, {f(b)})" for a, b in seq) + "]"


def v3(p):
    return f"({f(p[0])}, {f(p[1])}, {f(p[2])})"


def radial(phi_deg, r):
    p = math.radians(phi_deg)
    return (r * math.sin(p), r * math.cos(p))     # (y, z)


out = []


def w(line=""):
    out.append(line)


def rev_x(profile, segs=128):
    """Revolve an (r, x) profile around the missile axis (+X)."""
    return f"revolve({pts(profile)}, segs={segs}) | rot(0, 90, 0)"


def section_profile(x0, x1, c0=CH, c1=CH):
    return [(0, x0), (R - c0, x0), (R, x0 + c0), (R, x1 - c1), (R - c1, x1), (0, x1)]


def moved(dx=0.0, dy=0.0, dz=0.0):
    if abs(dx) + abs(dy) + abs(dz) < 1e-9:
        return ""
    return f" | move({f(dx)}, {f(dy)}, {f(dz)})"


# --------------------------------------------------------------- fastener rings
SCREW_PROTO = "_screw = cyl(3.1, 1.5, segs=16, z0=-0.6) | bevel(top_rim, 0.6, segs=2)"
SCREW_BASE = "_screw_ax = cyl(4.2, 2.2, segs=6, z0=-0.8) | bevel(top_rim, 0.5)"


def screw_ring(x, n=24, phase=7.5, skip=()):
    res = []
    for k in range(n):
        phi = phase + k * 360.0 / n
        if any(abs(((phi - s + 180) % 360) - 180) < 9 for s in skip):
            continue
        y, z = radial(phi, R)
        res.append(((x, y, z), (-phi, 0.0, 0.0)))
    return res


def inst_line(name, proto, items, group, dx=0.0):
    at = "[" + ", ".join(v3((p[0] + dx, p[1], p[2])) for p, _ in items) + "]"
    rot = "[" + ", ".join(v3(r) for _, r in items) + "]"
    return f'{name} = inst({proto}, at={at}, rot={rot}, group="{group}", name="{name}")'


# --------------------------------------------------------------- panel grooves
def groove_axial(x0, x1, phi, depth=0.9, width=1.8):
    y, z = radial(phi, R)
    return (f"box({f(x1 - x0)}, {f(width)}, {f(2 * depth + 2)}) | move({f((x0 + x1) / 2)}, 0, {f(R)})"
            f" | rot({f(-phi)}, 0, 0)")


def groove_circ(x, phi0, phi1, depth=0.9, width=1.8, step=4.0):
    parts = []
    n = max(1, int(math.ceil(abs(phi1 - phi0) / step)))
    d = (phi1 - phi0) / n
    for i in range(n):
        pm = phi0 + (i + 0.5) * d
        chord = 2 * R * math.sin(math.radians(abs(d) / 2)) + 1.2
        parts.append(f"box({f(width)}, {f(chord)}, {f(2 * depth + 2)}) | move({f(x)}, 0, {f(R)})"
                     f" | rot({f(-pm)}, 0, 0)")
    return parts


def panel(x0, x1, phi0, phi1):
    g = [groove_axial(x0, x1, phi0), groove_axial(x0, x1, phi1)]
    g += groove_circ(x0, phi0, phi1) + groove_circ(x1, phi0, phi1)
    return g


def panel_screws(x0, x1, phi0, phi1, pitch=55.0, inset=9.0):
    items = []
    dphi = math.degrees(inset / R)
    pa, pb = phi0 + dphi, phi1 - dphi
    xa, xb = x0 + inset, x1 - inset
    nx = max(2, int((xb - xa) / pitch) + 1)
    arc = math.radians(pb - pa) * R
    nphi = max(2, int(arc / pitch) + 1)
    for i in range(nx):
        x = xa + (xb - xa) * i / (nx - 1)
        for phi in (pa, pb):
            y, z = radial(phi, R)
            items.append(((x, y, z), (-phi, 0.0, 0.0)))
    for j in range(1, nphi - 1):
        phi = pa + (pb - pa) * j / (nphi - 1)
        for x in (xa, xb):
            y, z = radial(phi, R)
            items.append(((x, y, z), (-phi, 0.0, 0.0)))
    return items


# --------------------------------------------------------------- flying surfaces
def airfoil(te, le, t):
    c = le - te
    wdg = 0.2 * c
    return [(te, -0.5), (te + wdg, -t / 2), (le - wdg, -t / 2), (le - 1.2, -0.9),
            (le, 0.0), (le - 1.2, 0.9), (le - wdg, t / 2), (te + wdg, t / 2), (te, 0.5)]


def surface_loft(root, tip, span, thick, embed):
    """Loft along +Z from inside the body (R - embed) to the tip."""
    def at(h):
        s = (h - R) / span
        te = root[0] + (tip[0] - root[0]) * s
        le = root[1] + (tip[1] - root[1]) * s
        t = thick[0] + (thick[1] - thick[0]) * s
        return airfoil(te, le, t)
    h0, h1 = R - embed, R + span
    # a tiny rounded cap: last section pulled in by 1.5 mm
    tip_in = [(x, y * 0.45) for x, y in at(h1)]
    secs = [(h0, at(h0)), (h1 - 1.5, at(h1 - 1.5)), (h1, tip_in)]
    body = ", ".join(f"({f(h)}, {pts(p)})" for h, p in secs)
    return f"loft([{body}])"


# ============================================================== structure helpers
T = 3.5                       # skin thickness
RB = R - T                    # skin bore
FR_IN = RB - 22.0             # ring-frame inner radius
SP_IN, SP_OUT = RB - 9.0, RB - 0.5   # coupling spigot (fits the next section's bore)
INT_DY = -1350.0 if EXPLODED else 0.0   # internals are laid out in front of the kit
EX_PANEL_R = 260.0


def ring(ri, ro, xa, xb, segs=128):
    return (f"{rev_x([(0, xa), (ro, xa), (ro, xb), (0, xb)], segs)}"
            f" | cut({rev_x([(0, xa - 1), (ri, xa - 1), (ri, xb + 1), (0, xb + 1)], segs)})")


def frame(x, w_=10.0):
    return ring(FR_IN, RB + 0.6, x - w_ / 2, x + w_ / 2)


def coupling(x1):
    """Forward joint: a ring frame plus a spigot that slides into the next section."""
    return [ring(FR_IN, RB + 0.6, x1 - 18, x1 - 8), ring(SP_IN, SP_OUT, x1 - 18, x1 + 30)]


def bulkhead(x, holes=(), w_=8.0):
    e = f"cyl({f(RB + 0.6)}, {f(w_)}, axis=x, segs=128, at=({f(x)}, 0, 0))"
    for (y, z, r) in holes:
        e += f" | cut(cyl({f(r)}, {f(w_ + 4)}, axis=x, segs=48, at=({f(x)}, {f(y)}, {f(z)})))"
    return e


STRINGER_PHI = [22.5 + 45 * k for k in range(8)]


def stringers(x0, x1):
    """Longitudinal stiffeners riveted to the inside of the skin, between the joints."""
    xa, xb = x0 + 6, x1 - 20
    out_ = []
    for phi in STRINGER_PHI:
        y, z = radial(phi, RB - 4.2)
        out_.append(f"box({f(xb - xa)}, 7, 9) | rot({f(-phi)}, 0, 0)"
                    f" | move({f(0.5 * (xa + xb))}, {f(y)}, {f(z)})")
    return out_


def shell(x0, x1, extra=(), fwd=True, stiff=True):
    """Thin-walled section: skin, stringers, ring frames/bulkheads, forward coupling spigot."""
    if GAME:
        return rev_x(section_profile(x0, x1))
    inner = [(0, x0 - 1), (RB, x0 - 1), (RB, x1 + 1), (0, x1 + 1)]
    adds = list(extra) + (coupling(x1) if fwd else []) + (stringers(x0, x1) if stiff else [])
    e = f"{rev_x(section_profile(x0, x1))} | cut({rev_x(inner)})"
    if adds:
        e += f" | add(union([{', '.join(adds)}]))"
    return e


def sector(phi0, phi1, xa, xb, ri, ro, n=14):
    """Annular-sector prism along x (for access-panel cut-outs)."""
    outer = [(-ro * math.cos(math.radians(phi0 + (phi1 - phi0) * k / n)),
              ro * math.sin(math.radians(phi0 + (phi1 - phi0) * k / n))) for k in range(n + 1)]
    inner = [(-ri * math.cos(math.radians(phi1 - (phi1 - phi0) * k / n)),
              ri * math.sin(math.radians(phi1 - (phi1 - phi0) * k / n))) for k in range(n + 1)]
    return f"extrude2d({pts(outer + inner)}, {f(xa)}, {f(xb)}) | rot(0, 90, 0)"


PAINT = 'mat("paint_white", color=(0.78, 0.78, 0.75), roughness=0.42)'
SURF = 'mat("paint_white_surface", color=(0.79, 0.79, 0.76), roughness=0.4)'
INTERNAL = []          # names, for grouping


def panel_parts(sec, name, x0, x1, phi0, phi1, dx):
    """Removable access panel: a patch of skin, its cut-out (1.2 mm gap) and its screws."""
    g = math.degrees(1.2 / R)
    hole = sector(phi0 - g, phi1 + g, x0 - 1.2, x1 + 1.2, RB - 2, R + 3)
    pm = 0.5 * (phi0 + phi1)
    py, pz = radial(pm, EX_PANEL_R if EXPLODED else 0.0)
    w(f"{name} = {ring(RB, R, x0 - 6, x1 + 6)} | intersect({sector(phi0, phi1, x0, x1, RB - 3, R + 3)})")
    w(f"  | {PAINT}" + moved(dx, py, pz))
    w(inst_line(f"screws_{name}", "_screw", panel_screws(x0, x1, phi0, phi1), f"exocet/{sec}",
                0.0).replace("at=[", "at=[", 1))
    if EXPLODED:  # move the panel screws with the panel
        out[-1] = inst_line(f"screws_{name}", "_screw",
                            [((p[0] + dx, p[1] + py, p[2] + pz), r)
                             for p, r in panel_screws(x0, x1, phi0, phi1)], f"exocet/{sec}")
    else:
        out[-1] = inst_line(f"screws_{name}", "_screw", panel_screws(x0, x1, phi0, phi1),
                            f"exocet/{sec}")
    return hole


def internal(name, expr, material, dx, dz=0.0):
    if GAME:
        return
    w(f"{name} = {expr}")
    w(f"  | {material}" + moved(dx, INT_DY, dz))
    INTERNAL.append(name)


M_PRIMER = 'mat("primer_green", color=(0.36, 0.42, 0.26), roughness=0.6)'
M_STEEL = 'mat("case_steel", color=(0.2, 0.21, 0.22), metallic=0.6, roughness=0.45)'
M_OLIVE = 'mat("case_olive", color=(0.2, 0.22, 0.13), roughness=0.55)'
M_BOX = 'mat("avionics_grey", color=(0.3, 0.31, 0.32), metallic=0.3, roughness=0.5)'
M_ALU = 'mat("bare_alu", color=(0.7, 0.71, 0.72), metallic=1.0, roughness=0.35)'
M_LOOM = 'mat("loom_black", color=(0.02, 0.02, 0.022), roughness=0.7)'
M_GOLD = 'mat("antenna_gold", color=(0.85, 0.62, 0.3), metallic=1.0, roughness=0.3)'
M_BURNT = 'mat("burnt_steel", color=(0.19, 0.18, 0.17), metallic=1.0, roughness=0.55)'

# ============================================================== header
w("# Exocet AM39 -- scale model kit (skin, structure, generic internals), gen_exocet.py"
  + (" (exploded view)" if EXPLODED else ""))
w('units("mm")')
w("smooth(40)")
w(SCREW_PROTO)
w(SCREW_BASE)
w()

# ---------------------------------------------------------------- aft closure
x0, x1 = J["aft_closure"]
aft = [(0, 0), (150, 0), (156, 1.5), (159.5, 5), (162, 14), (166, 40),
       (170.5, 75), (173.8, 105), (R, x1 - CH), (R - CH, x1), (0, x1)]
aft_in = [(0, 12), (146, 12), (152, 24), (158, 45), (163, 75), (166.5, 100), (RB, 112),
          (RB, x1 + 1), (0, x1 + 1)]
dx = ex("aft_closure")
if GAME:
    w(f"aft_closure = {rev_x(aft)}")
else:
    w(f"aft_closure = {rev_x(aft)} | cut({rev_x(aft_in)})")
    w(f"  | add(union([{', '.join(coupling(x1))}]))")
w("  | cut(cyl(46, 40, axis=x, segs=96, at=[(0, 64, 0), (0, -64, 0)]))")
w("  | cut(cyl(12.5, 40, axis=x, segs=48, at=(0, 0, -104)))")
w(f"  | {PAINT}" + moved(dx))
items = []
for k in range(20):
    a = math.radians(9 + k * 18)
    items.append(((0.0, 138 * math.sin(a), 138 * math.cos(a)), (0.0, -90.0, 0.0)))
w(inst_line("screws_base", "_screw_ax", items, "exocet/aft", dx))
for name, y in (("nozzle_port", -64.0), ("nozzle_stbd", 64.0)):
    outer = [(0, 2), (45, 2), (45, 30), (43, 34), (43, 62), (0, 62)]
    inner = [(0, 1), (41.5, 1), (38.5, 9), (31, 23), (24.5, 38), (22, 46), (24, 54), (30, 63), (0, 63)]
    ndx = dx + (EX_NOZ_DX if EXPLODED else 0.0)
    w(f"{name} = {rev_x(outer, 96)} | cut({rev_x(inner, 96)})")
    w(f"  | {M_BURNT}" + moved(ndx, y, 0))
w()

# ---------------------------------------------------------------- tail section
x0, x1 = J["tail_section"]
dx = ex("tail_section")
fin_holes = []
for phi in WING_PHI:
    fin_holes.append(f"cyl(13, 30, segs=32, z0={f(R - 20)}, at=({f(F_HINGE_X)}, 0, 0)) | rot({f(-phi)}, 0, 0)")
hole = None
w(f"tail_section = {shell(x0, x1, [frame(300), frame(560)])}")
w(f"  | cut(union([{', '.join(fin_holes)}]))")
tail_hole = sector(-22 - math.degrees(1.2 / R), 22 + math.degrees(1.2 / R), 330 - 1.2, 700 + 1.2, RB - 2, R + 3)
w(f"  | cut({tail_hole})")
w(f"  | {PAINT}" + moved(dx))
w(inst_line("screws_tail", "_screw", screw_ring(x0 + 14) + screw_ring(x1 - 14), "exocet/tail", dx))
panel_parts("tail", "panel_tail", 330, 700, -22, 22, dx)
for i, phi in enumerate(WING_PHI, 1):
    loft = surface_loft(F_ROOT, F_TIP, F_SPAN, F_T, 10.0)
    boss = f"cyl(25, 14, segs=48, z0={f(R - 8)}, at=({f(F_HINGE_X)}, 0, 0))"
    spindle = f"cyl(10, 44, segs=32, z0={f(R - 48)}, at=({f(F_HINGE_X)}, 0, 0))"
    ry, rz = radial(phi, EX_FIN_R if EXPLODED else 0.0)
    w(f"fin_{i} = {loft} | add({boss}) | add({spindle}) | rot({f(-phi)}, 0, 0)")
    w(f"  | {SURF}" + moved(dx, ry, rz))
    # electromechanical fin actuator: gearbox, motor, output shaft to the fin spindle
    act = (f"box(140, 64, 56, at=(230, 0, 100)) | bevel(all, 4, segs=2)"
           f" | add(cyl(21, 104, axis=x, segs=40, at=(350, 0, 98)) | bevel(all, 2))"
           f" | add(cyl(9, 44, segs=24, z0=126, at=({f(F_HINGE_X)}, 0, 0)))"
           f" | add(box(40, 40, 6, at=(392, 0, 98)))"
           f" | rot({f(-phi)}, 0, 0)")
    internal(f"fin_actuator_{i}", act, M_BOX, dx)
# exhaust plumbing: blast tube from the motor's aft dome, split to the twin nozzles
internal("blast_tube", ring(60, 72, 200, 846, 96) + " | add(" + ring(60, 84, 826, 846, 96) + ")",
         M_STEEL, dx)
manifold = ("box(90, 236, 124, at=(160, 0, 0)) | bevel(all, 12, segs=3)"
            " | add(cyl(72, 40, axis=x, segs=64, at=(215, 0, 0)))"
            " | add(cyl(40, 54, axis=x, segs=64, at=[(88, 64, 0), (88, -64, 0)]))"
            " | cut(cyl(30, 60, axis=x, segs=48, at=[(86, 64, 0), (86, -64, 0)]))")
internal("nozzle_manifold", manifold, M_STEEL, dx)
w()

# ---------------------------------------------------------------- motor section
x0, x1 = J["motor_section"]
dx = ex("motor_section")
SPIG_X = (1350.0, 1950.0)
w(f"motor_section = {shell(x0, x1, [frame(907), frame(1235, 14), frame(1577)])}")
w(f"  | cut(union([{', '.join(groove_circ(1235, -180, 180, step=6.0))}]))")
w("  | cut(union([" + ", ".join(
    f"cyl(11.6, 30, segs=24, z0={f(R - 20)}, at=({f(SPIG_X[0])}, 0, 0)) | rot({f(-p)}, 0, 0)"
    for p in WING_PHI) + "]))")
w(f"  | {PAINT}" + moved(dx))
items = screw_ring(x0 + 14) + screw_ring(x1 - 14) + screw_ring(1235 - 16, 32, 5.625) \
    + screw_ring(1235 + 16, 32, 5.625)
w(inst_line("screws_motor", "_screw", items, "exocet/motor", dx))
for i, phi in enumerate(WING_PHI, 1):
    loft = surface_loft(W_ROOT, W_TIP, W_SPAN, W_T, 12.0)
    shoe = (f"box(150, 40, 26, at=({f(W_ROOT[1] - 120)}, 0, {f(R + 2)}))"
            " | bevel(all, 3, segs=2)")
    spig = " | ".join(f"add(cyl(11, 24, segs=24, z0={f(R - 26)}, at=({f(sx)}, 0, 0)))" for sx in SPIG_X)
    ry, rz = radial(phi, EX_WING_R if EXPLODED else 0.0)
    w(f"wing_{i} = {loft} | add({shoe}) | {spig} | rot({f(-phi)}, 0, 0)")
    w(f"  | {SURF}" + moved(dx, ry, rz))
# sealed solid-propellant motor case (casing only): domes, skirts, aft boss
case = [(0, 832), (84, 832), (84, 846), (100, 849), (120, 856), (136, 866), (146, 878), (150, 892),
        (150, 1580), (146, 1594), (136, 1606), (118, 1617), (90, 1626), (50, 1631), (0, 1633)]
mc = (f"{rev_x(case)}"
      f" | add({ring(149, 157, 900, 914)}) | add({ring(149, 157, 1570, 1584)})"
      f" | add({ring(149, 151.5, 1100, 1300)})")
internal("motor_case", mc, M_STEEL, dx)
w()

# ---------------------------------------------------------------- center section
x0, x1 = J["center_section"]
dx = ex("center_section")
strongback = f"box(870, 80, 20, at=(2175, 0, {f(RB - 10 + 0.6)}))"
w(f"center_section = {shell(x0, x1, [frame(1726, 12), frame(2150), frame(2624, 12), strongback])}")
w("  | cut(union([" + ", ".join(
    f"cyl(11.6, 30, segs=24, z0={f(R - 20)}, at=({f(SPIG_X[1])}, 0, 0)) | rot({f(-p)}, 0, 0)"
    for p in WING_PHI) + "]))")
w(f"  | cut({sector(150 - 0.4, 210 + 0.4, 1880 - 1.2, 2420 + 1.2, RB - 2, R + 3)})")
w(f"  | {PAINT}" + moved(dx))
w(inst_line("screws_center", "_screw", screw_ring(x0 + 14, skip=WING_PHI) + screw_ring(x1 - 14),
            "exocet/center", dx))
panel_parts("center", "panel_belly", 1880, 2420, 150, 210, dx)
ear = ([(-30, R - 6), (30, R - 6), (30, R + 6), (22, R + 14)]
       + [(22 * math.cos(math.radians(a)), R + 26 + 22 * math.sin(math.radians(a)))
          for a in range(0, 181, 10)]
       + [(-22, R + 14), (-30, R + 6)])
hole_l = [(10.5 * math.cos(math.radians(a)), R + 26 + 10.5 * math.sin(math.radians(a)))
          for a in range(0, 360, 15)]
for i, x in enumerate(LUG_X, 1):
    lug = (f"extrude2d({pts(ear)}, -9, 9, holes=[{pts(hole_l)}]) | rot(90, 0, 0)"
           f" | add(box(96, 58, 16, at=(0, 0, {f(R - 3)})) | bevel(vertical, 10, segs=3))"
           f" | add(cyl(7, 34, segs=24, z0={f(R - 40)}, at=[(-32, 0, 0), (32, 0, 0)]))")
    w(f"lug_{i} = {lug} | move({f(x)}, 0, 0)")
    w('  | mat("zinc_steel", color=(0.66, 0.64, 0.56), metallic=1.0, roughness=0.38)'
      + moved(dx, 0, EX_LUG_Z if EXPLODED else 0.0))
    for side, phi in (("p", -34.0), ("s", 34.0)):
        w(f"sway_pad_{i}{side} = box(84, 52, 10, at=({f(x)}, 0, {f(R + 1)}))"
          f" | bevel(vertical, 8, segs=2) | rot({f(-phi)}, 0, 0)")
        py, pz = radial(phi, EX_PAD_Z if EXPLODED else 0.0)
        w('  | mat("doubler_grey", color=(0.6, 0.61, 0.6), metallic=0.2, roughness=0.5)'
          + moved(dx, py, pz))
w(f"umbilical = cyl(36, 22, segs=64, z0={f(R - 8)}, at=({f(UMB_X)}, 0, 0))"
  " | bevel(top_rim, 2, segs=2)"
  f" | add(cyl(26, 8, segs=48, z0={f(R + 13)}, at=({f(UMB_X)}, 0, 0)) | bevel(top_rim, 1.2))"
  f" | cut(cyl(16, 10, segs=48, z0={f(R + 17)}, at=({f(UMB_X)}, 0, 0)))"
  f" | add(box(18, 8, 6, at=({f(UMB_X + 30)}, 0, {f(R + 15)})))"
  f" | add(cyl(22, 44, segs=48, z0={f(R - 50)}, at=({f(UMB_X)}, 0, 0)))")
w('  | mat("connector_olive", color=(0.17, 0.18, 0.12), metallic=0.3, roughness=0.55)'
  + moved(dx, 0, EX_UMB_Z if EXPLODED else 0.0))
# sealed payload case (casing only), bolted to the two end frames
pc = [(0, 1716), (156, 1716), (156, 1730), (146, 1730), (146, 2614), (156, 2614), (156, 2628),
      (0, 2628)]
pcase = (f"{rev_x(pc)}"
         " | add(torus(16, 5, segs=32, at=[(1990, 0, 146), (2360, 0, 146)]) | rot(0, 0, 0))")
internal("payload_case", pcase, M_OLIVE, dx)
w()

# ---------------------------------------------------------------- guidance section
x0, x1 = J["guidance_section"]
dx = ex("guidance_section")
P = [("panel_guid_stbd", 2860, 3240, 112, 158), ("panel_guid_port", 3330, 3760, 202, 248),
     ("panel_guid_top", 2960, 3420, -20, 20)]
bh = [bulkhead(2752, [(0, 0, 58), (-95, 95, 17)]), bulkhead(3928, [(0, 0, 58), (-95, 95, 17)])]
w(f"guidance_section = {shell(x0, x1, [frame(3000), frame(3320), frame(3650)] + bh)}")
cuts = []
for _, a, b, p0, p1 in P:
    g = math.degrees(1.2 / R)
    cuts.append(sector(p0 - g, p1 + g, a - 1.2, b + 1.2, RB - 2, R + 3))
w(f"  | cut(union([{', '.join(cuts)}]))")
w(f"  | {PAINT}" + moved(dx))
w(inst_line("screws_guidance", "_screw", screw_ring(x0 + 14) + screw_ring(x1 - 14),
            "exocet/guidance", dx))
for name, a, b, p0, p1 in P:
    panel_parts("guidance", name, a, b, p0, p1, dx)
for i, x in enumerate((3050.0, 3560.0), 1):
    ay, az = radial(180.0, EX_ANT_R if EXPLODED else 0.0)
    w(f"altimeter_antenna_{i} = box(140, 92, 12, at=({f(x)}, 0, {f(-(R - 1))}))"
      " | bevel(vertical, 12, segs=3) | bevel(bottom_rim, 2.5, segs=2)")
    w('  | mat("radome_tan", color=(0.62, 0.6, 0.52), roughness=0.6)' + moved(dx, ay, az))
# equipment tray and generic avionics boxes
tray = ("box(1160, 290, 8, at=(3340, 0, -62))"
        " | add(box(1160, 12, 30, at=[(3340, 139, -77), (3340, -139, -77)]))")
internal("equipment_tray", tray, M_ALU, dx)
fins = ", ".join(f"(2900, {f(-80 + 20 * k)}, 101)" for k in range(9))
internal("inertial_unit", "box(200, 200, 150, at=(2900, 0, 17)) | bevel(all, 5, segs=2)"
         f" | add(box(176, 5, 22, at=[{fins}]))", M_BOX, dx)
conn = ", ".join(f"(3044, {f(y)}, {f(z)})" for y, z in ((-60, 20), (0, 20), (60, 20), (-30, -25), (30, -25)))
internal("flight_computer", "box(280, 230, 110, at=(3190, 0, -3)) | bevel(all, 5, segs=2)"
         f" | add(cyl(13, 16, axis=x, segs=24, at=[{conn}]))", M_BOX, dx)
internal("altimeter_unit", "box(200, 180, 90, at=(3480, 0, -13)) | bevel(all, 4, segs=2)"
         " | add(cyl(9, 14, axis=x, segs=20, at=[(3586, -40, -13), (3586, 40, -13)]))", M_BOX, dx)
internal("power_unit", "box(220, 200, 130, at=(3730, 0, 7)) | bevel(all, 5, segs=2)"
         " | add(box(200, 6, 18, at=[(3730, -60, 81), (3730, -20, 81), (3730, 20, 81), (3730, 60, 81)]))",
         M_BOX, dx)
internal("cable_loom", "tube(nurbs([(2700, -95, 95), (3000, -104, 101), (3350, -92, 97),"
         " (3700, -100, 99), (3975, -95, 95)], degree=3, segs=64), r=11)", M_LOOM, dx)
w()

# ---------------------------------------------------------------- seeker section + radome
x0, x1 = J["seeker_band"]
dx = ex("seeker_band")
w(f"seeker_band = {shell(x0, x1, stiff=False, extra=[bulkhead(4015, [(0, 0, 40), (-95, 95, 17)])])}")
w('  | mat("band_navy", color=(0.035, 0.045, 0.075), roughness=0.38)' + moved(dx))
w(inst_line("screws_band", "_screw", screw_ring(x0 + 14), "exocet/seeker", dx))
internal("seeker_electronics", "cyl(118, 110, axis=x, segs=96, at=(4080, 0, 0)) | bevel(all, 4, segs=2)"
         " | add(box(60, 90, 40, at=(4080, 0, 128)))", M_BOX, dx)
slots = [(4257, y, z) for y in range(-96, 97, 24) for z in range(-90, 91, 18)
         if (y * y + z * z) ** 0.5 < 106]
gimbal = ("cyl(58, 16, axis=x, segs=64, at=(4146, 0, 0))"
          " | add(box(16, 296, 30, at=(4160, 0, 0)))"
          " | add(box(96, 14, 34, at=[(4205, 141, 0), (4205, -141, 0)]))"
          " | add(cyl(9, 300, axis=y, segs=24, at=(4250, 0, 0)))")
internal("seeker_gimbal", gimbal, M_ALU, dx)
internal("seeker_antenna", "cyl(122, 12, axis=x, segs=128, at=(4252, 0, 0)) | bevel(all, 2)"
         f" | cut(box(4, 20, 4, at=[{', '.join(v3(s) for s in slots)}]))", M_GOLD, dx)

x0, x1 = J["radome"]
dx = ex("radome")
cyl_len, rn = 40.0, 24.0


def blunt_ogive(Lo):
    rho = (R * R + Lo * Lo) / (2 * R)
    x0b = Lo - math.sqrt((rho - rn) ** 2 - (rho - R) ** 2)
    yt = rn * (rho - R) / (rho - rn)
    xt = x0b - math.sqrt(rn * rn - yt * yt)
    xa = x0b - rn
    return rho, x0b, yt, xt, xa


Lo = 400.0
for _ in range(60):
    rho, x0b, yt, xt, xa = blunt_ogive(Lo)
    Lo += (x1 - x0 - cyl_len) - (Lo - xa)
rho, x0b, yt, xt, xa = blunt_ogive(Lo)
base_x = x0 + cyl_len
to_x = lambda s: base_x + (Lo - s)
og = [(0, to_x(xa))]
a_t = math.atan2(yt, x0b - xt)
for k in range(1, 13):
    a = a_t * k / 12
    og.append((rn * math.sin(a), to_x(x0b - rn * math.cos(a))))
for k in range(1, 49):
    s = xt + (Lo - xt) * (k / 48) ** 1.15
    r = math.sqrt(max(rho * rho - (Lo - s) ** 2, 0)) + R - rho
    og.append((r, to_x(s)))
prof = [(0, x0), (R - CH, x0), (R, x0 + CH)] + list(reversed(og))
# inner surface: 8 mm wall measured along the normal, open base that takes the spigot
WALL = 8.0
inner = []
for i in range(1, len(og) - 1):
    r, xx = og[i]
    dr = og[i + 1][0] - og[i - 1][0]
    dxx = og[i + 1][1] - og[i - 1][1]
    slope = abs(dr / dxx) if abs(dxx) > 1e-9 else 50.0
    ri_ = r - WALL * math.sqrt(1 + slope * slope)
    if ri_ > 8 and xx > x0 + 52:
        inner.append((min(ri_, RB - 4.5), xx))
inner.sort(key=lambda p: p[1])                     # base -> tip
tip_x = inner[-1][1] + 1.0
inner = [(0, x0 - 1), (RB, x0 - 1), (RB, x0 + 45), (RB - 4.5, x0 + 46)] + inner + [(0, tip_x)]
w(f"radome = {rev_x(prof)}" + ("" if GAME else f" | cut({rev_x(inner)})"))
w('  | mat("radome_grey", color=(0.6, 0.62, 0.63), roughness=0.3)' + moved(dx))
w()

# ---------------------------------------------------------------- cable raceway
rx0, rx1 = RACEWAY
side = [(rx0, R - 9), (rx0 + 70, R + 19), (rx1 - 70, R + 19), (rx1, R - 9)]
chan = [(rx0 + 76, R - 14), (rx0 + 76, R + 15), (rx1 - 76, R + 15), (rx1 - 76, R - 14)]
ry = EX_RACE_R if EXPLODED else 0.0
w(f"raceway = extrude2d({pts(side)}, -22, 22) | bevel(all, 2.5, segs=2)"
  f" | cut(extrude2d({pts(chan)}, -18, 18)) | rot(180, 0, 0)")
w(f"  | {SURF}" + moved(0, -ry, 0))
straps = [rx0 + 160 + i * (rx1 - rx0 - 320) / 7 for i in range(8)]
sy = EX_STRAP_R if EXPLODED else 0.0
w("raceway_straps = box(26, 32, 54, at=["
  + ", ".join(v3((x, R + 8, 0)) for x in straps) + "]) | bevel(all, 2, segs=2) | rot(180, 0, 0)")
w('  | mat("doubler_grey", color=(0.6, 0.61, 0.6), metallic=0.2, roughness=0.5)' + moved(0, -sy, 0))
cables = []
for k, zc in enumerate((-12, -4, 4, 12)):
    yc = R + 6 + (k % 2) * 4
    cables.append(f"tube(nurbs([({f(rx0 + 60)}, {f(R - 12)}, {f(zc)}), ({f(rx0 + 120)}, {f(yc)}, {f(zc)}),"
                  f" ({f(rx1 - 120)}, {f(yc)}, {f(zc)}), ({f(rx1 - 60)}, {f(R - 12)}, {f(zc)})],"
                  f" degree=2, segs=48), r=3.6)")
w(f"raceway_cables = union([{', '.join(cables)}]) | rot(180, 0, 0)")
w(f"  | {M_LOOM}" + moved(0, -(ry * 0.55), 0))
w()

# ---------------------------------------------------------------- engine metadata
UV = ["aft_closure", "tail_section", "motor_section", "center_section", "guidance_section",
      "seeker_band", "radome", "raceway"] + [f"wing_{i}" for i in range(1, 5)] \
    + [f"fin_{i}" for i in range(1, 5)]
for p in UV:
    w(f"{p} = {p} | unwrap(angle=50, margin=0.004)")
groups = {
    "exocet/aft": ["aft_closure", "nozzle_port", "nozzle_stbd"],
    "exocet/tail": ["tail_section", "panel_tail"] + [f"fin_{i}" for i in range(1, 5)],
    "exocet/motor": ["motor_section"] + [f"wing_{i}" for i in range(1, 5)],
    "exocet/center": ["center_section", "panel_belly", "lug_1", "lug_2", "umbilical"]
                     + [f"sway_pad_{i}{s}" for i in (1, 2) for s in "ps"],
    "exocet/guidance": ["guidance_section", "panel_guid_stbd", "panel_guid_port", "panel_guid_top",
                        "altimeter_antenna_1", "altimeter_antenna_2"],
    "exocet/seeker": ["seeker_band", "radome"],
    "exocet/raceway": ["raceway", "raceway_straps", "raceway_cables"],
    "exocet/internal": INTERNAL,
}
for gname, parts in groups.items():
    for p in parts:
        w(f'{p} = {p} | group("{gname}")')

print("\n".join(out))

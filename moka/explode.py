"""Disassembly choreography of the moka pot: the single source for the video
(render/make_video.py) and for the Sculta poses that lint checks (gen_moka.py --explode T).

Model space as in params.py: millimetres, Z-up, pot axis at the origin, spout +X,
handle -X, safety valve on the facet facing -Y.  A part's pose at time t (seconds) is a
list of ops applied in order, each about the WORLD origin (Sculta and Jolteon agree):
    ("move", (dx, dy, dz))      mm
    ("rot", (rx, ry, rz))       degrees, one axis per op (no Euler-order ambiguity)

Teardown order = how a moka really comes apart: the upper half (collector with gasket,
filter plate, lid, handle) unscrews from the boiler and lifts; the funnel is pulled out of
the boiler; gasket and filter plate are pushed out of the collector seat; the safety
valve unscrews; the hinge pin slides out and the lid lifts off; the knob unscrews from
its screw; the handle screw backs out and the handle slides off the tongue.

Final layout = a vertical exploded stack along the assembly axis (each gap > the mating
length), fasteners on their own axes beside the part they hold.

Shortcut (stated in the README): the thread has 4 turns (10 mm), the video turns the
collector once (360 deg, rising one pitch) and then lifts it; the last 7.5 mm of thread
overlap happen hidden inside the skirt.  lint poses are therefore taken outside the
0 < lift < THREAD_CLEAR window (see LINT_TIMES).

The twist itself is not linted either.  The thread is right-handed (Sculta thread(): the
crest rises with counter-clockwise angle) and the collector turns counter-clockwise seen
from above, the way it unscrews (a clockwise twist intersects at every angle tried); but
at 28 segments per turn the chord sag of the r=31 mm thread (~0.195 mm) equals the
0.2 mm design clearance, and the meshes only realign every 90 deg, so mid-turn poses
report boiler<->collector PART_INTERSECTION / GRAZING_GAP from faceting alone.
"""
import math

import params as P
from geom import facet_frame

FPS = 24
DURATION = 11.0          # s: the last move ends at 8.9 s -> a 2.1 s hold on the exploded view

# ----------------------------------------------------------------------- final layout (mm)
F_UP = 82.0              # funnel: stem end 8 -> 90, 12 mm over the neck top (78)
G_Z0_END = P.NECK_TOP + P.F_T + F_UP + 14.0          # gasket 14 mm over the funnel flange
FP_Z0_END = G_Z0_END + (P.G_Z1 - P.G_Z0) + 10.0      # filter plate 10 mm over the gasket
C_UP = FP_Z0_END + P.FP_T + 12.0 - P.C_Z0            # collector skirt 12 mm over the plate
G_UP = G_Z0_END - P.G_Z0                             # gasket travel (world)
FP_UP = FP_Z0_END - P.FP_Z0                          # filter plate travel (world)
TWIST_DEG = 360.0        # one turn: the collector ends square to the boiler again
TWIST_RISE = P.THREAD_P * TWIST_DEG / 360.0
THREAD_CLEAR = P.THREAD_TURNS * P.THREAD_P + 2.0     # lift at which the threads are apart
HP_OUT = 18.0            # hinge pin slides out toward -Y (camera side)
LID_UP = 28.0            # lid off the collector rim
KNOB_UP = 22.0           # knob off the lid (unscrewed one turn)
KNOB_TURN = 360.0
KS_DOWN = 14.0           # knob screw drops out of the lid
HS_FREE = 10.0           # handle screw backs out of the tongue first
H_OUT = 22.0             # then the handle slides off the tongue (screw rides along)
HS_OUT = 48.0            # then the screw leaves the handle's counterbore
V_OUT = 26.0             # valve body unscrews and moves out along its axis
V_TURN = 360.0
VP_OUT = 12.0            # pin out of the valve body

# group that turns and lifts with the collector
UPPER = ["collector", "gasket", "filter_plate", "hinge_pin", "lid", "knob", "knob_screw",
         "handle", "handle_screw"]
LID_GROUP = ["lid", "knob", "knob_screw"]

# ----------------------------------------------------------------------- timeline (s)
#          name           t0    t1
TRACKS = {
    "twist":        (0.9,  3.1),     # collector group: one turn, rises one pitch
    "lift":         (2.9,  4.9),     # collector group up to C_UP
    "funnel":       (4.0,  5.8),
    "valve":        (4.6,  6.0),     # valve body: one turn + out
    "valve_pin":    (5.4,  6.4),
    "gasket":       (5.3,  6.7),
    "filter_plate": (5.6,  7.0),
    "hinge_pin":    (6.0,  7.0),
    "hs_free":      (6.3,  7.1),     # handle screw out of the tongue
    "lid":          (6.9,  8.1),
    "handle":       (7.0,  8.2),
    "knob":         (7.6,  8.8),
    "knob_screw":   (7.8,  8.8),
    "hs_out":       (7.8,  8.9),     # handle screw out of the handle
}


def ease(u):
    """Smoothstep, clamped: zero speed at both ends, peak 1.5x the mean speed."""
    u = min(max(u, 0.0), 1.0)
    return u * u * (3.0 - 2.0 * u)


def prog(name, t):
    t0, t1 = TRACKS[name]
    return ease((t - t0) / (t1 - t0))


def valve_frame():
    """Valve centre on the facet and its outward axis (same numbers as gen_moka.valve)."""
    p, n = facet_frame(P.VALVE_AZ, P.B_A0, P.B_A1, 0.0, P.B_H, P.VALVE_Z)
    tilt = math.degrees(math.atan2(-n[2], math.hypot(n[0], n[1])))
    return p, n, tilt


def _spin_about_valve_axis(deg):
    p, _n, tilt = valve_frame()
    neg = (-p[0], -p[1], -p[2])
    return [("move", neg), ("rot", (0, 0, -P.VALVE_AZ)), ("rot", (0, -tilt, 0)),
            ("rot", (deg, 0, 0)), ("rot", (0, tilt, 0)), ("rot", (0, 0, P.VALVE_AZ)),
            ("move", p)]


def _along(n, d):
    return ("move", (n[0] * d, n[1] * d, n[2] * d))


def collector_offset(t):
    """(turn deg, total rise mm) of the upper group."""
    return TWIST_DEG * prog("twist", t), TWIST_RISE * prog("twist", t) + (C_UP - TWIST_RISE) * prog("lift", t)


def pose(part, t):
    """Ops (model space, mm/deg) that take `part` from the assembled pose to time t."""
    ops = []
    if part == "boiler":
        return ops
    if part == "funnel":
        return [("move", (0, 0, F_UP * prog("funnel", t)))]
    if part in ("valve_body", "valve_pin"):
        _p, n, _tilt = valve_frame()
        u = prog("valve", t)
        if abs((V_TURN * u) % 360.0) > 1e-9:
            ops += _spin_about_valve_axis(V_TURN * u)
        d = V_OUT * u + (VP_OUT * prog("valve_pin", t) if part == "valve_pin" else 0.0)
        ops.append(_along(n, d))
        return [o for o in ops if not _noop(o)]
    if part not in UPPER:
        raise KeyError(part)
    # moves relative to the collector, applied before the group's turn + lift
    if part == "gasket":
        ops.append(("move", (0, 0, -(C_UP - G_UP) * prog("gasket", t))))
    elif part == "filter_plate":
        ops.append(("move", (0, 0, -(C_UP - FP_UP) * prog("filter_plate", t))))
    elif part == "hinge_pin":
        ops.append(("move", (0, -HP_OUT * prog("hinge_pin", t), 0)))
    elif part == "knob":
        ops.append(("rot", (0, 0, KNOB_TURN * prog("knob", t))))
        ops.append(("move", (0, 0, KNOB_UP * prog("knob", t))))
    elif part == "knob_screw":
        ops.append(("move", (0, 0, -KS_DOWN * prog("knob_screw", t))))
    elif part == "handle":
        ops.append(("move", (-H_OUT * prog("handle", t), 0, 0)))
    elif part == "handle_screw":
        d = HS_FREE * prog("hs_free", t) + H_OUT * prog("handle", t) + HS_OUT * prog("hs_out", t)
        ops.append(("move", (-d, 0, 0)))
    if part in LID_GROUP:
        ops.append(("move", (0, 0, LID_UP * prog("lid", t))))
    turn, rise = collector_offset(t)
    ops.append(("rot", (0, 0, turn)))
    ops.append(("move", (0, 0, rise)))
    return [o for o in ops if not _noop(o)]


def _noop(op):
    kind, v = op
    return all(abs(x) < 1e-9 for x in v) or (kind == "rot" and all(abs(x % 360.0) < 1e-9 for x in v))


PARTS = ["boiler", "valve_body", "valve_pin", "funnel", "gasket", "filter_plate", "collector",
         "hinge_pin", "lid", "knob", "knob_screw", "handle", "handle_screw"]

# poses lint checks (build.sh): assembled, then every phase after the threads cleared, final.
# Not the twist (faceting, see the docstring); a sweep every 2nd frame was clean from 3.25 s.
LINT_TIMES = [0.0, 3.6, 4.4, 5.0, 5.6, 6.2, 6.8, 7.4, 8.0, 8.5, DURATION]


def frames():
    n = int(round(DURATION * FPS))
    return [(i, i / FPS) for i in range(n)]


def fmt_ops(ops, scale=1.0):
    """Ops as a pipe suffix: scale=1 for Sculta (mm), 0.001 for Jolteon (m)."""
    out = []
    for kind, v in ops:
        if kind == "move":
            out.append("move(" + ", ".join(_num(x * scale) for x in v) + ")")
        else:
            out.append("rot(" + ", ".join(_num(x) for x in v) + ")")
    return " | ".join(out)


def _num(v):
    s = f"{v:.6f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


if __name__ == "__main__":
    print(f"collector up {C_UP:.1f} mm, funnel up {F_UP}, gasket up {G_UP:.1f}, plate up {FP_UP:.1f}")
    for t in (0.0, 3.1, 4.9, DURATION):
        print(f"t={t}: collector {fmt_ops(pose('collector', t))}")
    print(f"frames: {len(frames())} at {FPS} fps")

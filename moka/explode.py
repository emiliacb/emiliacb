"""Disassembly choreography of the moka pot: the single source for the video
(render/make_video.py) and for the Sculta poses that lint checks (gen_moka.py --explode T).

Model space as in params.py: millimetres, Z-up, pot axis at the origin, spout +X,
handle -X, safety valve on the facet facing -Y.  A part's pose at time t (seconds) is a
list of ops applied in order, each about the WORLD origin (Sculta and Jolteon agree):
    ("move", (dx, dy, dz))      mm
    ("rot", (rx, ry, rz))       degrees, one axis per op (no Euler-order ambiguity)

Teardown order = how a moka really comes apart: the upper half (collector with gasket,
filter plate, lid, handle) unscrews from the boiler and lifts; the funnel is pulled out of
the boiler; the safety valve unscrews; gasket and filter plate are pushed out of the
collector seat; the hinge pin slides out and the lid lifts off; the handle screw backs out
and the handle slides off the tongue; the knob screw is backed out from under the lid
and the knob lifts off.

Threads: every threaded joint turns until its thread is free -- until the inner end of the
male thread has come out past the outer end of the female -- rising one lead per turn the
whole time, and only then moves on in a straight line: turns = travel to free / lead.  That
travel is the engaged length when the male thread ends inside the female, and more when it
runs past it (the valve's shank, like a bolt through a nut).  All threads are right-handed,
so a part unscrews with a positive (right-hand-rule) rotation about the direction it
withdraws in (the collector: counter-clockwise seen from above).

    joint                          lead      engaged  travel to free  turns
    collector off the boiler neck  2.5 mm    10.0 mm  10.0 mm         4      (all the male thread)
    safety valve out of its boss   1.0 (M6)  4.57 mm  6.10 mm         6.1    (shank 1.5 mm past the wall)
    handle screw out of the tongue 0.7 (M4)  7.34 mm  7.34 mm         10.5   (tip inside the tongue)
    knob screw out of the knob     0.7 (M4)  7.50 mm  7.50 mm         10.7   (the knob is held: only
                                                                              the screw turns)

The two M4 screws are plain cylinders (no drive recess is modelled), so their turning cannot
be seen; it is in the poses all the same (lint and render use the same ops).  make_video only
leaves it out of its motion-blur and framing estimates: pose(..., spin=False).

Lint (build.sh) checks the poses at LINT_TIMES, including the twist itself at multiples of
90 deg: with 28 segments per turn the thread meshes only realign every 90 deg (chord sag
~0.195 mm = the 0.2 mm design clearance), so in-between angles report faceting overlaps.
Probed on the model: straight up from 4 turns (10 mm) is clean at +0.3/+1/+2.5 mm; straight
up from 3.75 turns intersects the boiler thread; turning the other way intersects at once.
Separations are linted once the gap is past Sculta's grazing window (see LINT_TIMES).
"""
import math

import params as P
from geom import facet_frame

FPS = 24
DURATION = 15.0          # s: start hold 2 s, last move ends at 13.0 s -> a 2 s final hold

# ----------------------------------------------------------------------- final layout (mm)
F_UP = 82.0              # funnel: stem end 8 -> 90, 12 mm over the neck top (78)
G_Z0_END = P.NECK_TOP + P.F_T + F_UP + 14.0          # gasket 14 mm over the funnel flange
FP_Z0_END = G_Z0_END + (P.G_Z1 - P.G_Z0) + 10.0      # filter plate 10 mm over the gasket
C_UP = FP_Z0_END + P.FP_T + 12.0 - P.C_Z0            # collector skirt 12 mm over the plate
G_UP = G_Z0_END - P.G_Z0                             # gasket travel (world)
FP_UP = FP_Z0_END - P.FP_Z0                          # filter plate travel (world)
HP_OUT = 18.0            # hinge pin slides out toward -Y (camera side)
LID_UP = 28.0            # lid off the collector rim
KNOB_UP = 22.0           # knob off the lid
KS_DOWN = 14.0           # knob screw, in all: out of the knob, then out of the lid
H_OUT = 22.0             # handle slides off the tongue (screw rides along)
HS_OUT = 48.0            # then the screw leaves the handle's counterbore
V_OUT = 26.0             # valve body, in all, out along its axis
VP_OUT = 12.0            # pin out of the valve body

# ----------------------------------------------------------------------- threads
# *_FREE: travel until the thread is free (see the docstring); turns = *_FREE / lead.
# collector: the male thread on the neck runs [THREAD_Z0, +THREAD_TURNS pitches]; the
# collector's female thread from its skirt bottom (C_Z0, 0.4 mm lower) to NECK_TOP + 0.5
# (gen_moka.collector) -> the whole male thread is engaged.  Sharp thread ends would free
# only when the skirt bottom clears the male's top end (10.4 mm); Sculta fades the last 0.35
# pitch of a thread, and lint (probed) finds the straight lift clean from 10.0 mm and
# intersecting from 9.78 mm: free at the engaged length, 4 turns.
_MALE = (P.THREAD_Z0, P.THREAD_Z0 + P.THREAD_TURNS * P.THREAD_P)
_FEMALE = (P.C_Z0, P.NECK_TOP + 0.5)
THREAD_LEAD = P.THREAD_P * P.THREAD_STARTS
THREAD_ENGAGED = min(_MALE[1], _FEMALE[1]) - max(_MALE[0], _FEMALE[0])     # 10.0 mm
THREAD_FREE = THREAD_ENGAGED
TWIST_TURNS = THREAD_FREE / THREAD_LEAD                                    # 4.0
TWIST_DEG = 360.0 * TWIST_TURNS
TWIST_RISE = THREAD_LEAD * TWIST_TURNS                                     # = THREAD_FREE


def valve_frame():
    """Valve centre on the facet and its outward axis (same numbers as gen_moka.valve)."""
    p, n = facet_frame(P.VALVE_AZ, P.B_A0, P.B_A1, 0.0, P.B_H, P.VALVE_Z)
    tilt = math.degrees(math.atan2(-n[2], math.hypot(n[0], n[1])))
    return p, n, tilt


# valve (gen_moka.valve): the tapped hole runs from the boss face (VALVE_BOSS_OUT off the
# facet) through the cast wall (B_WALL measured level -> B_WALL * cos(facet lean) along the
# valve axis): 4.57 mm engaged.  The shank, threaded from the hex down, is VALVE_BOSS_OUT +
# B_WALL + VALVE_SHANK_IN long (0.1 of it inside the hex): its end has to come all the way
# back to the boss face
VALVE_ENGAGED = P.VALVE_BOSS_OUT + P.B_WALL * math.cos(math.radians(valve_frame()[2]))
VALVE_FREE = P.VALVE_BOSS_OUT + P.B_WALL + P.VALVE_SHANK_IN - 0.1          # 6.1 mm
VALVE_TURNS = VALVE_FREE / P.VALVE_THREAD_P                                # 6.1
VALVE_DEG = 360.0 * VALVE_TURNS
# knob screw (gen_moka.knob): shank from 0.1 mm under the lid's underside, KS_SHANK_L long;
# the knob sits on the lid top, L_T above that underside; the tip ends inside the knob
KS_FREE = P.KS_SHANK_L - P.L_T - 0.1                                       # 7.5 mm
KS_DEG = 360.0 * KS_FREE / P.SCREW_P
# handle screw (gen_moka.handle): threaded from the tongue's outer face (TG_X) to its tip,
# which ends inside the tongue's blind hole
_A_SCREW = P.C_A0 + (P.C_A1 - P.C_A0) * (P.H_SCREW_Z - P.C_Z0) / (P.C_TOP - P.C_Z0)
HS_TIP_X = -_A_SCREW + P.C_WALL - P.H_SCREW_TIP
HS_FREE = HS_TIP_X - P.TG_X                                                # 7.34 mm
HS_DEG = 360.0 * HS_FREE / P.SCREW_P

# group that turns and lifts with the collector
UPPER = ["collector", "gasket", "filter_plate", "hinge_pin", "lid", "knob", "knob_screw",
         "handle", "handle_screw"]
LID_GROUP = ["lid", "knob", "knob_screw"]
# turning about their own axis cannot be seen (plain cylinders): left out of blur estimates
SPIN_INVISIBLE = ("valve_pin", "knob_screw", "handle_screw")

# ----------------------------------------------------------------------- timeline (s)
#          name           t0     t1
TRACKS = {
    "twist":        (2.0,  6.8),     # collector group: 4 turns while it rises 10 mm
    "lift":         (6.8,  8.8),     # then straight up to C_UP (shot cut at 7.3 s)
    "valve_screw":  (7.4, 12.0),     # valve: 6.1 turns while it backs out 6.1 mm
    "funnel":       (7.9,  9.7),
    "gasket":       (9.2, 10.6),
    "filter_plate": (9.5, 10.9),
    "hinge_pin":    (9.9, 10.9),
    "hs_screw":     (10.2, 11.0),    # handle screw: 10.5 turns, 7.34 mm out of the tongue
    "lid":          (10.8, 12.0),
    "handle":       (11.0, 12.2),    # handle off the tongue once the screw is free
    "ks_screw":     (11.1, 11.9),    # knob screw: 10.7 turns, 7.5 mm down out of the knob
    "hs_out":       (11.8, 12.9),    # handle screw out of the handle
    "valve_out":    (12.0, 12.6),    # valve straight out once its thread is free
    "knob":         (11.9, 12.9),    # knob off the lid once its screw is free
    "ks_drop":      (11.9, 12.7),    # knob screw on down, out of the lid's clearance hole
    "valve_pin":    (12.3, 13.0),
}
# visible turns get a trapezoidal speed (smooth ramps over this fraction of the track at each
# end, constant speed between): 1.18x the mean speed at the peak instead of smoothstep's
# 1.5x, so the octagon (45 deg period) stays under 15 deg/frame (1/3 of its period) and the
# valve hex (60 deg) under 24 deg/frame (0.4) -- clear of the wagon-wheel half-period, where
# a turn starts to read backwards.  Everything else: smoothstep.
RAMP = {"twist": 0.15, "valve_screw": 0.15}
# helix phase -> the straight move that may only start once that thread is free
THREAD_THEN = {"twist": "lift", "valve_screw": "valve_out", "hs_screw": "handle",
               "ks_screw": "knob"}


def ease(u):
    """Smoothstep, clamped: zero speed at both ends, peak 1.5x the mean speed."""
    u = min(max(u, 0.0), 1.0)
    return u * u * (3.0 - 2.0 * u)


def ramp(u, r):
    """Trapezoidal speed with smoothstep ramps over [0, r] and [1-r, 1]; position in [0, 1].
    Peak speed 1 / (1 - r) times the mean; speed and acceleration continuous."""
    u = min(max(u, 0.0), 1.0)
    vp = 1.0 / (1.0 - r)

    def head(x):                       # integral of vp * smoothstep(s / r) over [0, x]
        a = x / r
        return vp * r * (a ** 3 - 0.5 * a ** 4)
    if u <= r:
        return head(u)
    if u >= 1.0 - r:
        return 1.0 - head(1.0 - u)
    return vp * (0.5 * r + (u - r))


def prog(name, t):
    t0, t1 = TRACKS[name]
    u = (t - t0) / (t1 - t0)
    return ramp(u, RAMP[name]) if name in RAMP else ease(u)


def time_at(name, value, lo=None, hi=None):
    """Earliest time in the track where prog == value (bisection; prog is monotonic)."""
    lo, hi = TRACKS[name] if lo is None else (lo, hi)
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if prog(name, mid) < value:
            lo = mid
        else:
            hi = mid
    return hi


def _spin_about_valve_axis(deg):
    p, _n, tilt = valve_frame()
    neg = (-p[0], -p[1], -p[2])
    return [("move", neg), ("rot", (0, 0, -P.VALVE_AZ)), ("rot", (0, -tilt, 0)),
            ("rot", (deg, 0, 0)), ("rot", (0, tilt, 0)), ("rot", (0, 0, P.VALVE_AZ)),
            ("move", p)]


def _along(n, d):
    return ("move", (n[0] * d, n[1] * d, n[2] * d))


def _turned(deg):
    return abs(deg % 360.0) > 1e-9 and abs(deg % 360.0 - 360.0) > 1e-9


def collector_offset(t):
    """(turn deg, total rise mm) of the upper group: on the helix, then straight up."""
    u = prog("twist", t)
    return TWIST_DEG * u, TWIST_RISE * u + (C_UP - TWIST_RISE) * prog("lift", t)


def screw_state(name, t):
    """(spin deg, axial mm) of a threaded fastener's helix phase at time t."""
    u = prog(name, t)
    return {"twist": (TWIST_DEG * u, TWIST_RISE * u),
            "valve_screw": (VALVE_DEG * u, VALVE_FREE * u),
            "hs_screw": (HS_DEG * u, HS_FREE * u),
            "ks_screw": (KS_DEG * u, KS_FREE * u)}[name]


def pose(part, t, spin=True):
    """Ops (model space, mm/deg) that take `part` from the assembled pose to time t.
    spin=False drops the (invisible) turning of SPIN_INVISIBLE parts about their own axis."""
    spin = spin or part not in SPIN_INVISIBLE
    ops = []
    if part == "boiler":
        return ops
    if part == "funnel":
        return [("move", (0, 0, F_UP * prog("funnel", t)))]
    if part in ("valve_body", "valve_pin"):
        _p, n, _tilt = valve_frame()
        deg, d = screw_state("valve_screw", t)
        if spin and _turned(deg):
            ops += _spin_about_valve_axis(deg)
        d += (V_OUT - VALVE_FREE) * prog("valve_out", t)
        if part == "valve_pin":
            d += VP_OUT * prog("valve_pin", t)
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
        ops.append(("move", (0, 0, KNOB_UP * prog("knob", t))))
    elif part == "knob_screw":
        # backs out downward (-Z): unscrewing = positive turn about -Z = negative rz
        deg, d = screw_state("ks_screw", t)
        if spin and _turned(deg):
            ops.append(("rot", (0, 0, -deg)))
        ops.append(("move", (0, 0, -(d + (KS_DOWN - KS_FREE) * prog("ks_drop", t)))))
    elif part == "handle":
        ops.append(("move", (-H_OUT * prog("handle", t), 0, 0)))
    elif part == "handle_screw":
        # backs out toward -X about its own axis (y=0, z=H_SCREW_Z): negative rx
        deg, d = screw_state("hs_screw", t)
        if spin and _turned(deg):
            ops += [("move", (0, 0, -P.H_SCREW_Z)), ("rot", (-deg, 0, 0)),
                    ("move", (0, 0, P.H_SCREW_Z))]
        d += H_OUT * prog("handle", t) + HS_OUT * prog("hs_out", t)
        ops.append(("move", (-d, 0, 0)))
    if part in LID_GROUP:
        ops.append(("move", (0, 0, LID_UP * prog("lid", t))))
    turn, rise = collector_offset(t)
    ops.append(("rot", (0, 0, turn)))
    ops.append(("move", (0, 0, rise)))
    return [o for o in ops if not _noop(o)]


def _noop(op):
    kind, v = op
    return all(abs(x) < 1e-9 for x in v) or (kind == "rot" and all(not _turned(x) for x in v))


PARTS = ["boiler", "valve_body", "valve_pin", "funnel", "gasket", "filter_plate", "collector",
         "hinge_pin", "lid", "knob", "knob_screw", "handle", "handle_screw"]


# ----------------------------------------------------------------------- checks
def _check():
    """The thread rule, asserted on the numbers the poses use (rendering-animations-with-jolteon)."""
    assert abs(THREAD_ENGAGED - P.THREAD_TURNS * P.THREAD_P) < 1e-9, "male thread not all engaged"
    assert VALVE_FREE > VALVE_ENGAGED and HS_FREE > 0 and KS_FREE > 0
    for name, (deg_total, free, lead) in {
            "twist": (TWIST_DEG, THREAD_FREE, THREAD_LEAD),
            "valve_screw": (VALVE_DEG, VALVE_FREE, P.VALVE_THREAD_P),
            "hs_screw": (HS_DEG, HS_FREE, P.SCREW_P),
            "ks_screw": (KS_DEG, KS_FREE, P.SCREW_P)}.items():
        t0, t1 = TRACKS[name]
        a0, z0 = screw_state(name, t0)
        a1, z1 = screw_state(name, t1)
        # total angle / 360 = travel to free / lead, and the travel on the helix = that travel
        assert abs((a1 - a0) / 360.0 - free / lead) < 1e-9, name
        assert abs((z1 - z0) - free) < 1e-9, name
        # rise = turns x lead at every instant, not only at the ends
        for k in range(101):
            a, z = screw_state(name, t0 + (t1 - t0) * k / 100.0)
            assert abs(z - a / 360.0 * lead) < 1e-9, (name, k)
        # the straight move that frees the part starts only once the thread is free
        then = THREAD_THEN[name]
        assert TRACKS[then][0] >= t1 - 1e-9, (name, then)
    assert collector_offset(TRACKS["twist"][1]) == (TWIST_DEG, TWIST_RISE)
    assert all(t1 <= DURATION - 2.0 + 1e-9 for _t0, t1 in TRACKS.values()), "final hold < 2 s"
    assert min(t0 for t0, _t1 in TRACKS.values()) >= 2.0 - 1e-9, "start hold < 2 s"


_check()

# poses lint checks (build.sh): assembled; the twist at multiples of 90 deg (where the faceted
# threads realign, see the docstring) up to the end of the 4 turns; the straight lift just
# after the thread is free; every later phase mid-way, the fastener helices included; final.
LINT_TIMES = sorted(
    [0.0]
    + [time_at("twist", k / 16.0) for k in (1, 6, 11, 15, 16)]          # 90, 540, 990, 1350, 1440 deg
    + [time_at("lift", v / (C_UP - TWIST_RISE)) for v in (0.3, 2.0)]    # +0.3, +2 mm off the thread
    # the valve after half a turn (180 deg = a hex symmetry, 0.5 mm out).  Not earlier: in
    # the first ~0.1 mm of ANY separation the gap is inside Sculta's grazing window (5e-4 x
    # the pair's bbox diagonal) and lint reports GRAZING_GAP (t=7.6: boiler<->valve_body,
    # 0.00058 mm) -- a real, invisible gap of a part starting to move away, not a defect
    + [time_at("valve_screw", 0.5 / VALVE_FREE)]
    + [8.4, 9.0, 9.9, 10.5, 10.7, 11.5, 11.8, 12.3, 12.6, DURATION])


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


def thread_report():
    """Per threaded part, at the first and last FRAME of its helix phase: angle and travel,
    turns against travel to free / lead; plus the peak turn per frame of the visible ones."""
    fr = frames()
    rows = []
    for name, part, lead, free, period in (
            ("twist", "collector", THREAD_LEAD, THREAD_FREE, 45.0),
            ("valve_screw", "valve_body", P.VALVE_THREAD_P, VALVE_FREE, 60.0),
            ("hs_screw", "handle_screw", P.SCREW_P, HS_FREE, None),
            ("ks_screw", "knob_screw", P.SCREW_P, KS_FREE, None)):
        t0, t1 = TRACKS[name]
        inside = [(i, t) for i, t in fr if t0 - 1.0 / FPS < t < t1 + 1.0 / FPS]
        first = max((it for it in fr if it[1] <= t0), key=lambda it: it[1])
        last = min((it for it in fr if it[1] >= t1), key=lambda it: it[1])
        a0, z0 = screw_state(name, first[1])
        a1, z1 = screw_state(name, last[1])
        steps = [abs(screw_state(name, t)[0] - screw_state(name, tp)[0])
                 for (_i, tp), (_j, t) in zip(inside, inside[1:])]
        rows.append((name, part, first, last, a0, a1, z0, z1, lead, free, max(steps), period))
    return rows


if __name__ == "__main__":
    print(f"collector up {C_UP:.1f} mm, funnel up {F_UP}, gasket up {G_UP:.1f}, plate up {FP_UP:.1f}")
    print(f"frames: {len(frames())} at {FPS} fps ({DURATION} s)")
    print("threaded parts (first/last frame of the helix phase):")
    for name, part, first, last, a0, a1, z0, z1, lead, free, step, period in thread_report():
        turns = (a1 - a0) / 360.0
        ok = abs(turns - free / lead) < 1e-6 and abs((z1 - z0) - free) < 1e-6
        vis = f", peak {step:.1f} deg/frame = {step / period:.2f} of its {period:.0f} deg symmetry" \
            if period else " (round: turning not visible)"
        print(f"  {part:13s} f{first[0]:04d} t={first[1]:.3f}: {a0:8.1f} deg {z0:6.2f} mm -> "
              f"f{last[0]:04d} t={last[1]:.3f}: {a1:8.1f} deg {z1:6.2f} mm | turns {turns:.3f} "
              f"= travel to free {free:.3f} / lead {lead} = {free / lead:.3f} {'OK' if ok else 'MISMATCH'}"
              f"{vis}")
    print("lint times:", [round(t, 4) for t in LINT_TIMES])

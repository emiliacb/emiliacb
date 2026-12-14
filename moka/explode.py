"""Disassembly choreography of the moka pot: the single source for the video
(render/make_video.py) and for the Sculta poses that lint checks (gen_moka.py --explode T).

Model space as in params.py: millimetres, Z-up, pot axis at the origin, spout +X,
handle -X, safety valve on the facet facing -Y.  A part's pose at time t (seconds) is a
list of ops applied in order, each about the WORLD origin (Sculta and Jolteon agree):
    ("move", (dx, dy, dz))      mm
    ("rot", (rx, ry, rz))       degrees, one axis per op (no Euler-order ambiguity)

Teardown order = how a moka really comes apart, one phase at a time (starts staggered by a
few frames): the upper half (collector with gasket, filter plate, lid, handle) unscrews from
the boiler and lifts; the safety valve starts unscrewing; the funnel is pulled out of the
boiler; gasket and filter plate are pushed out of the collector seat; the hinge pin slides
out along its own axis, and only then does the lid lift off; the handle screw backs out of
the tongue and on out through the handle, and only then does the handle slide off the
tongue; the knob screw is backed out from under the lifted lid; the valve, free, comes out
and its pin out of it; the knob lifts off its screw.

Motion craft (directing-videos): every helix phase speeds up from rest, cruises and slows
down over its last stretch (the thread coming free: a speed ramp, never fewer turns); every
straight move starts from rest and ends with a small overshoot that settles (3 %).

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
H_OUT = 22.0             # handle slides off the tongue
HS_OUT = 70.0            # handle screw, straight out after its thread is free: right through
                         # the handle (its tip must clear the handle's outer face) and on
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
# shots (render/make_video.py SHOTS) cut at 2.2, 4.0, 6.95, 8.25, 9.95, 11.3, 12.2
#          name           t0     t1
TRACKS = {
    "twist":        (2.00,  6.80),   # collector group: 4 turns while it rises 10 mm
    "lift":         (6.90,  8.25),   # then straight up to C_UP, once the thread is free
    "valve_screw":  (7.00, 11.55),   # valve: 6.1 turns while it backs out 6.1 mm
    "funnel":       (8.35,  9.45),   # pulled up out of the boiler
    "gasket":       (9.10,  9.85),   # pushed down out of the collector seat...
    "filter_plate": (9.22,  9.97),   # ... and the plate after it (3 frames later)
    "hinge_pin":    (10.00, 10.45),  # slides out along its axis (-Y)...
    "hs_screw":     (10.05, 10.45),  # handle screw: 10.5 turns, 7.34 mm out of the tongue
    "lid":          (10.50, 10.95),  # ... then the lid lifts off
    "hs_out":       (10.45, 10.95),  # the free screw straight out through the handle
    "handle":       (10.95, 11.45),  # then the handle slides off the tongue
    "ks_screw":     (11.00, 11.40),  # knob screw: 10.7 turns, 7.5 mm down out of the knob
    "valve_out":    (11.60, 11.95),  # valve straight out once its thread is free
    "valve_pin":    (11.95, 12.22),
    "knob":         (12.12, 12.60),  # knob off the lid once its screw is free
    "ks_drop":      (12.12, 12.55),  # knob screw on down, out of the lid's clearance hole
}
# Helix phases: speed profile (a, b) = smooth ramp up over the first a of the track, constant
# speed, smooth ramp down over the last b (speed and acceleration continuous).  b > a: the last
# stretch is slow, the moment the thread comes free.  Peak speed = mean / (1 - (a + b) / 2):
# the octagon (45 deg period) peaks at 15.3 deg/frame (0.34 of its period), the valve hex (60
# deg) at 24.0 (0.40) -- clear of the wagon-wheel half-period, where a turn reads backwards.
HELIX = {"twist": (0.12, 0.25), "valve_screw": (0.12, 0.22), "hs_screw": (0.2, 0.2),
         "ks_screw": (0.2, 0.2)}
# straight moves: eased start from rest, OVERSHOOT past the end, settling back (see settle())
OVERSHOOT_C = 0.9            # back-out constant: overshoot = 4c^3 / (27 (c+1)^2) = 3.0 %
# helix phase -> the straight move that may only start once that thread is free
THREAD_THEN = {"twist": "lift", "valve_screw": "valve_out", "hs_screw": "hs_out",
               "ks_screw": "knob"}
# (first, then): what has to be finished before the next part moves (real order)
ORDER = [("twist", "lift"), ("lift", "funnel"), ("lift", "gasket"), ("lift", "filter_plate"),
         ("hinge_pin", "lid"),            # a pin slides out before what it holds moves
         ("hs_screw", "hs_out"), ("hs_out", "handle"),
         ("lid", "ks_screw"),             # the knob screw's head is under the lid
         ("ks_screw", "knob"), ("ks_screw", "ks_drop"),
         ("valve_screw", "valve_out"), ("valve_out", "valve_pin")]
# (first, then): pushed out together, `then` a few frames after `first` and never touching it
# (the plate sits on the gasket: it starts later and travels less)
STAGGER = [("gasket", "filter_plate")]


def ease(u):
    """Smoothstep, clamped: zero speed at both ends, peak 1.5x the mean speed."""
    u = min(max(u, 0.0), 1.0)
    return u * u * (3.0 - 2.0 * u)


def ramp2(u, a, b):
    """Position in [0, 1] for a speed that rises over [0, a] (smoothstep), stays constant and
    falls over [1-b, 1] (smoothstep).  Speed and acceleration continuous."""
    u = min(max(u, 0.0), 1.0)
    vp = 1.0 / (1.0 - 0.5 * (a + b))

    def area(x, w):                    # integral of vp * smoothstep(s / w) over [0, x]
        if w <= 0:
            return 0.0
        q = x / w
        return vp * w * (q ** 3 - 0.5 * q ** 4)
    if u <= a:
        return area(u, a)
    if u >= 1.0 - b:
        return 1.0 - area(1.0 - u, b)
    return vp * (0.5 * a + (u - a))


def settle(u, c=OVERSHOOT_C):
    """Straight move: starts from rest (eased), passes the end by 4c^3/(27(c+1)^2) and settles
    back onto it with zero speed (an easeOutBack on an eased-in clock)."""
    if u <= 0.0 or u >= 1.0:
        return 0.0 if u <= 0.0 else 1.0
    v = u * u * (2.0 - u) - 1.0        # eased-in clock - 1: zero speed at 0, speed 1 at 1
    return 1.0 + (c + 1.0) * v ** 3 + c * v ** 2


def prog(name, t):
    t0, t1 = TRACKS[name]
    u = (t - t0) / (t1 - t0)
    return ramp2(u, *HELIX[name]) if name in HELIX else settle(u)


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
        d += HS_OUT * prog("hs_out", t)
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
    """The mechanics, asserted on the numbers the poses use (directing-videos: turns, rise,
    order, speeds, holds; contact with the ground in ground_check)."""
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
        # rise = turns x lead at every instant, not only at the ends; never backwards
        prev = -1.0
        for k in range(101):
            a, z = screw_state(name, t0 + (t1 - t0) * k / 100.0)
            assert abs(z - a / 360.0 * lead) < 1e-9, (name, k)
            assert a >= prev - 1e-9, (name, k, "turns backwards")
            prev = a
        # the straight move that frees the part starts only once the thread is free
        then = THREAD_THEN[name]
        assert TRACKS[then][0] >= t1 - 1e-9, (name, then)
    for first, then in ORDER:
        assert TRACKS[then][0] >= TRACKS[first][1] - 1e-9, f"{then} starts before {first} ends"
    for first, then in STAGGER:
        assert TRACKS[then][0] > TRACKS[first][0], (first, then)
    for k in range(2001):        # plate underside stays above the gasket top (collector frame)
        t = TRACKS["gasket"][0] + (TRACKS["filter_plate"][1] - TRACKS["gasket"][0]) * k / 2000
        gap = ((P.FP_Z0 - (C_UP - FP_UP) * prog("filter_plate", t))
               - (P.G_Z1 - (C_UP - G_UP) * prog("gasket", t)))
        assert gap > P.CLR - 1e-9, ("plate touches the gasket", t, gap)
    assert collector_offset(TRACKS["twist"][1]) == (TWIST_DEG, TWIST_RISE)
    assert all(t1 <= DURATION - 2.0 + 1e-9 for _t0, t1 in TRACKS.values()), "final hold < 2 s"
    assert min(t0 for t0, _t1 in TRACKS.values()) >= 2.0 - 1e-9, "start hold < 2 s"
    # every straight move ends exactly at its end value, at rest
    for name in TRACKS:
        if name not in HELIX:
            t1 = TRACKS[name][1]
            assert abs(prog(name, t1) - 1.0) < 1e-12 and abs(prog(name, t1 - 1e-4) - 1.0) < 1e-6
    # speeds: the visible turns stay under 0.45 of their symmetry period per frame
    for name, period in (("twist", 45.0), ("valve_screw", 60.0)):
        assert peak_turn_per_frame(name) < 0.45 * period, (name, peak_turn_per_frame(name))


def peak_turn_per_frame(name):
    t0, t1 = TRACKS[name]
    n = int((t1 - t0) * FPS * 8)
    return max(abs(screw_state(name, t0 + (t1 - t0) * (k + 1) / n)[0]
                   - screw_state(name, t0 + (t1 - t0) * k / n)[0]) * n / ((t1 - t0) * FPS)
               for k in range(n))


TRAVEL = {}                  # straight moves: mm of travel (filled below, for the report)


def _travels():
    TRAVEL.update({"lift": C_UP - TWIST_RISE, "funnel": F_UP, "gasket": C_UP - G_UP,
                   "filter_plate": C_UP - FP_UP, "hinge_pin": HP_OUT, "hs_out": HS_OUT,
                   "lid": LID_UP, "handle": H_OUT, "valve_out": V_OUT - VALVE_FREE,
                   "valve_pin": VP_OUT, "knob": KNOB_UP, "ks_drop": KS_DOWN - KS_FREE})


def peak_speed(name):
    """Peak speed of a straight move, mm per frame."""
    t0, t1 = TRACKS[name]
    n = 400
    du = max(abs(prog(name, t0 + (t1 - t0) * (k + 1) / n) - prog(name, t0 + (t1 - t0) * k / n))
             for k in range(n))
    return TRAVEL[name] * du * n / ((t1 - t0) * FPS)


def overshoot_time(name):
    """Time of the overshoot peak of a straight move (golden-section on prog)."""
    t0, t1 = TRACKS[name]
    lo, hi = t0 + 0.3 * (t1 - t0), t1
    for _ in range(100):
        m1, m2 = lo + 0.382 * (hi - lo), lo + 0.618 * (hi - lo)
        if prog(name, m1) < prog(name, m2):
            lo = m1
        else:
            hi = m2
    return 0.5 * (lo + hi)


_check()
_travels()


def part_boxes(path=None):
    """Model-space AABBs (mm) of the assembled parts, from `sculta eval out/moka.sculta`."""
    import os
    import re
    path = path or os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", "moka.eval.txt")
    rx = re.compile(r"^- (\w+): .*bbox=\[([-\d.,]+)\]\.\.\[([-\d.,]+)\]")
    boxes = {}
    if os.path.exists(path):
        for line in open(path):
            m = rx.match(line)
            if m:
                boxes[m.group(1)] = (tuple(map(float, m.group(2).split(","))),
                                     tuple(map(float, m.group(3).split(","))))
    return boxes


def apply_ops(p, ops):
    import math as _m
    p = list(map(float, p))
    for kind, v in ops:
        if kind == "move":
            p = [p[0] + v[0], p[1] + v[1], p[2] + v[2]]
        else:
            for axis, deg in enumerate(v):
                if abs(deg) < 1e-12:
                    continue
                c, s_ = _m.cos(_m.radians(deg)), _m.sin(_m.radians(deg))
                i, j = [(1, 2), (2, 0), (0, 1)][axis]
                pi, pj = p[i] * c - p[j] * s_, p[i] * s_ + p[j] * c
                p[i], p[j] = pi, pj
    return p


def ground_check(boxes=None):
    """Contact with the ground: the boiler never moves and stands on z = 0; no posed part's
    box corner goes below the worktop at any frame; the handle screw's tip clears the
    handle's outer face before the handle moves.  Returns (lowest z, its part and frame)."""
    boxes = boxes or part_boxes()
    if not boxes:
        return None
    assert pose("boiler", DURATION / 2) == [] and abs(boxes["boiler"][0][2]) < 1e-9
    low = (1e9, None, None)
    for i, t in frames():
        for part in PARTS:
            lo, hi = boxes[part]
            ops = pose(part, t, spin=False)
            for x in (lo[0], hi[0]):
                for y in (lo[1], hi[1]):
                    for z in (lo[2], hi[2]):
                        q = apply_ops((x, y, z), ops)
                        if q[2] < low[0]:
                            low = (q[2], part, i)
    assert low[0] >= -1e-6, f"{low[1]} goes {-low[0]:.2f} mm under the worktop at f{low[2]:04d}"
    tip = HS_TIP_X - HS_FREE - HS_OUT
    assert tip < boxes["handle"][0][0] - 1.0, f"handle screw tip {tip:.1f} still in the handle"
    return low


def mechanics_report():
    """Lines for the report: turns and rise per thread (frames), order, speeds, ground."""
    out = []
    for name, part, first, last, a0, a1, z0, z1, lead, free, step, period in thread_report():
        turns = (a1 - a0) / 360.0
        ok = abs(turns - free / lead) < 1e-6 and abs((z1 - z0) - free) < 1e-6
        vis = (f"peak {step:.1f} deg/frame = {step / period:.2f} of its {period:.0f} deg symmetry"
               if period else "round: its turning cannot be seen")
        out.append(f"{part:13s} f{first[0]:04d} {a0:7.1f} deg {z0:5.2f} mm -> f{last[0]:04d} "
                   f"{a1:7.1f} deg {z1:5.2f} mm: {turns:.3f} turns = {free:.2f} mm / lead {lead} "
                   f"{'OK' if ok else 'MISMATCH'}; {vis}")
    out.append("order: " + ", ".join(f"{a}<{b}" for a, b in ORDER) + "; staggered: "
               + ", ".join(f"{a}~{b}" for a, b in STAGGER) + " -> OK")
    out.append("straight moves (travel mm, peak mm/frame, overshoot 3 %): " + ", ".join(
        f"{n} {TRAVEL[n]:.1f}/{peak_speed(n):.1f}" for n in TRAVEL))
    g = ground_check()
    out.append("ground: boiler fixed on z=0; lowest posed corner " +
               ("(no part boxes)" if g is None else f"{g[0]:.2f} mm ({g[1]}, f{g[2]:04d}) -> OK"))
    starts = min(t0 for t0, _ in TRACKS.values())
    ends = max(t1 for _, t1 in TRACKS.values())
    out.append(f"holds: start {starts:.2f} s, final {DURATION - ends:.2f} s (>= 2 s) -> OK")
    return out


# poses lint checks (build.sh): assembled; the twist at multiples of 90 deg (where the faceted
# threads realign, see the docstring) up to the end of the 4 turns; the straight lift just
# after the thread is free; every later phase mid-way and at its overshoot peak (the farthest
# a part travels), the fastener helices mid-way; final.
_STRAIGHT_LATER = ["funnel", "gasket", "filter_plate", "hinge_pin", "hs_out", "lid", "handle",
                   "valve_out", "valve_pin", "knob", "ks_drop"]
LINT_TIMES = sorted(set(round(t, 6) for t in (
    [0.0]
    + [time_at("twist", k / 16.0) for k in (1, 6, 11, 15, 16)]          # 90, 540, 990, 1350, 1440 deg
    + [time_at("lift", v / (C_UP - TWIST_RISE)) for v in (0.3, 2.0)]    # +0.3, +2 mm off the thread
    # the valve after half a turn (180 deg = a hex symmetry, 0.5 mm out).  Not earlier: in
    # the first ~0.1 mm of ANY separation the gap is inside Sculta's grazing window (5e-4 x
    # the pair's bbox diagonal) and lint reports GRAZING_GAP (t=7.6: boiler<->valve_body,
    # 0.00058 mm) -- a real, invisible gap of a part starting to move away, not a defect
    + [time_at("valve_screw", 0.5 / VALVE_FREE)]
    + [overshoot_time("lift")]
    + [0.5 * sum(TRACKS[n]) for n in _STRAIGHT_LATER + ["hs_screw", "ks_screw"]]
    + [overshoot_time(n) for n in _STRAIGHT_LATER]
    + [DURATION])))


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
    for line in mechanics_report():
        print("  " + line)
    print(f"lint times ({len(LINT_TIMES)}):", [round(t, 3) for t in LINT_TIMES])

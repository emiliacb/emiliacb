#!/usr/bin/env python3
"""Choreography of the moka pot taking itself apart -- ONE source for the video (render/make_video.py) and for the
Sculta pose lint (gen_moka.py --explode T).  Nothing here knows about renderers; everything is in metres, Z up, in the
frame of the assembled GLB (pot axis = Z, handle on +X, valve on -Y).

Time is the *motion clock* tm (seconds): tm = 0 is the moment the lid starts to open.  The film puts HOLD0 seconds of
the closed pot before it and HOLD1 seconds of the final pose (plus the fade-out) after the last move.

Order of work (what comes off first moves first, one phase at a time, every move eased in and out):
  1. lid opens on its hinge (100 deg, small overshoot)
  2. the top chamber (collector + handle + hinged lid) unscrews: ONE full turn counter-clockwise seen from above,
     rising turns x pitch (animation pitch THREAD_PITCH; the model has no thread geometry), then lifts straight off
  3. gasket, filter plate, funnel leave the boiler, top one first, each after the previous one has nearly stopped
  4. hinge pin slides out along its axis (close-up shot)
  5. the freed lid lifts off the bracket ears and swings flat
  6. knob lifts, lid screw spins out downwards (close-up shot)
  7. safety valve slides out of the boiler flat (close-up shot)

  python3 explode.py            print the phase table and the exploded pose
"""
import math

import numpy as np

import params as P

# ----------------------------------------------------------------------------- easing
def clamp01(x):
    return min(1.0, max(0.0, x))


def smoother(u):
    u = clamp01(u)
    return u * u * u * (u * (6 * u - 15) + 10)


def smooth(u):
    u = clamp01(u)
    return u * u * (3 - 2 * u)


def out_back(u, c=0.9):
    u = clamp01(u)
    return 1 + (c + 1) * (u - 1) ** 3 + c * (u - 1) ** 2


def seg(t, t0, t1):
    return clamp01((t - t0) / (t1 - t0))


# ----------------------------------------------------------------------------- timeline
HOLD0 = 2.5        # closed pot before the first move: 0.5 s fade-in + 2 s held (camera and pot at rest: identical frames)
HOLD1 = 2.0        # final exploded pose after the last move (camera at rest), before the fade-out
FADE_IN, FADE_OUT = 0.5, 0.7

# (start, end) seconds on the motion clock; boundaries overlap by <= 0.2 s so a phase starts as the previous one settles
T = dict(
    open=(0.00, 1.50),
    unscrew=(1.30, 3.70),     # thread phase: one turn
    lift=(3.80, 5.10),        # thread free: straight lift of the top chamber
    gasket=(4.90, 5.80),
    plate=(5.65, 6.55),
    funnel=(6.40, 7.30),
    pin=(7.60, 9.10),
    lid_lift=(9.45, 10.20),
    lid_flat=(10.05, 11.05),
    knob=(11.35, 12.65),
    valve=(13.95, 15.45),     # leaves >= 0.6 s of wide shot between the knob close-up and the valve close-up
)
END = max(b for _, b in T.values())
DURATION = HOLD0 + END + HOLD1 + FADE_OUT      # film length in seconds (frames = round(DURATION * fps))

LID_OPEN_DEG = 100.0
HINGE = np.array([P.HINGE_X, 0.0, P.HINGE_Z]) / 1000.0
PIN_OUT = 0.042
LID_EXTRA = 0.0366                 # lid rise above the (lifted) collector in the exploded layout
KNOB_UP, SCREW_DOWN, SCREW_TURNS = 0.022, 0.030, 2.0   # the lid screw turns out as the knob lifts (animation pitch 15 mm/turn)
THREAD_TURNS = 1.0                 # full turns while the thread is engaged (>= 1: the viewer must see it turn)
THREAD_PITCH = 0.016               # rise per turn (animation pitch; a real moka thread is ~2.5 mm and needs several turns)
COLL_DZ_TOTAL = 0.1314             # total rise of the top chamber
GASKET_DZ, PLATE_DZ, FUNNEL_DZ = 0.108, 0.090, 0.072
VALVE_OUT = 0.050
_tilt = math.atan2(P.B_A_BOT - P.B_A_TOP, P.B_Z_TOP)          # facet lean (rad)
VALVE_DIR = np.array([0.0, -math.cos(_tilt), math.sin(_tilt)])  # outward normal of the front flat

COLLECTOR_GROUP = ("collector", "bracket", "handle", "handle_rivet", "rivet_0", "rivet_1")
NODES = ("boiler", "valve", "funnel", "filter_plate", "gasket", "collector", "bracket", "handle", "handle_rivet",
         "rivet_0", "rivet_1", "hinge_pin", "lid", "lid_knob", "lid_screw")


def state(t):
    """Scalar state of every move at motion-clock time t (clamped before the first and after the last move)."""
    s = {}
    s["lid_open"] = LID_OPEN_DEG * smoother(seg(t, *T["open"]))
    s["lid_phi"] = s["lid_open"] * (1.0 - smoother(seg(t, *T["lid_flat"])))
    s["lid_dz"] = LID_EXTRA * smoother(seg(t, *T["lid_lift"]))
    s["pin_out"] = PIN_OUT * smoother(seg(t, *T["pin"]))
    k = smoother(seg(t, *T["knob"]))
    s["knob_up"], s["screw_down"], s["screw_turn"] = KNOB_UP * k, SCREW_DOWN * k, 360.0 * SCREW_TURNS * k
    u = smooth(seg(t, *T["unscrew"]))                 # one easing drives rotation AND rise: rise = turns x pitch
    s["theta"] = 360.0 * THREAD_TURNS * u
    thread_rise = THREAD_PITCH * THREAD_TURNS
    s["coll_dz"] = thread_rise * u + (COLL_DZ_TOTAL - thread_rise) * smoother(seg(t, *T["lift"]))
    s["gasket_dz"] = GASKET_DZ * smoother(seg(t, *T["gasket"]))
    s["plate_dz"] = PLATE_DZ * smoother(seg(t, *T["plate"]))
    s["funnel_dz"] = FUNNEL_DZ * smoother(seg(t, *T["funnel"]))
    s["valve_out"] = VALVE_OUT * smoother(seg(t, *T["valve"]))
    return s


def rot_about(p, rx, ry, rz):
    return [("move", tuple(-v for v in p)), ("rot", (rx, ry, rz)), ("move", tuple(p))]


def chains(st):
    """node -> ordered list of world-frame ops (Jolteon move/rot semantics: each op is applied after the previous one,
    rot = Euler Rz*Ry*Rx in degrees, right-handed; move in metres)."""
    coll = [("rot", (0.0, 0.0, st["theta"])), ("move", (0.0, 0.0, st["coll_dz"]))]
    lid = rot_about(HINGE, 0.0, st["lid_phi"], 0.0) + [("move", (0.0, 0.0, st["lid_dz"]))] + coll
    c = {}
    c["lid"] = lid
    c["lid_knob"] = [("move", (0.0, 0.0, st["knob_up"]))] + lid
    c["lid_screw"] = [("rot", (0.0, 0.0, st["screw_turn"])), ("move", (0.0, 0.0, -st["screw_down"]))] + lid
    c["hinge_pin"] = [("move", (0.0, -st["pin_out"], 0.0))] + coll
    for nm in COLLECTOR_GROUP:
        c[nm] = coll
    c["gasket"] = [("move", (0.0, 0.0, st["gasket_dz"]))]
    c["filter_plate"] = [("move", (0.0, 0.0, st["plate_dz"]))]
    c["funnel"] = [("move", (0.0, 0.0, st["funnel_dz"]))]
    c["valve"] = [("move", tuple(VALVE_DIR * st["valve_out"]))]
    return c


def chains_in_collector_frame(st):
    """The same poses seen from the top chamber (collector) at rest.  Intersections and clearances are invariant under a
    common rigid motion, so a pose lint can leave the collector untouched: Sculta re-validates a part after ANY rigid
    transform and the collector mesh (pinched bevel at the spout rim) trips that check.  Parts that ride with the
    collector lose its ops, every other part gets the collector's inverse appended."""
    ch = chains(st)
    coll = [("rot", (0.0, 0.0, st["theta"])), ("move", (0.0, 0.0, st["coll_dz"]))]
    inv = [("move", (0.0, 0.0, -st["coll_dz"])), ("rot", (0.0, 0.0, -st["theta"]))]
    out = {}
    for nm in NODES:                     # the boiler is in no chain (it never moves): it still has to take the inverse
        ops = ch.get(nm, [])
        out[nm] = ops[:-2] if ops[-2:] == coll else ops + inv
    return out


def mat_t(d):
    m = np.eye(4)
    m[:3, 3] = d
    return m


def mat_r(rx, ry, rz):
    """Same convention as Jolteon Mat4::from_euler_deg: Rz * Ry * Rx (degrees)."""
    a, b, c = (math.radians(v) for v in (rx, ry, rz))
    ca, sa, cb, sb, cc, sc = math.cos(a), math.sin(a), math.cos(b), math.sin(b), math.cos(c), math.sin(c)
    rx_ = np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]])
    ry_ = np.array([[cb, 0, sb], [0, 1, 0], [-sb, 0, cb]])
    rz_ = np.array([[cc, -sc, 0], [sc, cc, 0], [0, 0, 1]])
    m = np.eye(4)
    m[:3, :3] = rz_ @ ry_ @ rx_
    return m


def chain_matrix(ops):
    m = np.eye(4)
    for kind, v in ops:
        m = (mat_t(v) if kind == "move" else mat_r(*v)) @ m
    return m


def active(t, eps=1e-6):
    """Names of the phases that are moving at time t (for logs and shot planning)."""
    return [k for k, (a, b) in T.items() if a - eps <= t <= b + eps]


if __name__ == "__main__":
    print(f"film {DURATION:.2f} s = hold {HOLD0} + motion {END} + hold {HOLD1} + fade {FADE_OUT}")
    for k, (a, b) in sorted(T.items(), key=lambda kv: kv[1]):
        print(f"  {k:9s} {a:5.2f} .. {b:5.2f}  ({b - a:.2f} s)")
    st = state(END)
    print("final state:", {k: round(v, 4) for k, v in st.items()})
    print(f"thread: {THREAD_TURNS:g} turn(s), pitch {THREAD_PITCH * 1000:.1f} mm/turn -> {THREAD_TURNS * THREAD_PITCH * 1000:.1f} mm, "
          f"counter-clockwise seen from above (Rz > 0)")

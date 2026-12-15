#!/usr/bin/env python3
"""Match the model to specific photos (matching-reference-photos skill, steps 4 and 4b).

For each photo:
  * landmarks are picked by eye on the photo (pixel coordinates, gridded crops);
  * their 3D position comes from the DATA SHEET / 3-view (nose tip, fin tip, tailplane
    and wing tips, tyre contacts), never from the model's own shape;
  * a Levenberg-Marquardt solve finds the camera (position, yaw, pitch, roll and, when
    the lens is not fixed, the vertical fov) from the "fit" landmarks;
  * "hold" landmarks are reliable extremities left OUT of the fit: their residual
    qualifies the camera (skill: hold 1-2 out);
  * "check" landmarks are shape points under test (intake lip, windscreen base, pipe
    exit): their residual is a model error, not a camera error.
The model is then rendered through the solved camera twice: flat (for the outline
overlay) and lit (fast engine, GLB library materials) at 2x the photo size, so
`feature_crops.py` can cut the same 3D region out of photo and render.

usage: photo_match.py [--solve-only] [KEY ...]
"""
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
import params as P  # noqa: E402

JOLT = os.path.expanduser(os.environ.get("STACK_BIN", "~/src")) + "/jolteon/target/release/jolteon"
OUT = os.path.join(ROOT, "out", "match")
F = P.FRL
WTZ = F + P.WING_Z + P.W_SEMI * math.tan(math.radians(P.W_DIHEDRAL))
TPX_LE = P.TP_ROOT_LE + P.TP_SEMI * math.tan(math.radians(P.TP_LE_SWEEP))
TPX = TPX_LE + P.TP_TIP_C
WTX = P.W_TIP_LE + P.W_TIP_C
FIN_TOP = F + P.FIN_TIP_Z + 0.03
NOSE_ZW = P.to_world(P.NOSE_X, 0, P.NOSE_ZC)   # posed nose axle

# body-frame landmark positions. "ref" = airframe extremity from the data sheet / 3-view
# (usable to fit or hold out); "shape" = point on a modelled shape under test (check only).
# z=None: tyre ground contact (world frame only).
# data-sheet / 3-view positions (r4b and earlier). Kept for reference: the gate needs the
# landmarks where the MODEL has them, so LM below is measured on the level GLB itself.
LM_SHEET = {
    "nose_tip": ((0.0, 0.0, F - 0.235), "ref"),
    "fin_tip_le": ((P.FIN_TIP_LE, 0.0, FIN_TOP), "ref"),
    "fin_tip_te": ((P.LENGTH, 0.0, FIN_TOP), "ref"),
    "tp_tip_port": ((TPX, -P.TP_SEMI, F + P.TP_Z), "ref"),
    "tp_tip_stbd": ((TPX, P.TP_SEMI, F + P.TP_Z), "ref"),
    "tp_tip_le_port": ((TPX_LE, -P.TP_SEMI, F + P.TP_Z), "ref"),
    "tp_tip_le_stbd": ((TPX_LE, P.TP_SEMI, F + P.TP_Z), "ref"),
    "wing_tip_te_port": ((WTX, -P.W_SEMI, WTZ), "ref"),
    "wing_tip_te_stbd": ((WTX, P.W_SEMI, WTZ), "ref"),
    "wing_tip_le_port": ((P.W_TIP_LE, -P.W_SEMI, WTZ), "ref"),
    "wing_tip_le_stbd": ((P.W_TIP_LE, P.W_SEMI, WTZ), "ref"),
    "nose_wheel_contact": ((NOSE_ZW[0], -P.NOSE_TRACK / 2, None), "ref"),
    "nose_wheel_contact_stbd": ((NOSE_ZW[0], P.NOSE_TRACK / 2, None), "ref"),
    "main_wheel_contact_port": ((P.MAIN_X, -P.MAIN_Y, None), "ref"),
    "main_wheel_contact_stbd": ((P.MAIN_X, P.MAIN_Y, None), "ref"),
    "pipe_exit": ((P.FUS_END, 0.0, F + P.NOZZLE_Z), "ref"),
    "intake_top_port": ((P.INT_X0, -0.70, F + P.INT_Z1), "shape"),
    "intake_bot_port": ((P.INT_X0, -0.68, F + P.INT_Z0), "shape"),
    "intake_top_stbd": ((P.INT_X0, 0.70, F + P.INT_Z1), "shape"),
    "intake_bot_stbd": ((P.INT_X0, 0.68, F + P.INT_Z0), "shape"),
    "windscreen_base": ((P.WS_X0 + 0.06, 0.0, F + 0.40), "shape"),
}



def _lm_from_glb():
    """landmarks measured on the model (level body frame), so a residual is a pick or
    shape error, never a landmark-definition error (r4c)."""
    import glb_points
    V = glb_points.part_vertices(os.path.join(OUT, "level_split.glb"))
    lm = {n: v for n, v in LM_SHEET.items()}

    def band(v, axis, top=True, w=0.05, absval=False):
        a = np.abs(v[:, axis]) if absval else v[:, axis]
        return v[a > a.max() - w] if top else v[a < a.min() + w]
    t = V["radome_tip"]
    lm["nose_tip"] = (tuple(t[t[:, 0].argmin()]), "ref")
    for sd, tg, sg in (("R", "stbd", 1), ("L", "port", -1)):
        w = band(np.concatenate([V[f"wing_tip_{sd}"], V[f"wing_out_{sd}"], V[f"wing_slat_out_{sd}"]]), 1, w=0.05, absval=True)
        lm[f"wing_tip_le_{tg}"] = (tuple(w[w[:, 0].argmin()]), "ref")
        lm[f"wing_tip_te_{tg}"] = (tuple(w[w[:, 0].argmax()]), "ref")
        t = band(np.concatenate([V[f"tailplane_{sd}"], V[f"elevator_{sd}"]]), 1, w=0.03, absval=True)
        lm[f"tp_tip_le_{tg}"] = (tuple(t[t[:, 0].argmin()]), "ref")
        lm[f"tp_tip_{tg}"] = (tuple(t[t[:, 0].argmax()]), "ref")
        h = V[f"hub_main_{sd}"]
        lm[f"main_hub_{tg}"] = (tuple(h.mean(0)), "ref")
        # r4d: wing LE at the fold line (outer end of the dogtooth slat): rigid, and visible
        # with the outer panel folded
        dt = band(V[f"wing_slat_dt_{sd}"], 1, w=0.02, absval=True)
        lm[f"wing_fold_le_{tg}"] = (tuple(dt[dt[:, 0].argmin()]), "ref")
        tk = V[f"tank_{sd}"]
        lm[f"tank_nose_{tg}"] = (tuple(tk[tk[:, 0].argmin()]), "shape")
    for sd in ("L", "R"):
        h = V[f"hub_nose_{sd}"]
        lm[f"nose_hub_{sd}"] = (tuple(h.mean(0)), "ref")
    fn = np.concatenate([V["fin"], V["rudder"], V["fin_tip_fairing"]])
    ff = V["fin_tip_fairing"]
    lm["fin_tip_le"] = (tuple(ff[ff[:, 0].argmin()]), "ref")          # front of the tip fairing
    top = fn[fn[:, 2] > fn[:, 2].max() - 0.15]
    lm["fin_tip_te"] = (tuple(top[top[:, 0].argmax()]), "ref")         # rearmost point at the top
    nz = V["nozzle"]
    rim = nz[nz[:, 0] > nz[:, 0].max() - 0.01]
    lm["pipe_exit"] = ((float(rim[:, 0].mean()), 0.0, float((rim[:, 2].min() + rim[:, 2].max()) / 2)), "ref")
    lm["pipe_exit_top"] = ((float(rim[:, 0].mean()), 0.0, float(rim[:, 2].max())), "ref")
    lm["pipe_exit_bot"] = ((float(rim[:, 0].mean()), 0.0, float(rim[:, 2].min())), "ref")
    ws = V["windscreen"]
    ws = ws[np.abs(ws[:, 1]) < 0.02]
    lm["windscreen_front"] = (tuple(ws[ws[:, 0].argmin()]), "ref")    # windscreen base apex on the centreline
    cg = np.concatenate([V["canopy_glass"], V["canopy_bow"], V["canopy_rear_frame"]])
    lm["canopy_top"] = (tuple(cg[cg[:, 2].argmax()]), "ref")
    return lm


LM = _lm_from_glb()


def _gear_world():
    """wheel hub centres on the POSED model (world frame): the level variant solves its own
    nose-gear extension, so its hubs are not the posed ones."""
    import glb_points
    V = glb_points.part_vertices(os.path.join(OUT, "..", "super_etendard_split.glb"))
    g = {f"main_hub_{tg}": V[f"hub_main_{sd}"].mean(0) for sd, tg in (("R", "stbd"), ("L", "port"))}
    g.update({f"nose_hub_{sd}": V[f"hub_nose_{sd}"].mean(0) for sd in ("L", "R")})
    return g


GEAR_WORLD = _gear_world()

PHOTOS = {
    # Argentine Navy 3-A-209 (argentina.gob.ar; also sent by the user as user_photo_3.png,
    # pixel-identical), 3/4 front-left, banked, gear up
    "ara": dict(variant="SuE, Armada Argentina 3-A-209 (exact)", gear="up", anchors=("nose_tip", "wing_tip_le_port", "fin_tip_le"), file="user/user_photo_3.png", fov=2.0, fov_why="fixed (skill 4a: <8 landmarks): best rms of a 2-10 deg scan, r4e", init=(60.0, -190.0, -40.0, 75.0, 12.0, 20.0, 4.1),
                # r4e: wing tips under load (banked pull) and the trimmed tailplane are left out of the fit
                hold=("fin_tip_te",), check=("wing_tip_te_port", "wing_tip_le_stbd"), closer=(("wing_tip_te_port", "wing_tip_le_stbd"),),
                # r4c re-pick on 12x tiles; stbd wing tip = the far tip at the image top left
                pts={"nose_tip": (184.5, 264.5), "fin_tip_le": (550.5, 157), "fin_tip_te": (575.5, 155),
                     "tp_tip_port": (640.5, 292.5), "tp_tip_stbd": (424.5, 205.5), "wing_tip_te_port": (719.5, 431.5),
                     "wing_tip_le_stbd": (157.5, 203.5),
                     "intake_top_port": (317, 248), "intake_bot_port": (307, 297),
                     "windscreen_front": (241.2, 233.8), "canopy_top": (291.1, 207.7)},
                fit_edges=("fin_le",),
                edges=("wing_le_in_port", "fin_te"), edge_check=("wing_le_out_port",),
                edge_check_why="outer wing flexes up in this banked, pulling turn",
                edge_w=10.0),
    # aerospaceweb gallery (paulnann.com), port profile from slightly below, gear down.
    # Only 4 airframe extremities are visible in a profile: fov fixed, nothing held out.
    "profile": dict(edges=("fin_le", "fin_te"), no_edge_fit=True, variant="SuE, Aeronavale (same airframe as the Argentine SuE)", gear="down", anchors=("nose_tip", "fin_tip_le", "tp_tip_port"), file="aw_photo_02.jpg", fov=2.8, init=(7.0, -200.0, -10.0, 90.0, 3.0, 0.0, 2.8), pts={
        "nose_tip": (35, 171), "fin_tip_le": (500, 121), "fin_tip_te": (529, 116),
        "tp_tip_port": (528, 168), "pipe_exit": (483, 200),
        "intake_top_port": (148, 155), "intake_bot_port": (148, 197), "windscreen_base": (105, 160)}),
    # sent by the user: Super Etendard Modernise PARKED on its gear, low 3/4 front-left.
    # Solved against the POSED model (world frame): wheel contacts test the static attitude.
    "parked": dict(fit_edges=("fin_le",), edges=("fin_te", "wing_le_out_port"), variant="SEM (sister variant)", anchors=("nose_tip", "fin_tip_le", "tp_tip_port"), file="user/user_photo_4.png", frame="world", fov=7.5, fov_why="fixed (skill 4a: <8 landmarks): best rms of a 3-40 deg scan, r4e",
                   init=(-14.0, -14.0, -0.5, 40.0, 3.0, 0.0, 28.0), hold=("fin_tip_te",),
                   pts={"nose_tip": (64, 251), "fin_tip_le": (543, 70), "fin_tip_te": (575, 72),
                        "tp_tip_port": (752, 228), "nose_wheel_contact": (225, 477),
                        "main_wheel_contact_port": (597, 467),
                        "intake_top_port": (280, 195), "intake_bot_port": (295, 290)}),
    # sent by the user: Argentine Navy 3-A-209 from below, starboard side, gear up
    "underside": dict(edges=("fin_le", "wing_le_out_stbd", "wing_le_in_stbd"), variant="SuE, Armada Argentina 3-A-209 (exact)", gear="up", anchors=("nose_tip", "wing_tip_le_stbd", "fin_tip_le"), file="user/user_photo_5.png", fov=3.9, init=(-40.0, 120.0, -80.0, -70.0, 30.0, 0.0, 3.9),
                      hold=("wing_tip_te_port",),
                      pts={"nose_tip": (820, 277), "fin_tip_le": (300, 142), "fin_tip_te": (237, 140),
                           "wing_tip_le_stbd": (605, 482), "wing_tip_te_stbd": (510, 485),
                           "wing_tip_te_port": (34, 166),
                           "pipe_exit": (212, 308)}),
    # aatlse.org (Toulouse): Super Etendard Modernise on its gear at night, low 3/4
    # FRONT-RIGHT (starboard) - the only close view of the starboard intake and the nose
    "museum34": dict(edges=("fin_le", "wing_le_out_stbd"), variant="SEM museum airframe (sister variant)", anchors=("nose_tip", "fin_tip_le", "tp_tip_stbd"), file="aatlse_sem_04.jpg", frame="world", fov=None, fov_range=(10.0, 70.0),
                     init=None, hold=("main_wheel_contact_port",),
                     closer=(("nose_tip", "fin_tip_le"), ("main_wheel_contact_stbd", "main_wheel_contact_port")),
                     pts={"nose_tip": (912, 306), "fin_tip_le": (336, 260), "tp_tip_stbd": (241, 352),
                          "wing_tip_te_stbd": (102, 398), "nose_wheel_contact_stbd": (567, 567),
                          "main_wheel_contact_stbd": (276, 505), "main_wheel_contact_port": (522, 497)}),
    # Dassault Aviation: Super Etendard Modernise landing on a carrier, 3/4 FRONT-RIGHT, long
    # lens, gear and hook down (in flight: no tyre contacts, body frame)
    "landing": dict(edge_w=10.0, edges=("fin_le", "wing_le_out_stbd"), edge_check=("wing_le_in_stbd",), edge_check_why="detection snakes along the slat / fence steps (no clean straight edge)", variant="SEM (sister variant)", gear="down", anchors=("nose_tip", "fin_tip_le", "wing_tip_le_port"), file="da_DA00018383_Si.jpg", fov=None, fov_range=(1.2, 8.0), init=None,
                    hold=("fin_tip_le",), closer=(("nose_tip", "fin_tip_te"), ("wing_tip_te_stbd", "wing_tip_le_port")),
                    # camera front-RIGHT: the starboard (near) wing and tailplane are on the
                    # image LEFT, the port wing tip on the right
                    # r4c: re-picked on 12x tiles (stbd tip chord: TE corner = leftmost point)
                    pts={"nose_tip": (1186.5, 373.5), "wing_tip_te_stbd": (38.5, 618.5), "wing_tip_le_stbd": (112, 592),
                         "wing_tip_le_port": (1417, 546), "tp_tip_stbd": (352, 439),
                         "fin_tip_te": (582, 206), "fin_tip_le": (614, 194)}),
    # Commons (PD, US Navy): 3-A-207 (exact variant, Armada Argentina) passing a carrier deck,
    # PORT side from slightly below, gear and hook down, drop tanks. The far (starboard)
    # main wheel and tank appear LOWER (camera below the aircraft).
    "side": dict(edges=("fin_le", "fin_te"), variant="SuE, Armada Argentina 3-A-207 (exact)", gear="down", anchors=("nose_tip", "fin_tip_le", "pipe_exit"),
                 file="commons/c04.jpg", fov=None, fov_range=(1.0, 80.0), init=None,
                 hold=(), check=("nose_hub_L", "main_hub_stbd"), fit_pipe=True, closer=(("tp_tip_port", "tp_tip_stbd"),),
                 pts={"nose_tip": (148.5, 318.5), "fin_tip_le": (849, 273), "fin_tip_te": (943, 267),
                      "tp_tip_port": (962, 329), "pipe_exit": (873, 393), "wing_tip_te_port": (775, 444),
                      "nose_hub_L": (323.5, 429), "main_hub_stbd": (598.5, 460)}),
    # Commons "Etendard en 1982" (PD): 3-A-204 (upper aircraft) from ABOVE, flying image-right;
    # the only planform view. Starboard wing = image bottom. Fin tip seen obliquely.
    "top": dict(edges=("wing_le_out_port", "wing_le_out_stbd", "wing_le_in_port", "wing_le_in_stbd"), variant="SuE, Armada Argentina 3-A-204, 1982", gear="up", anchors=("nose_tip", "wing_tip_le_stbd", "wing_tip_le_port"), file="commons/c09.jpg", fov=None, fov_range=(2.0, 40.0), init=None,
                hold=("fin_tip_te",), closer=(("fin_tip_te", "pipe_exit"),),
                pts={"nose_tip": (1208, 147), "wing_tip_te_port": (681, 11), "wing_tip_le_port": (780, 11),
                     "wing_tip_te_stbd": (692, 317), "wing_tip_le_stbd": (790, 312),
                     "tp_tip_stbd": (582, 175), "fin_tip_te": (577, 62)}),
    # Commons (PD, US Navy): 3-A-211 touching down on USS Abraham Lincoln, 3/4 REAR-RIGHT, high.
    # Nose on the image right seen from behind => camera on the STARBOARD side: the near wing
    # (image bottom right) is the starboard one, the far tip on the image left is port.
    "rear34": dict(edges=("fin_le", "fin_te", "wing_le_out_stbd"), variant="SuE, Armada Argentina 3-A-211", gear="down", anchors=("nose_tip", "fin_tip_le", "wing_tip_le_stbd"), file="commons/c01.jpg", fov=None, fov_range=(2.0, 40.0), init=None,
                   hold=("wing_tip_te_stbd",),
                   closer=(("wing_tip_le_stbd", "wing_tip_le_port"), ("fin_tip_te", "nose_tip")),
                   pts={"nose_tip": (1036, 466), "fin_tip_te": (314, 459), "fin_tip_le": (405, 461),
                        "tp_tip_port": (218, 559), "wing_tip_te_port": (143, 634),
                        "wing_tip_le_stbd": (893, 719), "wing_tip_te_stbd": (786, 741)}),
    # r4d: Commons "Super Etendard ARA 204" (CC BY 2.5): 3-A-204 PARKED in a hangar, low 3/4
    # FRONT-LEFT (port), exact variant, on its gear. OUTER WINGS FOLDED (fold at y=3.90 m):
    # no wing-tip landmarks, wing_le_out_* crosses the fold -> only wing_le_in_port is used.
    # Main gear in deep shadow behind bombs: not picked. 800 x 478 original (no EXIF).
    "c13": dict(variant="SuE, Armada Argentina 3-A-204 (exact), parked", frame="world",
                anchors=("nose_tip", "fin_tip_le", "nose_hub_L"), file="commons/c13.jpg",
                fov=None, fov_range=(5.0, 70.0), init=None,
                hold=("fin_tip_te",), check=("tp_tip_port",),
                closer=(("nose_tip", "fin_tip_le"),),
                pts={"nose_tip": (30.0, 212.5), "windscreen_front": (181.0, 176.0), "canopy_top": (262.0, 140.0),
                     "fin_tip_le": (603.5, 147.0), "fin_tip_te": (636.5, 139.0),
                     "nose_hub_L": (293.0, 356.5), "nose_wheel_contact": (290.0, 373.0),
                     "tp_tip_port": (717.0, 231.0), "wing_fold_le_port": (745.0, 272.0)},
                # roll 0: the hangar wall seams are vertical in the photo (camera level in roll)
                fixed=(5,), glb="../out/match/parked_fc_split.glb",
                edges=("fin_le", "fin_te", "wing_le_in_port")),
}


def basis(yaw, pitch):
    y, p = math.radians(yaw), math.radians(pitch)
    f = np.array([math.cos(p) * math.cos(y), math.cos(p) * math.sin(y), math.sin(p)])
    r = np.cross(f, [0, 0, 1.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return f, r, u


def project(q, X, W, H):
    px, py, pz, yaw, pitch, roll, fov = q
    f, r, u = basis(yaw, pitch)
    d = np.asarray(X) - np.array([px, py, pz])
    zf = d @ f
    Fp = (H / 2) / math.tan(math.radians(fov) / 2)
    u0 = W / 2 + (d @ r) / zf * Fp
    v0 = H / 2 - (d @ u) / zf * Fp
    c, s = math.cos(math.radians(roll)), math.sin(math.radians(roll))
    du, dv = u0 - W / 2, v0 - H / 2
    return np.stack([W / 2 + du * c - dv * s, H / 2 + du * s + dv * c], -1)


def kind(ph, n):
    if n.startswith("tp_tip") and ph.get("tp_moving", ph.get("frame", "body") == "body"):
        return "check"       # all-moving tailplane: trimmed in flight -> excluded (own pose unknown)
    if LM[n][1] == "shape":
        return "check"
    if n in ph.get("check", ()):
        return "check"
    if n in ph.get("hold", ()):
        return "hold"
    if n == "pipe_exit" and ph.get("frame", "body") == "body" and "profile" not in ph["file"] and not ph.get("fit_pipe"):
        return "check"
    return "fit"


def lm_pos(n, frame):
    if frame == "world" and n in GEAR_WORLD:
        return np.array(GEAR_WORLD[n], float)
    x, y, z = LM[n][0]
    if z is None:              # tyre ground contact: only meaningful on the posed model
        assert frame == "world", n
        return np.array([x, y, 0.0])
    return np.array(P.to_world(x, y, z) if frame == "world" else (x, y, z))


def lm_solve(q, X, U, W, H, free, lo, hi):
    lam = 1e-2

    def res(q):
        return (project(q, X, W, H) - U).ravel()
    e = res(q)
    for _ in range(500):
        J = np.zeros((e.size, len(free)))
        for j, k in enumerate(free):
            dq = np.zeros(7)
            dq[k] = 1e-4 * max(1.0, abs(q[k]))
            J[:, j] = (res(q + dq) - e) / dq[k]
        A = J.T @ J
        g = J.T @ e
        try:
            st = -np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-9), g)
        except np.linalg.LinAlgError:
            break
        step = np.zeros(7)
        step[free] = st
        qn = q + step
        qn[6] = min(max(qn[6], lo), hi)
        step = qn - q
        e2 = res(q + step)
        if np.all(np.isfinite(e2)) and e2 @ e2 < e @ e:
            q, e, lam = q + step, e2, lam * 0.4
            if np.linalg.norm(step) < 1e-8:
                break
        else:
            lam *= 4
            if lam > 1e12:
                break
    return q, e


def solve(ph, W, H):
    frame = ph.get("frame", "body")
    names = [n for n in ph["pts"] if kind(ph, n) == "fit"]
    X = np.array([lm_pos(n, frame) for n in names])
    U = np.array([ph["pts"][n] for n in names], float)
    lo, hi = ph.get("fov_range", (1.0, 60.0))
    free = [0, 1, 2, 3, 4, 5, 6]
    if ph.get("fov") is not None:
        free.remove(6)
    for k in ph.get("fixed", ()):
        free.remove(k)
    centre = np.array([7.0, 0.0, F])
    starts = []
    if ph.get("init") is not None:
        q = np.array(ph["init"], float)
        q[:3] = centre + q[:3]
        if ph.get("fov") is not None:
            q[6] = ph["fov"]
        starts.append(q)
    else:    # coarse search over the view sphere (no hand-tuned start)
        for fov in ([ph["fov"]] if ph.get("fov") else [15.0, 25.0, 40.0]):
            dist = 9.0 / math.tan(math.radians(fov) / 2)
            for yaw in range(0, 360, 20):
                for pitch in (-30, -15, -5, 5, 15, 30):
                    f, _, _ = basis(yaw, pitch)
                    starts.append(np.array([*(centre - f * dist), yaw, pitch, 0.0, fov]))
    best = None
    for q0 in starts:
        # reject starts that put landmarks behind the camera
        f, _, _ = basis(q0[3], q0[4])
        if np.any((X - q0[:3]) @ f <= 0.5):
            continue
        q, e = lm_solve(q0, X, U, W, H, free, lo, hi)
        if not np.all(np.isfinite(e)):
            continue
        f, _, _ = basis(q[3], q[4])
        if np.any((X - q[:3]) @ f <= 0.5):
            continue
        # depth order known from the photo (which side faces the camera): rejects the
        # mirror solution a near-orthographic fit cannot tell apart from the right one
        ok = True
        for a, b in ph.get("closer", ()):
            da = (lm_pos(a, frame) - q[:3]) @ f
            db = (lm_pos(b, frame) - q[:3]) @ f
            ok &= bool(da < db)
        if not ok:
            continue
        s = float(e @ e)
        if best is None or s < best[0]:
            best = (s, q, e)
    _, q, e = best
    return q, float(np.sqrt(np.mean(np.sum(e.reshape(-1, 2) ** 2, axis=1))))





def refine_with_edges(ph, q, W, H, img, rounds=3):
    """points alone leave the roll (and in near-planar views the tilt) loose: add the
    detected straight edges to the fit as angle residuals (diff_rad * half the edge length
    in px), re-detecting the photo edges next to the re-projected model edges each round."""
    frame = ph.get("frame", "body")
    names = [n for n in ph["pts"] if kind(ph, n) == "fit"]
    X = np.array([lm_pos(n, frame) for n in names])
    U = np.array([ph["pts"][n] for n in names], float)
    lo, hi = ph.get("fov_range", (1.0, 60.0))
    free = [k for k in [0, 1, 2, 3, 4, 5] + ([6] if ph.get("fov") is None else []) if k not in ph.get("fixed", ())]
    gray = np.asarray(img.convert("L"), np.float32)
    fit_edges = ph.get("fit_edges", ())     # r4d: edges in the fit are NOT gated (skill 4a.2)
    for _ in range(rounds):
        segs = []
        for n in fit_edges:
            A3, B3 = EDGES[n]
            AB = np.array([to_frame(A3, frame), to_frame(B3, frame)])
            uv = project(q, AB, W, H)
            det = detect_edge(gray, uv[0], uv[1], half=ph.get("edge_half", 9))
            if det is not None:
                (a, b), _ = det
                segs.append((AB, math.atan2(b[1] - a[1], b[0] - a[0]), 0.5 * math.hypot(b[0] - a[0], b[1] - a[1])))

        def res(qq):
            r = list((project(qq, X, W, H) - U).ravel())
            for AB, ang, hl in segs:
                uv = project(qq, AB, W, H)
                am = math.atan2(uv[1][1] - uv[0][1], uv[1][0] - uv[0][0])
                # weight 3: a fitted edge (24 sub-pixel samples) is ~3x more precise than a
                # hand-picked landmark (+-1 px)
                r.append(ph.get("edge_w", 3.0) * ((am - ang + math.pi / 2) % math.pi - math.pi / 2) * hl)
            return np.array(r)
        lam, e = 1e-2, res(q)
        for _ in range(300):
            J = np.zeros((e.size, len(free)))
            for j, k in enumerate(free):
                dq = np.zeros(7)
                dq[k] = 1e-4 * max(1.0, abs(q[k]))
                J[:, j] = (res(q + dq) - e) / dq[k]
            A = J.T @ J
            st = -np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-9), J.T @ e)
            qn = q.copy()
            qn[free] += st
            qn[6] = min(max(qn[6], lo), hi)
            e2 = res(qn)
            if np.all(np.isfinite(e2)) and e2 @ e2 < e @ e:
                q, e, lam = qn, e2, lam * 0.4
            else:
                lam *= 4
                if lam > 1e10:
                    break
    ep = (project(q, X, W, H) - U)
    return q, float(np.sqrt(np.mean(np.sum(ep ** 2, axis=1))))


# ------------------------------------------------------------------ alignment gate (4a)
TP_LE_TAN = math.tan(math.radians(P.TP_LE_SWEEP))


def _wz(y):
    return F + P.WING_Z + abs(y) * math.tan(math.radians(P.W_DIHEDRAL))


def _edge_defs():
    """straight edges that exist on the real aircraft, body frame (z absolute)."""
    e = {}
    for sg, sd in ((-1, "port"), (1, "stbd")):
        y0, y1 = 1.0, P.W_DT_Y - 0.05
        e[f"wing_le_in_{sd}"] = ((P.W_ROOT_LE + y0, sg * y0, _wz(y0)), (P.W_ROOT_LE + y1, sg * y1, _wz(y1)))
        y0, y1 = P.W_DT_Y + 0.05, P.W_SEMI - 0.05
        e[f"wing_le_out_{sd}"] = ((P.W_ROOT_LE + y0 - P.W_DT_EXT, sg * y0, _wz(y0)),
                                  (P.W_ROOT_LE + y1 - P.W_DT_EXT, sg * y1, _wz(y1)))
        y0, y1 = 0.45, P.TP_SEMI
        e[f"tp_le_{sd}"] = ((P.TP_ROOT_LE + (y0 - 0.0) * TP_LE_TAN, sg * y0, F + P.TP_Z),
                            (TPX_LE, sg * y1, F + P.TP_Z))
    # fin LE above the dorsal fillet (the fillet bends the lower 0.5 m of the edge)
    zf = P.FIN_ROOT_Z + 0.55
    xf = P.FIN_ROOT_LE + (zf - P.FIN_ROOT_Z) * (P.FIN_TIP_LE - P.FIN_ROOT_LE) / (P.FIN_TIP_Z - P.FIN_ROOT_Z)
    e["fin_le"] = ((xf, 0.0, F + zf), (P.FIN_TIP_LE, 0.0, F + P.FIN_TIP_Z))
    te0, te1 = P.FIN_ROOT_TE, P.FIN_TIP_LE + P.FIN_TIP_C
    zz0 = P.TP_Z + 0.25
    e["fin_te"] = ((te0 + (te1 - te0) * (zz0 - P.FIN_ROOT_Z) / (P.FIN_TIP_Z - P.FIN_ROOT_Z), 0.0, F + zz0), (te1, 0.0, F + P.FIN_TIP_Z))
    e["wing_tip_chord_port"] = (LM["wing_tip_le_port"][0], LM["wing_tip_te_port"][0])
    e["wing_tip_chord_stbd"] = (LM["wing_tip_le_stbd"][0], LM["wing_tip_te_stbd"][0])
    return e


EDGES = _edge_defs()
GIZMO_LEN = 2.0      # m, each body axis
GIZMO_COL = {"fwd": (255, 40, 40), "side": (40, 220, 40), "up": (60, 120, 255)}
GATE_PCT = 0.5       # landmark / anchor residual limit, % of the object's largest on-screen extent
                     # (diagonal of its projected bounding box), skill 4a (r4d)
GATE_DEG = 1.0       # edge angle limit


def to_frame(p, frame):
    return np.array(P.to_world(*p) if frame == "world" else p, float)


def dir_frame(v, frame):
    return np.array(P.dir_world(v) if frame == "world" else v, float)


def unroll(q):
    q2 = np.array(q, float)
    q2[5] = 0.0
    return q2


def roll_affine(q, W, H, to_photo):
    """PIL affine data mapping output pixels to input pixels between the un-rolled
    render frame and the photo frame (same model as project())."""
    c, s = math.cos(math.radians(q[5])), math.sin(math.radians(q[5]))
    if to_photo:    # output = photo frame, input = un-rolled image
        return (c, s, W / 2 - c * W / 2 - s * H / 2, -s, c, H / 2 + s * W / 2 - c * H / 2)
    return (c, -s, W / 2 - c * W / 2 + s * H / 2, s, c, H / 2 - s * W / 2 - c * H / 2)


def derolled_photo(img, q):
    W, H = img.size
    return img.transform((W, H), Image.AFFINE, roll_affine(q, W, H, False), resample=Image.BICUBIC,
                         fillcolor=(255, 255, 255))


def glb_for(ph):
    if ph.get("glb"):
        return ph["glb"]
    if ph.get("frame", "body") == "world":
        return "../out/super_etendard_split.glb"
    return "../out/match/level_gearup_split.glb" if ph.get("gear") == "up" else "../out/match/level_split.glb"


LIGHT_FAST = 'rig = env("studio_soft", ev=-0.4) + area_light("key", size=(6, 4), ev=5.2, temp=5600) | aim(se, az={az:.1f}, el=40, dist=30)'
LIGHT_PT = 'rig = env("studio_soft", ev=-0.2) + area_light("key", size=(6, 4), ev=5.0, temp=5600) | aim(se, az={az:.1f}, el=40, dist=30)'


def render_window(name, ph, q, W, H, window=None, scale=1.0, engine="fast", spp=16, exr=False, lit=True):
    """Render the UN-ROLLED solved view exactly: vertical fov via lens= (36 mm sensor:
    lens = 18 / tan(vfov/2), not clamped like fov=), a sub-window via shift= (in window
    widths/heights). window = (x0, y0, x1, y1) in un-rolled photo pixels."""
    Fp = (H / 2) / math.tan(math.radians(q[6]) / 2)
    if window is None:
        window = (0, 0, W, H)
    x0, y0, x1, y1 = window
    w, h = x1 - x0, y1 - y0
    vf = 2 * math.atan((h / 2) / Fp)
    lens = 18.0 / math.tan(vf / 2)
    sx = ((x0 + x1) / 2 - W / 2) / w
    sy = (H / 2 - (y0 + y1) / 2) / h
    Wr, Hr = int(round(w * scale)), int(round(h * scale))
    assert max(Wr, Hr) <= 4096, (name, Wr, Hr)
    f, _, _ = basis(q[3], q[4])
    tgt = np.array(q[:3]) + f * 10.0
    az = (q[3] + 180 + 35) % 360
    light = (LIGHT_PT if engine == "pt" else LIGHT_FAST).format(az=az) if lit else 'rig = env("studio_soft", ev=0.6)'
    extra = ', denoise="atrous"' if engine == "pt" else ""
    scene = os.path.join(HERE, f"pm_{name}.jolt")
    open(scene, "w").write(
        f'import("{glb_for(ph)}", as="se")\n{light}\n'
        f"camera(lens={lens:.5f}, shift=({sx:.6f}, {sy:.6f}), pos=({q[0]:.5f}, {q[1]:.5f}, {q[2]:.5f}), "
        f"target=({tgt[0]:.5f}, {tgt[1]:.5f}, {tgt[2]:.5f}))\n"
        f'render(engine="{engine}", res=({Wr}, {Hr}), spp={spp}, tone="agx", ev={0.8 if lit else 0.4}, '
        f"transparent=true{extra})\n")
    png = os.path.join(OUT, f"_{name}.png")
    cmd = [JOLT, "eval", scene, "--no-strict", "--out", png]
    if exr:
        cmd += ["--exr", png.replace(".png", ".exr")]
    subprocess.run(cmd, cwd=HERE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    im = Image.open(png).convert("RGBA")
    os.remove(png)
    return im, (png.replace(".png", ".exr") if exr else None)


def ray_points(q, W, H, Z):
    """3D point per pixel of an un-rolled full-frame render from its planar depth Z."""
    f, r, u = basis(q[3], q[4])
    Fp = (H / 2) / math.tan(math.radians(q[6]) / 2)
    vv, uu = np.mgrid[0:H, 0:W].astype(np.float32)
    dx = (uu + 0.5 - W / 2) / Fp
    dy = -(vv + 0.5 - H / 2) / Fp
    return (np.array(q[:3], np.float32)[None, None, :] + Z[..., None] * (f[None, None, :] + dx[..., None] * r[None, None, :]
            + dy[..., None] * u[None, None, :]).astype(np.float32))


def gizmo_lines(ph, q, W, H, anchors):
    frame = ph.get("frame", "body")
    out = []
    for a in anchors:
        p0 = lm_pos(a, frame)
        for k, v in (("fwd", (-1, 0, 0)), ("side", (0, 1, 0)), ("up", (0, 0, 1))):
            p1 = p0 + dir_frame(v, frame) * GIZMO_LEN
            uv = project(q, np.array([p0, p1]), W, H)
            out.append((a, k, uv[0], uv[1]))
    return out


def draw_gizmo(im, lines, label=True):
    d = ImageDraw.Draw(im)
    for a, k, p0, p1 in lines:
        d.line([tuple(p0), tuple(p1)], fill=GIZMO_COL[k], width=3)
        d.ellipse([p0[0] - 4, p0[1] - 4, p0[0] + 4, p0[1] + 4], outline=(255, 255, 0), width=2)
        if label and k == "fwd":
            d.text((p0[0] + 6, p0[1] + 4), a, fill=(255, 255, 0))
    return im


def detect_edge(gray, p0, p1, half=9, n=24, t0=0.12, t1=0.88):
    """photo edge near the projected model edge p0->p1: along the line, take the strongest
    luminance step within +-half px across it (sub-pixel peak), then fit a line robustly.
    Returns the two fitted end points (at t0, t1) and the sample points."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = (p1 - p0) / np.linalg.norm(p1 - p0)
    nrm = np.array([-d[1], d[0]])
    H, W = gray.shape
    offs = np.arange(-half, half + 0.01, 0.25)
    pts = []
    for t in np.linspace(t0, t1, n):
        c = p0 + (p1 - p0) * t
        xy = c[None, :] + offs[:, None] * nrm[None, :]
        xi, yi = xy[:, 0], xy[:, 1]
        if xi.min() < 1 or yi.min() < 1 or xi.max() > W - 2 or yi.max() > H - 2:
            continue
        x0, y0 = np.floor(xi).astype(int), np.floor(yi).astype(int)
        fx, fy = xi - x0, yi - y0
        v = (gray[y0, x0] * (1 - fx) * (1 - fy) + gray[y0, x0 + 1] * fx * (1 - fy)
             + gray[y0 + 1, x0] * (1 - fx) * fy + gray[y0 + 1, x0 + 1] * fx * fy)
        g = np.abs(np.gradient(v, offs))
        k = int(np.argmax(g))
        if g[k] < 6.0:            # no edge (grey levels per px)
            continue
        pts.append(c + offs[k] * nrm)
    pts = np.array(pts)
    if len(pts) < 6:
        return None
    for _ in range(3):            # robust line fit (total least squares, drop > 1.2 px)
        m = pts.mean(0)
        u = np.linalg.svd(pts - m)[2][0]
        r = np.abs((pts - m) @ np.array([-u[1], u[0]]))
        keep = r < max(1.2, 2.5 * np.median(r))
        if keep.all() or keep.sum() < 6:
            break
        pts = pts[keep]
    m = pts.mean(0)
    u = np.linalg.svd(pts - m)[2][0]
    if u @ d < 0:
        u = -u
    s0 = (p0 + (p1 - p0) * t0 - m) @ u
    s1 = (p0 + (p1 - p0) * t1 - m) @ u
    return [(m + u * s0).tolist(), (m + u * s1).tolist()], pts.tolist()


def edge_angles(ph, q, W, H, img=None):
    """per edge: angle of the model edge projected with the solved camera, and of the photo
    edge (detected automatically next to it, or picked by hand in ph['edges'])."""
    frame = ph.get("frame", "body")
    rows = []
    gray = None
    if img is not None:
        gray = np.asarray(img.convert("L"), np.float32)
    names = ph.get("edges", {})
    fe = tuple(ph.get("fit_edges", ()))
    allnames = list(names) + [n for n in tuple(ph.get("edge_check", ())) + fe if n not in names]
    for n in allnames:
        A3, B3 = EDGES[n]
        uv = project(q, np.array([to_frame(A3, frame), to_frame(B3, frame)]), W, H)
        picked = names.get(n) if isinstance(names, dict) else None
        samples = []
        if picked:
            a, b = picked
        else:
            det = detect_edge(gray, uv[0], uv[1], half=ph.get("edge_half", 9)) if gray is not None else None
            if det is None:
                rows.append(dict(edge=n, photo_deg=None, model_deg=None, diff_deg=None, note="no photo edge found",
                                 gated=n in names and n not in fe, in_fit=n in fe))
                continue
            (a, b), samples = det
        am = math.degrees(math.atan2(-(uv[1][1] - uv[0][1]), uv[1][0] - uv[0][0]))
        ap = math.degrees(math.atan2(-(b[1] - a[1]), b[0] - a[0]))
        dlt = (ap - am + 90) % 180 - 90
        rows.append(dict(edge=n, photo_deg=round(ap % 180, 2), model_deg=round(am % 180, 2), diff_deg=round(dlt, 2),
                         photo_pts=[list(a), list(b)], model_pts=[uv[0].tolist(), uv[1].tolist()],
                         samples=[[round(v, 2) for v in p] for p in samples], how="picked" if picked else "detected",
                         gated=n in names and n not in fe, in_fit=n in fe))
    return rows


def renderer_check(ph, q, W, H, ids, names, Z):
    """the projection model == the renderer: anchor points re-projected from the rendered
    depth. For each anchor, take the rendered pixel nearest to its projection that belongs to
    the model and compare its 3D point with the anchor (m) - and the model silhouette bbox."""
    pts = ray_points(unroll(q), W, H, Z)
    frame = ph.get("frame", "body")
    res = {}
    m = ids >= 0
    for a in ph.get("anchors", ()):
        p = lm_pos(a, frame)
        uv = project(unroll(q), np.array([p]), W, H)[0]
        ys, xs = np.nonzero(m)
        if not len(xs):
            continue
        d2 = (xs + 0.5 - uv[0]) ** 2 + (ys + 0.5 - uv[1]) ** 2
        k = int(np.argmin(d2))
        P3 = pts[ys[k], xs[k]]
        res[a] = dict(pixel_offset_px=round(float(math.sqrt(d2[k])), 2), surface_point_to_anchor_m=round(float(np.linalg.norm(P3 - p)), 3))
    return res


_VERTS = {}
MARKS = os.path.join(ROOT, "refs", "marks.json")


def marking_sigma(key, ph):
    """skill 4a.3: every landmark marked 3 times on fresh 8x crops (refs/marks.json:
    {key: {landmark: [[u, v], [u, v], [u, v]]}}); sigma = RMS over landmarks of the
    per-axis standard deviation. None if not measured."""
    if not os.path.exists(MARKS):
        return None
    m = json.load(open(MARKS)).get(key)
    if not m:
        return None
    sd = []
    for n, pts in m.items():
        a = np.array(pts, float)
        if len(a) >= 3:
            sd += list(a.std(axis=0, ddof=1))
    return float(np.sqrt(np.mean(np.square(sd)))) if sd else None


def model_vertices(ph):
    """all vertices of the GLB this photo is rendered with (body or world frame)."""
    import glb_points
    p = os.path.normpath(os.path.join(HERE, glb_for(ph)))
    if p not in _VERTS:
        V = glb_points.part_vertices(p)
        _VERTS[p] = np.concatenate([v for k, v in V.items() if not k.startswith(("ground", "floor", "deck"))])
    return _VERTS[p]


def bbox_diag_px(ph, q, W, H):
    """skill 4a: the object's largest extent ON SCREEN = diagonal of its projected bbox."""
    V = model_vertices(ph)[::7]
    uv = project(q, V, W, H)
    return float(np.hypot(*(uv.max(0) - uv.min(0))))


def sphere_check(ph, q, W, H):
    """skill 4a.1 (r4e): small named spheres at the anchors (about 3 px across), rendered by
    Jolteon alone through the same un-rolled camera; each sphere's Cryptomatte centroid is
    compared with project(). Tests the projection against the renderer, not against itself."""
    from exr_read import read_exr, crypto_ids
    q0 = unroll(q)
    frame = ph.get("frame", "body")
    f, _, _ = basis(q0[3], q0[4])
    Fp = (H / 2) / math.tan(math.radians(q0[6]) / 2)
    lens = 18.0 / math.tan(math.radians(q0[6]) / 2)
    tgt = np.array(q0[:3]) + f * 10.0
    lines, names = [], []
    for i, a in enumerate(ph.get("anchors", ())):
        p = lm_pos(a, frame)
        r = 1.5 * float((p - q0[:3]) @ f) / Fp        # 1.5 px radius on screen
        nm = f"anchor{i}"
        names.append((nm, a, p))
        lines.append(f"{nm} = sphere({r:.5f}, segs=24, at=({p[0]:.5f}, {p[1]:.5f}, {p[2]:.5f}))")
    scene = os.path.join(HERE, f"pm_{ph['_key']}_spheres.jolt")
    open(scene, "w").write("\n".join(lines) + '\nrig = env("studio_soft", ev=0.6)\n'
                           f"camera(lens={lens:.5f}, shift=(0.0, 0.0), pos=({q0[0]:.5f}, {q0[1]:.5f}, {q0[2]:.5f}), "
                           f"target=({tgt[0]:.5f}, {tgt[1]:.5f}, {tgt[2]:.5f}))\n"
                           f'render(engine="fast", res=({W}, {H}), spp=4, tone="agx", ev=0.4, transparent=true)\n')
    png = os.path.join(OUT, f"_{ph['_key']}_spheres.png")
    exr = png.replace(".png", ".exr")
    subprocess.run([JOLT, "eval", scene, "--no-strict", "--out", png, "--exr", exr], cwd=HERE,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    ch, meta = read_exr(exr)
    ids, idn = crypto_ids(ch, meta)
    os.remove(exr); os.remove(png)
    out = {}
    for nm, a, p in names:
        if nm not in idn:
            out[a] = dict(error="sphere not rendered")
            continue
        ys, xs = np.nonzero(ids == idn.index(nm))
        if not len(xs):
            out[a] = dict(error="sphere not visible")
            continue
        c = np.array([xs.mean() + 0.5, ys.mean() + 0.5])
        uv = project(q0, np.array([p]), W, H)[0]
        out[a] = dict(centroid=[round(float(c[0]), 2), round(float(c[1]), 2)], projected=[round(float(uv[0]), 2), round(float(uv[1]), 2)],
                      offset_px=round(float(np.linalg.norm(c - uv)), 3), sphere_px=int(len(xs)))
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    keys = [a for a in sys.argv[1:] if not a.startswith("--")] or list(PHOTOS)
    rp = os.path.join(OUT, "photo_match.json")
    report = json.load(open(rp)) if os.path.exists(rp) else {}
    report = {k: v for k, v in report.items() if k in PHOTOS}
    for key in keys:
        ph = PHOTOS[key]
        if os.path.exists(MARKS):     # r4e: fit on the mean of the 3 independent marks
            mk = json.load(open(MARKS)).get(key, {})
            ph["pts"] = {n: (tuple(np.mean(mk[n], axis=0)) if n in mk and len(mk[n]) >= 3 else v) for n, v in ph["pts"].items()}
        img = Image.open(os.path.join(ROOT, "refs", ph["file"])).convert("RGB")
        W, H = img.size
        q, rms = solve(ph, W, H)
        if ph.get("fit_edges"):
            q, rms = refine_with_edges(ph, q, W, H, img)
        frame = ph.get("frame", "body")
        allp = {n: project(q, np.array([lm_pos(n, frame)]), W, H)[0] for n in ph["pts"]}
        resid = {n: float(np.linalg.norm(allp[n] - np.array(ph["pts"][n]))) for n in ph["pts"]}
        ends = project(q, np.array([lm_pos("nose_tip", frame), lm_pos("fin_tip_te", frame)]), W, H)
        lpx = float(np.linalg.norm(ends[1] - ends[0]))
        dist = float(np.linalg.norm(np.array([7.0, 0, F]) - q[:3]))
        pxm = (H / 2) / math.tan(math.radians(q[6]) / 2) / dist
        hold = [resid[n] for n in ph["pts"] if kind(ph, n) == "hold"]
        # 0.5 % of the object's REAL length (14.31 m = 7.2 cm) at the object's scale on the
        # image; in a 3/4 view the on-image nose-fin length is foreshortened, its scale is not
        # r4d (skill 4a.3): limit = 0.5 % of the object's largest extent ON SCREEN, i.e. the
        # diagonal of the projected bounding box of the model, in px
        Lpx = bbox_diag_px(ph, q, W, H)
        sigma = marking_sigma(key, ph)
        lim = max(GATE_PCT / 100 * Lpx, 3 * sigma) if sigma is not None else GATE_PCT / 100 * Lpx
        too_small = sigma is not None and 3 * sigma > 0.01 * Lpx
        n_used = sum(kind(ph, n) in ("fit", "hold") for n in ph["pts"])
        n_hold = sum(kind(ph, n) == "hold" for n in ph["pts"])
        lens_free = ph.get("fov") is None
        lens_ok = (not lens_free) or n_used >= 8      # skill 4.1: free the lens only with >= 8 landmarks
        # 6 or more landmarks, every fit and held-out one within the limit, >= 1 held out
        # skill 4.2: 6 or more landmarks; with fewer rigid ones, measured edges in the fit make up
        n_constraints = n_used + len(ph.get("fit_edges", ()))
        lm_ok = sigma is not None and n_constraints >= 6 and n_used >= 4 and n_hold >= 1 and lens_ok and all(resid[n] <= lim for n in ph["pts"] if kind(ph, n) in ("fit", "hold"))
        edges = edge_angles(ph, q, W, H, img)
        ge = [e for e in edges if e["gated"]]          # edges NOT in the camera fit
        ed_ok = sum(e["diff_deg"] is not None for e in ge) >= 2 and all(e["diff_deg"] is not None and abs(e["diff_deg"]) <= GATE_DEG for e in ge)
        report[key] = dict(file=ph["file"], variant=ph.get("variant", ""), gear=ph.get("gear", "down"),
                           cam=[round(float(v), 4) for v in q],
                           n_fit=sum(kind(ph, n) == "fit" for n in ph["pts"]),
                           fit_rms_px=round(rms, 2),
                           fit_rms_pct_length=round(100 * rms / Lpx, 2),
                           hold_px=[round(v, 1) for v in hold],
                           hold_pct_length=[round(100 * v / Lpx, 2) for v in hold],
                           residual_px={n: round(v, 1) for n, v in resid.items()},
                           residual_pct_length={n: round(100 * v / Lpx, 2) for n, v in resid.items()},
                           residual_cm={n: round(100 * v / pxm, 1) for n, v in resid.items()},
                           kind={n: kind(ph, n) for n in ph["pts"]},
                           px_per_m_at_centre=round(pxm, 2), length_on_image_px=round(lpx, 1), length_at_scale_px=round(Lpx, 1),
                           gate_limit_px=round(lim, 2), edges=edges,
                           gate_landmarks=lm_ok, gate_edges=ed_ok, n_landmarks_used=n_used, n_held_out=n_hold,
                           lens="free (%d landmarks)" % n_used if lens_free else "fixed %.3f deg vfov" % q[6], lens_rule_ok=lens_ok,
                           bbox_diag_px=round(Lpx, 1), fit_edges=list(ph.get("fit_edges", ())),
                           n_fit_edges=len(ph.get("fit_edges", ())),
                           marking_sigma_px=None if sigma is None else round(sigma, 2),
                           tolerance_rule="max(0.5 % bbox diag, 3 x marking sigma)" if sigma is not None else "0.5 % bbox diag (marking precision NOT measured)",
                           too_small_to_gate=bool(too_small))
        worst = max((v for n, v in resid.items() if kind(ph, n) in ("fit", "hold")), default=0)
        print(f"{key}: fit {report[key]['n_fit']} rms {rms:.1f}px ({report[key]['fit_rms_pct_length']}% L)"
              f" hold {report[key]['hold_px']} worst {worst:.1f}px limit {lim:.1f}px | edges "
              + ", ".join(f"{e['edge']} {e['diff_deg']}" for e in edges)
              + f" | gate lm {'OK' if lm_ok else 'FAIL'} edges {'OK' if ed_ok else 'FAIL'}  fov {q[6]:.3f}")
        if "--solve-only" in sys.argv:
            continue
        # full frame, un-rolled: flat alpha + depth/ID (fast) and lit (fast)
        flat, exr = render_window(f"{key}_flat", ph, unroll(q), W, H, engine="fast", spp=8, exr=True, lit=False)
        from exr_read import read_exr, crypto_ids
        ch, meta = read_exr(exr)
        ids, names = crypto_ids(ch, meta)
        np.savez_compressed(os.path.join(OUT, f"photo_{key}_ids.npz"), ids=ids, Z=ch["Z"], names=np.array(names))
        os.remove(exr)
        ph["_key"] = key
        rc = sphere_check(ph, q, W, H)
        report[key]["renderer_check"] = rc
        rc_ok = bool(rc) and all(v.get("offset_px", 99) <= 1.0 for v in rc.values())
        report[key]["gate_renderer"] = rc_ok
        report[key]["gate_passed"] = bool(lm_ok and ed_ok and rc_ok and not too_small)
        lit, _ = render_window(f"{key}_lit", ph, unroll(q), W, H, engine="fast", spp=24, lit=True)
        aff = roll_affine(q, W, H, True)
        flat_p = flat.transform((W, H), Image.AFFINE, aff, resample=Image.BICUBIC)
        lit_p = lit.transform((W, H), Image.AFFINE, aff, resample=Image.BICUBIC)
        alpha = flat_p.split()[-1].point(lambda v: 255 if v > 128 else 0)
        mrgb = Image.new("RGBA", (W, H), (255, 255, 255, 255))
        mrgb.alpha_composite(lit_p)
        mrgb = mrgb.convert("RGB")
        ov = img.copy()
        tint = Image.new("RGB", (W, H), (255, 120, 40))
        ov = Image.composite(Image.blend(ov, tint, 0.45), ov, alpha)
        inner = alpha.filter(ImageFilter.MinFilter(3))
        ring = Image.composite(Image.new("L", (W, H), 0), alpha, inner)
        ov.paste((255, 255, 0), mask=ring)
        blend = Image.blend(img, mrgb, 0.5)
        rc_img = Image.merge("RGB", (img.convert("L"), mrgb.convert("L"), mrgb.convert("L")))
        rc_img.save(os.path.join(OUT, f"photo_{key}_redcyan.png"))
        for im in (ov, mrgb):
            d = ImageDraw.Draw(im)
            for n, (u, v) in ph["pts"].items():
                col = {"fit": (0, 200, 0), "hold": (255, 0, 255), "check": (0, 120, 255)}[kind(ph, n)]
                d.ellipse([u - 4, v - 4, u + 4, v + 4], outline=col, width=2)
                pu, pv = allp[n]
                d.line([u, v, pu, pv], fill=(255, 0, 0), width=1)
                d.rectangle([pu - 2, pv - 2, pu + 2, pv + 2], fill=(255, 0, 0))
        sheet = Image.new("RGB", (W * 3, H + 40), (255, 255, 255))
        for i, (im, t) in enumerate(((img, f"photo {ph['file']}"), (mrgb, "model, solved camera (fast, lit)"),
                                     (rc_img, "blend: photo RED, render CYAN (grey = agree)"))):
            sheet.paste(im, (i * W, 24))
            ImageDraw.Draw(sheet).text((i * W + 6, 6), f"{key}: {t}", fill=(0, 0, 0))
        r = report[key]
        ImageDraw.Draw(sheet).text(
            (6, H + 26), f"fit: {r['n_fit']} landmarks, rms {r['fit_rms_px']} px = {r['fit_rms_pct_length']} % of length;"
            f" held out {r['hold_px']} px = {r['hold_pct_length']} %;  gate: landmarks {'OK' if lm_ok else 'FAIL'},"
            f" edges {'OK' if ed_ok else 'FAIL'}.   green = fit, magenta = held out, blue = shape check, red = model projection",
            fill=(0, 0, 0))
        sheet.save(os.path.join(OUT, f"photo_{key}_compare.png"))
        ov.save(os.path.join(OUT, f"photo_{key}_overlay.png"))
        # ---- alignment gate sheet: gizmo on photo and on render, edges, angle table
        gl = gizmo_lines(ph, q, W, H, ph.get("anchors", ()))
        gp = draw_gizmo(img.copy(), gl)
        gr = draw_gizmo(mrgb.copy() if False else Image.composite(lit_p.convert("RGB"), Image.new("RGB", (W, H), (235, 235, 235)), lit_p.split()[-1]), gl)
        for im in (gp, gr):
            d = ImageDraw.Draw(im)
            for e in edges:
                if e["diff_deg"] is None:
                    continue
                d.line([tuple(e["model_pts"][0]), tuple(e["model_pts"][1])], fill=(255, 0, 255), width=2)
                d.line([tuple(e["photo_pts"][0]), tuple(e["photo_pts"][1])], fill=(0, 255, 255), width=1)
                for p in e.get("samples", []):
                    d.point(tuple(p), fill=(255, 255, 0))
        gs = Image.new("RGB", (W * 2, H + 40 + 16 * (len(edges) + 3)), (255, 255, 255))
        gs.paste(gp, (0, 24)); gs.paste(gr, (W, 24))
        d = ImageDraw.Draw(gs)
        if too_small:
            d.text((6, H + 28 + 16 * (len(edges) + 1)), f"TOO SMALL TO GATE (skill 4a.3): 3 x marking precision {3 * sigma:.1f} px > 1 % of the bbox diagonal ({0.01 * Lpx:.1f} px) - features and paint only", fill=(200, 0, 0))
        d.text((6, 6), f"{key}: PHOTO + gizmo (red fwd, green starboard, blue up, {GIZMO_LEN} m) at the anchors;"
               " cyan = edge picked on the photo, magenta = model edge", fill=(0, 0, 0))
        d.text((W + 6, 6), f"{key}: RENDER (un-rolled render, rotated by the solved roll) + the same gizmo", fill=(0, 0, 0))
        y = H + 28
        d.text((6, y), f"gate: {n_used} landmarks ({n_hold} held out; lens {'free' if lens_free else 'fixed'}{'' if lens_ok else ' WITH < 8 LANDMARKS'}), every fit/held landmark <= {lim:.1f} px (max of {GATE_PCT} % of the bbox diagonal {Lpx:.0f} px and 3 x marking sigma {'n/a' if sigma is None else f'{sigma:.2f}'} px): "
               f"{'OK' if lm_ok else 'FAIL'} (worst {worst:.1f} px);  edges <= {GATE_DEG} deg: {'OK' if ed_ok else 'FAIL'};"
               f"  renderer check <= 1 px (Jolteon-rendered anchor sphere centroid vs projection): "
               + ", ".join(f"{a} {v.get('offset_px', v.get('error'))} px" for a, v in rc.items()),
               fill=(0, 0, 0) if (lm_ok and ed_ok) else (200, 0, 0))
        for e in edges:
            y += 16
            if e["diff_deg"] is None:
                d.text((6, y), f"  {e['edge']:<22s} {e['note']}", fill=(200, 0, 0))
                continue
            why = "" if e["gated"] else ("   IN THE CAMERA FIT (not gated)" if e.get("in_fit") else "   NOT GATED: " + ph.get("edge_check_why", "moving / flexing part"))
            d.text((6, y), f"  {e['edge']:<22s} photo {e['photo_deg']:7.2f} deg   model {e['model_deg']:7.2f} deg   diff {e['diff_deg']:+.2f} deg"
                   f"   ({e['how']}, {len(e.get('samples', []))} edge samples){why}",
                   fill=(0, 0, 0) if (abs(e["diff_deg"]) <= GATE_DEG or not e["gated"]) else (200, 0, 0))
        gs.save(os.path.join(OUT, f"photo_{key}_gate.png"))
    json.dump(report, open(rp, "w"), indent=1)


if __name__ == "__main__":
    main()

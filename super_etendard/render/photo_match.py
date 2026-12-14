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
LM = {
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

PHOTOS = {
    # Argentine Navy 3-A-209 (argentina.gob.ar; also sent by the user as user_photo_3.png,
    # pixel-identical), 3/4 front-left, banked, gear up
    "ara": dict(file="user/user_photo_3.png", fov=4.1, init=(60.0, -190.0, -40.0, 75.0, 12.0, 20.0, 4.1),
                hold=("fin_tip_te",), pts={
        "nose_tip": (185, 265), "fin_tip_le": (550, 156), "fin_tip_te": (577, 154),
        "tp_tip_port": (639, 293), "tp_tip_stbd": (425, 207), "wing_tip_te_port": (718, 432),
        "wing_tip_le_port": (683, 427), "tp_tip_le_port": (604, 283),
        "intake_top_port": (317, 248), "intake_bot_port": (307, 297)}),
    # aerospaceweb gallery (paulnann.com), port profile from slightly below, gear down.
    # Only 4 airframe extremities are visible in a profile: fov fixed, nothing held out.
    "profile": dict(file="aw_photo_02.jpg", fov=2.8, init=(7.0, -200.0, -10.0, 90.0, 3.0, 0.0, 2.8), pts={
        "nose_tip": (35, 171), "fin_tip_le": (500, 121), "fin_tip_te": (529, 116),
        "tp_tip_port": (528, 168), "pipe_exit": (483, 200),
        "intake_top_port": (148, 155), "intake_bot_port": (148, 197), "windscreen_base": (105, 160)}),
    # sent by the user: Super Etendard Modernise PARKED on its gear, low 3/4 front-left.
    # Solved against the POSED model (world frame): wheel contacts test the static attitude.
    "parked": dict(file="user/user_photo_4.png", frame="world", fov=None, fov_range=(2.5, 50.0),
                   init=(-14.0, -14.0, -0.5, 40.0, 3.0, 0.0, 28.0), hold=("fin_tip_te",),
                   pts={"nose_tip": (64, 251), "fin_tip_le": (543, 70), "fin_tip_te": (575, 72),
                        "tp_tip_port": (752, 228), "nose_wheel_contact": (225, 477),
                        "main_wheel_contact_port": (597, 467), "main_wheel_contact_stbd": (233, 470),
                        "intake_top_port": (280, 195), "intake_bot_port": (295, 290)}),
    # sent by the user: Argentine Navy 3-A-209 from below, starboard side, gear up
    "underside": dict(file="user/user_photo_5.png", fov=3.9, init=(-40.0, 120.0, -80.0, -70.0, 30.0, 0.0, 3.9),
                      hold=("wing_tip_te_port",),
                      pts={"nose_tip": (820, 277), "fin_tip_le": (300, 142), "fin_tip_te": (237, 140),
                           "wing_tip_le_stbd": (605, 482), "wing_tip_te_stbd": (510, 485),
                           "wing_tip_te_port": (34, 166),
                           "pipe_exit": (212, 308)}),
    # aatlse.org (Toulouse): Super Etendard Modernise on its gear at night, low 3/4
    # FRONT-RIGHT (starboard) - the only close view of the starboard intake and the nose
    "museum34": dict(file="aatlse_sem_04.jpg", frame="world", fov=None, fov_range=(10.0, 70.0),
                     init=None, hold=("main_wheel_contact_port",),
                     closer=(("nose_tip", "fin_tip_le"), ("main_wheel_contact_stbd", "main_wheel_contact_port")),
                     pts={"nose_tip": (912, 306), "fin_tip_le": (336, 260), "tp_tip_stbd": (241, 352),
                          "wing_tip_te_stbd": (102, 398), "nose_wheel_contact_stbd": (567, 567),
                          "main_wheel_contact_stbd": (276, 505), "main_wheel_contact_port": (522, 497)}),
    # Dassault Aviation: Super Etendard Modernise landing on a carrier, 3/4 FRONT-RIGHT, long
    # lens, gear and hook down (in flight: no tyre contacts, body frame)
    "landing": dict(file="da_DA00018383_Si.jpg", fov=2.5, init=None,
                    hold=("fin_tip_le",), closer=(("nose_tip", "fin_tip_te"), ("wing_tip_te_stbd", "wing_tip_le_port")),
                    # camera front-RIGHT: the starboard (near) wing and tailplane are on the
                    # image LEFT, the port wing tip on the right
                    pts={"nose_tip": (1187, 374), "wing_tip_te_stbd": (36, 620),
                         "wing_tip_le_port": (1417, 545), "tp_tip_stbd": (350, 437),
                         "fin_tip_te": (582, 206), "fin_tip_le": (614, 194)}),
    # Commons "Etendard en 1982" (PD): 3-A-204 (upper aircraft) from ABOVE, flying image-right;
    # the only planform view. Starboard wing = image bottom. Fin tip seen obliquely.
    "top": dict(file="commons/c09.jpg", fov=None, fov_range=(2.0, 40.0), init=None,
                hold=("fin_tip_te",), closer=(("fin_tip_te", "pipe_exit"),),
                pts={"nose_tip": (1208, 147), "wing_tip_te_port": (681, 11), "wing_tip_le_port": (780, 11),
                     "wing_tip_te_stbd": (692, 317), "wing_tip_le_stbd": (790, 312),
                     "tp_tip_stbd": (582, 175), "fin_tip_te": (577, 62)}),
    # Commons (PD, US Navy): 3-A-211 touching down on USS Abraham Lincoln, 3/4 REAR-RIGHT, high.
    # Nose on the image right seen from behind => camera on the STARBOARD side: the near wing
    # (image bottom right) is the starboard one, the far tip on the image left is port.
    "rear34": dict(file="commons/c01.jpg", fov=None, fov_range=(2.0, 40.0), init=None,
                   hold=("wing_tip_te_stbd",),
                   closer=(("wing_tip_le_stbd", "wing_tip_le_port"), ("fin_tip_te", "nose_tip")),
                   pts={"nose_tip": (1036, 466), "fin_tip_te": (314, 459), "fin_tip_le": (405, 461),
                        "tp_tip_port": (218, 559), "wing_tip_te_port": (143, 634),
                        "wing_tip_le_stbd": (893, 719), "wing_tip_te_stbd": (786, 741)}),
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
    if LM[n][1] == "shape":
        return "check"
    if n in ph.get("hold", ()):
        return "hold"
    if n == "pipe_exit" and ph.get("frame", "body") == "body" and "profile" not in ph["file"]:
        return "check"
    return "fit"


def lm_pos(n, frame):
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


def write_scene(path, glb, q, tgt, fov_r, Wr, Hr, lit):
    if lit:   # shape-reading light: soft key from the camera's upper side + sky fill
        light = ('rig = env("studio_soft", ev=-0.4) + area_light("key", size=(6, 4), ev=5.2, temp=5600)'
                 f' | aim(se, az={(q[3] + 180 + 35) % 360:.1f}, el=40, dist=30)')
        rnd = f'render(engine="fast", res=({Wr}, {Hr}), spp=24, tone="agx", ev=0.8, transparent=true)'
    else:
        light = 'rig = env("studio_soft", ev=0.6)'
        rnd = f'render(engine="fast", res=({Wr}, {Hr}), spp=16, tone="agx", ev=0.4, transparent=true)'
    open(path, "w").write(
        f'import("{glb}", as="se")\n{light}\n'
        f"camera(fov={fov_r:.4f}, pos=({q[0]:.4f}, {q[1]:.4f}, {q[2]:.4f}), "
        f"target=({tgt[0]:.4f}, {tgt[1]:.4f}, {tgt[2]:.4f}))\n{rnd}\n")


def render_aligned(key, ph, q, W, H, scale, lit):
    """render through the solved camera at scale x the photo size, cropped, de-rolled."""
    frame = ph.get("frame", "body")
    f, _, _ = basis(q[3], q[4])
    tgt = np.array(q[:3]) + f * 10.0
    fov_r = max(q[6], 5.0)        # Jolteon clamps fov to >= 5 deg: render wider, crop
    grow = math.tan(math.radians(fov_r) / 2) / math.tan(math.radians(q[6]) / 2)
    want = (int(W * scale), int(H * scale))
    scale = min(scale, 4096 / (W * grow), 4096 / (H * grow))   # Jolteon's 4096 px limit
    Ws, Hs = int(W * scale), int(H * scale)
    Wr, Hr = int(round(Ws * grow)), int(round(Hs * grow))
    glb = "../out/super_etendard_split.glb" if frame == "world" else "../out/match/level_split.glb"
    tag = "lit" if lit else "model"
    scene = os.path.join(HERE, f"photo_{key}_{tag}.jolt")
    write_scene(scene, glb, q, tgt, fov_r, Wr, Hr, lit)
    png = os.path.join(OUT, f"photo_{key}_{tag}_raw.png")
    subprocess.run([JOLT, "eval", scene, "--no-strict", "--out", png], cwd=HERE,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    m = Image.open(png).convert("RGBA")
    os.remove(png)
    if m.size != (Ws, Hs):
        l, t = (m.size[0] - Ws) // 2, (m.size[1] - Hs) // 2
        m = m.crop((l, t, l + Ws, t + Hs))
    m = m.rotate(-q[5], resample=Image.BICUBIC, center=(Ws / 2, Hs / 2))
    return m if m.size == want else m.resize(want, Image.LANCZOS)


def main():
    os.makedirs(OUT, exist_ok=True)
    keys = [a for a in sys.argv[1:] if not a.startswith("--")] or list(PHOTOS)
    rp = os.path.join(OUT, "photo_match.json")
    report = json.load(open(rp)) if os.path.exists(rp) else {}
    report = {k: v for k, v in report.items() if k in PHOTOS}
    for key in keys:
        ph = PHOTOS[key]
        img = Image.open(os.path.join(ROOT, "refs", ph["file"])).convert("RGB")
        W, H = img.size
        q, rms = solve(ph, W, H)
        frame = ph.get("frame", "body")
        allp = {n: project(q, np.array([lm_pos(n, frame)]), W, H)[0] for n in ph["pts"]}
        resid = {n: float(np.linalg.norm(allp[n] - np.array(ph["pts"][n]))) for n in ph["pts"]}
        # object length on the image: projected nose tip -> fin-tip TE
        ends = project(q, np.array([lm_pos("nose_tip", frame), lm_pos("fin_tip_te", frame)]), W, H)
        lpx = float(np.linalg.norm(ends[1] - ends[0]))
        dist = float(np.linalg.norm(np.array([7.0, 0, F]) - q[:3]))
        pxm = (H / 2) / math.tan(math.radians(q[6]) / 2) / dist
        hold = [resid[n] for n in ph["pts"] if kind(ph, n) == "hold"]
        report[key] = dict(file=ph["file"], cam=[round(float(v), 3) for v in q],
                           n_fit=sum(kind(ph, n) == "fit" for n in ph["pts"]),
                           fit_rms_px=round(rms, 2),
                           fit_rms_pct_length=round(100 * rms / pxm / P.LENGTH, 2),
                           hold_px=[round(v, 1) for v in hold],
                           hold_pct_length=[round(100 * v / pxm / P.LENGTH, 2) for v in hold],
                           residual_px={n: round(v, 1) for n, v in resid.items()},
                           residual_m={n: round(v / pxm, 3) for n, v in resid.items()},
                           kind={n: kind(ph, n) for n in ph["pts"]},
                           px_per_m_at_centre=round(pxm, 2), length_on_image_px=round(lpx, 1))
        print(key, f"fit {report[key]['n_fit']} pts rms {rms:.1f}px ({report[key]['fit_rms_pct_length']}% L)",
              "hold", report[key]["hold_px"], "fov", round(q[6], 2))
        if "--solve-only" in sys.argv:
            continue
        m = render_aligned(key, ph, q, W, H, 1, lit=False)
        lit = render_aligned(key, ph, q, W, H, 2, lit=True)
        lit.save(os.path.join(OUT, f"photo_{key}_lit2x.png"))
        alpha = m.split()[-1].point(lambda v: 255 if v > 128 else 0)
        mrgb = Image.new("RGBA", (W, H), (255, 255, 255, 255))
        mrgb.alpha_composite(lit.resize((W, H), Image.LANCZOS))
        mrgb = mrgb.convert("RGB")
        ov = img.copy()
        tint = Image.new("RGB", (W, H), (255, 120, 40))
        ov = Image.composite(Image.blend(ov, tint, 0.45), ov, alpha)
        inner = alpha.filter(ImageFilter.MinFilter(3))
        ring = Image.composite(Image.new("L", (W, H), 0), alpha, inner)
        ov.paste((255, 255, 0), mask=ring)
        for im in (ov, mrgb):
            d = ImageDraw.Draw(im)
            for n, (u, v) in ph["pts"].items():
                col = {"fit": (0, 200, 0), "hold": (255, 0, 255), "check": (0, 120, 255)}[kind(ph, n)]
                d.ellipse([u - 4, v - 4, u + 4, v + 4], outline=col, width=2)
                pu, pv = allp[n]
                d.line([u, v, pu, pv], fill=(255, 0, 0), width=1)
                d.rectangle([pu - 2, pv - 2, pu + 2, pv + 2], fill=(255, 0, 0))
        sheet = Image.new("RGB", (W * 3, H + 40), (255, 255, 255))
        for i, (im, t) in enumerate(((img, f"photo {ph['file']}"), (mrgb, "model, solved camera (lit)"),
                                     (ov, "overlay (orange = model, yellow = model outline)"))):
            sheet.paste(im, (i * W, 24))
            ImageDraw.Draw(sheet).text((i * W + 6, 6), f"{key}: {t}", fill=(0, 0, 0))
        r = report[key]
        ImageDraw.Draw(sheet).text(
            (6, H + 26), f"fit: {r['n_fit']} landmarks, rms {r['fit_rms_px']} px = {r['fit_rms_pct_length']} % of length;"
            f" held out {r['hold_px']} px = {r['hold_pct_length']} %.   green = fit, magenta = held out,"
            f" blue = shape check, red = model projection", fill=(0, 0, 0))
        sheet.save(os.path.join(OUT, f"photo_{key}_compare.png"))
        ov.save(os.path.join(OUT, f"photo_{key}_overlay.png"))
    json.dump(report, open(rp, "w"), indent=1)


if __name__ == "__main__":
    main()

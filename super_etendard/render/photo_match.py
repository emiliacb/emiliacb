#!/usr/bin/env python3
"""Match the model to specific photos (matching-reference-photos skill, step 4).

For each photo: landmarks picked by eye on the photo (pixel) and their body-frame
position from the data sheet (nose tip, fin tip, tailplane and wing tips: these
follow from LENGTH / SPAN / HEIGHT, not from the model's own shape).  A small
Levenberg-Marquardt solve finds the camera (position, yaw, pitch, roll, vertical
fov); the level-frame GLB is rendered with that camera (Jolteon has no roll, so
the render is rotated in the image plane), and photo | render | overlay is saved.
CHECK landmarks (intake lip, windscreen base, jet pipe) are NOT used in the fit:
their residual in pixels measures how far the model's shape is from the photo.

usage: photo_match.py [--solve-only]
"""
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
import params as P  # noqa: E402

JOLT = os.path.expanduser(os.environ.get("STACK_BIN", "~/src")) + "/jolteon/target/release/jolteon"
OUT = os.path.join(ROOT, "out", "match")
F = P.FRL
WTZ = F + P.WING_Z + P.W_SEMI * math.tan(math.radians(P.W_DIHEDRAL))
TPX = P.TP_ROOT_LE + P.TP_SEMI * math.tan(math.radians(P.TP_LE_SWEEP)) + P.TP_TIP_C
WTX = P.W_TIP_LE + P.W_TIP_C
FIN_TOP = F + P.FIN_TIP_Z + 0.03

# body-frame landmark positions (fit = from overall data; check = shape under test)
LM = {
    "nose_tip": ((0.0, 0.0, F - 0.235), "fit"),
    "fin_tip_le": ((P.FIN_TIP_LE, 0.0, FIN_TOP), "fit"),
    "fin_tip_te": ((P.LENGTH, 0.0, FIN_TOP), "fit"),
    "tp_tip_port": ((TPX, -P.TP_SEMI, F + P.TP_Z), "fit"),
    "tp_tip_stbd": ((TPX, P.TP_SEMI, F + P.TP_Z), "fit"),
    "wing_tip_te_port": ((WTX, -P.W_SEMI, WTZ), "fit"),
    "wing_tip_te_stbd": ((WTX, P.W_SEMI, WTZ), "fit"),
    "wing_tip_le_stbd": ((P.W_TIP_LE, P.W_SEMI, WTZ), "fit"),
    "nose_wheel_contact": ((P.NOSE_X, -P.NOSE_TRACK / 2, None), "check"),
    "main_wheel_contact_port": ((P.MAIN_X, -P.MAIN_Y, None), "check"),
    "intake_top_port": ((P.INT_X0, -0.70, F + P.INT_Z1), "check"),
    "intake_bot_port": ((P.INT_X0, -0.68, F + P.INT_Z0), "check"),
    "windscreen_base": ((P.WS_X0 + 0.06, 0.0, F + 0.40), "check"),
    "pipe_exit": ((P.FUS_END, 0.0, F + P.NOZZLE_Z), "check"),
}

PHOTOS = {
    # Argentine Navy 3-A-209 (argentina.gob.ar; also sent by the user as user_photo_3.png,
    # pixel-identical), 3/4 front-left, banked, gear up
    "ara": dict(file="user/user_photo_3.png", fov=4.1, init=(60.0, -190.0, -40.0, 75.0, 12.0, 20.0, 4.1), pts={
        "nose_tip": (185, 265), "fin_tip_le": (550, 156), "fin_tip_te": (577, 154),
        "tp_tip_port": (639, 293), "tp_tip_stbd": (425, 207), "wing_tip_te_port": (718, 432),
        "intake_top_port": (317, 248), "intake_bot_port": (307, 297)}),
    # aerospaceweb gallery (paulnann.com), port profile from slightly below, gear down
    "profile": dict(file="aw_photo_02.jpg", fov=2.8, init=(7.0, -200.0, -10.0, 90.0, 3.0, 0.0, 2.8), pts={
        "nose_tip": (35, 171), "fin_tip_le": (500, 121), "fin_tip_te": (529, 116),
        "tp_tip_port": (528, 168), "pipe_exit": (483, 200),
        "intake_top_port": (148, 155), "intake_bot_port": (148, 197), "windscreen_base": (105, 160)}),
    # sent by the user: Super Etendard Modernise PARKED on its gear, low 3/4 front-left.
    # Solved against the POSED model (world frame): wheel contacts test the static attitude.
    "parked": dict(file="user/user_photo_4.png", frame="world", fov=None, fov_range=(2.5, 50.0),
                   # only 4 airframe extremities are in frame: the two tyre contacts (track
                   # 3.5 m [3V]) join the fit; the intake lip stays as the shape check
                   extra_fit=("nose_wheel_contact", "main_wheel_contact_port"),
                   init=(-14.0, -14.0, -0.5, 40.0, 3.0, 0.0, 28.0),
                   pts={"nose_tip": (64, 251), "fin_tip_le": (543, 70), "fin_tip_te": (575, 72),
                        "tp_tip_port": (752, 228), "nose_wheel_contact": (225, 477),
                        "main_wheel_contact_port": (597, 467), "intake_top_port": (280, 195),
                        "intake_bot_port": (295, 290)}),
    # sent by the user: Argentine Navy 3-A-209 from below, starboard side, gear up
    "underside": dict(file="user/user_photo_5.png", fov=3.9, init=(-40.0, 120.0, -80.0, -70.0, 30.0, 0.0, 3.9),
                      pts={"nose_tip": (820, 277), "fin_tip_le": (300, 142), "fin_tip_te": (237, 140),
                           "wing_tip_le_stbd": (605, 482), "wing_tip_te_stbd": (510, 485),
                           "wing_tip_te_port": (34, 166), "pipe_exit": (212, 308)}),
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
    return "fit" if n in ph.get("extra_fit", ()) else LM[n][1]


def lm_pos(n, frame):
    x, y, z = LM[n][0]
    if z is None:              # tyre ground contact: only meaningful on the posed model
        return np.array([x, y, 0.0]) if frame == "world" else np.array([x, y, P.MAIN_R - P.MAIN_R])
    return np.array(P.to_world(x, y, z) if frame == "world" else (x, y, z))


def solve(ph, W, H):
    frame = ph.get("frame", "body")
    names = [n for n in ph["pts"] if kind(ph, n) == "fit"]
    X = np.array([lm_pos(n, frame) for n in names])
    U = np.array([ph["pts"][n] for n in names], float)
    q = np.array(ph["init"], float)
    # init: pos given as (x, y, z) offsets around the aircraft centre; aim at the centre
    q[:3] = np.array([7.0, 0.0, F]) + q[:3]
    # the lens is estimated first (skill step 4.1) and held fixed unless "fov" is None:
    # with 5-6 landmarks a free fov slides into a far telephoto that fits everything.
    free = [0, 1, 2, 3, 4, 5, 6]
    if ph.get("fov") is not None:
        q[6] = ph["fov"]
        free.remove(6)
    lo, hi = ph.get("fov_range", (1.0, 60.0))
    lam = 1e-2
    def res(q):
        return (project(q, X, W, H) - U).ravel()
    e = res(q)
    for _ in range(400):
        J = np.zeros((e.size, len(free)))
        for j, k in enumerate(free):
            dq = np.zeros(7)
            dq[k] = 1e-4 * max(1.0, abs(q[k]))
            J[:, j] = (res(q + dq) - e) / dq[k]
        A = J.T @ J
        g = J.T @ e
        st = -np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-9), g)
        step = np.zeros(7)
        step[free] = st
        qn = q + step
        qn[6] = min(max(qn[6], lo), hi)
        step = qn - q
        e2 = res(q + step)
        if e2 @ e2 < e @ e:
            q, e, lam = q + step, e2, lam * 0.4
            if np.linalg.norm(step) < 1e-7:
                break
        else:
            lam *= 4
    return q, float(np.sqrt(np.mean(e.reshape(-1, 2) ** 2) * 2))


def main():
    os.makedirs(OUT, exist_ok=True)
    report = {}
    for key, ph in PHOTOS.items():
        img = Image.open(os.path.join(ROOT, "refs", ph["file"])).convert("RGB")
        W, H = img.size
        q, rms = solve(ph, W, H)
        f, _, _ = basis(q[3], q[4])
        tgt = np.array(q[:3]) + f * 10.0
        frame = ph.get("frame", "body")
        allp = {n: project(q, np.array([lm_pos(n, frame)]), W, H)[0] for n in ph["pts"]}
        resid = {n: float(np.linalg.norm(allp[n] - np.array(ph["pts"][n]))) for n in ph["pts"]}
        report[key] = dict(cam=[round(float(v), 3) for v in q], fit_rms_px=round(rms, 2),
                           residual_px={n: round(v, 1) for n, v in resid.items()},
                           kind={n: kind(ph, n) for n in ph["pts"]},
                           px_per_m_at_centre=round((H / 2) / math.tan(math.radians(q[6]) / 2)
                                                    / float(np.linalg.norm(np.array([7.0, 0, F]) - q[:3])), 2))
        if "--solve-only" in sys.argv:
            continue
        # Jolteon clamps fov to >= 5 deg silently: render a wider frame and crop the centre
        fov_r = max(q[6], 5.0)
        grow = math.tan(math.radians(fov_r) / 2) / math.tan(math.radians(q[6]) / 2)
        Wr, Hr = int(round(W * grow)), int(round(H * grow))
        scene = os.path.join(HERE, f"photo_{key}.jolt")
        open(scene, "w").write(
            f'import("../out/{"super_etendard_split.glb" if frame == "world" else "match/level_split.glb"}", as="se")\n'
            'rig = env("studio_soft", ev=0.6)\n'
            f"camera(fov={fov_r:.4f}, pos=({q[0]:.4f}, {q[1]:.4f}, {q[2]:.4f}), "
            f"target=({tgt[0]:.4f}, {tgt[1]:.4f}, {tgt[2]:.4f}))\n"
            f'render(engine="fast", res=({Wr}, {Hr}), spp=16, tone="agx", ev=0.4, transparent=true)\n')
        png = os.path.join(OUT, f"photo_{key}_model.png")
        subprocess.run([JOLT, "eval", scene, "--no-strict", "--out", png], cwd=HERE,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        m = Image.open(png).convert("RGBA")
        if m.size != (W, H):
            l, t = (m.size[0] - W) // 2, (m.size[1] - H) // 2
            m = m.crop((l, t, l + W, t + H))
        m = m.rotate(-q[5], resample=Image.BICUBIC, center=(W / 2, H / 2))
        alpha = m.split()[-1].point(lambda v: 255 if v > 128 else 0)
        mrgb = Image.new("RGBA", (W, H), (255, 255, 255, 255))
        mrgb.alpha_composite(m)
        mrgb = mrgb.convert("RGB")
        ov = img.copy()
        tint = Image.new("RGB", (W, H), (255, 120, 40))
        ov = Image.composite(Image.blend(ov, tint, 0.45), ov, alpha)
        from PIL import ImageFilter
        edge = Image.eval(Image.eval(alpha.filter(ImageFilter.MaxFilter(3)), lambda v: v) , lambda v: v)
        edge = Image.composite(Image.new("L", (W, H), 255), Image.new("L", (W, H), 0),
                               Image.eval(alpha.filter(ImageFilter.MaxFilter(3)), lambda v: v))
        edge = Image.eval(Image.merge("L", [edge]), lambda v: v)
        inner = alpha.filter(ImageFilter.MinFilter(3))
        ring = Image.eval(Image.merge("L", [alpha]), lambda v: v)
        ring = Image.composite(Image.new("L", (W, H), 0), alpha, inner)
        ov.paste((255, 255, 0), mask=ring)
        for im in (ov, mrgb):
            d = ImageDraw.Draw(im)
            for n, (u, v) in ph["pts"].items():
                col = (0, 200, 0) if kind(ph, n) == "fit" else (0, 120, 255)
                d.ellipse([u - 4, v - 4, u + 4, v + 4], outline=col, width=2)
                pu, pv = allp[n]
                d.line([u, v, pu, pv], fill=(255, 0, 0), width=1)
                d.rectangle([pu - 2, pv - 2, pu + 2, pv + 2], fill=(255, 0, 0))
        sheet = Image.new("RGB", (W * 3, H + 24), (255, 255, 255))
        for i, (im, t) in enumerate(((img, "photo"), (mrgb, "model, solved camera"),
                                     (ov, "overlay (orange = model, yellow = model outline)"))):
            sheet.paste(im, (i * W, 24))
            ImageDraw.Draw(sheet).text((i * W + 6, 6), f"{key}: {t}", fill=(0, 0, 0))
        ImageDraw.Draw(sheet).text((2 * W + 6, H + 10 - 4), "green = fit landmark, blue = check landmark, red = model projection",
                                   fill=(0, 0, 0))
        sheet.save(os.path.join(OUT, f"photo_{key}_compare.png"))
        ov.save(os.path.join(OUT, f"photo_{key}_overlay.png"))
    json.dump(report, open(os.path.join(OUT, "photo_match.json"), "w"), indent=1)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()

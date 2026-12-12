#!/usr/bin/env python3
"""Rest pose of the Exocet on soft ground, plus a procedural grass patch around it.

1. Rest pose: the missile lies in its carriage roll (X wings). It settles on
   the two lower wing tips and pitches nose-down until the nose touches the
   ground. The pitch is solved from the exported mesh, then the whole
   missile is sunk SINK metres into the turf.
2. Grass: clumped blades (green and dry), broad-leaf weeds and a few
   clover-like leaves, written as geometry to grass.glb. Blades that would
   pass through the missile are crushed (shortened) or removed.

Writes grass.glb and pose.json (read by render/make_shot.py).
Usage: python3 gen_grass.py MODEL.glb OUT_DIR [--density 1.0]
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glbio  # noqa: E402

model, out_dir = sys.argv[1], sys.argv[2]
DENS = float(sys.argv[sys.argv.index("--density") + 1]) if "--density" in sys.argv else 1.0
rng = np.random.default_rng(1982)

SINK = 0.018          # metres the contact points sink into the turf
YAW = 0.0

# ------------------------------------------------------------------ rest pose
P = glbio.world_points(model)
pts = np.concatenate(list(P.values()))


def pitch(p, th):
    c, s = math.cos(th), math.sin(th)
    x = p[:, 0] * c + p[:, 2] * s
    z = -p[:, 0] * s + p[:, 2] * c
    return np.stack([x, p[:, 1], z], axis=1)


aft = pts[pts[:, 0] < 2.4]
fwd = pts[pts[:, 0] > 3.0]
lo, hi = 0.0, 0.3
for _ in range(60):
    th = 0.5 * (lo + hi)
    if pitch(fwd, th)[:, 2].min() > pitch(aft, th)[:, 2].min():
        lo = th
    else:
        hi = th
TH = 0.5 * (lo + hi)
posed = pitch(pts, TH)
cx = 0.5 * (posed[:, 0].min() + posed[:, 0].max())
TX, TZ = -cx, -posed[:, 2].min() - SINK
print(f"pose: pitch {math.degrees(TH):.3f} deg nose-down, move ({TX:.4f}, 0, {TZ:.4f})")

R, L = 0.175, 4.69


def to_missile(p):
    """World -> missile frame (inverse of pitch then translate)."""
    q = p - np.array([TX, 0.0, TZ])
    c, s = math.cos(TH), math.sin(TH)
    x = q[:, 0] * c - q[:, 2] * s
    z = q[:, 0] * s + q[:, 2] * c
    return np.stack([x, q[:, 1], z], axis=1)


def planform_hit(x, rho, tau, root, tip, span, t_half):
    s = (rho - R) / span
    te = root[0] + (tip[0] - root[0]) * s
    le = root[1] + (tip[1] - root[1]) * s
    return (s >= 0) & (s <= 1) & (x >= te) & (x <= le) & (np.abs(tau) < t_half)


def inside(p, pad=0.012):
    m = to_missile(p)
    x, y, z = m[:, 0], m[:, 1], m[:, 2]
    hit = (np.hypot(y, z) < R + pad) & (x > -pad) & (x < L + pad)
    for phi in (135.0, 225.0):
        a = math.radians(phi)
        rho = y * math.sin(a) + z * math.cos(a)
        tau = y * math.cos(a) - z * math.sin(a)
        hit |= planform_hit(x, rho, tau, (1.12, 2.30), (1.50, 1.62), 0.375, 0.011 + pad)
        hit |= planform_hit(x, rho, tau, (0.09, 0.335), (0.215, 0.265), 0.20, 0.006 + pad)
    return hit


# ------------------------------------------------------------------ grass
X0, X1, Y0, Y1 = -8.0, 24.0, -7.0, 28.0    # turf region (camera-adaptive density inside)
CAM = np.array([float(v) for v in (sys.argv[sys.argv.index("--cam") + 1].split(",")
                if "--cam" in sys.argv else "-2.75,-1.3,1.55".split(","))])
D0 = 2.7          # full density within D0 metres of the camera, then ~1/d^2 ...
S_MAX = 4.0       # ... compensated by larger blades (equal ground coverage), capped


def lod_accept(cxy):
    d = np.sqrt((cxy[:, 0] - CAM[0]) ** 2 + (cxy[:, 1] - CAM[1]) ** 2 + CAM[2] ** 2)
    p = np.minimum(1.0, (D0 / d) ** 2)
    s = np.minimum(np.sqrt(1.0 / p), S_MAX)
    keep = rng.random(len(cxy)) < np.maximum(p, 1.0 / S_MAX ** 2)
    return keep, s


def ground_z(x, y):
    """Gentle undulation of the turf (a few cm)."""
    return (0.012 * np.sin(1.7 * x + 0.4) * np.cos(1.3 * y - 0.2)
            + 0.006 * np.sin(4.1 * x + 2.3 * y))


def blades(n, h_rng, w_rng, segs, clump_r, per_clump, dry=False):
    nc = max(1, n // per_clump)
    cxy = np.stack([rng.uniform(X0, X1, nc), rng.uniform(Y0, Y1, nc)], 1)
    acc, sc_c = lod_accept(cxy)
    cxy, sc_c = cxy[acc], sc_c[acc]
    nc = len(cxy)
    k = rng.integers(max(1, per_clump // 2), per_clump * 3 // 2 + 1, nc)
    base = np.repeat(cxy, k, axis=0) + rng.normal(0, clump_r, (k.sum(), 2)) * np.repeat(sc_c, k)[:, None]
    m = len(base)
    lod_s = np.repeat(sc_c, k)
    h = rng.uniform(*h_rng, m) * np.repeat(rng.uniform(0.75, 1.25, nc), k) * lod_s ** 0.5
    wd = rng.uniform(*w_rng, m) * lod_s ** 1.5
    yaw = rng.uniform(0, 2 * np.pi, m)                    # blade facing
    lean_dir = rng.uniform(0, 2 * np.pi, m)
    lean = rng.uniform(0.05, 0.5, m) * (1.4 if dry else 1.0)
    curl = rng.uniform(0.2, 1.1, m)                       # how much the tip droops
    z0 = ground_z(base[:, 0], base[:, 1]) - 0.004
    t = np.linspace(0, 1, segs + 1)
    # centreline: up, leaning, tip drooping (quadratic in t)
    off = (lean[:, None] * t[None] + curl[:, None] * lean[:, None] * t[None] ** 2) * h[:, None] * 0.6
    cx = base[:, 0:1] + off * np.cos(lean_dir)[:, None]
    cy = base[:, 1:2] + off * np.sin(lean_dir)[:, None]
    cz = z0[:, None] + h[:, None] * (t[None] - 0.35 * curl[:, None] * lean[:, None] * t[None] ** 2)
    width = wd[:, None] * (1 - t[None] ** 2.2) * (0.85 + 0.3 * np.sin(np.pi * t[None]))
    ux, uy = np.cos(yaw)[:, None], np.sin(yaw)[:, None]
    # crush blades that would pierce the missile: shorten until clear, else drop
    keep = np.ones(m, bool)
    scale = np.ones(m)
    for f in (1.0, 0.7, 0.45, 0.25):
        tip = np.stack([base[:, 0] + (cx[:, -1] - base[:, 0]) * f,
                        base[:, 1] + (cy[:, -1] - base[:, 1]) * f,
                        z0 + (cz[:, -1] - z0) * f], 1)
        mid = np.stack([base[:, 0] + (cx[:, segs // 2] - base[:, 0]) * f,
                        base[:, 1] + (cy[:, segs // 2] - base[:, 1]) * f,
                        z0 + (cz[:, segs // 2] - z0) * f], 1)
        bad = inside(tip) | inside(mid)
        if f == 1.0:
            need = bad
            scale[:] = 1.0
        else:
            fix = need & ~bad
            scale[fix] = f
            need &= bad
    keep &= ~need
    sc = scale[:, None]
    cx = base[:, 0:1] + (cx - base[:, 0:1]) * sc
    cy = base[:, 1:2] + (cy - base[:, 1:2]) * sc
    cz = z0[:, None] + (cz - z0[:, None]) * sc
    cx, cy, cz, width, ux, uy = cx[keep], cy[keep], cz[keep], width[keep], ux[keep], uy[keep]
    m = len(cx)
    # vertices: two per level, last level collapses to a point
    L_ = np.stack([cx - ux * width / 2, cy - uy * width / 2, cz], -1)
    Rr = np.stack([cx + ux * width / 2, cy + uy * width / 2, cz], -1)
    V = np.stack([L_, Rr], 2).reshape(m, (segs + 1) * 2, 3)
    # normals: across-blade x along-blade
    along = np.gradient(np.stack([cx, cy, cz], -1), axis=1)
    across = np.stack([ux, uy, np.zeros_like(ux)], -1) * np.ones_like(cx)[..., None]
    N = np.cross(across, along)
    N /= np.maximum(np.linalg.norm(N, axis=-1, keepdims=True), 1e-9)
    N = np.repeat(N, 2, axis=1)
    tri = []
    for i in range(segs):
        a, b, c, d = 2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 3
        tri += [(a, b, d), (a, d, c)]
    tri = np.array(tri)
    idx = (tri[None] + (np.arange(m) * (segs + 1) * 2)[:, None, None]).reshape(-1, 3)
    return V.reshape(-1, 3), N.reshape(-1, 3), idx, m


def leaves(n, size_rng, flat=True):
    """Broad leaves (plantain / clover-like): flat, slightly cupped ovals."""
    m = n
    c = np.stack([rng.uniform(X0, X1, m), rng.uniform(Y0, Y1, m)], 1)
    acc, sc_c = lod_accept(c)
    c, sc_c = c[acc], sc_c[acc]
    m = len(c)
    ln = rng.uniform(*size_rng, m) * sc_c
    wd = ln * rng.uniform(0.35, 0.55, m)
    yaw = rng.uniform(0, 2 * np.pi, m)
    tilt = rng.uniform(0.15, 0.6, m)
    z0 = ground_z(c[:, 0], c[:, 1]) + 0.004
    k = 6
    s = np.linspace(0, 1, k + 1)
    half = np.sin(np.pi * s) ** 0.8
    ux, uy = np.cos(yaw), np.sin(yaw)
    px, py = -uy, ux
    X = c[:, 0:1] + ux[:, None] * ln[:, None] * s
    Y = c[:, 1:2] + uy[:, None] * ln[:, None] * s
    Z = z0[:, None] + tilt[:, None] * ln[:, None] * s - 0.25 * ln[:, None] * s ** 2 * tilt[:, None]
    V = []
    for sign in (-1, 0, 1):
        V.append(np.stack([X + sign * px[:, None] * wd[:, None] * half / 2,
                           Y + sign * py[:, None] * wd[:, None] * half / 2,
                           Z - (abs(sign) * 0.12 * wd[:, None] * half)], -1))
    V = np.stack(V, 2)                      # (m, k+1, 3, 3)
    keep = ~inside(V[:, k // 2, 1])
    V = V[keep]
    m = len(V)
    tri = []
    for i in range(k):
        r0, r1 = 3 * i, 3 * (i + 1)
        tri += [(r0, r1, r0 + 1), (r0 + 1, r1, r1 + 1), (r0 + 1, r1 + 1, r0 + 2), (r0 + 2, r1 + 1, r1 + 2)]
    tri = np.array(tri)
    idx = (tri[None] + (np.arange(m) * (k + 1) * 3)[:, None, None]).reshape(-1, 3)
    Vf = V.reshape(m, -1, 3)
    N = np.zeros_like(Vf)
    for a, b, c_ in tri:
        n_ = np.cross(Vf[:, b] - Vf[:, a], Vf[:, c_] - Vf[:, a])
        N[:, a] += n_
        N[:, b] += n_
        N[:, c_] += n_
    N[..., 2] = np.abs(N[..., 2]) + 1e-6
    return Vf.reshape(-1, 3), N.reshape(-1, 3), idx, m


def ground_mesh(nx=520, ny=560, pad=0.0):
    xs = np.linspace(X0 - pad, X1 + pad, nx)
    ys = np.linspace(Y0 - pad, Y1 + pad, ny)
    gx, gy = np.meshgrid(xs, ys)
    gz = ground_z(gx, gy) - 0.006
    V = np.stack([gx, gy, gz], -1).reshape(-1, 3)
    dzdx = np.gradient(gz, xs, axis=1)
    dzdy = np.gradient(gz, ys, axis=0)
    N = np.stack([-dzdx, -dzdy, np.ones_like(gz)], -1).reshape(-1, 3)
    i = np.arange(nx * ny).reshape(ny, nx)
    a, b, c, d = i[:-1, :-1], i[:-1, 1:], i[1:, :-1], i[1:, 1:]
    idx = np.concatenate([np.stack([a, b, d], -1).reshape(-1, 3), np.stack([a, d, c], -1).reshape(-1, 3)])
    return V, N, idx


area = (X1 - X0) * (Y1 - Y0)
green = blades(int(area * 6500 * DENS), (0.045, 0.115), (0.0035, 0.0065), 4, 0.05, 5)
fine = blades(int(area * 6000 * DENS), (0.025, 0.065), (0.003, 0.0045), 3, 0.0, 1)
dry = blades(int(area * 160 * DENS), (0.05, 0.12), (0.0025, 0.004), 3, 0.03, 6, dry=True)
leaf = leaves(int(area * 140 * DENS), (0.025, 0.06))
soil = ground_mesh()


def ring_blades(n, rmax):
    """Sparser, coarser turf from the dense patch out to rmax (outside the patch)."""
    global X0, X1, Y0, Y1
    keep = (X0, X1, Y0, Y1)
    X0, X1, Y0, Y1 = -rmax, rmax, -rmax, rmax
    V, N, I, m = blades(n, (0.05, 0.12), (0.006, 0.011), 3, 0.05, 18)
    X0, X1, Y0, Y1 = keep
    nb = len(V) // m
    c = V.reshape(m, nb, 3)[:, 0, :2]
    ok = ~((c[:, 0] > X0 + 0.15) & (c[:, 0] < X1 - 0.15) & (c[:, 1] > Y0 + 0.15) & (c[:, 1] < Y1 - 0.15))
    ok &= np.hypot(c[:, 0], c[:, 1]) < rmax
    V = V.reshape(m, nb, 3)[ok].reshape(-1, 3)
    N = N.reshape(m, nb, 3)[ok].reshape(-1, 3)
    tri_per = len(I) // m
    I = I.reshape(m, tri_per, 3)[ok]
    I = (I - (np.arange(m)[ok] * nb)[:, None, None] + (np.arange(ok.sum()) * nb)[:, None, None]).reshape(-1, 3)
    return V, N, I, int(ok.sum())


def treeline(n=700, r0=42.0, r1=80.0):
    """Distant shelter belt: clusters of lumpy ellipsoids (read as trees once defocused)."""
    import itertools
    t = (1 + 5 ** 0.5) / 2
    base = np.array([(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t),
                     (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)], float)
    base /= np.linalg.norm(base, axis=1, keepdims=True)
    faces = np.array([(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4),
                      (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8),
                      (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)])
    Vs, Ns, Is, o = [], [], [], 0
    ang = rng.uniform(0, 2 * np.pi, n)
    rad = rng.uniform(r0, r1, n)
    for a, r in zip(ang, rad):
        h = rng.uniform(5, 13)
        wdt = rng.uniform(3, 7)
        cx, cy = r * np.cos(a), r * np.sin(a)
        for _ in range(3):
            j = base * (1 + rng.normal(0, 0.12, (12, 1)))
            p = j * np.array([wdt, wdt, h * 0.55]) + np.array([cx + rng.normal(0, 2), cy + rng.normal(0, 2),
                                                               h * rng.uniform(0.45, 0.7)])
            Vs.append(p)
            Ns.append(j)
            Is.append(faces + o)
            o += 12
    return np.concatenate(Vs), np.concatenate(Ns), np.concatenate(Is), n


trees = treeline()


def cat(*parts):
    V = np.concatenate([p[0] for p in parts])
    N = np.concatenate([p[1] for p in parts])
    I, o = [], 0
    for p in parts:
        I.append(p[2] + o)
        o += len(p[0])
    return V, N, np.concatenate(I)


gV, gN, gI = cat(green, fine)
meshes = [
    {"name": "grass_green", "positions": gV, "normals": gN, "indices": gI,
     "material": {"name": "grass_green", "color": (0.085, 0.16, 0.035), "roughness": 0.48}},
    {"name": "grass_dry", "positions": dry[0], "normals": dry[1], "indices": dry[2],
     "material": {"name": "grass_dry", "color": (0.36, 0.3, 0.14), "roughness": 0.6}},
    {"name": "weeds", "positions": leaf[0], "normals": leaf[1], "indices": leaf[2],
     "material": {"name": "weeds", "color": (0.06, 0.14, 0.03), "roughness": 0.42}},
    {"name": "treeline", "positions": trees[0], "normals": trees[1], "indices": trees[2],
     "material": {"name": "treeline", "color": (0.03, 0.06, 0.025), "roughness": 0.8}},
    {"name": "soil", "positions": soil[0], "normals": soil[1], "indices": soil[2],
     "material": {"name": "soil", "color": (0.03, 0.035, 0.018), "roughness": 0.95}},
]
os.makedirs(out_dir, exist_ok=True)
glbio.write_glb(os.path.join(out_dir, "grass.glb"), meshes)
tris = sum(len(m["indices"]) for m in meshes)
print(f"grass: blades green={green[3] + fine[3]} dry={dry[3]} leaves={leaf[3]} tris={tris}")
json.dump({"pitch_deg": math.degrees(TH), "tx": TX, "ty": 0.0, "tz": TZ, "yaw_deg": YAW,
           "sink": SINK, "region": [X0, X1, Y0, Y1], "cam": CAM.tolist()},
          open(os.path.join(out_dir, "pose.json"), "w"), indent=2)

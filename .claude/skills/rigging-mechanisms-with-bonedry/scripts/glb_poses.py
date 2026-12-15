#!/usr/bin/env python3
"""Sample the clip in a BoneDry-exported .glb and write per-frame part poses for Jolteon.

BoneDry exports a flat list of rigid part nodes with TRS animation channels (glTF, Y-up).
Jolteon has no timeline and no hierarchy: each frame's .jolt poses every moving part with
`part | rot(rx,ry,rz) | move(x,y,z)`, rot in degrees, Rz*Ry*Rx about the world origin,
Z-up. This script turns each node's world transform at time t into that pair, relative to
the part's pose at the clip's rest time (default t=0, which is how the source GLB was built).

  glb_poses.py anim.glb --fps 24 --out poses.json [--clip NAME] [--rest-time 0]
  glb_poses.py anim.glb --fps 24 --jolt-frame 12      # print the pose lines of one frame

poses.json: {"fps":..,"frames":N,"parts":[..],"poses":[{part:{"rot":[..],"move":[..]}}, ..]}
Parts that never move are left out of every frame.
"""
import argparse, json, math, struct, sys

C = ((1, 0, 0), (0, 0, -1), (0, 1, 0))   # glTF Y-up (x,y,z) -> Jolteon Z-up (x,-z,y)


def load(path):
    d = open(path, "rb").read()
    if d[:4] != b"glTF":
        sys.exit("not a binary glTF: " + path)
    jl = struct.unpack_from("<I", d, 12)[0]
    g = json.loads(d[20:20 + jl])
    off = 20 + jl
    bl = struct.unpack_from("<I", d, off)[0]
    return g, d[off + 8: off + 8 + bl]


def accessor(g, binb, i):
    a = g["accessors"][i]
    bv = g["bufferViews"][a["bufferView"]]
    n = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]]
    start = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = bv.get("byteStride", 4 * n)
    return [struct.unpack_from("<%df" % n, binb, start + k * stride) for k in range(a["count"])]


def qmul(a, b):
    ax, ay, az, aw = a; bx, by, bz, bw = b
    return (aw*bx + ax*bw + ay*bz - az*by, aw*by - ax*bz + ay*bw + az*bx,
            aw*bz + ax*by - ay*bx + az*bw, aw*bw - ax*bx - ay*by - az*bz)


def slerp(a, b, u):
    dot = sum(x*y for x, y in zip(a, b))
    if dot < 0:
        b, dot = tuple(-x for x in b), -dot
    if dot > 0.9995:
        r = tuple(x + u*(y - x) for x, y in zip(a, b))
    else:
        th = math.acos(dot)
        s0, s1 = math.sin((1-u)*th)/math.sin(th), math.sin(u*th)/math.sin(th)
        r = tuple(s0*x + s1*y for x, y in zip(a, b))
    n = math.sqrt(sum(x*x for x in r))
    return tuple(x/n for x in r)


def sample(times, vals, interp, t, is_rot):
    if t <= times[0]:
        return vals[0]
    if t >= times[-1]:
        return vals[-1]
    for k in range(len(times) - 1):
        if times[k] <= t <= times[k+1]:
            if interp == "STEP":
                return vals[k]
            u = (t - times[k]) / (times[k+1] - times[k])
            if is_rot:
                return slerp(vals[k], vals[k+1], u)
            return tuple(x + u*(y - x) for x, y in zip(vals[k], vals[k+1]))


def qmat(q):
    x, y, z, w = q
    return ((1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)),
            (2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)),
            (2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)))


def mm(a, b):
    return tuple(tuple(sum(a[i][k]*b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def mv(a, v):
    return tuple(sum(a[i][k]*v[k] for k in range(3)) for i in range(3))


def tr(a):
    return tuple(tuple(a[j][i] for j in range(3)) for i in range(3))


def euler_zyx(R):
    """R = Rz(c)*Ry(b)*Rx(a) -> (a, b, c) degrees."""
    sb = max(-1.0, min(1.0, -R[2][0]))
    b = math.asin(sb)
    if abs(math.cos(b)) > 1e-6:
        a = math.atan2(R[2][1], R[2][2]); c = math.atan2(R[1][0], R[0][0])
    else:  # gimbal lock: put everything in c
        a = 0.0; c = math.atan2(-R[0][1], R[1][1])
    return tuple(math.degrees(v) for v in (a, b, c))


def world(g, tracks, t):
    """World (R, t) of every named node at time t, composing the node hierarchy."""
    out = {}

    def local(i):
        n = g["nodes"][i]
        T = n.get("translation", (0, 0, 0)); Q = n.get("rotation", (0, 0, 0, 1))
        if i in tracks:
            tk = tracks[i]
            if "translation" in tk: T = sample(*tk["translation"], t, False)
            if "rotation" in tk: Q = sample(*tk["rotation"], t, True)
        if "scale" in n and any(abs(s - 1) > 1e-6 for s in n["scale"]):
            sys.exit("node %s has a scale; only rigid parts are supported" % n.get("name"))
        return qmat(Q), tuple(T)

    def walk(i, R, T):
        lr, lt = local(i)
        R2 = mm(R, lr); T2 = tuple(a + b for a, b in zip(mv(R, lt), T))
        n = g["nodes"][i]
        if "mesh" in n:
            out[n.get("name", "node%d" % i)] = (R2, T2)
        for c in n.get("children", []):
            walk(c, R2, T2)

    I = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
    for s in g["scenes"][g.get("scene", 0)]["nodes"]:
        walk(s, I, (0, 0, 0))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("glb"); ap.add_argument("--fps", type=float, required=True)
    ap.add_argument("--clip"); ap.add_argument("--rest-time", type=float, default=0.0)
    ap.add_argument("--out"); ap.add_argument("--jolt-frame", type=int)
    ap.add_argument("--eps", type=float, default=1e-5, help="pose below this (m, rad) counts as still")
    a = ap.parse_args()
    g, binb = load(a.glb)
    anims = g.get("animations", [])
    if not anims:
        sys.exit("no animation in " + a.glb)
    anim = next((x for x in anims if x.get("name") == a.clip), None) if a.clip else anims[0]
    if anim is None:
        sys.exit("clip %r not found; clips: %s" % (a.clip, [x.get("name") for x in anims]))
    tracks, tmax = {}, 0.0
    for ch in anim["channels"]:
        s = anim["samplers"][ch["sampler"]]
        times = [v[0] for v in accessor(g, binb, s["input"])]
        vals = accessor(g, binb, s["output"])
        tracks.setdefault(ch["target"]["node"], {})[ch["target"]["path"]] = (times, vals, s.get("interpolation", "LINEAR"))
        tmax = max(tmax, times[-1])
    nfr = int(round(tmax * a.fps)) + 1
    rest = world(g, tracks, a.rest_time)
    poses, moving = [], set()
    for f in range(nfr):
        w = world(g, tracks, f / a.fps)
        fr = {}
        for name, (R, T) in w.items():
            R0, T0 = rest[name]
            D = mm(R, tr(R0))                       # delta: p' = D p + dt
            dt = tuple(x - y for x, y in zip(T, mv(D, T0)))
            Dj = mm(mm(C, D), tr(C)); tj = mv(C, dt)
            e = euler_zyx(Dj)
            if max(abs(x) for x in tj) > a.eps or max(abs(math.radians(x)) for x in e) > a.eps:
                moving.add(name)
            fr[name] = {"rot": [round(x, 5) for x in e], "move": [round(x, 7) for x in tj]}
        poses.append(fr)
    parts = sorted(moving)
    poses = [{p: fr[p] for p in parts} for fr in poses]
    if a.jolt_frame is not None:
        for p, v in poses[a.jolt_frame].items():
            print("%s | rot(%g, %g, %g) | move(%g, %g, %g)" % (p, *v["rot"], *v["move"]))
    if a.out:
        json.dump({"fps": a.fps, "frames": nfr, "clip": anim.get("name"), "parts": parts, "poses": poses},
                  open(a.out, "w"))
        print("wrote %s: %d frames, moving parts: %s" % (a.out, nfr, ", ".join(parts)))


if __name__ == "__main__":
    main()

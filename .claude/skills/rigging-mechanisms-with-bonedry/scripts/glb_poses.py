#!/usr/bin/env python3
"""Turn the clip in a BoneDry-exported .glb into per-frame Jolteon poses.

BoneDry's .glb export is a flat list of rigid part nodes, each with LINEAR translation and
rotation channels (glTF, Y-up), and each mesh still in the coordinates of the model it was
loaded from (the static node transform is the as-modelled pose). Jolteon has no timeline
and no hierarchy: each frame's .jolt poses every moving part of the ORIGINAL model GLB with
    part | rot(rx, ry, rz) | move(x, y, z)
(rot in degrees, Rz*Ry*Rx about the world origin, Z-up). This script writes that pair for
every part and frame, as the motion from the as-modelled pose, so the same lines pose the
model GLB you imported (keep its materials, hide nothing).

  glb_poses.py anim.glb --fps 24 --out poses.json [--clip NAME] [--model model.glb]
  glb_poses.py anim.glb --fps 24 --jolt-frame 12     # print one frame's pose lines
  glb_poses.py anim.glb --fps 24 --out poses.json --jolt-template shot.jolt --jolt-dir frames/
                                                     # one .jolt per frame: the template's "#POSES" line
                                                     # is replaced by that frame's pose lines
  glb_poses.py anim.glb --fps 24 --map 0:2:0:0,2:5:0:3,5:6:3:3,6:9:3:0 --out poses.json
                                                     # video time -> clip time: hold, play, hold,
                                                     # play backwards (v0:v1:c0:c1, seconds)
  glb_poses.py anim.glb --fps 24 --times clip_times.txt --out poses.json
                                                     # any re-timing: one clip time (s) per video frame
  glb_poses.py anim.glb --pin lid:base:0,0.15,0.11   # drift of a point two parts share (hinge anchor,
                                                     # loop pin, rider), model Z-up coords; repeatable
  glb_poses.py --selftest                            # check the Euler round trip

--model   check that every part of anim.glb exists in the model GLB with the same mesh
          bounds (so the poses apply to it); exits non-zero if not.
--pin A:B:x,y,z  the point x,y,z (as modelled) is carried by part A and by part B; prints the
          largest distance between the two copies over the clip. A joint, loop pin or fixed rider
          that holds has ~0 drift; BoneDry's XPBD solver leaves some on chained and fixed links.
--map     re-time the clip for the video: each v0:v1:c0:c1 maps video seconds v0..v1 linearly
          onto clip seconds c0..c1 (c0 = c1 holds; c1 < c0 plays backwards). Holds and reversals
          reuse poses BoneDry already solved and linted. Without --map, video time = clip time.
--times   a file with one clip time in seconds per video frame (whitespace separated), for any
          timing profile: e.g. sweep the driver linearly in BoneDry, then write clip times from your
          own ease, holds and reversals. Overrides --map.
--fps     the video frame rate. Use a multiple of it in BoneDry's animate(): frames that fall
          between keys are interpolated (slerp + linear translation), and the translation
          chord cuts inside the arc of a hinged part. The script warns when that happens.

poses.json: {"fps", "frames", "clip", "parts", "poses": [{part: {"rot": [..], "move": [..]}}]}
Parts that never move are left out.
"""
import argparse, json, math, random, struct, sys

C = ((1, 0, 0), (0, 0, -1), (0, 1, 0))   # glTF Y-up (x,y,z) -> Jolteon Z-up (x,-z,y)
I3 = ((1, 0, 0), (0, 1, 0), (0, 0, 1))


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
    """Returns (value, on_key)."""
    if t <= times[0] + 1e-9:
        return vals[0], True
    if t >= times[-1] - 1e-9:
        return vals[-1], True
    for k in range(len(times) - 1):
        if abs(t - times[k]) < 1e-6:
            return vals[k], True
        if times[k] < t < times[k+1]:
            if abs(t - times[k+1]) < 1e-6:
                return vals[k+1], True
            if interp == "STEP":
                return vals[k], True
            u = (t - times[k]) / (times[k+1] - times[k])
            if is_rot:
                return slerp(vals[k], vals[k+1], u), False
            return tuple(x + u*(y - x) for x, y in zip(vals[k], vals[k+1])), False
    return vals[-1], True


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


def rx(a):
    c, s = math.cos(a), math.sin(a); return ((1, 0, 0), (0, c, -s), (0, s, c))


def ry(a):
    c, s = math.cos(a), math.sin(a); return ((c, 0, s), (0, 1, 0), (-s, 0, c))


def rz(a):
    c, s = math.cos(a), math.sin(a); return ((c, -s, 0), (s, c, 0), (0, 0, 1))


def euler_zyx(R):
    """R = Rz(c)*Ry(b)*Rx(a) -> (a, b, c) in degrees (Jolteon rot(a, b, c))."""
    sb = max(-1.0, min(1.0, -R[2][0]))
    b = math.asin(sb)
    if abs(math.cos(b)) > 1e-6:
        a = math.atan2(R[2][1], R[2][2]); c = math.atan2(R[1][0], R[0][0])
    elif sb > 0:   # b = +90: R = [[0, sin(a-c), cos(a-c)], [0, cos(a-c), -sin(a-c)], ...]; take c = 0
        c = 0.0; a = math.atan2(R[0][1], R[1][1])
    else:          # b = -90: R[0][1] = -sin(a+c), R[1][1] = cos(a+c); take c = 0
        c = 0.0; a = math.atan2(-R[0][1], R[1][1])
    return tuple(math.degrees(v) for v in (a, b, c))


def euler_mat(e):
    a, b, c = (math.radians(v) for v in e)
    return mm(rz(c), mm(ry(b), rx(a)))


def selftest():
    rnd = random.Random(1); worst = 0.0
    cases = [(rnd.uniform(-180, 180), rnd.uniform(-90, 90), rnd.uniform(-180, 180)) for _ in range(2000)]
    cases += [(30, 90, 10), (-70, -90, 45), (0, 90, 0), (180, 0, -180)]
    for e in cases:
        R = euler_mat(e); R2 = euler_mat(euler_zyx(R))
        worst = max(worst, max(abs(R[i][j] - R2[i][j]) for i in range(3) for j in range(3)))
    print("euler round trip, worst matrix error: %.2e" % worst)
    sys.exit(0 if worst < 1e-9 else 1)


SCALES = {}   # leaf-node scale of instanced parts (Sculta reuses one mesh, scaled), for mesh_bounds


def node_world(g, tracks, t, use_anim):
    """World (R, T) of every mesh node; animated values at time t if use_anim, else static TRS.
    Also returns whether every animated value fell on a key."""
    out, on_keys = {}, [True]
    scales = SCALES

    def local(i):
        n = g["nodes"][i]
        T = tuple(n.get("translation", (0, 0, 0))); Q = tuple(n.get("rotation", (0, 0, 0, 1)))
        if use_anim and i in tracks:
            tk = tracks[i]
            if "translation" in tk:
                T, ok = sample(*tk["translation"], t, False); on_keys[0] &= ok
            if "rotation" in tk:
                Q, ok = sample(*tk["rotation"], t, True); on_keys[0] &= ok
        if "scale" in n and any(abs(s - 1) > 1e-6 for s in n["scale"]):
            if n.get("children") or (use_anim and i in tracks):
                sys.exit("node %s: a scale on an animated or parent node is not supported" % n.get("name"))
            scales[n.get("name", "node%d" % i)] = tuple(n["scale"])   # leaf instance: bounds only
        if "matrix" in n:
            sys.exit("node %s uses a matrix; only TRS nodes are supported" % n.get("name"))
        return qmat(Q), T

    def walk(i, R, T):
        lr, lt = local(i)
        R2 = mm(R, lr); T2 = tuple(a + b for a, b in zip(mv(R, lt), T))
        n = g["nodes"][i]
        if "mesh" in n:
            out[n.get("name", "node%d" % i)] = (R2, T2)
        for c in n.get("children", []):
            walk(c, R2, T2)

    for s in g["scenes"][g.get("scene", 0)]["nodes"]:
        walk(s, I3, (0, 0, 0))
    return out, on_keys[0]


def mesh_bounds(g, binb, name, R, T, scaled=False):
    """World bbox (Y-up) of a named node's mesh under (R, T)."""
    lo, hi = [1e30]*3, [-1e30]*3
    for n in g["nodes"]:
        if n.get("name") != name or "mesh" not in n:
            continue
        for pr in g["meshes"][n["mesh"]]["primitives"]:
            sc = SCALES.get(name, (1, 1, 1)) if scaled else (1, 1, 1)
            for p in accessor(g, binb, pr["attributes"]["POSITION"]):
                w = tuple(a + b for a, b in zip(mv(R, tuple(x * k for x, k in zip(p, sc))), T))
                lo = [min(x, y) for x, y in zip(lo, w)]; hi = [max(x, y) for x, y in zip(hi, w)]
    return lo, hi


def check_model(model, g, binb, rest, parts):
    gm, bm = load(model)
    mrest, _ = node_world(gm, {}, 0.0, False)
    bad = 0
    for p in parts:
        if p not in mrest:
            print("MISSING: part %r is not a node of %s" % (p, model)); bad += 1; continue
        a = mesh_bounds(g, binb, p, *rest[p]); b = mesh_bounds(gm, bm, p, *mrest[p], scaled=True)
        err = max(abs(x - y) for x, y in zip(a[0] + a[1], b[0] + b[1]))
        if err > 1e-4:
            print("MISMATCH: %s mesh bounds differ by %.4g m between the clip and %s" % (p, err, model)); bad += 1
    if bad:
        sys.exit("%d part(s) do not match the model; the poses would not apply to it" % bad)
    print("model check: all %d moving parts match %s" % (len(parts), model))


def pin_drift(g, tracks, pins):
    times = sorted({t for tk in tracks.values() for (ts, _, _) in tk.values() for t in ts})
    rest, _ = node_world(g, tracks, 0.0, False)
    for spec in pins:
        try:
            pa, pb, xyz = spec.split(":"); p = tuple(float(v) for v in xyz.split(","))
        except ValueError:
            sys.exit("--pin wants A:B:x,y,z, got %r" % spec)
        q = mv(tr(C), p)                      # model Z-up -> glTF Y-up
        worst, wt = 0.0, 0.0
        for t in times:
            w, _ = node_world(g, tracks, t, True)
            ends = []
            for part in (pa, pb):
                if part not in w:
                    sys.exit("no part %r in the clip" % part)
                R0, T0 = rest[part]; R, T = w[part]
                local = mv(tr(R0), tuple(x - y for x, y in zip(q, T0)))
                ends.append(tuple(x + y for x, y in zip(mv(R, local), T)))
            d = math.dist(*ends)
            if d > worst:
                worst, wt = d, t
        print("pin %s: max drift %.3f mm at t=%.3f s" % (spec, worst * 1000, wt))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("glb", nargs="?"); ap.add_argument("--fps", type=float)
    ap.add_argument("--clip"); ap.add_argument("--model")
    ap.add_argument("--out"); ap.add_argument("--jolt-frame", type=int)
    ap.add_argument("--eps", type=float, default=1e-5, help="pose below this (m, rad) counts as still")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--pin", action="append", default=[])
    ap.add_argument("--map"); ap.add_argument("--times")
    ap.add_argument("--jolt-template"); ap.add_argument("--jolt-dir")
    a = ap.parse_args()
    if a.selftest:
        selftest()
    if not a.glb or not (a.fps or a.pin):
        ap.error("glb and --fps (or --pin) are required")
    g, binb = load(a.glb)
    anims = g.get("animations", [])
    if not anims:
        sys.exit("no animation in " + a.glb)
    anim = next((x for x in anims if x.get("name") == a.clip), None) if a.clip else anims[0]
    if anim is None:
        sys.exit("clip %r not found; clips: %s" % (a.clip, [x.get("name") for x in anims]))
    tracks, tmax, big_step = {}, 0.0, []
    for ch in anim["channels"]:
        s = anim["samplers"][ch["sampler"]]
        times = [v[0] for v in accessor(g, binb, s["input"])]
        vals = accessor(g, binb, s["output"])
        path = ch["target"]["path"]
        tracks.setdefault(ch["target"]["node"], {})[path] = (times, vals, s.get("interpolation", "LINEAR"))
        tmax = max(tmax, times[-1])
        if path == "rotation":
            for q0, q1 in zip(vals, vals[1:]):
                d = abs(sum(x*y for x, y in zip(q0, q1)))
                if 2*math.degrees(math.acos(min(1.0, d))) > 90:
                    big_step.append(g["nodes"][ch["target"]["node"]].get("name")); break
    if big_step:
        print("WARNING: rotation steps > 90 deg between keys on %s: a frame between keys would be "
              "interpolated the short way; sample on keys or raise animate(fps=)" % ", ".join(sorted(set(big_step))), file=sys.stderr)
    if a.pin:
        pin_drift(g, tracks, a.pin)
        if not a.fps:
            return
    segs = []
    if a.map:
        try:
            segs = [tuple(float(x) for x in seg.split(":")) for seg in a.map.split(",")]
            assert all(len(sg) == 4 and sg[1] > sg[0] for sg in segs)
        except (ValueError, AssertionError):
            sys.exit("--map wants v0:v1:c0:c1[,...] with v1 > v0")
        for sg in segs:
            if not (-1e-9 <= min(sg[2], sg[3]) and max(sg[2], sg[3]) <= tmax + 1e-9):
                sys.exit("--map clip time outside the clip (0..%g s): %s" % (tmax, sg))
        segs.sort()
        vend = segs[-1][1]
    else:
        vend = tmax

    def clip_time(tv):
        if not segs:
            return tv
        for v0, v1, c0, c1 in segs:
            if v0 - 1e-9 <= tv <= v1 + 1e-9:
                return c0 + (c1 - c0) * (tv - v0) / (v1 - v0)
        sys.exit("--map leaves video time %.4f s uncovered" % tv)

    nfr = int(round(vend * a.fps)) + 1
    ctimes = None
    if a.times:
        ctimes = [float(x) for x in open(a.times).read().split()]
        bad = [t for t in ctimes if t < -1e-9 or t > tmax + 1e-9]
        if bad:
            sys.exit("--times has clip times outside the clip (0..%g s), e.g. %g" % (tmax, bad[0]))
        nfr = len(ctimes)
    rest, _ = node_world(g, tracks, 0.0, False)
    poses, moving, off_key = [], set(), 0
    for f in range(nfr):
        w, on_keys = node_world(g, tracks, ctimes[f] if ctimes else clip_time(f / a.fps), True)
        off_key += not on_keys
        fr = {}
        for name, (R, T) in w.items():
            R0, T0 = rest[name]
            D = mm(R, tr(R0))                       # delta from the as-modelled pose: p' = D p + dt
            dt = tuple(x - y for x, y in zip(T, mv(D, T0)))
            Dj = mm(mm(C, D), tr(C)); tj = mv(C, dt)
            e = euler_zyx(Dj)
            if max(abs(x) for x in tj) > a.eps or max(abs(math.radians(x)) for x in e) > a.eps:
                moving.add(name)
            fr[name] = {"rot": [round(x, 5) for x in e], "move": [round(x, 7) for x in tj]}
        poses.append(fr)
    if off_key:
        print("WARNING: %d of %d frames fall between the clip's keys and are interpolated; "
              "use a BoneDry animate(fps=) that is a multiple of %g, or a high one (240) when re-timing" % (off_key, nfr, a.fps), file=sys.stderr)
    parts = sorted(moving)
    if a.model:
        check_model(a.model, g, binb, rest, parts)
    poses = [{p: fr[p] for p in parts} for fr in poses]
    if a.jolt_frame is not None:
        for p, v in poses[a.jolt_frame].items():
            print("%s | rot(%g, %g, %g) | move(%g, %g, %g)" % (p, *v["rot"], *v["move"]))
    if a.jolt_template:
        tpl = open(a.jolt_template).read()
        if "#POSES" not in tpl:
            sys.exit("template has no #POSES line")
        import os
        os.makedirs(a.jolt_dir or ".", exist_ok=True)
        for f, fr in enumerate(poses):
            lines = "\n".join("%s | rot(%g, %g, %g) | move(%g, %g, %g)" % (p, *v["rot"], *v["move"])
                              for p, v in fr.items())
            open(os.path.join(a.jolt_dir or ".", "f_%04d.jolt" % f), "w").write(tpl.replace("#POSES", lines))
        print("wrote %d .jolt files to %s" % (len(poses), a.jolt_dir or "."))
    if a.out:
        json.dump({"fps": a.fps, "frames": nfr, "clip": anim.get("name"), "parts": parts, "poses": poses},
                  open(a.out, "w"))
        print("wrote %s: %d frames, moving parts: %s" % (a.out, nfr, ", ".join(parts)))


if __name__ == "__main__":
    main()

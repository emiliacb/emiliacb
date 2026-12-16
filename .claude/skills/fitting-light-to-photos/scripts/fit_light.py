#!/usr/bin/env python3
"""Find the sun direction of a photo from its shading, with or without cast shadows.

With the camera solved, the model can be rendered exactly as the photo sees it. The script renders
the model in plain matte grey under a sky alone and under a sun from each of a set of directions
(cast shadows included), then explains the photo's brightness, part by part (each part has its
own paint), as  I = a + s * sky + b * sun(direction). It keeps the direction that explains the
photo best, drops the worst-fitting pixels (markings, highlights, glass, metal) and fits again,
then refines around the best direction.

    python3 fit_light.py --scene u3_render.jolt --photo p.png --exr u3_render_aligned.exr --out light/
    python3 fit_light.py ... --align "python3 tools/align.py {raw} {out}"   # if your renders are
                                                                             # warped or cropped to the photo

--scene: the .jolt of the aligned render (same camera). Each candidate render goes through
--align when given (it must turn {raw} into {out} exactly as your aligned render was made), else
it must already be the photo's size. --exr: the aligned render's EXR (object mask and part IDs).

Prints the sun as Jolteon sun_light(az=, el=), the sun-to-sky ratio, the fit (R2) and the spread
of the directions that fit almost as well; writes light/sheet.png (photo | the model lit by that
sun and sky, fitted per part | residual) and light/fit.json. Re-render with that sun, set the exposure,
sky and ground with key_fill.py, and compare only renders lit this way (fitting-light-to-photos SKILL.md). A wide spread means the
photo's shading does not pin the sun down: say so.

What it measured on two test "photos" rendered with a known sun (640x480, about 200 candidate
renders, 4-core machine):
  - time: 202-215 s with --jobs 1; 183-192 s with --jobs 2; 282 s with --jobs 4 (each Jolteon
    render already uses several cores). --scale 0.5: 90 s; 0.25: 48 s, but the answer moves:
    sun 1 (true az 300, el 40) came out 16.5 deg off at full size (printed spread 3 deg), 26.7 deg
    at 0.5, 18.1 deg at 0.25; sun 2 about 4.5 deg off at full size, 7-8 deg at 0.5 and 0.25.
    So the printed spread can be smaller than the real error.
  - the sun/sky ratio is not a light setting: it came out 12 (the top of its grid) and 1.0 where
    both photos had 0.87. Set the sky with key_fill.py instead, and the exposure with
    incident(facing=<the sun>) then key_fill.py (fitting-light-to-photos SKILL.md, step 3).
Needs numpy, pillow and Jolteon (JOLTEON or ~/src/jolteon/target/release/jolteon).
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# depth_compare (EXR reader) and quadrants live in the matching-reference-photos skill
SHARED = os.path.normpath(os.path.join(HERE, "..", "..", "matching-reference-photos", "scripts"))
sys.path.insert(1, SHARED)


def lit_scene(src, light, scale=1.0, dark_set=False):
    """The scene with every material matte grey and only `light` (Jolteon lines) as lighting,
    rendered at `scale` times the scene's resolution. dark_set: the scene's own primitives (ground,
    set) turn black, so nothing but the imported object reflects light (no bounce from the ground)."""
    keep = []
    for ln in open(src).read().splitlines():
        t = re.sub(r"^[A-Za-z_]\w*\s*=\s*", "", ln.strip())   # "hero = import(...)" reads as "import(...)"
        if re.match(r"(env|sun_light|area_light|point_light|clear_lights|incident)\s*\(", t):
            continue
        m = re.match(r'(\s*(?:[A-Za-z_]\w*\s*=\s*)?import\(\s*")([^"]+)(".*)', ln)
        if m and not os.path.isabs(m.group(2)):       # candidates are written elsewhere: keep the path valid
            ln = m.group(1) + os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(src)), m.group(2))) + m.group(3)
        if re.match(r"(import|box|sphere|cyl|torus|plane)\s*\(", t):
            ln = ln + ' | mat("matte_grey", base=(0.5,0.5,0.5), rough=1, metallic=0)'
        if dark_set and not t.startswith("import") and re.search(r"\b(box|sphere|cyl|torus|plane)\s*\(", t):
            ln = ln + ' | mat("set_black", base=(0,0,0), rough=1, metallic=0)'
        if re.match(r"render\s*\(", t):
            res = re.search(r"res\s*=\s*\(\s*(\d+)\s*,\s*(\d+)\s*\)", t)
            w, h = (int(res.group(1)), int(res.group(2))) if res else (1024, 1024)
            w, h = max(32, round(w * scale)), max(32, round(h * scale))
            ln = f'render(engine="pt", res=({w},{h}), spp=8, tone="standard", denoise="atrous", ev=0, seed=1, strict=false)'
        keep.append(ln)
    return "clear_lights()\n" + "\n".join(keep) + "\n" + light + "\n"


def render_lin(scene_src, light, a, tag, dark_set=False):
    """Render the matte scene under `light`, align it, return linear luminance."""
    import numpy as np
    import subprocess
    from PIL import Image
    d = os.path.join(a.out, "renders"); os.makedirs(d, exist_ok=True)
    jf, raw, out = (os.path.join(d, tag + x) for x in (".jolt", "_raw.png", ".png"))
    if not os.path.exists(out):
        open(jf, "w").write(lit_scene(scene_src, light, a.scale, dark_set))
        r = subprocess.run([JOLT, "eval", jf, "--no-strict", "--out", raw], capture_output=True, text=True)
        if r.returncode:
            sys.exit(r.stdout[-600:] + r.stderr[-600:])
        if a.scale != 1.0:                       # back to the scene's own size before any alignment
            im = Image.open(raw); im.resize(scene_size(scene_src), Image.BILINEAR).save(raw)
        if a.align:
            r = subprocess.run(a.align.format(raw=raw, out=out), shell=True, capture_output=True, text=True)
            if r.returncode:
                sys.exit("--align failed: " + r.stdout[-400:] + r.stderr[-400:])
        else:
            os.replace(raw, out)
    im = np.asarray(Image.open(out).convert("RGB"), float)
    return srgb_to_lin(im) @ np.array([0.2126, 0.7152, 0.0722])


def scene_size(src):
    for ln in open(src).read().splitlines():
        m = re.match(r"\s*render\s*\(.*res\s*=\s*\(\s*(\d+)\s*,\s*(\d+)\s*\)", ln)
        if m:
            return int(m.group(1)), int(m.group(2))
    return 1024, 1024


JOLT = os.environ.get("JOLTEON", os.path.expanduser("~/src/jolteon/target/release/jolteon"))
SKY = 'env("sky", ev=0, sun_el=-90)'
DARK = 'env("sky", ev=-30)'


def srgb_to_lin(a):
    import numpy as np
    a = a / 255.0
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def read_ids(path):
    """Object mask and Cryptomatte object id per pixel from a Jolteon EXR."""
    import numpy as np
    import struct
    d = open(path, "rb").read()
    p, hdr = 8, {}
    while d[p] != 0:
        e = d.index(b"\0", p); name = d[p:e].decode(); p = e + 1
        e = d.index(b"\0", p); p = e + 1
        sz = struct.unpack_from("<i", d, p)[0]; p += 4
        hdr[name] = d[p:p + sz]; p += sz
    p += 1
    v, chans, q = hdr["channels"], [], 0
    while v[q] != 0:
        e = v.index(b"\0", q); n = v[q:e].decode(); q = e + 1
        chans.append((n, struct.unpack_from("<i", v, q)[0])); q += 16
    x0, y0, x1, y1 = struct.unpack("<4i", hdr["dataWindow"]); W, H = x1 - x0 + 1, y1 - y0 + 1
    out = {n: np.zeros((H, W), np.float32) for n, _ in chans}
    for o in struct.unpack_from(f"<{H}Q", d, p):
        y = struct.unpack_from("<i", d, o)[0]; q = o + 8
        for n, pt in chans:
            w = 2 if pt == 1 else 4
            out[n][y - y0] = np.frombuffer(d, np.float16 if pt == 1 else np.float32, W, q)
            q += w * W
    z = out.get("Z")
    obj = np.isfinite(z) & (z > 0) & (z < 1e9)
    ids = None
    for k in out:
        if k.startswith("CryptoObject") and k.endswith(".R"):
            ids = out[k]
            break
    return obj, ids


RATIOS = (0.0, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0)   # sun : sky
GAMMAS = (0.7, 0.85, 1.0, 1.2, 1.45)                                   # the photo's unknown tone curve


def fit_dir(I, sky, sun, part, drop):
    """One light for the whole object: I = a + rho_k * (sky + t*sun)^g, with an albedo rho_k per
    part (its paint), one sun-to-sky ratio t, one tone exponent g and one offset a. Each candidate
    drops its own worst `drop` percent of pixels (markings, highlights, glass, metal) and is fitted
    again, so no candidate is judged on pixels chosen for another.
    Returns (error, prediction, (t, g, a, rho), kept)."""
    import numpy as np
    uq, pk = np.unique(part, return_inverse=True); K = pk.max() + 1
    best = None
    for t in RATIOS:
        base = sky + t * sun
        for g in GAMMAS:
            L = np.maximum(base, 0) ** g
            keep = np.ones(len(I), bool)
            for it in range(2):
                w = keep.astype(float); off = 0.0
                for _ in range(3):   # alternate albedo per part and the common offset
                    rho = np.bincount(pk, w * (I - off) * L, K) / np.maximum(np.bincount(pk, w * L * L, K), 1e-12)
                    rho = np.maximum(rho, 0)
                    off = float(np.sum(w * (I - rho[pk] * L)) / max(w.sum(), 1))
                    off = max(off, 0.0)
                pred = off + rho[pk] * L
                r = np.abs(I - pred)
                if it == 0:
                    keep = r <= np.percentile(r, 100 - drop)
            e = float(np.mean(r[keep] ** 2))
            if best is None or e < best[0]:
                best = (e, pred, (t, g, off, rho, uq), keep)
    return best


def ang(a1, e1, a2, e2):
    import numpy as np
    v = lambda a, e: np.array([np.cos(np.radians(e)) * np.cos(np.radians(a)), np.cos(np.radians(e)) * np.sin(np.radians(a)), np.sin(np.radians(e))])
    return float(np.degrees(np.arccos(np.clip(v(a1, e1) @ v(a2, e2), -1, 1))))


def run(a):
    import numpy as np
    from PIL import Image, ImageDraw
    from quadrants import box_blur
    P = Image.open(a.photo).convert("RGB")
    obj, ids = read_ids(a.exr)
    if ids is None:
        from depth_compare import EXR_HELP
        print(f"warning: {a.exr} has no Cryptomatte ids, so every part gets one albedo. " + EXR_HELP)
    if obj.shape != (P.size[1], P.size[0]):
        sys.exit(f"exr {obj.shape[::-1]} must match the photo {P.size}")
    I = srgb_to_lin(np.asarray(P, float)) @ np.array([0.2126, 0.7152, 0.0722])
    m = box_blur(obj.astype(float), 2) > 0.999          # well inside the object: no outline blending
    if a.box:
        x0, y0, x1, y1 = map(int, a.box.split(",")); bx = np.zeros_like(m); bx[y0:y1, x0:x1] = True; m &= bx
    ys, xs = np.nonzero(m)
    if len(xs) < 200:
        sys.exit("too few object pixels to fit")
    sel = np.random.default_rng(0).choice(len(xs), min(len(xs), a.samples), replace=False); ys, xs = ys[sel], xs[sel]
    pid = ids.astype(np.float32).view(np.int32).astype(np.int64) if ids is not None else np.zeros(I.shape, np.int64)
    pv = pid[ys, xs]
    u, cnt = np.unique(pv, return_counts=True); small = set(u[cnt < 60].tolist())
    pv = np.array([-1 if v in small else v for v in pv]); Iv = I[ys, xs]
    skyimg = render_lin(a.scene, SKY, a, "sky")
    if skyimg.shape != I.shape:
        sys.exit(f"candidate renders are {skyimg.shape[::-1]}, the photo {I.shape[::-1]}: pass --align")
    skyv = skyimg[ys, xs]
    cache = {}

    def sun_at(az, el):
        key = (round(az % 360, 2), round(el, 2))
        if key not in cache:
            img = render_lin(a.scene, DARK + f'\nsun_light("fit", az={key[0]}, el={key[1]}, power=5.0, angle=0.53)', a, f"sun_{key[0]:06.2f}_{key[1]:05.2f}")
            cache[key] = (img, img[ys, xs])
        return cache[key][1]

    def prefetch(dirs):                          # render the missing candidates --jobs at a time
        from concurrent.futures import ThreadPoolExecutor
        todo = list({(round(az % 360, 2), round(el, 2)): (az, el) for az, el in dirs
                     if (round(az % 360, 2), round(el, 2)) not in cache}.values())   # one render per key
        with ThreadPoolExecutor(max(1, a.jobs)) as ex:
            list(ex.map(lambda d: sun_at(*d), todo))

    score = lambda az, el: fit_dir(Iv, skyv, sun_at(az, el), pv, a.drop)[0]
    cands = [(az, el) for el in (5, 20, 35, 50, 65, 80) for az in range(0, 360, 20)] + [(0, 89)]
    prefetch(cands)
    scored = sorted((score(az, el), az, el) for az, el in cands)
    starts = []                                  # refine from the 3 best basins, not only the best point
    for t in scored:
        if all(ang(t[1], t[2], s0[1], s0[2]) > 25 for s0 in starts):
            starts.append(t)
        if len(starts) == 3:
            break
    for best in starts:
        for step in (10.0, 5.0, 2.5, 1.25):
            az0, el0 = best[1], best[2]
            loc = [((az0 + da) % 360, min(89.0, max(1.0, el0 + de))) for da in (-step, 0, step) for de in (-step, 0, step)]
            done = {(t[1], t[2]) for t in scored}
            prefetch([d for d in loc if d not in done])
            new_ = [(score(az, el), az, el) for az, el in loc if (az, el) not in done]
            scored += new_
            best = min([best] + new_)
    scored.sort(); best = scored[0]
    err, az, el = best
    _, pred, coefs, keep = fit_dir(Iv, skyv, sun_at(az, el), pv, a.drop)
    good = [t for t in scored if t[0] <= err * 1.10]
    spread = max(ang(az, el, t[1], t[2]) for t in good)
    ratio = coefs[0]; gamma = coefs[1]
    r2 = 1 - err / max(float(np.var(Iv[keep])), 1e-12)
    # sheet over the whole object
    sun_full = cache[(round(az % 360, 2), round(el, 2))][0]
    t, g, off, rho, uq = coefs
    lut = dict(zip(uq.tolist(), rho.tolist())); dflt = float(np.median(rho))
    rmap = np.vectorize(lambda v: lut.get(int(v), lut.get(-1, dflt)))(pid[m])
    full = np.zeros_like(I)
    full[m] = off + rmap * np.maximum(skyimg[m] + t * sun_full[m], 0) ** g
    to8 = lambda x: np.clip(255 * np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.maximum(x, 0) ** (1 / 2.4) - 0.055), 0, 255).astype(np.uint8)
    ph = np.asarray(P).copy()
    pr = np.zeros(ph.shape, np.uint8); pr[m] = to8(full[m])[:, None]
    rs = np.zeros(ph.shape, np.uint8); d = (I - full) / max(np.percentile(np.abs(I[m] - full[m]), 95), 1e-6)
    rs[m, 0] = np.clip(128 + 127 * d[m], 0, 255); rs[m, 2] = np.clip(128 - 127 * d[m], 0, 255); rs[m, 1] = 110
    W, H = P.size; sc = 700 / W
    pans = [Image.fromarray(x).resize((int(W * sc), int(H * sc)), Image.BILINEAR) for x in (ph, pr, rs)]
    sh = Image.new("RGB", (3 * pans[0].size[0] + 20, pans[0].size[1] + 44), "white"); dr = ImageDraw.Draw(sh)
    for i, pn in enumerate(pans):
        sh.paste(pn, (i * (pn.size[0] + 10), 44))
    dr.text((4, 4), f"sun_light(az={az:.0f}, el={el:.0f})  sun/sky {ratio:.2f}  tone g {gamma:.2f}  R2 {r2:.2f}  spread {spread:.0f} deg  ({int(keep.sum())} of {len(keep)} px kept)", fill="black")
    dr.text((4, 22), "photo | matte model under that sun and sky, one light, one albedo per part (cast shadows included) | residual: red = photo brighter, blue = darker", fill="black")
    os.makedirs(a.out, exist_ok=True); sh.save(os.path.join(a.out, "sheet.png"))
    json.dump({"az": round(float(az), 1), "el": round(float(el), 1), "sun_to_sky": round(float(ratio), 3), "tone_gamma": gamma, "r2": round(float(r2), 3),
               "spread_deg": round(spread, 1), "renders": len(cache) + 1}, open(os.path.join(a.out, "fit.json"), "w"), indent=1)
    print(f"sun_light(az={az:.0f}, el={el:.0f})   sun/sky {ratio:.2f}   R2 {r2:.2f}   spread {spread:.0f} deg   -> {a.out}/sheet.png")
    if spread > 30:
        print("wide spread: this photo's shading does not pin the sun down; say so, and lean on another photo or the depth images (matching-reference-photos depth.md)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scene", required=True); ap.add_argument("--photo", required=True); ap.add_argument("--exr", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--align", help="shell command turning {raw} into {out}, aligned like your render")
    ap.add_argument("--box", help="x0,y0,x1,y1: fit only inside this box (full-size px)")
    ap.add_argument("--samples", type=int, default=30000)
    ap.add_argument("--scale", type=float, default=1.0, help="render the candidates at this fraction of the scene's resolution, then scale them back up")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2), help="candidate renders run at once")
    ap.add_argument("--drop", type=float, default=25.0, help="percent of worst-fitting pixels dropped before the final fit")
    a = ap.parse_args()
    try:
        import numpy as np  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError:
        sys.exit("needs numpy and pillow: python3 -m venv .venv && .venv/bin/pip install numpy pillow")
    run(a)


if __name__ == "__main__":
    main()

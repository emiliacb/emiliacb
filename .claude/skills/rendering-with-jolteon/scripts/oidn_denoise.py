#!/usr/bin/env python3
"""Denoise a Jolteon render with Intel Open Image Denoise (OIDN) and write the PNG Jolteon would have.

Render with denoise="off" and --exr, then run this on the EXR. It denoises the linear beauty
(RGB) with OIDN, then applies Jolteon's own exposure, tone map, sRGB and dither, so the PNG
matches what Jolteon writes for the same render (checked with --check, below).

    jolteon eval shot.jolt --no-strict --out shot_raw.png --exr shot.exr   # render(..., denoise="off")
    python3 oidn_denoise.py --exr shot.exr --scene shot.jolt --out shot.png

--scene reads ev=, tone=, auto_ev= and transparent= from the scene's render() line (or pass
--ev/--tone/--auto-ev/--transparent). Jolteon's bloom is already in the EXR's beauty. Pixels
where no object was hit (Cryptomatte coverage 0: the bare environment) keep the raw render.
Motion blur: pass every sub-frame's EXR (--exr f_000_s*.exr); they are averaged in linear light
and denoised once.
What Jolteon's EXR holds (encode_openexr): RGBA, albedo (first hit) and normal.Z only, so OIDN
gets no normals. --albedo passes the albedo AOV: measured worse than colour alone (SKILL.md).

Check the tone map first on any render: --no-denoise --check shot_raw.png tone-maps the EXR as
it is and prints the difference to Jolteon's own PNG of that render. Measured: mean 0.01 level of
255, p99 0. Jolteon's half-float encoder (f32_to_f16) loses the rounding carry and writes a few
values at half their size; in a smooth sky they lie on iso-lines of the gradient and show as dotted
1-px dark lines. read_exr repairs them (repair_half): on a 480x360 render over a sky gradient, the
background pixels more than 3 levels off Jolteon's PNG went from 28 (on two dotted arcs) to 0, the
object's from 67 to 10 (noise hides some there; OIDN smooths those).

Self-test (no files needed): python3 oidn_denoise.py --self-test

Setup, once (CPU; Apple silicon also works, OIDN picks the device):
    python3 -m venv ~/.venvs/jolteon-post
    ~/.venvs/jolteon-post/bin/pip install pyoidn numpy pillow
pyoidn ships OIDN and its trained weights inside the wheel (~170 MB installed); nothing is
downloaded at run time.

Licences: OIDN (library and weights) Apache-2.0, Intel; pyoidn binding MIT. Neither has a
non-commercial or military-use clause.
"""
import argparse
import os
import re
import struct
import sys


def read_exr(path, repair=True, fixed=None):
    """Uncompressed scanline OpenEXR (Jolteon --exr) -> dict of float32 channels.
    repair: undo the half-float carry bug in R, G, B (repair_half); counts go into `fixed`."""
    fixed = {} if fixed is None else fixed
    import numpy as np
    d = open(path, "rb").read()
    if d[:4] != b"v/1\x01":
        sys.exit(f"{path}: not an OpenEXR file")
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
    if hdr["compression"][0] != 0:
        sys.exit(f"{path}: only uncompressed EXR is supported")
    x0, y0, x1, y1 = struct.unpack("<4i", hdr["dataWindow"]); W, H = x1 - x0 + 1, y1 - y0 + 1
    out = {n: np.zeros((H, W), np.float32) for n, _ in chans}
    for o in struct.unpack_from(f"<{H}Q", d, p):
        y = struct.unpack_from("<i", d, o)[0]; q = o + 8
        for n, pt in chans:
            dt, sz = {0: (np.uint32, 4), 1: (np.float16, 2), 2: (np.float32, 4)}[pt]
            out[n][y - y0] = np.frombuffer(d, dt, W, q); q += sz * W
    if repair:
        for n, pt in chans:
            if pt == 1 and n in ("R", "G", "B"):
                out[n], k = repair_half(out[n])
                fixed[n] = fixed.get(n, 0) + k
    return out


def repair_half(v):
    """Undo Jolteon's half-float rounding bug (f32_to_f16 ORs the mantissa carry into the exponent):
    a value that rounds up to 2^(e+1) is written as 2^e when e's field is odd. In a smooth sky those
    pixels lie on iso-lines of the gradient and show as dotted 1-px lines at half brightness.
    Doubles every half value with a zero mantissa and an odd exponent field whose 3x3 neighbours'
    median is 1.8-2.2 times it. Returns (repaired array, pixels changed)."""
    import numpy as np
    h = v.astype(np.float16).view(np.uint16)
    cand = ((h & 0x3FF) == 0) & (((h >> 10) & 0x1F) % 2 == 1) & (v > 0)
    if not cand.any():
        return v, 0
    p = np.pad(v, 1, mode="edge"); H, W = v.shape
    nb = np.stack([p[1 + dy:1 + dy + H, 1 + dx:1 + dx + W] for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx], 0)
    med = np.median(nb, 0)
    bad = cand & (med >= 1.8 * v) & (med <= 2.2 * v)
    out = v.copy(); out[bad] *= 2.0
    return out, int(bad.sum())


# ---- Jolteon's display transform (crates/jolteon-cpu/src/postfx.rs), reproduced -------------
def _agx_lut():
    import numpy as np
    XP, YP, D, E = 0.60606061, 0.48943709, -1.45454545, 2.4
    t = np.arange(257, dtype=np.float64) / 256.0
    ca = np.where(t < XP, -1.144175, 0.904968); cb = np.where(t < XP, 35.355953, -27.964273)
    cc = np.where(t < XP, -58.337322, 46.141050)
    den = np.maximum(np.abs(1.0 + ca * (t - XP) * np.sqrt(np.abs(cb + cc * t))), 1e-6) ** (1 / 1.5)
    y = np.clip(YP + (D + E * t) / den, 0, 1)
    return np.round(y ** 2.4 * 65536.0) / 65536.0


def _lum(c):
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def tonemap(c, tone):
    import numpy as np
    c = np.maximum(c, 0.0)
    if tone == "standard":
        return np.clip(c, 0, 1)
    if tone in ("aces", "aces_fitted"):
        v = c @ np.array([[0.59719, 0.35458, 0.04823], [0.07600, 0.90834, 0.01566], [0.02840, 0.13383, 0.83777]]).T
        a = (v * (v + 0.0245786) - 0.000090537) / (v * (0.983729 * v + 0.4329510) + 0.238081)
        return np.clip(a @ np.array([[1.60475, -0.53108, -0.07367], [-0.10208, 1.10813, -0.00605], [-0.00327, -0.07276, 1.07602]]).T, 0, 1)
    if tone in ("pbr_neutral", "neutral", "khronos"):
        x = c.min(-1, keepdims=True); off = np.where(x < 0.08, x - 6.25 * x * x, 0.04); c = c - off
        peak = c.max(-1, keepdims=True); d = 0.24
        newp = 1 - d * d / (peak + d - 0.76); g = 1 - 1 / (0.15 * (peak - newp) + 1)
        hi = c * (newp / np.maximum(peak, 1e-12) * (1 - g)) + newp * g
        return np.clip(np.where(peak < 0.76, c, hi), 0, 1)
    if tone in ("agx", "agx_punchy", "punchy", "agx_high_contrast", "high_contrast"):
        m_in = np.array([[0.544814746, 0.373787398, 0.081397855], [0.140416948, 0.754137555, 0.105445497], [0.088810420, 0.178871756, 0.732317824]])
        m_out = np.array([[1.964887412, -0.855988496, -0.108898916], [-0.299313365, 1.326397965, -0.027084600], [-0.164352743, -0.238183969, 1.402536712]])
        v = c @ m_in.T
        x = np.clip((np.log2(np.maximum(v, 2e-10)) + 12.4739312) / 16.5, 0, 1)
        lut = _agx_lut(); f = x * 256.0; i0 = np.minimum(f.astype(int), 255)
        s = lut[i0] + (lut[i0 + 1] - lut[i0]) * (f - i0)
        out = np.clip(s @ m_out.T, 0, 1)
        if tone != "agx":
            k, sat = (1.22, 1.25) if tone in ("agx_punchy", "punchy") else (1.38, 1.35)
            out = out ** k; l2 = _lum(out)[..., None]
            out = np.clip(l2 + (out - l2) * sat, 0, 1)
        return out
    sys.exit(f"tone {tone!r} is not reproduced here (filmic needs Jolteon's LUT): render with agx, aces, pbr_neutral or standard")


def auto_exposure_scale(c):
    import numpy as np
    lum = _lum(c); lum = lum[np.isfinite(lum) & (lum > 1e-6)]
    if not lum.size:
        return 1.0
    b = np.clip(((np.log2(lum) + 10.0) / 16.0) * 255.0, 0, 255).astype(int)
    hist = np.bincount(b, minlength=256); n = int(hist.sum())
    lo, hi = int(n * 0.10), int(n * 0.95)
    end = np.cumsum(hist); start = end - hist
    keep = np.clip(np.minimum(end, hi) - np.maximum(start, lo), 0, None)
    if keep.sum() == 0:
        return 1.0
    ev = -10.0 + (np.arange(256) + 0.5) / 256.0 * 16.0
    avg = 2.0 ** float((ev * keep).sum() / keep.sum())
    return float(np.clip(0.18 / max(avg, 1e-4), 0.05, 32.0))


def to_rgba8(beauty, alpha, ev=0.0, tone="agx", auto_ev=False):
    """Linear beauty (H,W,3) -> uint8 RGBA exactly as Jolteon's resolve_to_rgba8."""
    import numpy as np
    beauty = np.where(np.isfinite(beauty).all(-1, keepdims=True), beauty, 0.0).astype(np.float32)
    scale = (auto_exposure_scale(beauty) if auto_ev else 1.0) * 2.0 ** ev
    m = tonemap(beauty.astype(np.float64) * np.float32(scale), tone)
    lut = np.array([((i / 4096.0) * 12.92 if i / 4096.0 <= 0.0031308 else 1.055 * (i / 4096.0) ** (1 / 2.4) - 0.055) for i in range(4097)], np.float32)
    s = lut[np.minimum((np.clip(m, 0, 1) * 4096.0 + 0.5).astype(int), 4096)]
    H, W = alpha.shape; y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    ign = lambda xx, yy: np.modf(np.float32(52.9829189) * np.modf(np.float32(0.06711056) * xx + np.float32(0.00583715) * yy)[0])[0]
    tpdf = (ign(x, y) - ign(x + 17, y + 31)) / 255.0
    s = np.clip(s + tpdf[..., None] * np.clip(s * 255.0, 0, 1), 0, 1)
    rgba = np.concatenate([s, np.clip(alpha, 0, 1)[..., None]], -1)
    return (rgba * 255.0 + 0.5).astype(np.uint8)


def render_settings(scene):
    """ev, tone, auto_ev, transparent, denoise from the render(...) line of a .jolt."""
    txt = [ln for ln in open(scene).read().splitlines() if re.match(r"\s*render\s*\(", ln)]
    if not txt:
        sys.exit(f"{scene}: no render(...) line")
    t = txt[-1]
    get = lambda k, dflt: (lambda m: m.group(1).strip('"\' ') if m else dflt)(re.search(rf"\b{k}\s*=\s*(\"[^\"]*\"|'[^']*'|[^,)\s]+)", t))
    return dict(ev=float(get("ev", 0)), tone=get("tone", "agx").lower(), auto_ev=get("auto_ev", "false") == "true",
                transparent=get("transparent", "false") == "true", denoise=get("denoise", "atrous").lower())


def denoise(rgb, albedo=None, quality="high"):
    import numpy as np
    try:
        import pyoidn
    except ImportError:
        sys.exit("needs pyoidn: see Setup at the top of " + __file__)
    rgb = np.ascontiguousarray(np.maximum(np.nan_to_num(rgb, nan=0, posinf=0, neginf=0), 0), np.float32)
    kw = {"albedo": np.ascontiguousarray(np.clip(albedo, 0, 1), np.float32)} if albedo is not None else {}
    return pyoidn.denoise(rgb, hdr=True, quality=quality, **kw)


def self_test():
    import numpy as np
    rng = np.random.default_rng(1)
    H, W = 128, 160; y, x = np.mgrid[0:H, 0:W] / 64.0
    clean = np.stack([0.2 + 0.15 * np.sin(x * 3), 0.25 + 0.1 * np.cos(y * 2), 0.3 + 0.0 * x], -1).astype(np.float32)
    clean[40:90, 50:110] = [0.8, 0.5, 0.2]
    noisy = (clean * rng.gamma(4.0, 0.25, clean.shape)).astype(np.float32)        # unbiased, path-tracer-like
    out = denoise(noisy)
    e0, e1 = float(np.mean((noisy - clean) ** 2)), float(np.mean((out - clean) ** 2))
    a = np.ones((H, W), np.float32)
    lv = to_rgba8(np.full((H, W, 3), 0.18, np.float32), a)[0, 0, :3]
    print(f"denoise: MSE {e0:.5f} -> {e1:.5f}; AgX of linear 0.18 at ev=0 -> sRGB {lv.tolist()}")
    assert e1 < 0.25 * e0, "OIDN did not reduce the noise"
    # Jolteon's f32_to_f16 carry bug on a smooth sky gradient, and its repair
    sky = np.linspace(0.02, 0.9, W, dtype=np.float32)[None].repeat(H, 0) * np.linspace(0.8, 1.0, H, dtype=np.float32)[:, None]
    b = sky.view(np.uint32); ex = ((b >> 23) & 0xFF).astype(np.int64) - 112; mant = (b & 0x7FFFFF).astype(np.int64)
    hb = (ex << 10) | ((mant + 0x1000) >> 13)                     # OR, as Jolteon does, instead of +
    bug = hb.astype(np.uint16).view(np.float16).astype(np.float32)
    rep, k = repair_half(bug)
    ref = sky.astype(np.float16).astype(np.float32)
    nb, nr = int((np.abs(bug - ref) > 0.25 * ref).sum()), int((np.abs(rep - ref) > 0.25 * ref).sum())
    print(f"half-float carry bug: {nb} pixels at half value on a sky gradient, {nr} after repair ({k} changed)")
    assert nb > 0 and nr == 0 and k == nb, "repair_half did not undo the carry bug exactly"
    assert out.shape == noisy.shape and np.isfinite(out).all()
    print("self-test OK")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exr", nargs="+", help="Jolteon --exr of a render made with denoise=\"off\"; several (sub-frames) are averaged first")
    ap.add_argument("--out", help="output PNG")
    ap.add_argument("--scene", help=".jolt of that render: ev, tone, auto_ev, transparent are read from its render() line")
    ap.add_argument("--ev", type=float); ap.add_argument("--tone"); ap.add_argument("--auto-ev", action="store_true", default=None)
    ap.add_argument("--transparent", action="store_true", default=None, help="alpha 0 on the background, as render(transparent=true)")
    ap.add_argument("--albedo", action="store_true", help="also pass the albedo AOV to OIDN (measured worse on Jolteon renders)")
    ap.add_argument("--denoise-background", action="store_true",
                    help="also denoise pixels where no object was hit (by default they keep the raw render: measured better)")
    ap.add_argument("--quality", default="high", choices=["high", "balanced", "fast"])
    ap.add_argument("--no-denoise", action="store_true", help="tone-map only (to --check the reproduction of Jolteon's PNG)")
    ap.add_argument("--check", help="Jolteon's PNG of the same render: print the difference to ours (use with --no-denoise)")
    ap.add_argument("--save-linear", help="also save the denoised linear RGB as .npy (for averaging or compositing)")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        sys.exit("needs numpy and pillow: see Setup at the top of " + __file__)
    if a.self_test:
        return self_test()
    if not (a.exr and a.out):
        ap.error("--exr and --out are required (or --self-test)")
    st = render_settings(a.scene) if a.scene else dict(ev=0.0, tone="agx", auto_ev=False, transparent=False, denoise="off")
    if a.scene and st["denoise"] != "off" and not a.no_denoise:
        print(f"warning: {a.scene} renders with denoise=\"{st['denoise']}\": the EXR is already filtered. Use denoise=\"off\".", file=sys.stderr)
    for k in ("ev", "tone", "auto_ev", "transparent"):
        if getattr(a, k) is not None:
            st[k] = getattr(a, k)
    fixed = {}
    chs = [read_exr(p, fixed=fixed) for p in a.exr]       # several EXRs (motion-blur sub-frames): averaged in linear light
    if any(fixed.values()):
        print(f"repaired {sum(fixed.values())} half-float values written at half size by Jolteon's EXR encoder ({fixed})")
    if len({c["R"].shape for c in chs}) > 1:
        sys.exit("the EXRs are not all the same size")
    mean = lambda k: np.mean([c[k] for c in chs], 0)
    ch = {k: mean(k) for k in ("R", "G", "B", "A", "CryptoObject00.G", "albedo.R", "albedo.G", "albedo.B")}
    rgb = np.stack([ch["R"], ch["G"], ch["B"]], -1)
    alpha = ch["A"].copy()
    if st["transparent"]:
        alpha[ch["CryptoObject00.G"] <= 0] = 0.0
    if not a.no_denoise:
        alb = np.stack([ch["albedo.R"], ch["albedo.G"], ch["albedo.B"]], -1) if a.albedo else None
        den = denoise(rgb, alb, a.quality)
        if a.denoise_background:
            rgb = den
        else:   # OIDN smears the plain background a little: keep the raw pixels where no object was hit
            cov = np.clip(ch["CryptoObject00.G"], 0, 1)[..., None]
            rgb = cov * den + (1 - cov) * rgb
    if a.save_linear:
        np.save(a.save_linear, rgb.astype(np.float32))
    rgba = to_rgba8(rgb, alpha, st["ev"], st["tone"], st["auto_ev"])
    tmp = a.out + ".tmp.png"
    Image.fromarray(rgba, "RGBA").save(tmp); os.replace(tmp, a.out)
    print(f"{' + '.join(a.exr)} -> {a.out} (OIDN {'off' if a.no_denoise else 'on' + (' + albedo' if a.albedo else '')}, "
          f"tone={st['tone']} ev={st['ev']} auto_ev={st['auto_ev']} transparent={st['transparent']})")
    if a.check:
        ref = np.asarray(Image.open(a.check).convert("RGBA"), np.int16)
        d = np.abs(ref[..., :3] - rgba[..., :3].astype(np.int16))
        print(f"vs {a.check}: RGB levels of 255, mean {d.mean():.3f}, p99 {np.percentile(d, 99):.0f}, max {d.max()}; "
              f"alpha max diff {np.abs(ref[..., 3] - rgba[..., 3]).max()}")


if __name__ == "__main__":
    main()

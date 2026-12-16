#!/usr/bin/env python3
"""Key-to-fill check: is the shadow side of the render as bright, relative to its sunlit side, as
in the photo? Suggests how far to raise or lower the sky (the fill) of the comparison render.

    python3 key_fill.py --photo p.png --render r.png --exr r.exr --scene r.jolt --out kf/

--photo: the aligned photo; --render, --exr: the comparison render from its solved camera, lit
with the fitted sun (fitting-light-to-photos SKILL.md) and its Jolteon EXR (or one warped with warp_exr.py; the same
--align as fit_light.py turns the sun-only pass into the photo's pixels). --scene: that render's
.jolt; its sun_light line is rendered alone on matte grey to find which pixels the sun reaches.

The sun_light line is rendered alone (power=5, fit_light's unit, so the sunlit side does not
clip), on matte grey, with the scene's ground and set primitives black, so a pixel the sun reaches
only by bouncing off the ground counts as shadow. Per part (Cryptomatte id, one paint), well
inside the object: sunlit pixels get >= 50 % of that pass's 95th percentile, shadow pixels <= 2 %.
Shadow pixels whose normal points down (normal.Z < -0.5) are kept apart: they see the ground, not
the sky. For each part with 40 or more of both, the fill ratio is median(shadow) / median(sunlit)
in linear light, in the photo (p) and in the render (r). The sky's multiplier
f = p(1-r) / (r(1-p)) (median over parts) makes the render's ratio p if the side-facing shadow is
lit by the sky alone and the sky lights both sides about equally; the step printed is half of
log2 f in env(..., ev=), because the full step overshoots (the tone curve is not undone and the two
sides do not see the same sky). The down-facing shadow gives the ground bounce multiplier
median(p/r): scale the albedo of the ground under the object by it. It also prints how far to
change render(ev=) so the sunlit side's median matches the photo's (log2 of the two linear
medians; the whole object when no side is sunlit). Apply all three, re-render, run again.

Measured on a test object whose "photo" was rendered with a known sky (env ev 5), exposure
(ev -4.83) and a camera-invisible ground plane (albedo 0.3), starting from env ev 0, the ev_hint of
incident(facing=<the sun>) (-5.47) and ground albedo 0.05: the first render's shadow/sunlit ratio
on the side facing away from the sun was 0.08 against the photo's 0.30 (the near-black shadow side
of a sun-only fit). Applying the full exposure change, half the sky step and the full ground
multiplier after each render, the 10th render had sky ev 4.71, ground albedo 0.27, ev -4.73; with
half the ground multiplier the 6th had 4.39 and 0.18. Without a ground plane in either, the 6th
render had sky ev 4.71 and ev -4.74 with the true sun, 4.88 and -4.54 with the sun fit_light.py
found (16 deg off). Full sky steps overshot and swung between 4.4 and 6.1.
Writes kf/sheet.png (photo | render, sunlit pixels outlined yellow, shadow pixels outlined blue)
and kf/key_fill.json. Paint the render like the photo first (markings change the medians).

Needs numpy, pillow, scipy and Jolteon. Self-test: key_fill.py --self-test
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


def lin_lum(rgb8):
    import numpy as np
    a = rgb8 / 255.0
    a = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return a @ np.array([0.2126, 0.7152, 0.0722])


def ratios(I_photo, I_render, sun, part, inside, min_px=40, shadow_sel=None):
    """Per part: (n sunlit, n shadow, photo ratio, render ratio). sun: sun-only pass (any scale).
    shadow_sel: only these pixels count as shadow (e.g. the faces turned down)."""
    import numpy as np
    out = {}
    s95 = np.percentile(sun[inside], 95) if inside.any() else 0
    if s95 <= 0:
        return out, inside & False, inside & False
    lit, sh = inside & (sun >= 0.5 * s95), inside & (sun <= 0.02 * s95)
    if shadow_sel is not None:
        sh &= shadow_sel
    for p in np.unique(part[inside]):
        L, S = lit & (part == p), sh & (part == p)
        if L.sum() < min_px or S.sum() < min_px:
            continue
        # an 8-bit shadow median of 0 only says "below half a level": use that as its upper bound,
        # so the multiplier is a lower bound ("at least") and the next round refines it
        floor = (0.5 / 255) / 12.92
        rp = max(np.median(I_photo[S]), floor) / max(np.median(I_photo[L]), 1e-9)
        rr = max(np.median(I_render[S]), floor) / max(np.median(I_render[L]), 1e-9)
        out[p] = (int(L.sum()), int(S.sum()), float(rp), float(rr))
    return out, lit, sh


def suggest(per_part):
    import numpy as np
    if not per_part:
        return None
    # shadow = f*k, sunlit = u + f*k with the sky k about the same on both sides: the render's
    # ratio r = k/(u+k) gives the sky's share of the sunlit side, and f solves the photo's ratio
    f = [rp * (1 - rr) / max(rr * (1 - rp), 1e-9) for _, _, rp, rr in per_part.values() if rp < 1 and rr < 1]
    if not f:       # a shadow side as bright as the sunlit side: the sun-only pass does not match this photo's sun
        return None
    return float(np.median(f))


def sun_pass(scene, a):
    """Render the scene's own sun_light alone on matte grey (fit_light.lit_scene), aligned like the render."""
    import numpy as np
    import fit_light as fl
    suns = [ln for ln in open(scene).read().splitlines() if re.match(r"\s*sun_light\s*\(", ln)]
    if not suns:
        sys.exit(f"{scene} has no sun_light(...): there is no key to compare the fill with")

    class A:
        pass
    o = A(); o.out = a.out; o.align = a.align; o.scale = 1.0
    # its strength is replaced by fit_light's own (power=5 at ev 0), which leaves the sunlit side
    # unclipped: with the scene's real sun (e.g. lux=95000) at ev 0 every sunlit pixel clips and the
    # shadow side reads 0.29 of "sunlit" from bounces between the object's own parts
    suns = [re.sub(r",\s*(lux|power)\s*=\s*[-+0-9.eE]+", "", ln).rstrip().rstrip(")") + ", power=5.0)" for ln in suns]
    # the ground and set turn black: a pixel the sun reaches only by a bounce off the ground is shadow
    return fl.render_lin(scene, fl.DARK + "\n" + "\n".join(suns), o, "sun_only", dark_set=True)


def self_test():
    """Matte parts lit by sun + sky; the 'photo' has 3x the render's sky: f must come out 3."""
    import numpy as np
    rng = np.random.default_rng(0)
    H, W = 80, 120
    sun = np.zeros((H, W)); sun[:, :60] = 1.0; sun[:, 60:] = 0.0          # left half sunlit, right half shadow
    sky = np.full((H, W), 0.05) * (1 + 0.1 * rng.random((H, W)))
    part = np.zeros((H, W), int); part[40:] = 1
    rho = np.where(part == 0, 0.6, 0.3)
    render = rho * (sun + sky); photo = rho * (sun + 3 * sky)
    pp, _, _ = ratios(photo, render, sun, part, np.ones((H, W), bool))
    f = suggest(pp)
    print(f"parts {len(pp)}, suggested sky multiplier {f:.3f} (true 3)")
    ok = len(pp) == 2 and 2.9 < f < 3.1
    print("self-test", "OK" if ok else "FAILED")
    sys.exit(0 if ok else 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--photo"); ap.add_argument("--render"); ap.add_argument("--exr"); ap.add_argument("--scene")
    ap.add_argument("--align", help="as fit_light.py: shell command turning {raw} into {out}")
    ap.add_argument("--exclude", default="", help="Cryptomatte names (prefixes) that are not the object: set,floor")
    ap.add_argument("--out"); ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    try:
        import numpy as np
        from PIL import Image, ImageDraw
        from scipy import ndimage as ndi
    except ImportError:
        sys.exit("needs numpy, pillow and scipy")
    if a.self_test:
        self_test()
    if not all((a.photo, a.render, a.exr, a.scene, a.out)):
        ap.error("--photo, --render, --exr, --scene and --out are required (or --self-test)")
    from depth_compare import read_exr, object_mask, require_crypto
    os.makedirs(a.out, exist_ok=True)
    ch, hdr = read_exr(a.exr); require_crypto(ch, hdr, a.exr)
    obj = object_mask(ch, hdr, [x for x in a.exclude.split(",") if x])
    part = ch["CryptoObject00.R"].view(np.uint32)
    P = np.asarray(Image.open(a.photo).convert("RGB"), float); R = np.asarray(Image.open(a.render).convert("RGB"), float)
    if not (P.shape == R.shape and P.shape[:2] == obj.shape):
        sys.exit(f"photo {P.shape[1::-1]}, render {R.shape[1::-1]} and EXR {obj.shape[::-1]} must be the same size and aligned")
    sun = sun_pass(a.scene, a)
    if sun.shape != obj.shape:
        sys.exit(f"the sun-only pass is {sun.shape[::-1]}, the photo {obj.shape[::-1]}: pass --align")
    inside = ndi.binary_erosion(obj, iterations=3)
    down = ch["normal.Z"] < -0.5 if "normal.Z" in ch else np.zeros(obj.shape, bool)   # faces turned to the ground
    pp, lit, sh = ratios(lin_lum(P), lin_lum(R), sun, part, inside, shadow_sel=~down)
    f = suggest(pp)
    pd, _, shd = ratios(lin_lum(P), lin_lum(R), sun, part, inside, shadow_sel=down)
    b = float(np.median([rp / max(rr, 1e-9) for _, _, rp, rr in pd.values()])) if pd else None
    sh = sh | shd
    man = {}
    keys = [k for k in hdr if k.endswith("/manifest")]
    if keys:
        man = {int(h, 16): n for n, h in json.loads(hdr[keys[0]][1].decode()).items()}
    rows = {man.get(int(p), str(p)): dict(sunlit_px=v[0], shadow_px=v[1], photo_ratio=round(v[2], 4), render_ratio=round(v[3], 4)) for p, v in pp.items()}
    for n, r in rows.items():
        print(f"{n}: sunlit {r['sunlit_px']} px, shadow {r['shadow_px']} px, shadow/sunlit photo {r['photo_ratio']:.3f}, render {r['render_ratio']:.3f}")
    Ip, Ir = lin_lum(P), lin_lum(R)
    dev = None
    if lit.any():
        import math
        dev = math.log2(max(np.median(Ip[lit]), 1e-9) / max(np.median(Ir[lit]), 1e-9))
        print(f"sunlit side: photo {np.median(P[lit].mean(1)):.0f}, render {np.median(R[lit].mean(1)):.0f} (sRGB median): "
              f"render(ev={dev:+.2f} relative to now) brings them together; set the exposure first, then the sky")
    elif inside.any():                        # no sunlit side in view (back-lit, overcast): the whole object
        import math
        dev = math.log2(max(np.median(Ip[inside]), 1e-9) / max(np.median(Ir[inside]), 1e-9))
        print(f"no sunlit side in view; whole object: photo {np.median(P[inside].mean(1)):.0f}, render {np.median(R[inside].mean(1)):.0f}: render(ev={dev:+.2f} relative to now)")
    if f is None:
        print("no part has both a sunlit and a shadow side in this view: judge the fill from another photo")
    else:
        import math
        print(f"sky (fill) multiplier {f:.2f}; step: env(..., ev={0.5 * math.log2(f):+.2f} relative to now), half of log2 of it; the sun stays")
    for p, v in pd.items():
        print(f"{man.get(int(p), str(p))} turned down: shadow {v[1]} px, shadow/sunlit photo {v[2]:.3f}, render {v[3]:.3f}")
    if b is not None:
        print(f"ground bounce multiplier {b:.2f}: scale the albedo of the ground under the object by it (a camera-invisible "
              "plane() at the ground's height if the scene has none); set the sky first")
    json.dump(dict(parts=rows, sky_multiplier=f, exposure_ev_change=dev, ground_bounce_multiplier=b), open(os.path.join(a.out, "key_fill.json"), "w"), indent=1)
    sheet = []
    for img in (P, R):
        im = img.copy()
        for m, c in ((lit, (255, 220, 0)), (sh, (40, 120, 255))):
            e = m & ~ndi.binary_erosion(m)
            im[e] = c
        sheet.append(Image.fromarray(im.astype(np.uint8)))
    W, H = sheet[0].size
    out = Image.new("RGB", (2 * W + 10, H + 24), "white"); dr = ImageDraw.Draw(out)
    out.paste(sheet[0], (0, 24)); out.paste(sheet[1], (W + 10, 24))
    dr.text((4, 5), "photo | render; yellow outline = sunlit pixels, blue = shadow side (from the sun-only pass)", fill="black")
    out.save(os.path.join(a.out, "sheet.png"))
    print(f"wrote {a.out}/sheet.png and key_fill.json")


if __name__ == "__main__":
    main()

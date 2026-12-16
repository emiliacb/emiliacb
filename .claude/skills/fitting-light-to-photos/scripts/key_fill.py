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
f = p(1-r) / (r(1-p)) (median over parts; each part's own is printed) makes the render's ratio p if
the side-facing shadow is lit by the sky alone; the step printed is log2 f in env(..., ev=). The
down-facing shadow gives the ground: the multiplier printed for its albedo is the square root of
median(p/r) (half the step in log), as the full step overshoots. It also prints how far to change
render(ev=) so the sunlit side's median matches the photo's (the whole object when no side is
sunlit), and the next render's absolute values read from the scene (render ev, env ev, and the
base of a camera-invisible plane() taken as the ground). Apply all three, re-render, run again,
until it prints "converged".

No sun_light in the scene (overcast, haze with no usable sun): only the exposure (whole object) and
the ground (faces turned down against faces turned up, per part, full step) are set; the sky's ev
stays, as it trades off against render(ev=).

Measured (480x320, 96 spp; every "photo" rendered with known values, every run started from sky ev
0, ground albedo 0.05 and the ev_hint of incident(facing=<the sun>)):
  - object 1 (cylinder, wing, fin, pod; faces turned down in view), photo sky ev 5, ev -4.83,
    ground 0.3: converged at the 12th render with sky 5.09, ground 0.29, ev -4.83. The earlier rule
    (half the sky step, the full ground step) had sky 3.40 after 12 renders: the first full ground
    step (x7.7) lit the shadow side from below, after which the sky steps were 0.07-0.2.
  - object 2 (box, top, leg, drum; camera above, no face turned down in view), photo sky ev 4,
    ground 0.15: the ground is never set (it warns), and the sky took the ground's bounce too:
    converged at the 7th render with sky 6.02 (truth 4). Started at the true ground 0.15 instead,
    the sky reached 3.84 after 22 renders. So a view without faces turned down cannot separate sky
    and ground: set the ground from another photo, or say so.
  - overcast (arch_overcast, photo ev 0.7, ground 0.25, object 1 seen from low): converged at the
    5th render with ev 0.73, ground 0.24.
  - stop rule: at one converged state, 5 render seeds gave the same render ev change (0.00), sky
    steps of -0.01 and ground multipliers of 1.00-1.01. "converged" is printed when every ev change
    is within 0.02 and the ground multiplier within 2 % of 1 (twice that spread).
  - parts that disagree: each part's line prints its own exposure and sky asks. A part that is metal
    in the photo but matte in the render (object 1's wing, at the converged state) got no sky step,
    as its shadow side was brighter than its sunlit side, and its sunlit side pulled the exposure
    change to -1.56 (truth 0.00); with --exclude wing: 0.00 and converged. Other causes: markings,
    glass, two paints on one part, a sun-only pass whose shadows are not the photo's. Check the
    part's paint against the photo, leave it out with --exclude, and check the sheet's outlines
    against the photo's shadows.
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


STOP_EV = 0.02        # twice the seed-to-seed spread measured at a converged state (docstring)
STOP_GROUND = 0.02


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


def part_f(rp, rr):
    """The sky multiplier one part asks for (None if its shadow side is at least as bright as its sunlit side)."""
    # shadow = f*k, sunlit = u + f*k with the sky k about the same on both sides: the render's
    # ratio r = k/(u+k) gives the sky's share of the sunlit side, and f solves the photo's ratio
    return rp * (1 - rr) / max(rr * (1 - rp), 1e-9) if rp < 1 and rr < 1 else None


def suggest(per_part):
    import numpy as np
    f = [part_f(rp, rr) for _, _, rp, rr in per_part.values()]
    f = [x for x in f if x is not None]
    if not f:       # a shadow side as bright as the sunlit side: the sun-only pass does not match this photo's sun
        return None
    return float(np.median(f))


def current(scene):
    """The scene's render(ev=), env(..., ev=) and the albedo of its camera-invisible ground plane."""
    src = open(scene).read()
    num = r"([-+]?[0-9.]+(?:[eE][-+]?[0-9]+)?)"
    r = re.search(r"render\s*\(.*?\bev\s*=\s*" + num, src)
    e = re.search(r"env\s*\(.*?\bev\s*=\s*" + num, src)
    g = None
    for ln in src.splitlines():
        if re.search(r"\bplane\s*\(", ln) and "camera_visible(false)" in ln.replace(" ", ""):
            m = re.search(r"base\s*=\s*\(\s*" + num, ln)
            g = float(m.group(1)) if m else None
    return (float(r.group(1)) if r else 0.0), (float(e.group(1)) if e else 0.0), g


def sun_pass(scene, a):
    """Render the scene's own sun_light alone on matte grey (fit_light.lit_scene), aligned like the render.
    None if the scene has no sun_light (overcast mode)."""
    import fit_light as fl
    suns = [ln for ln in open(scene).read().splitlines() if re.match(r"\s*sun_light\s*\(", ln)]
    if not suns:
        return None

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
        sys.exit("needs numpy, pillow and scipy: python3 -m venv .venv && .venv/bin/pip install numpy pillow scipy")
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
    from depth_compare import manifest_ids
    man = {int(np.float32(v).view(np.uint32)): n for n, v in manifest_ids(hdr).items()}
    name = lambda p: man.get(int(p), f"id {int(p):08x} (not in the manifest)")
    inside = ndi.binary_erosion(obj, iterations=3)
    nz = ch["normal.Z"] if "normal.Z" in ch else np.zeros(obj.shape)
    down = nz < -0.5                                   # faces turned to the ground
    Ip, Ir = lin_lum(P), lin_lum(R)
    ev0, sky0, g0 = current(a.scene)
    sun = sun_pass(a.scene, a)
    res = dict(exposure_ev_change=None, sky_ev_step=None, ground_albedo_multiplier=None, parts={}, warnings=[])

    def warn(msg):
        print("warning: " + msg); res["warnings"].append(msg)

    if sun is None:
        # no sun_light: an overcast or hazy light. Only exposure and ground are set here; the sky's
        # ev and render(ev=) trade off against each other, so the sky stays and the exposure moves.
        print(f"{a.scene} has no sun_light: overcast mode (whole-object exposure, ground from faces turned down vs up)")
        up = nz > 0.5
        dev = float(np.log2(max(np.median(Ip[inside]), 1e-9) / max(np.median(Ir[inside]), 1e-9)))
        rows, mul = {}, []
        for p in np.unique(part[inside]):
            U, D = inside & up & (part == p), inside & down & (part == p)
            if U.sum() < 40 or D.sum() < 40:
                continue
            rp = np.median(Ip[D]) / max(np.median(Ip[U]), 1e-9); rr = np.median(Ir[D]) / max(np.median(Ir[U]), 1e-9)
            rows[name(p)] = dict(up_px=int(U.sum()), down_px=int(D.sum()), photo_down_up=round(float(rp), 4), render_down_up=round(float(rr), 4))
            mul.append(rp / max(rr, 1e-9))
            print(f"{name(p)}: up {U.sum()} px, down {D.sum()} px, down/up photo {rp:.3f}, render {rr:.3f}")
        b = float(np.median(mul)) if mul else None
        lit, sh = inside & up, inside & down
        res.update(exposure_ev_change=dev, ground_albedo_multiplier=b, parts=rows)
        print(f"whole object: photo {np.median(P[inside].mean(1)):.0f}, render {np.median(R[inside].mean(1)):.0f} (sRGB median): render(ev={dev:+.2f} relative to now)")
        if b is None:
            warn("no part shows 40 px of both faces turned up and faces turned down: the ground is not set by this view")
        else:
            if len(mul) == 1:
                warn(f"the ground comes from one part only ({next(iter(rows))}): check it in another photo")
            print(f"ground albedo multiplier {b:.2f} (median over parts of photo down/up over render down/up)")
        sky_step = None
    else:
        if sun.shape != obj.shape:
            sys.exit(f"the sun-only pass is {sun.shape[::-1]}, the photo {obj.shape[::-1]}: pass --align")
        pp, lit, sh = ratios(Ip, Ir, sun, part, inside, shadow_sel=~down)
        f = suggest(pp)
        pd, _, shd = ratios(Ip, Ir, sun, part, inside, shadow_sel=down)
        b = float(np.sqrt(np.median([rp / max(rr, 1e-9) for _, _, rp, rr in pd.values()]))) if pd else None
        sh = sh | shd
        rows = {}; asks = {}; no_ask = []
        for p, v in pp.items():
            fp = part_f(v[2], v[3])
            L = lit & (part == p)
            pev = float(np.log2(max(np.median(Ip[L]), 1e-9) / max(np.median(Ir[L]), 1e-9)))
            asks[name(p)] = pev
            rows[name(p)] = dict(sunlit_px=v[0], shadow_px=v[1], photo_ratio=round(v[2], 4), render_ratio=round(v[3], 4),
                                 sky_ev_step=round(float(np.log2(fp)), 3) if fp else None, exposure_ev_change=round(pev, 3))
            if not fp:
                no_ask.append(name(p))
            print(f"{name(p)}: sunlit {v[0]} px, shadow {v[1]} px, shadow/sunlit photo {v[2]:.3f}, render {v[3]:.3f}, "
                  f"its sunlit side asks for render ev {pev:+.2f}"
                  + (f", env ev {np.log2(fp):+.2f}" if fp else ", no sky step (its shadow side is at least as bright as its sunlit side)"))
        if no_ask:
            warn(f"left out of the sky step: {', '.join(no_ask)}: its shadow side is at least as bright as its sunlit side in the photo or the render "
                 "(metal, glass, a marking, or a sun-only pass whose shadows are not the photo's): check its paint against the photo, and "
                 "if it differs leave it out with --exclude, as its sunlit side still sets the exposure below")
        if len(asks) > 1:
            print(f"the parts' own exposure asks span {min(asks.values()):+.2f} to {max(asks.values()):+.2f} ev: "
                  "a part far from the others has another paint, metal or glass than the render: --exclude it")
        dev = None
        if lit.any():
            dev = float(np.log2(max(np.median(Ip[lit]), 1e-9) / max(np.median(Ir[lit]), 1e-9)))
            print(f"sunlit side: photo {np.median(P[lit].mean(1)):.0f}, render {np.median(R[lit].mean(1)):.0f} (sRGB median): "
                  f"render(ev={dev:+.2f} relative to now) brings them together")
        elif inside.any():                    # no sunlit side in view (back-lit): the whole object
            dev = float(np.log2(max(np.median(Ip[inside]), 1e-9) / max(np.median(Ir[inside]), 1e-9)))
            print(f"no sunlit side in view; whole object: photo {np.median(P[inside].mean(1)):.0f}, render {np.median(R[inside].mean(1)):.0f}: render(ev={dev:+.2f} relative to now)")
        sky_step = float(np.log2(f)) if f else None
        if f is None:
            warn("no part has both a sunlit and a shadow side in this view: judge the fill from another photo")
        else:
            used = [p for p in pp if part_f(pp[p][2], pp[p][3])]
            if len(used) == 1:
                warn(f"the sky step comes from one part only ({name(used[0])}, {pp[used[0]][1]} shadow px): "
                     "check it in another photo or a view that shows more parts in shadow")
            print(f"sky (fill) multiplier {f:.2f}: env(..., ev={sky_step:+.2f} relative to now); the sun stays")
        for p, v in pd.items():
            print(f"{name(p)} turned down: shadow {v[1]} px, shadow/sunlit photo {v[2]:.3f}, render {v[3]:.3f}")
        if b is None:
            warn("no shadow on faces turned down in this view, so the ground is not set by it, and the sky step above also "
                 "carries the ground's bounce: set the ground from a photo that shows faces turned down, or say the two are not separated")
        else:
            if len(pd) == 1:
                warn(f"the ground comes from one part only ({name(next(iter(pd)))}, {next(iter(pd.values()))[1]} px)")
            print(f"ground albedo multiplier {b:.2f} (the square root of what the faces turned down ask for: the full step overshoots)")
        res.update(exposure_ev_change=dev, sky_ev_step=sky_step, ground_albedo_multiplier=b, parts=rows)
    nxt = []
    if dev is not None:
        nxt.append(f"render(ev={ev0 + dev:.2f})")
    if sky_step is not None:
        nxt.append(f"env(..., ev={sky0 + sky_step:.2f})")
    if b is not None:
        nxt.append(f"ground base={g0 * b:.3f}" if g0 is not None else
                   f"ground albedo x{b:.2f} (no camera-invisible ground plane found in the scene: add one)")
    if nxt:
        print("next render: " + ", ".join(nxt) + "   (apply all, re-render, run again)")
    done = (dev is not None and abs(dev) <= STOP_EV and (sky_step is None or abs(sky_step) <= STOP_EV)
            and (b is None or abs(b - 1) <= STOP_GROUND))
    res["converged"] = bool(done)
    if done:
        print(f"converged: every change is within the seed-to-seed spread (|ev| <= {STOP_EV}, ground within {STOP_GROUND:.0%}); stop")
    json.dump(res, open(os.path.join(a.out, "key_fill.json"), "w"), indent=1)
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
    dr.text((4, 5), "photo | render; yellow outline = sunlit pixels, blue = shadow side (from the sun-only pass)" if sun is not None
            else "photo | render; yellow outline = faces turned up, blue = faces turned down (overcast mode)", fill="black")
    out.save(os.path.join(a.out, "sheet.png"))
    print(f"wrote {a.out}/sheet.png and key_fill.json")


if __name__ == "__main__":
    main()

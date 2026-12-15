#!/usr/bin/env python3
"""Clay photo: the reference photo redrawn as matte grey clay (paint, markings, decals, reflections removed,
same geometry), checked against the photo for edges the edit moved, and compared with a clay render.

    photo_clay.py PHOTO --out DIR [--mask PHOTO_MASK.png] [--glass GLASS.png | --exr R.exr --glass-parts a,b]
                  [--clay-render CLAY.png] [--object "aircraft"] [--tol 3]
    photo_clay.py PHOTO --out DIR --edited EDIT.png ...      check an edit you already have: no call
    photo_clay.py --self-test                                 synthetic photo, mocked edit, no network

The edit is one call to the remote, paid image-model backend of depth_estimate.py (the only file that names
the model; setup, price, terms and the running ComfyUI it needs are at its top). Each call costs credits, the
photo leaves the machine, and two calls on the same photo differ: keep the output and reuse it (--edited).

Writes, for PHOTO named p.png:
  DIR/p_clay.png        the edit, same size as the photo
  DIR/p_clay_trust.png  white = pixels whose shading can be read as form; black = glass (--glass/--exr) and
                        the places where the edit moved the outline (dilated)
  DIR/p_clay_check.png  photo | edit | edge check: photo edges cyan, edit edges red, outline stretches the edit
                        moved by more than --tol px yellow, glass hatched
  DIR/p_clay.json       the prompt, every number below and the warnings
With --clay-render (a clay render of the model from the photo's solved camera, under the light fitted to the
photo, same size): DIR/p_clay_vs_render.png  photo | clay photo | clay render | difference, the difference after
a gain and offset fit of the clay photo's brightness to the render's on trusted object pixels.

Checks (printed as WARNING lines, and in the json):
  - outline offset (needs --mask, the photo's own silhouette, e.g. from photo_mask.py): at every point of the
    mask's edge where the photo has an edge, the distance to the nearest edge of the edit; stretches over
    --tol px are listed with their box.
  - silhouette IoU (needs --mask): the edit segmented like the photo (photo_mask.py: SAM, else a threshold),
    against the mask.
  - local shift: phase correlation of gradient tiles (48 px) inside the object; tiles shifted over --tol px.
  - glass (--glass, or --exr with --glass-parts): marked untrusted; how much the edit changed there.
Measured ranges and what the edit gets wrong: see the matching-reference-photos skill, step 4d2.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PROMPT = ("Edit this photo: repaint the {obj} as a single uniform matte light-grey clay material. Remove every "
          "marking, number, letter, sticker, decal, stencil, panel colour, stripe, dirt and reflection, so only the "
          "shading of its form is left. Keep everything else exactly: the same camera, the same geometry and outline "
          "of every part at exactly the same pixels, the same light direction, the same shadows, and the same "
          "background. Do not move, crop, rescale, rotate or redraw anything.")
LUMA = (0.299, 0.587, 0.114)


def luma(a):
    import numpy as np
    return a[..., :3] @ np.array(LUMA, np.float32)


def load_rgb(path, size=None):
    import numpy as np
    from PIL import Image
    im = Image.open(path).convert("RGB")
    if size and im.size != size:
        sys.exit(f"{path} is {im.size[0]}x{im.size[1]}, the photo {size[0]}x{size[1]}: align and size it first")
    return np.asarray(im, np.float32) / 255.0


def load_mask(path, size):
    import numpy as np
    from PIL import Image
    im = Image.open(path).convert("L")
    if im.size != size:
        sys.exit(f"{path} is {im.size[0]}x{im.size[1]}, the photo {size[0]}x{size[1]}")
    return np.asarray(im) > 127


def glass_from_exr(exr, parts, size):
    """Union of the Cryptomatte parts whose names start with any of `parts`."""
    import numpy as np
    from depth_compare import read_exr
    ch, hdr = read_exr(exr)
    keys = [k for k in hdr if k.endswith("/manifest")]
    if not keys:
        sys.exit(f"{exr} has no Cryptomatte manifest (render with Jolteon --exr)")
    man = json.loads(hdr[keys[0]][1].decode())
    idf, cov = ch["CryptoObject00.R"], ch["CryptoObject00.G"]
    if idf.shape != (size[1], size[0]):
        sys.exit(f"{exr} is {idf.shape[1]}x{idf.shape[0]}, the photo {size[0]}x{size[1]}: warp it onto the photo "
                 "with warp_exr.py first")
    g = np.zeros(idf.shape, bool); hit = []
    for name, h in man.items():
        if any(name.lower().startswith(p.lower()) for p in parts):
            g |= (idf == np.uint32(int(h, 16)).view(np.float32)) & (cov > 0.5); hit.append(name)
    if not hit:
        print(f"WARNING: no part of {exr} starts with {','.join(parts)}: no glass marked", file=sys.stderr)
    return g, hit


def edges(L):
    """Edge pixels of a luminance image: gradient magnitude (sigma 1) over a level set by the image itself."""
    import numpy as np
    from scipy import ndimage as ndi
    g = ndi.gaussian_filter(L, 1.0)
    m = np.hypot(ndi.sobel(g, 0), ndi.sobel(g, 1))
    return m > max(0.12, 0.2 * float(np.percentile(m, 99.5)))


def outline_offset(photo_L, edit_L, mask, tol):
    """Where the outline sits in the edit, against the photo, along the mask's normal at each edge point.

    At every point of the mask's edge where the photo shows an edge, the brightness profile across the
    outline (+-R px along the normal) is read in both images; the edge is where the gradient along the normal
    peaks (the peak nearest the mask edge). Offset = distance between the two peaks. Where the edit keeps under 0.3 of its median outline contrast
    (light clay on a light background) there is no edge to place: counted as faint, not as moved."""
    import numpy as np
    from scipy import ndimage as ndi
    edge = mask & ~ndi.binary_erosion(mask)
    pe, ee = edges(photo_L), edges(edit_L)
    seen = edge & ndi.binary_dilation(pe, iterations=2)          # outline points the photo itself shows
    sm = ndi.gaussian_filter(mask.astype(np.float32), 2.0)
    ny, nx = ndi.sobel(sm, 0), ndi.sobel(sm, 1); nn = np.hypot(nx, ny) + 1e-9
    ys, xs = np.nonzero(seen); uy, ux = ny[ys, xs] / nn[ys, xs], nx[ys, xs] / nn[ys, xs]
    R = max(8.0, 3 * tol); t = np.arange(-R, R + 0.25, 0.5)
    def peak(L):
        g = ndi.gaussian_filter(L, 1.0); gy, gx = ndi.sobel(g, 0), ndi.sobel(g, 1)
        Y, X = ys[:, None] + t[None] * uy[:, None], xs[:, None] + t[None] * ux[:, None]
        pr = np.abs(ndi.map_coordinates(gy, [Y, X], order=1) * uy[:, None] + ndi.map_coordinates(gx, [Y, X], order=1) * ux[:, None])
        # the edge nearest the mask's edge: the local maximum closest to t = 0 among those over 0.4 of the
        # profile's peak (a stronger shading, shadow or paint edge a few px inside is not the outline)
        lm = np.zeros_like(pr, bool); lm[:, 1:-1] = (pr[:, 1:-1] >= pr[:, :-2]) & (pr[:, 1:-1] >= pr[:, 2:])
        lm &= pr >= 0.4 * pr.max(1, keepdims=True)
        k = np.argmin(np.where(lm, np.abs(t)[None], np.inf), 1)
        return t[k], pr[np.arange(len(k)), k]
    tp, vp = peak(photo_L); te, ve = peak(edit_L)
    tp = np.where(np.abs(tp) <= 2, tp, 0.0)                     # the photo's outline is the mask's edge: paint or a
                                                               # reflection next to it is not
    faint = ve < 0.3 * np.median(ve)                           # clay against a light background: no contrast left,
    dv = np.where(faint, 0.0, np.abs(te - tp))                 # so no position to read (counted apart, not as moved)
    d = np.full(mask.shape, np.nan, np.float32); d[ys, xs] = np.where(faint, np.nan, dv)
    bad = np.zeros(mask.shape, bool); bad[ys, xs] = dv > tol
    lab, n = ndi.label(ndi.binary_dilation(bad, iterations=3))
    spans = []
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        pts = bad[sl] & (lab[sl] == i)
        if pts.sum() >= 8:
            spans.append({"box": [sl[1].start, sl[0].start, sl[1].stop, sl[0].stop], "px": int(pts.sum()),
                          "max_offset_px": round(float(d[sl][pts].max()), 1)})
    spans.sort(key=lambda s: -s["px"])
    res = {"outline_px_checked": int(seen.sum()), "faint_pct": round(float(faint.mean() * 100), 1) if len(dv) else None}
    dv = dv[~faint]
    if len(dv):
        res.update(median_px=round(float(np.median(dv)), 2), p95_px=round(float(np.percentile(dv, 95)), 2),
                   over_tol_pct=round(float((dv > tol).mean() * 100), 1))
    return res, spans, bad, pe, ee, d


def tile_shifts(a, b, region, tol, T=48, S=24):
    """Phase correlation of gradient-magnitude tiles; returns stats and the tiles shifted over tol."""
    import numpy as np
    from scipy import ndimage as ndi
    gm = lambda x: np.hypot(*(ndi.sobel(ndi.gaussian_filter(x, 1.0), k) for k in (0, 1)))
    A, B = gm(a), gm(b); win = np.outer(np.hanning(T), np.hanning(T)); sh, moved = [], []
    for y in range(0, a.shape[0] - T + 1, S):
        for x in range(0, a.shape[1] - T + 1, S):
            if region[y:y + T, x:x + T].mean() < 0.5:
                continue
            ta, tb = A[y:y + T, x:x + T], B[y:y + T, x:x + T]
            if ta.std() < 0.01 or tb.std() < 0.01:
                continue
            R = np.fft.fft2((ta - ta.mean()) * win) * np.conj(np.fft.fft2((tb - tb.mean()) * win))
            r = np.real(np.fft.ifft2(R / (np.abs(R) + 1e-9)))
            pk = np.unravel_index(np.argmax(r), r.shape)
            if r[pk] < 0.15:                                       # no shared structure (paint edges gone)
                continue
            dy, dx = [p if p < T // 2 else p - T for p in pk]
            s = float(np.hypot(dx, dy)); sh.append(s)
            if s > tol:
                moved.append({"box": [x, y, x + T, y + T], "shift_px": [int(-dx), int(-dy)]})
    sh = np.array(sh)
    st = {"tiles": int(len(sh))}
    if len(sh):
        st.update(median_px=round(float(np.median(sh)), 2), p90_px=round(float(np.percentile(sh, 90)), 2),
                  over_tol_pct=round(float((sh > tol).mean() * 100), 1))
    return st, moved


def silhouette(edit_rgb, mask, method):
    """IoU of the edit's segmentation (same tool as the photo's mask) against the mask."""
    import numpy as np
    from PIL import Image
    from photo_mask import box_of, make_mask, iou
    from scipy import ndimage as ndi
    em, used = make_mask(Image.fromarray((edit_rgb * 255).astype(np.uint8)), box_of(mask), method, ref=mask)
    eb = lambda m: m & ~ndi.binary_erosion(m)
    d = np.concatenate([ndi.distance_transform_edt(~eb(mask))[eb(em)], ndi.distance_transform_edt(~eb(em))[eb(mask)]])
    return {"iou": round(iou(em, mask), 4), "edge_mean_px": round(float(d.mean()), 2),
            "edge_p95_px": round(float(np.percentile(d, 95)), 2), "method": used}, em


def robust_fit(x, y):
    import numpy as np
    keep = np.ones(len(x), bool); a, b = 1.0, 0.0
    for _ in range(5):
        a, b = np.polyfit(x[keep], y[keep], 1); r = np.abs(a * x + b - y)
        keep = r < 3 * np.median(r[keep]) + 1e-6
    return float(a), float(b)


def hatch(img, m, col=(90, 200, 255)):
    import numpy as np
    h, w = m.shape; yy, xx = np.mgrid[0:h, 0:w]; s = m & (((xx + yy) // 4) % 2 == 0)
    img[s] = col
    return img


def labelled(panels, key):
    import numpy as np
    from PIL import Image, ImageDraw
    h, w = panels[0][1].shape[:2]
    out = Image.new("RGB", (w * len(panels), h + 38), "white"); d = ImageDraw.Draw(out)
    for i, (title, a) in enumerate(panels):
        out.paste(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), (i * w, 38)); d.text((i * w + 4, 4), title, fill="black")
    d.text((4, 20), key, fill="black")
    return out


def check(photo, edit, out, name, mask=None, glass=None, render=None, tol=3.0, seg="sam", prompt=None, glass_parts=None):
    import numpy as np
    from PIL import Image
    from scipy import ndimage as ndi
    H, W = photo.shape[:2]
    pL, eL = luma(photo), luma(edit)
    rep = {"photo": name, "size": [W, H], "tol_px": tol, "prompt": prompt}
    warn = []
    region = ndi.binary_dilation(mask, iterations=8) if mask is not None else np.ones((H, W), bool)
    bad = np.zeros((H, W), bool)
    if mask is not None:
        rep["outline"], spans, bad, pe, ee, _ = outline_offset(pL, eL, mask, tol)
        rep["outline_moved"] = spans
        for s in spans:
            warn.append(f"the edit moved or lost the outline over {s['px']} px in box {s['box']} (up to "
                        f"{s['max_offset_px']} px): don't read form there")
        try:
            rep["silhouette"], _ = silhouette(edit, mask, seg)
            if rep["silhouette"]["iou"] < 0.95:
                warn.append(f"silhouette IoU {rep['silhouette']['iou']} against the photo's mask: the edit changed "
                            "the outline; compare outlines in the check sheet before using it")
        except Exception as e:                                   # segmentation is a check, not the product
            rep["silhouette"] = {"error": str(e)[:200]}
    else:
        pe, ee = edges(pL), edges(eL)
        warn.append("no --mask: outline offset and silhouette IoU not checked")
    rep["local_shift"], moved = tile_shifts(pL, eL, region, tol)
    for t in moved:
        warn.append(f"local shift {t['shift_px']} px in tile {t['box']}")
    trust = region.copy() if mask is None else mask.copy()
    trust &= ~ndi.binary_dilation(bad, iterations=int(3 * tol) + 1)
    if glass is not None and glass.any():
        g = glass & (mask if mask is not None else True)
        ch = np.abs(edit - photo).mean(-1)[g]
        rep["glass"] = {"parts": glass_parts, "px": int(g.sum()), "mean_change": round(float(ch.mean()), 3)}
        warn.append(f"glass ({int(g.sum())} px) is marked untrusted: the edit turns transparent parts into opaque "
                    "clay and may redraw their shape")
        trust &= ~ndi.binary_dilation(glass, iterations=2)
    rep["trusted_px"] = int(trust.sum())
    stem = os.path.join(out, name)
    Image.fromarray((trust * 255).astype(np.uint8)).save(stem + "_clay_trust.png")
    P, E = (photo * 255).astype(np.uint8), (edit * 255).astype(np.uint8)
    ov = (np.stack([pL] * 3, -1) * 160).astype(np.uint8)
    ov[pe] = (40, 220, 230); ov[ee] = (235, 40, 40); ov[pe & ee] = (255, 255, 255)
    ov[ndi.binary_dilation(bad, iterations=1)] = (255, 220, 0)
    if glass is not None:
        ov = hatch(ov, glass)
    labelled([("photo", P), ("clay edit", E), ("edge check", ov)],
             "cyan = photo edge, red = edit edge, white = both, yellow = outline the edit moved > tol, "
             "blue hatch = glass (untrusted)").save(stem + "_clay_check.png")
    if render is not None:
        rL = luma(render)
        obj = mask if mask is not None else np.ones((H, W), bool)
        t = trust & obj
        a, b = robust_fit(eL[t], rL[t])
        diff = a * eL + b - rL
        rng = float(np.percentile(rL[t], 98) - np.percentile(rL[t], 2)) or 1.0
        ad = np.abs(diff[t]) / rng
        rep["vs_render"] = {"gain": round(a, 3), "offset": round(b, 3), "median_abs_pct_of_range": round(float(np.median(ad)) * 100, 1),
                            "p90_abs_pct_of_range": round(float(np.percentile(ad, 90)) * 100, 1)}
        s = np.clip(diff / (0.25 * rng), -1, 1)
        dimg = np.full((H, W, 3), 235, np.float32)
        dimg[..., 0] = np.where(s > 0, 235, 235 * (1 + s)); dimg[..., 1] = 235 * (1 - np.abs(s)); dimg[..., 2] = np.where(s < 0, 235, 235 * (1 - s))
        dimg[~obj] = 255
        dimg = hatch(dimg, obj & ~trust, (150, 150, 150))
        labelled([("photo", P), ("clay photo", E), ("clay render", (render * 255)), ("difference", dimg)],
                 "red = clay photo brighter than the render, blue = darker (full colour = 25 % of the render's range), "
                 "grey hatch = untrusted (glass, moved outline)").save(stem + "_clay_vs_render.png")
    rep["warnings"] = warn
    json.dump(rep, open(stem + "_clay.json", "w"), indent=1)
    for w in warn:
        print("WARNING:", w)
    o = rep.get("outline", {})
    print(f"{name}: outline offset median {o.get('median_px')} px, p95 {o.get('p95_px')} px; silhouette IoU "
          f"{rep.get('silhouette', {}).get('iou')}; local shift median {rep['local_shift'].get('median_px')} px over "
          f"{rep['local_shift']['tiles']} tiles" + (f"; vs render median |diff| {rep['vs_render']['median_abs_pct_of_range']} % "
                                                  "of range" if render is not None else ""))
    print(f"wrote {stem}_clay.png, _clay_check.png, _clay_trust.png, _clay.json" + (", _clay_vs_render.png" if render is not None else ""))
    return rep


def mock_edit(photo, shift_box=None, shift=(0, 0)):
    """Local stand-in for the call: the photo's brightness blurred, optionally one box shifted."""
    import numpy as np
    from scipy import ndimage as ndi
    g = ndi.gaussian_filter(luma(photo), 1.5)
    e = np.stack([g] * 3, -1)
    if shift_box:
        x0, y0, x1, y1 = shift_box
        e[y0:y1, x0:x1] = np.roll(np.roll(e, shift[1], 0), shift[0], 1)[y0:y1, x0:x1]
    return e


def self_test(out):
    """A striped sphere on a plane, with a glass disc; mocked edits with and without a moved outline."""
    import numpy as np
    H, W = 240, 320; y, x = np.mgrid[0:H, 0:W]; r2 = ((x - 160) ** 2 + (y - 120) ** 2) / 80.0 ** 2
    sph = r2 < 1
    shade = np.where(sph, 0.35 + 0.6 * np.sqrt(np.clip(1 - r2, 0, 1)), 0.08 + 0.0005 * y)
    paint = np.where(sph & ((x // 16) % 2 == 0), 0.5, 1.0)          # stripes the clay edit must not keep
    photo = np.stack([shade * paint, shade, shade * paint * 0.9], -1).astype(np.float32)
    glass = ((x - 160) ** 2 + (y - 80) ** 2) < 20 ** 2
    os.makedirs(out, exist_ok=True)
    good = check(photo, mock_edit(photo), out, "selftest_good", mask=sph, glass=glass, render=np.stack([shade] * 3, -1),
                 seg="threshold", prompt="(mock)")
    assert good["outline"]["p95_px"] <= 2 and not good["outline_moved"], good["outline"]
    assert good["silhouette"]["iou"] > 0.9, good["silhouette"]
    assert good["glass"]["px"] > 1000 and good["vs_render"]["median_abs_pct_of_range"] < 25   # the mock keeps the stripes
    bad = check(photo, mock_edit(photo, (200, 60, 260, 180), (9, 0)), out, "selftest_moved", mask=sph, seg="threshold",
                prompt="(mock)")
    hit = [s for s in bad["outline_moved"] if s["box"][0] >= 190 and s["box"][2] <= 270]
    assert hit, f"the moved right-hand outline was not flagged: {bad['outline_moved']}"
    print("self-test OK")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("photo", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--mask", help="the photo's silhouette (white = object), e.g. from photo_mask.py")
    ap.add_argument("--glass", help="mask of transparent parts (white = glass), same size as the photo")
    ap.add_argument("--exr", help="the aligned render's EXR (Cryptomatte), to take the glass from --glass-parts")
    ap.add_argument("--glass-parts", help="comma-separated part-name prefixes of the transparent parts in --exr")
    ap.add_argument("--clay-render", help="clay render of the model from the photo's solved camera, under the fitted light")
    ap.add_argument("--object", default="object", help="what the photo shows, one or two words (default: object)")
    ap.add_argument("--tol", type=float, default=3.0, help="px an edge may move before it is reported (the camera error)")
    ap.add_argument("--edited", help="an existing clay edit of this photo: check it, make no call")
    ap.add_argument("--seg", choices=["sam", "threshold"], default="sam", help="how the edit is segmented for the IoU")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test(a.out or "photo_clay_selftest")
    if not (a.photo and a.out):
        ap.error("PHOTO and --out are required (or --self-test)")
    import numpy as np
    from PIL import Image
    os.makedirs(a.out, exist_ok=True)
    pim = Image.open(a.photo).convert("RGB"); size = pim.size
    photo = np.asarray(pim, np.float32) / 255.0
    name = os.path.splitext(os.path.basename(a.photo))[0]
    prompt = PROMPT.format(obj=a.object)
    if a.edited:
        edit = load_rgb(a.edited, size)
    else:
        import depth_estimate as de
        edit = np.clip(de._NanoBanana3().edit(pim, prompt, label="clay"), 0, 1)
    Image.fromarray((edit * 255 + 0.5).astype(np.uint8)).save(os.path.join(a.out, name + "_clay.png"))
    mask = load_mask(a.mask, size) if a.mask else None
    glass, parts = None, None
    if a.glass:
        glass = load_mask(a.glass, size)
    elif a.exr and a.glass_parts:
        glass, parts = glass_from_exr(a.exr, a.glass_parts.split(","), size)
    render = load_rgb(a.clay_render, size) if a.clay_render else None
    check(photo, edit, a.out, name, mask, glass, render, a.tol, a.seg, prompt, parts)


if __name__ == "__main__":
    main()

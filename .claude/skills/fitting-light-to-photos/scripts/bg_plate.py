#!/usr/bin/env python3
"""Put the photo's sky behind a render: a flat plate of the photo's sky colour, with the render's
anti-aliased edge pixels unmixed from the render's own sky and remixed with the photo's.

    python3 bg_plate.py --render r.png --exr r.exr --photo p_aligned.png --out r_plate.png
    python3 bg_plate.py ... --photo-mask p_mask.png     # sky = photo pixels outside its mask
    python3 bg_plate.py ... --sky 161,180,205           # or give the sky colour (sRGB 0-255)

Why: at the exposure metered for a sunlit object, a renderer's sky can come out near black, so a
dark underside merges with it and every edge between object and sky has another contrast than in
the photo. The plate gives the render the photo's background, so blends, edge maps and masks
(matching-reference-photos camera.md and methods.md) compare the object and not the sky.

How (render, EXR and photo must be the same size and pixel-aligned; the EXR is the render's own
Jolteon --exr, or one warped with warp_exr.py, so its Cryptomatte coverage marks the object):
  - photo sky S_p: median of the photo outside its mask (--photo-mask), or outside the render's
    object grown by 8 px; or --sky.
  - pixels farther than --ring px (default 2) outside the object: set to S_p.
  - pixels within --ring px of the object's edge (both sides): each is a mix C = a*O + (1-a)*S_r
    of the object O (nearest object pixel more than --ring px inside) and the render's sky S_r
    (nearest sky pixel more than --ring px outside). a is solved per pixel and the pixel becomes
    C + (1-a)*(S_p - S_r): the object's share is kept, only the sky's share changes.
  - object pixels farther inside: unchanged.
The mix is solved on the 8-bit display values, not in linear light. Render with bloom=0: bloom
spreads the sky into the object, and no plate can take it out again.

Measured on a test object rendered over a dark sky and checked against the same object's
transparent render composited on a flat sky (480x360), mean 8-bit error against that truth:
                         raw render  bg_ev=5  bg_ev=6  plate
  anti-aliased edge px      43.1      26.7     33.8    14.9   (273 px; plate p95 36)
  2-px band at the edge     93.2      63.9     47.3     8.8
  sky                      189       131       96       0
  object interior            0         0        0       0
(bg_ev alone cannot match: it only lifts the render's own sky, which differs from the photo's in
colour, and its edges stay mixed with the old sky.)

Needs numpy, pillow, scipy. Self-test: bg_plate.py --self-test
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# depth_compare (EXR reader) and quadrants live in the matching-reference-photos skill
SHARED = os.path.normpath(os.path.join(HERE, "..", "..", "matching-reference-photos", "scripts"))
sys.path.insert(1, SHARED)


def plate(C, obj, S_p, ring=2):
    """C: HxWx3 float render (0-255), obj: HxW bool object mask, S_p: (3,) photo sky. -> HxWx3 float."""
    import numpy as np
    from scipy import ndimage as ndi
    inner = ndi.binary_erosion(obj, iterations=ring)
    outer = ~ndi.binary_dilation(obj, iterations=ring)
    band = ~inner & ~outer
    out = C.copy()
    out[outer] = S_p
    if not band.any():
        return out
    # nearest far-sky and nearest deep-object pixel for every band pixel
    if outer.any():
        _, (sy, sx) = ndi.distance_transform_edt(~outer, return_indices=True)
        S_r = C[sy, sx]
    else:
        S_r = np.broadcast_to(np.asarray(S_p, float), C.shape)
    src = inner if inner.any() else obj
    _, (oy, ox) = ndi.distance_transform_edt(~src, return_indices=True)
    O = C[oy, ox]
    b = band
    d = O[b] - S_r[b]
    n2 = (d * d).sum(1)
    a = np.where(n2 > 9.0, ((C[b] - S_r[b]) * d).sum(1) / np.maximum(n2, 1e-9), obj[b].astype(float))
    a = np.clip(a, 0.0, 1.0)
    out[b] = C[b] + (1.0 - a)[:, None] * (np.asarray(S_p, float)[None] - S_r[b])
    return out


def sky_of_photo(P, obj, pmask=None):
    import numpy as np
    from scipy import ndimage as ndi
    sky = ~pmask if pmask is not None else ~ndi.binary_dilation(obj, iterations=8)
    if sky.sum() < 50:
        sys.exit("too few sky pixels in the photo: pass --sky r,g,b")
    return np.median(P[sky], axis=0)


def self_test():
    """A disc with anti-aliased edges over a dark gradient sky; the plate must match the same disc
    composited over a flat light sky."""
    import numpy as np
    H, W, ss = 120, 160, 8
    yy, xx = (np.mgrid[0:H * ss, 0:W * ss] + 0.5) / ss
    cov_hi = ((xx - 80) ** 2 + (yy - 60) ** 2 < 35 ** 2) | ((abs(xx - 80) < 1.2) & (yy < 30))   # disc + thin mast
    alpha = cov_hi.reshape(H, ss, W, ss).mean((1, 3))
    O = np.array([150.0, 150.0, 155.0]); Od = np.array([20.0, 20.0, 22.0])
    yv = np.arange(H)[:, None, None] / H
    objcol = np.where(np.arange(H)[:, None, None] > 60, Od, O) * np.ones((H, W, 3))       # dark lower half
    sky_r = np.array([5.0, 8.0, 20.0]) + yv * np.array([10.0, 12.0, 30.0])                 # dark gradient
    S_p = np.array([170.0, 185.0, 205.0])
    R = alpha[..., None] * objcol + (1 - alpha[..., None]) * sky_r
    T = alpha[..., None] * objcol + (1 - alpha[..., None]) * S_p
    obj = alpha >= 0.5                       # Cryptomatte-like: the id at the pixel centre
    out = plate(R, obj, S_p)
    e_raw, e = np.abs(R - T).max(2), np.abs(out - T).max(2)
    edge = (alpha > 0) & (alpha < 1)
    print(f"edge px {edge.sum()}: error vs truth raw mean {e_raw[edge].mean():.1f} max {e_raw[edge].max():.0f}; "
          f"plate mean {e[edge].mean():.1f} max {e[edge].max():.0f}; sky px max error {e[alpha == 0].max():.1f}")
    from scipy import ndimage as ndi
    far = ~ndi.binary_dilation(obj, iterations=2)
    print(f"sky beyond the ring: max error {e[far].max():.1f}; object inside: max error {e[alpha == 1].max():.1f}")
    ok = e[edge].mean() < 0.1 * e_raw[edge].mean() and e[edge].max() <= 5 and e[far].max() < 1e-6 and e[alpha == 1].max() <= 5
    print("self-test", "OK" if ok else "FAILED")
    sys.exit(0 if ok else 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--render"); ap.add_argument("--exr"); ap.add_argument("--photo")
    ap.add_argument("--photo-mask"); ap.add_argument("--sky", help="r,g,b (sRGB 0-255) instead of the photo's median")
    ap.add_argument("--ring", type=int, default=2, help="px on each side of the edge that are unmixed")
    ap.add_argument("--exclude", default="", help="Cryptomatte names (prefixes) that are not the object: set,floor")
    ap.add_argument("--out"); ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    try:
        import numpy as np
        from PIL import Image
        import scipy  # noqa: F401
    except ImportError:
        sys.exit("needs numpy, pillow and scipy: python3 -m venv .venv && .venv/bin/pip install numpy pillow scipy")
    if a.self_test:
        self_test()
    if not (a.render and a.exr and a.out and (a.photo or a.sky)):
        ap.error("--render, --exr, --out and --photo (or --sky) are required")
    from depth_compare import read_exr, object_mask
    ch, hdr = read_exr(a.exr)
    obj = object_mask(ch, hdr, [x for x in a.exclude.split(",") if x])
    R = np.asarray(Image.open(a.render).convert("RGB"), float)
    if R.shape[:2] != obj.shape:
        sys.exit(f"render {R.shape[1::-1]} and EXR {obj.shape[::-1]} must be the same size")
    if a.sky:
        S_p = np.array([float(v) for v in a.sky.split(",")])
    else:
        P = np.asarray(Image.open(a.photo).convert("RGB"), float)
        if P.shape != R.shape:
            sys.exit(f"photo {P.shape[1::-1]} and render {R.shape[1::-1]} must be the same size and aligned")
        pm = np.asarray(Image.open(a.photo_mask).convert("L")) > 127 if a.photo_mask else None
        S_p = sky_of_photo(P, obj, pm)
    out = plate(R, obj, S_p, a.ring)
    Image.fromarray(np.clip(np.round(out), 0, 255).astype(np.uint8)).save(a.out)
    print(f"photo sky {S_p.round(1).tolist()}; render sky median {np.median(R[~obj], 0).round(1).tolist()}; wrote {a.out}")


if __name__ == "__main__":
    main()

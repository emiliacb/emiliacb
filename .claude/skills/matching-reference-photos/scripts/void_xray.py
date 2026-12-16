#!/usr/bin/env python3
"""X-ray of the negative spaces from one camera: where each void solid shows through its opening
and where it runs on hidden inside the body.

    python3 void_xray.py --render r.png --exr r.exr --void-png v.png --void-exr v.exr --out xray.png

r.png / r.exr: the comparison render of the model (the body, voids cut out) with Jolteon --exr.
v.png / v.exr: the same .jolt and camera with the import swapped for the voids-only GLB variant
(each void a closed solid named void_<name>, voids.md, 4f); a few spp is enough for the EXR.
Both EXRs come from the same camera: the same .jolt with only the import swapped. A voids EXR
rendered at another res= of the same aspect is resampled (nearest) to the body EXR's size; if you
warp onto a photo, warp both with warp_exr.py.

The void must be the cutter intersected with the uncut body (voids.md, 4f). A void that sticks out
of the skin is drawn as opening wherever it sticks out: on a test duct whose cutter ran 0.15 m out
of the front face, the opening grew from 2052 to 3112 px. Check the "voids alone" panel: the void
must end at the body's surface.

Per void, from the two depths: where the void's front surface is nearer than the body's surface,
the camera looks into the opening (solid colour, outlined); where it is farther, the void is
hidden behind the skin (light hatching). Writes xray.png: render with the x-ray | the voids
alone, shaded, each with a colour key, and prints the opening and hidden pixel counts per void.
The opening outline drawn here is the one part_masks.py compares with the photo (--parts void_...).
Needs numpy and pillow. Self-test: void_xray.py --self-test
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
COLS = [(230, 40, 170), (30, 170, 230), (250, 200, 20), (60, 200, 90), (240, 110, 30), (150, 90, 230)]


def masks(ch, hdr, prefix):
    import numpy as np
    keys = [k for k in hdr if k.endswith("/manifest")]
    man = json.loads(hdr[keys[0]][1].decode()) if keys else {}
    idf, cov = ch["CryptoObject00.R"], ch["CryptoObject00.G"]
    return {n: (idf == np.uint32(int(h, 16)).view(np.float32)) & (cov > 0.5) for n, h in man.items() if n.lower().startswith(prefix)}


def match_size(vch, shape, vexr, exr):
    """Nearest-neighbour resample of every channel of the voids EXR to the body EXR's size, when
    both have the same aspect (the same camera rendered at another res=). Ids stay exact."""
    import numpy as np
    h0, w0 = vch["Z"].shape; H, W = shape
    if abs(w0 / h0 - W / H) > 0.005 * (W / H):
        sys.exit(f"{vexr} is {w0}x{h0} and {exr} {W}x{H}: not the same aspect, so not the same camera. "
                 "Render both from the same .jolt (only the import swapped), or warp both with warp_exr.py")
    iy = np.minimum(((np.arange(H) + 0.5) * h0 / H).astype(int), h0 - 1)
    ix = np.minimum(((np.arange(W) + 0.5) * w0 / W).astype(int), w0 - 1)
    print(f"note: {vexr} ({w0}x{h0}) resampled to {W}x{H} (nearest) to match {exr}")
    return {k: v[iy][:, ix] for k, v in vch.items()}


def classify(z_body, body_hit, z_void, void_m, eps):
    """opening: the void's front is nearer than what the camera sees of the body (or the body is
    not hit there); hidden: the void lies behind the body's surface."""
    opening = void_m & (~body_hit | (z_void < z_body - eps))
    return opening, void_m & ~opening


def outline(m):
    e = m.copy(); e[1:] &= m[:-1]; e[:-1] &= m[1:]; e[:, 1:] &= m[:, :-1]; e[:, :-1] &= m[:, 1:]
    return m & ~e


def run(render, exr, vpng, vexr, out, prefix="void_", eps_frac=1e-3):
    import numpy as np
    from PIL import Image, ImageDraw
    from depth_compare import read_exr, require_crypto
    ch, hdr = read_exr(exr); vch, vhdr = read_exr(vexr)
    for c, h, pth in ((ch, hdr, exr), (vch, vhdr, vexr)):
        require_crypto(c, h, pth)
    if ch["Z"].shape != vch["Z"].shape:
        vch = match_size(vch, ch["Z"].shape, vexr, exr)
    vm = masks(vch, vhdr, prefix)
    if not vm:
        sys.exit(f"no Cryptomatte name starting with '{prefix}' in {vexr}: render the voids-only GLB variant")
    body_hit = ch["CryptoObject00.G"] > 0.5
    zb, zv = ch["Z"], vch["Z"]
    eps = eps_frac * float(np.median(zv[np.any(list(vm.values()), 0)]))
    a = np.asarray(Image.open(render).convert("RGB")).astype(float)
    if a.shape[:2] != zb.shape:
        sys.exit(f"{render} {a.shape[1::-1]} and {exr} {zb.shape[::-1]} differ in size")
    yy, xx = np.mgrid[0:zb.shape[0], 0:zb.shape[1]]; hatch = ((xx + yy) // 3) % 3 == 0
    rows = []
    for k, (name, m) in enumerate(sorted(vm.items())):
        c = np.array(COLS[k % len(COLS)], float)
        op, hid = classify(zb, body_hit, zv, m, eps)
        a[op] = 0.35 * a[op] + 0.65 * c
        h = hid & hatch; a[h] = 0.5 * a[h] + 0.5 * c
        a[outline(op)] = c * 0.6
        rows.append((name, int(op.sum()), int(hid.sum()), tuple(int(v) for v in c)))
    left = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    right = Image.open(vpng).convert("RGB").resize(left.size)
    W, H = left.width, left.height
    sheet = Image.new("RGB", (2 * W + 8, H + 22 + 16 * len(rows)), "white"); sheet.paste(left, (0, 22)); sheet.paste(right, (W + 8, 22))
    dr = ImageDraw.Draw(sheet)
    dr.text((4, 4), "x-ray: solid = the void seen through its opening, hatched = the void hidden inside the body", fill="black")
    dr.text((W + 12, 4), "the void solids alone, same camera", fill="black")
    for i, (name, n_op, n_hid, c) in enumerate(rows):
        dr.rectangle([4, H + 26 + 16 * i, 14, H + 36 + 16 * i], fill=c)
        dr.text((20, H + 24 + 16 * i), f"{name}: opening {n_op} px, hidden {n_hid} px", fill="black")
        print(f"{name}: opening {n_op} px, hidden {n_hid} px")
    sheet.save(out)
    print(f"wrote {out}")
    return rows


def self_test():
    """Two synthetic depth maps: a void whose front is nearer than the body in its left half."""
    import numpy as np
    z_body = np.full((10, 20), 5.0); hit = np.ones((10, 20), bool)
    z_void = np.full((10, 20), 6.0); z_void[:, :10] = 4.0
    m = np.zeros((10, 20), bool); m[2:8, 4:16] = True
    op, hid = classify(z_body, hit, z_void, m, 0.01)
    assert op[:, :10].sum() == 36 and hid[:, 10:].sum() == 36 and not (op & hid).any()
    small = {"Z": z_void[::2, ::2].copy(), "CryptoObject00.R": m[::2, ::2].astype(np.float32)}
    big = match_size(small, (10, 20), "voids.exr", "body.exr")
    assert big["Z"].shape == (10, 20) and set(np.unique(big["CryptoObject00.R"])) <= {0.0, 1.0}
    assert (big["Z"][:, :10] == 4.0).all() and (big["Z"][:, 10:] == 6.0).all()
    print("self-test OK")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--render"); ap.add_argument("--exr"); ap.add_argument("--void-png"); ap.add_argument("--void-exr")
    ap.add_argument("--prefix", default="void_", help="name prefix of the void solids")
    ap.add_argument("--out"); ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    try:
        import numpy  # noqa: F401
        import PIL  # noqa: F401
    except ImportError:
        sys.exit("needs numpy and pillow")
    if a.self_test:
        return self_test()
    if not all((a.render, a.exr, a.void_png, a.void_exr, a.out)):
        ap.error("--render, --exr, --void-png, --void-exr and --out are required (or --self-test)")
    run(a.render, a.exr, a.void_png, a.void_exr, a.out, a.prefix.lower())


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Compare the FORM in a photo with the form of the model, through estimated depth.

Inputs must be pixel-aligned: a photo aligned with its solved camera (camera.md, 4a) and the render of the
model from its solved camera (same size, same roll/crop), plus that render's EXR (Jolteon
`--exr`, which carries the true Z and Cryptomatte IDs).

What it does, on the window --box (a critical part):
  1. picks the input framing on the RENDER, whose true depth is known: the whole frame, the
     window with one window of context around it, or the window alone. Each is estimated, cut
     to the window and scored against true Z; the framing with the lowest error is then used
     for the photo too (same framing, same model). Measured: a small part needs the whole
     frame (a tight crop doubles its error), a large one can do better cropped, so it is chosen
     per window, never assumed (see "Preparing the input" in depth_estimate.py);
  2. fits both to the render's TRUE Z (robust, affine in inverse depth) -> metres;
  3. measures the error floor: estimated render depth vs true render depth. Differences below
     it are the estimator's own error, not a shape difference;
  4. maps photo-estimate minus render-estimate and keeps only what is above the floor.

Outputs in --out: sheet.png (rows: photo estimate, render estimate, render true Z; columns:
image, shaded relief, iso-depth contours) + diff.png (significant differences over the photo:
red = the real surface is closer to the camera than the model, blue = farther) + report.json.
--photo-mask (photo_mask.py): where the model covers background in the photo (sky, ground), a
depth difference means nothing. Those pixels are left out of the photo's fit and of the
differences, and drawn yellow in diff.png: an outline difference, to read in the masks.

Usage (same environment as depth_estimate.py):
    python depth_compare.py --photo p.png --render r.png --exr r.exr --vfov 12.5 \
        --box 700,180,1320,640 --exclude set,floor --out cmp/part_x
--vfov: the render camera's vertical field of view in degrees (only shapes the relief).
"""
import argparse
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import depth_estimate as de  # noqa: E402
from depth_estimate import _check_deps, estimate  # noqa: E402


def read_exr(path):
    """Uncompressed scanline OpenEXR (Jolteon --exr) -> (channels dict, header dict)."""
    import numpy as np
    d = open(path, "rb").read()
    if d[:4] != b"v/1\x01":
        sys.exit(f"{path}: not an OpenEXR file")
    p, hdr = 8, {}
    while d[p] != 0:
        e = d.index(b"\0", p); name = d[p:e].decode(); p = e + 1
        e = d.index(b"\0", p); typ = d[p:e].decode(); p = e + 1
        sz = struct.unpack_from("<i", d, p)[0]; p += 4
        hdr[name] = (typ, d[p:p + sz]); p += sz
    p += 1
    v = hdr["channels"][1]; chans, q = [], 0
    while v[q] != 0:
        e = v.index(b"\0", q); n = v[q:e].decode(); q = e + 1
        chans.append((n, struct.unpack_from("<i", v, q)[0])); q += 16
    if hdr["compression"][1][0] != 0:
        sys.exit(f"{path}: compressed EXR; Jolteon --exr and warp_exr.py write uncompressed. " + EXR_HELP)
    x0, y0, x1, y1 = struct.unpack("<4i", hdr["dataWindow"][1]); W, H = x1 - x0 + 1, y1 - y0 + 1
    out = {n: np.zeros((H, W), np.float32) for n, _ in chans}
    for o in struct.unpack_from(f"<{H}Q", d, p):
        y = struct.unpack_from("<i", d, o)[0]; q = o + 8
        for n, pt in chans:
            if pt == 1:
                a = np.frombuffer(d, np.float16, W, q).astype(np.float32); q += 2 * W
            elif pt == 2:
                a = np.frombuffer(d, np.float32, W, q); q += 4 * W
            else:
                a = np.frombuffer(d, np.uint32, W, q).astype(np.float32); q += 4 * W
            out[n][y - y0] = a
    return out, hdr


EXR_HELP = ("Use the EXR exactly as Jolteon --exr wrote it, or one made from it with warp_exr.py: "
            "any other tool that resamples, crops or re-saves an EXR (an image library, a bilinear warp, "
            "a compressed or half-float copy) drops or blends the Cryptomatte ids and their manifest.")


def manifest_ids(hdr):
    """{name: id} from the Cryptomatte manifest, each id as the float32 the CryptoObject pixels hold.
    Jolteon's manifest lists the raw name hash, but its pixels hold the hash with the Cryptomatte fix
    applied (bit 23 flipped when the float exponent would be 0 or 255): measured on a render of 1000
    instances, the 8 names whose hash had such an exponent were missing from a plain lookup. The fix
    is a no-op on a hash that already has a valid exponent, so this also reads a corrected manifest."""
    import numpy as np
    keys = [k for k in hdr if k.endswith("/manifest")]
    if not keys:
        return {}
    out = {}
    for name, h in json.loads(hdr[keys[0]][1].decode()).items():
        v = int(h, 16)
        if (v >> 23) & 0xFF in (0, 0xFF):
            v ^= 1 << 23
        out[name] = np.uint32(v).view(np.float32)
    return out


def require_crypto(ch, hdr, path):
    """Exit with a clear message unless the EXR still holds Cryptomatte ids, coverage and manifest."""
    missing = [k for k in ("CryptoObject00.R", "CryptoObject00.G", "Z") if k not in ch]
    if not any(k.endswith("/manifest") for k in hdr):
        missing.append("cryptomatte manifest")
    if missing:
        sys.exit(f"{path}: no {', '.join(missing)}. " + EXR_HELP)
    if hdr["channels"][1].find(b"CryptoObject00.R\0") >= 0:
        v = hdr["channels"][1]; q = v.find(b"CryptoObject00.R\0") + len("CryptoObject00.R") + 1
        if struct.unpack_from("<i", v, q)[0] != 2:
            sys.exit(f"{path}: the Cryptomatte ids are not 32-bit float, so they no longer match the manifest. " + EXR_HELP)


def object_mask(ch, hdr, exclude):
    """True where the rank-0 Cryptomatte object is not in `exclude` (names, case-insensitive prefixes)."""
    if "CryptoObject00.R" not in ch:
        sys.exit("the EXR has no Cryptomatte ids. " + EXR_HELP)
    idf = ch["CryptoObject00.R"]
    m = ch["CryptoObject00.G"] > 0
    if not exclude:
        return m
    for name, v in manifest_ids(hdr).items():
        if any(name.lower().startswith(x.lower()) for x in exclude):
            m &= idf != v
    return m


def box_blur(a, k):
    import numpy as np
    c = np.cumsum(np.cumsum(np.pad(a, ((k + 1, k), (k + 1, k)), mode="edge"), 0), 1)
    return (c[2 * k + 1:, 2 * k + 1:] - c[:-2 * k - 1, 2 * k + 1:] - c[2 * k + 1:, :-2 * k - 1] + c[:-2 * k - 1, :-2 * k - 1]) / (2 * k + 1) ** 2


def erode(m, k):
    import numpy as np
    from numpy.lib.stride_tricks import sliding_window_view as sw
    return sw(np.pad(m, k), (2 * k + 1, 2 * k + 1)).min(axis=(2, 3)).astype(bool)


def fit_to(inv, z_true, m):
    """Robust fit 1/z = a*inv + b on mask m; returns metres."""
    import numpy as np
    x, y = inv[m], 1.0 / z_true[m]; keep = np.ones_like(x, bool)
    for _ in range(6):
        a, b = np.polyfit(x[keep], y[keep], 1); r = a * x + b - y
        keep = np.abs(r) < 3 * np.median(np.abs(r[keep])) + 1e-12
    return 1.0 / np.clip(a * inv + b, 1e-9, None)


def views(z, m, f, cx, cy, img):
    """(relief, contours) images for depth z on mask m."""
    import numpy as np
    from PIL import Image
    zz = np.where(m, z, np.nanmedian(z[m])); zz = box_blur(zz, 1)
    h, w = z.shape; u, v = np.meshgrid(np.arange(w) - cx, np.arange(h) - cy)
    P = np.stack([u * zz / f, v * zz / f, zz], -1)
    n = np.cross(np.gradient(P, axis=1), np.gradient(P, axis=0)); n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-12
    n[n[..., 2] > 0] *= -1
    L = np.array([-0.5, -0.6, -0.62]); L /= np.linalg.norm(L)
    s = np.clip((n * L).sum(-1), 0, 1) ** 0.8; s[~m] = 0.12
    relief = Image.fromarray((s * 255).astype(np.uint8)).convert("RGB")
    lo, hi = np.percentile(z[m], [1, 99]); band = np.floor((zz - lo) / max((hi - lo) / 25, 1e-9))
    edge = ((np.abs(np.gradient(band)[0]) + np.abs(np.gradient(band)[1])) > 0) & m
    base = np.asarray(img.convert("L"), float) * 0.6; c = np.stack([base] * 3, -1); c[edge] = [255, 220, 0]
    return relief, Image.fromarray(c.astype(np.uint8))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--photo", required=True); ap.add_argument("--render", required=True)
    ap.add_argument("--exr", required=True); ap.add_argument("--vfov", type=float, required=True)
    ap.add_argument("--box", help="x0,y0,x1,y1 in the full image (default: whole image)")
    ap.add_argument("--exclude", default="", help="Cryptomatte names (prefixes) that are not the object: set,floor")
    ap.add_argument("--min-width", type=int, default=1000, help="upscale the window to at least this width (display only)")
    ap.add_argument("--photo-mask", help="photo silhouette PNG from photo_mask.py (white = object)")
    ap.add_argument("--non-commercial", action="store_true", help="use depth_estimate.py's non-commercial model (licence printed)")
    ap.add_argument("--cache", help="folder for whole-frame estimates (default: <out>/../.depth_cache)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    _check_deps()
    de.use_model(de.NC_MODEL if a.non_commercial else None, a.non_commercial)
    import numpy as np
    from PIL import Image, ImageDraw

    photo, render = Image.open(a.photo).convert("RGB"), Image.open(a.render).convert("RGB")
    ch, hdr = read_exr(a.exr); Z = ch["Z"].astype(float)
    if not (photo.size == render.size == (Z.shape[1], Z.shape[0])):
        sys.exit(f"photo {photo.size}, render {render.size} and EXR {Z.shape[::-1]} must be the same size and pixel-aligned")
    W, H = photo.size
    obj = object_mask(ch, hdr, [x for x in a.exclude.split(",") if x]) & np.isfinite(Z) & (Z > 0)
    x0, y0, x1, y1 = map(int, a.box.split(",")) if a.box else (0, 0, W, H)
    cache = a.cache or os.path.join(os.path.dirname(os.path.abspath(a.out)), ".depth_cache")
    os.makedirs(cache, exist_ok=True)

    def whole_frame(path, img):
        """Estimate on the whole aligned frame once; reuse it for every --box."""
        st = os.stat(path); tag = "".join(ch_ if ch_.isalnum() else "_" for ch_ in de.MODEL)
        key = os.path.join(cache, f"{os.path.basename(path)}.{st.st_size}.{int(st.st_mtime)}.{tag}.npy")
        if not os.path.exists(key):
            np.save(key, estimate(img))
        return np.load(key)

    s = max(1.0, a.min_width / (x1 - x0)); size = (round((x1 - x0) * s), round((y1 - y0) * s))
    P = photo.crop((x0, y0, x1, y1)).resize(size, Image.LANCZOS)
    R = render.crop((x0, y0, x1, y1)).resize(size, Image.LANCZOS)
    up = lambda arr, res: np.asarray(Image.fromarray(arr[y0:y1, x0:x1].astype(np.float32)).resize(size, res), float)
    zt = up(Z, Image.NEAREST)
    m = np.asarray(Image.fromarray(obj[y0:y1, x0:x1].astype(np.uint8) * 255).resize(size, Image.NEAREST)) > 0
    me = erode(m, 4)
    pmw = np.ones_like(m)
    if a.photo_mask:
        pm = Image.open(a.photo_mask).convert("L")
        if pm.size != (W, H):
            sys.exit(f"--photo-mask {pm.size} must be the photo's size {(W, H)}")
        pmw = np.asarray(pm.crop((x0, y0, x1, y1)).resize(size, Image.NEAREST)) > 127
    if me.sum() < 500:
        sys.exit("too few object pixels in the window: check --box and --exclude")
    f = (H / 2) / np.tan(np.radians(a.vfov) / 2) * s
    cx, cy = (W / 2 - x0) * s, (H / 2 - y0) * s

    bw, bh = x1 - x0, y1 - y0
    framings = {"whole": (0, 0, W, H),
                "context": (max(0, x0 - bw), max(0, y0 - bh), min(W, x1 + bw), min(H, y1 + bh)),
                "window": (x0, y0, x1, y1)}

    def est(path, img, name):
        fx0, fy0, fx1, fy1 = framings[name]
        if name == "whole":
            inv = whole_frame(path, img)
        else:
            inv = np.full((H, W), np.nan, np.float32); inv[fy0:fy1, fx0:fx1] = estimate(img.crop(framings[name]))
        return up(inv, Image.BICUBIC)

    tried = {}
    for name in dict.fromkeys(framings):          # skip duplicates when the window is the frame
        if name != "whole" and framings[name] == framings["whole"]:
            continue
        zr_ = fit_to(est(a.render, render, name), zt, me)
        tried[name] = (float(np.median(np.abs(zr_ - zt)[me])), zr_)
    framing = min(tried, key=lambda k: tried[k][0]); zr = tried[framing][1]
    mp = me & pmw if (me & pmw).sum() >= 500 else me      # fit the photo only where it shows the object
    zp = fit_to(est(a.photo, photo, framing), zt, mp)
    ext = float(np.ptp(zt[me]))
    floor_map = box_blur(np.where(me, np.abs(zr - zt), 0), 15) / np.maximum(box_blur(me.astype(float), 15), 1e-6)
    floor_p90 = float(np.percentile(np.abs(zr - zt)[me], 90))
    D = zp - zr                                     # >0: real surface farther than the model
    sig = mp & (np.abs(D) > np.maximum(1.5 * floor_map, floor_p90))
    outline = me & ~pmw                             # model over photo background: not a depth difference

    os.makedirs(a.out, exist_ok=True)
    rows = [("PHOTO (estimated depth)", P, zp), ("RENDER (estimated depth)", R, zr), ("RENDER (true Z)", R, zt)]
    tw, th = size; sheet = Image.new("RGB", (3 * tw, 3 * (th + 24)), "white"); dr = ImageDraw.Draw(sheet)
    for i, (lab, img, z) in enumerate(rows):
        rel, con = views(z, m, f, cx, cy, img); y = i * (th + 24)
        for j, t in enumerate((img, rel, con)):
            sheet.paste(t, (j * tw, y + 24))
        dr.text((6, y + 6), f"{lab} | {de.MODEL}", fill="black")
    sheet.save(os.path.join(a.out, "sheet.png"))
    g = np.asarray(P.convert("L"), float) * 0.7; c = np.stack([g] * 3, -1)
    c[sig & (D < 0)] = [230, 40, 40]; c[sig & (D > 0)] = [40, 90, 230]; c[outline] = [235, 200, 0]
    dimg = Image.fromarray(c.astype(np.uint8)); key = Image.new("RGB", (dimg.width, dimg.height + 20), "white")
    key.paste(dimg, (0, 20))
    ImageDraw.Draw(key).text((4, 4), "red = real surface closer to camera than model, blue = farther"
                             + (", yellow = model over photo background (outline)" if a.photo_mask else ""), fill="black")
    key.save(os.path.join(a.out, "diff.png"))
    rep = dict(model=de.MODEL, box=[x0, y0, x1, y1], framing=framing,
               floor_median_m_by_framing={k: v[0] for k, v in tried.items()}, object_depth_range_m=ext,
               floor_median_m=float(np.median(np.abs(zr - zt)[me])), floor_p90_m=floor_p90,
               floor_p90_pct_of_range=100 * floor_p90 / ext,
               significant_pct_of_object=100 * float(sig.sum()) / float(me.sum()),
               model_over_photo_background_pct=100 * float(outline.sum()) / float(me.sum()),
               photo_vs_render_median_m=float(np.median(np.abs(D)[me])))
    json.dump(rep, open(os.path.join(a.out, "report.json"), "w"), indent=1)
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()

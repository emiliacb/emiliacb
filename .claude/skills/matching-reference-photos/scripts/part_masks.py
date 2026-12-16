#!/usr/bin/env python3
"""Per-part masks in the aligned photo, prompted by the render's Cryptomatte: which parts sit
elsewhere in the photo than in the model.

    python3 part_masks.py --photo p.png --exr r.exr --exclude set,floor --out parts/

For each part the render shows with at least --min-px pixels, its Cryptomatte mask gives a
box (+3 px) and one point inside it (the deepest pixel), and SAM 2.1-tiny segments that part in
the photo (all parts in one call). Per part it reports the IoU of the SAM mask with the render's
mask, how far its centroid sits from the render's (px and % of the object's size on screen), the
SAM mask's area over the render's, and SAM's own score. Writes parts/parts.json, prints the table
sorted by offset (largest first) and parts/parts_sheet.png: the photo with each render part's
edge in cyan and SAM's in red. Open the sheet and zoom on each part near the top of the table.

The table is a list of places to look, not a verdict. Measured on 3 aligned photo-render pairs
of one object (camera error 0.2-0.7 % of the length):
  - Works on parts with an edge of their own (a store, a wheel, a cap): one such part matched on
    one photo (IoU 0.94, offset 0.18 %) and stood out on another (IoU 0.22, offset 2.7 %, camera
    error 0.53 %), where the part really sat elsewhere in the model.
  - Fails on surfaces that run on into the body: SAM doesn't stop at the root, so such a part's
    mask was 3-6x the render's and its IoU 0.12-0.29.
  - Fails where paint splits a part: a mask stopped at a paint line (area ratio 1.03, so the
    numbers don't show it: only the sheet does); a glass part took its frame with it.
  - A part behind glass has no mask: the glass is the front-most id on its pixels. Render the
    EXR given here with the glass | camera_visible(false) (only the ids are read). On a test
    render, a part behind a transparent cover then got IoU 0.74, area ratio 1.28, side edges -12
    and +8 px.
  - Two dark hollows side by side, walls of 4 cm and 1 cm between them, back-lit, oblique, with
    the test photo blurred 1.5 and 3 px: each kept its own mask (IoU 0.91-0.98). A merge of
    neighbouring hollows was not reproduced; if one mask covers both, its area ratio shows it.
About 9-11 s per photo for all parts together on CPU.

Openings and hollows (voids.md, 4f): pass the void solid's name to --parts, with the EXR of a
render of the model that has the void solids in place (they fill their holes, so each one's
mask is the whole opening as that camera sees it), or the node__material name of the inside
faces from split_by_material.py (the same outline when nothing sits inside the opening). Run it on
every aligned photo with the same void: a 3D shape that is right gives the right opening in all.
Measured on rendered test "photos" of a duct mouth whose true outline is known:
  - SAM on a hollow segments the dark patch, not the opening: where lit inner walls or a shadowed
    body next to the mouth meet the dark inside, it follows the light, not the rim. With the
    model equal to the truth, IoU 0.61-0.88 and area ratio 0.92-0.98 over 3 views (the edges
    off by up to 7 px): that is the method's own error on an opening, not a shape error.
  - A mouth 12 % narrower and 15 deg less raked gave area ratios 1.19, 1.03 and 1.74 in the
    same 3 views (true 1.26, 1.16, 1.75); IoU barely moved in one view (0.88 -> 0.86). Read the
    area ratio and the edges from every view, and the crop, not one view's IoU.
  - SAM on the model's own render did not predict its error on the photo (area 1.38 on the
    render, 0.01 off on the photo, same view): don't use it as a correction.

Setup: as photo_mask.py (same model, same cache). Self-test: part_masks.py --self-test

Licence: SAM 2.1 code and weights Apache-2.0 (Meta); no non-commercial or military-use clause.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def part_masks(ch, hdr, exclude, min_px, only=None):
    """{name: mask} of the parts the render shows (rank-0 Cryptomatte, coverage > 0.5)."""
    from depth_compare import EXR_HELP, manifest_ids
    man = manifest_ids(hdr)
    if not man or "CryptoObject00.R" not in ch:
        sys.exit("the EXR has no Cryptomatte ids or manifest. " + EXR_HELP)
    idf, cov = ch["CryptoObject00.R"], ch["CryptoObject00.G"]
    out = {}
    for name, v in man.items():
        if any(name.lower().startswith(x.lower()) for x in exclude):
            continue
        if only and not any(name.lower().startswith(x.lower()) for x in only):
            continue
        m = (idf == v) & (cov > 0.5)
        if m.sum() >= min_px:
            out[name] = m
    return out


def segment(photo, parts):
    """SAM 2.1-tiny, one box + one interior point per part, all parts in one call."""
    import numpy as np
    import torch
    from scipy import ndimage as ndi
    import photo_mask as pmk
    from transformers import AutoProcessor, Sam2Model
    if pmk._sam is None:
        dev = "mps" if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available() else "cpu"
        print(f"loading {pmk.SAM_ID} (downloads ~150 MB on first use)", file=sys.stderr)
        pmk._sam = (AutoProcessor.from_pretrained(pmk.SAM_ID), Sam2Model.from_pretrained(pmk.SAM_ID).to(dev).eval(), dev)
    proc, model, dev = pmk._sam
    boxes, pts = [], []
    for m in parts.values():
        yy, xx = np.nonzero(m); dt = ndi.distance_transform_edt(m); iy, ix = np.unravel_index(np.argmax(dt), dt.shape)
        boxes.append([float(xx.min() - 3), float(yy.min() - 3), float(xx.max() + 3), float(yy.max() + 3)]); pts.append([[float(ix), float(iy)]])
    inp = proc(images=photo.convert("RGB"), input_boxes=[boxes], input_points=[pts], input_labels=[[[1] for _ in pts]], return_tensors="pt").to(dev)
    with torch.no_grad():
        out = model(**inp, multimask_output=True)
    masks = proc.post_process_masks(out.pred_masks.cpu(), inp["original_sizes"].cpu())[0].numpy() > 0
    sc = out.iou_scores[0].float().cpu().numpy()
    return [(masks[k][int(np.argmax(sc[k]))], float(sc[k].max())) for k in range(len(boxes))]


def edges(m, mk):
    """How far each side of the photo's mask sits from the render's (photo minus render, px):
    top and bottom (+ = lower in the image), left and right (+ = further right)."""
    import numpy as np
    if not mk.any():
        return None
    def bb(a):
        ys, xs = np.nonzero(a); return ys.min(), ys.max(), xs.min(), xs.max()
    r, p = bb(m), bb(mk)
    return dict(top=int(p[0] - r[0]), bottom=int(p[1] - r[1]), left=int(p[2] - r[2]), right=int(p[3] - r[3]))


def crops(photo, parts, segs, folder):
    """One enlarged crop per part: the photo with the render part's outline (cyan) and the photo
    mask's (red), so the whole shape of the part, or of a hollow, can be compared at once."""
    import numpy as np
    from PIL import Image, ImageDraw
    from scipy import ndimage as ndi
    a0 = np.asarray(photo.convert("RGB"))
    for (name, m), (mk, _) in zip(parts.items(), segs):
        u = m | mk; ys, xs = np.nonzero(u); pad = 12 + int(0.25 * max(np.ptp(xs), np.ptp(ys)))
        box = (max(0, xs.min() - pad), max(0, ys.min() - pad), min(a0.shape[1], xs.max() + pad + 1), min(a0.shape[0], ys.max() + pad + 1))
        sc = max(1, 600 // max(box[2] - box[0], box[3] - box[1]))
        big = lambda arr: np.kron(arr[box[1]:box[3], box[0]:box[2]], np.ones((sc, sc), bool))
        c = np.asarray(Image.fromarray(a0[box[1]:box[3], box[0]:box[2]]).resize(((box[2] - box[0]) * sc, (box[3] - box[1]) * sc), Image.NEAREST)).copy()
        for msk, col in ((big(m), (40, 220, 230)), (big(mk), (235, 40, 40))):
            c[ndi.binary_dilation(msk & ~ndi.binary_erosion(msk), iterations=1)] = col
        im = Image.fromarray(c); out = Image.new("RGB", (im.width, im.height + 20), "white"); out.paste(im, (0, 20))
        ImageDraw.Draw(out).text((4, 4), f"{name}: cyan = render part, red = the same part segmented in the photo  (photo px {box[0]},{box[1]} - {box[2]},{box[3]})", fill="black")
        out.save(os.path.join(folder, f"crop_{name}.png"))


def table(parts, segs, extent):
    import numpy as np
    from scipy import ndimage as ndi
    rows = []
    for (name, m), (mk, score) in zip(parts.items(), segs):
        cy0, cx0 = ndi.center_of_mass(m)
        off = float(np.hypot(*(np.array(ndi.center_of_mass(mk)) - (cy0, cx0)))) if mk.any() else float("nan")
        ed = edges(m, mk)
        rows.append(dict(part=name, render_px=int(m.sum()), sam_px=int(mk.sum()), area_ratio=round(float(mk.sum() / m.sum()), 2), edges_px=ed,
                         IoU=round(float((m & mk).sum() / max((m | mk).sum(), 1)), 3), offset_px=round(off, 1),
                         offset_pct=round(100 * off / extent, 2), sam_score=round(score, 3)))
    return sorted(rows, key=lambda r: -r["offset_pct"] if r["offset_pct"] == r["offset_pct"] else 0)


def sheet(photo, parts, segs):
    import numpy as np
    from PIL import Image, ImageDraw
    from scipy import ndimage as ndi
    a = np.asarray(photo.convert("RGB")).copy()
    for (name, m), (mk, _) in zip(parts.items(), segs):
        for msk, col in ((m, (40, 220, 230)), (mk, (235, 40, 40))):
            a[msk & ~ndi.binary_erosion(msk)] = col
    im = Image.fromarray(a); out = Image.new("RGB", (im.width, im.height + 20), "white"); out.paste(im, (0, 20)); dr = ImageDraw.Draw(out)
    for name, m in parts.items():
        cy, cx = ndi.center_of_mass(m); dr.text((cx, cy + 20), name, fill=(255, 255, 0))
    dr.text((4, 4), "cyan = render part (Cryptomatte), red = SAM mask of that part in the photo", fill="black")
    return out


def self_test():
    import numpy as np
    from PIL import Image
    # Jolteon's manifest lists the raw hash; its pixels hold it with bit 23 flipped when the float
    # exponent would be 0 or 255 (e.g. 000b565c -> 008b565c): both names must get their pixels
    raw = {"plain": 0x3c2569b2, "denormal": 0x000b565c, "nearinf": 0xffdd167d}
    idf = np.zeros((4, 3), np.uint32)
    for i, v in enumerate(raw.values()):
        idf[i] = v ^ (1 << 23) if (v >> 23) & 0xFF in (0, 0xFF) else v
    ch = {"CryptoObject00.R": idf.view(np.float32), "CryptoObject00.G": np.ones((4, 3), np.float32)}
    hdr = {"cryptomatte/x/manifest": ("string", json.dumps({k: f"{v:08x}" for k, v in raw.items()}).encode())}
    got = part_masks(ch, hdr, [], 1)
    assert sorted(got) == sorted(raw) and all(m.sum() == 3 for m in got.values()), {k: int(m.sum()) for k, m in got.items()}
    print("manifest ids with the Cryptomatte exponent fix: OK")
    H, W = 200, 300; y, x = np.mgrid[0:H, 0:W]
    a = ((x - 90) / 50.0) ** 2 + ((y - 100) / 30.0) ** 2 < 1
    b = ((x - 215) / 40.0) ** 2 + ((y - 110) / 40.0) ** 2 < 1
    img = np.full((H, W, 3), 210, np.uint8); img[a] = [50, 60, 70]; img[np.roll(b, 6, axis=0)] = [150, 40, 40]   # b sits 6 px lower in the "photo"
    parts = {"a": a, "b": b}
    try:
        segs = segment(Image.fromarray(img), parts)
    except ImportError as e:
        print(f"SAM not installed ({e}): nothing to test"); return
    rows = {r["part"]: r for r in table(parts, segs, 250.0)}
    print(rows)
    assert rows["a"]["IoU"] > 0.9 and rows["a"]["offset_px"] < 1.5 and abs(rows["b"]["offset_px"] - 6) < 1.5
    print("self-test OK")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--photo"); ap.add_argument("--exr", help="aligned render's EXR (Jolteon --exr, with Cryptomatte)")
    ap.add_argument("--out", help="folder for parts.json and parts_sheet.png")
    ap.add_argument("--exclude", default="", help="Cryptomatte names (prefixes) that are not the object: set,floor")
    ap.add_argument("--parts", help="only these parts (name prefixes, comma-separated)")
    ap.add_argument("--min-px", type=int, default=800, help="skip parts the render shows with fewer pixels")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    try:
        import numpy as np
        from PIL import Image
        import scipy  # noqa: F401
    except ImportError:
        sys.exit("needs numpy, pillow and scipy: see Setup in photo_mask.py")
    if a.self_test:
        return self_test()
    if not (a.photo and a.exr and a.out):
        ap.error("--photo, --exr and --out are required (or --self-test)")
    from depth_compare import read_exr, object_mask
    photo = Image.open(a.photo).convert("RGB"); ch, hdr = read_exr(a.exr)
    if ch["Z"].shape != (photo.height, photo.width):
        sys.exit(f"photo {photo.size} and EXR {ch['Z'].shape[::-1]} must be the same size and aligned (camera.md, 4a)")
    if not np.any(ch["CryptoObject00.R"]):
        sys.exit("this EXR's Cryptomatte ids are all zero. If you warped the render onto the photo, warp the EXR with "
                 "warp_exr.py (nearest neighbour, header and manifest kept)")
    from depth_compare import manifest_ids
    if manifest_ids(hdr):
        known = list(manifest_ids(hdr).values())
        nz = ch["CryptoObject00.R"][ch["CryptoObject00.R"] != 0]
        bad = 1 - float(np.isin(nz, known).mean()) if nz.size else 0.0
        if bad > 0.001:
            print(f"warning: {100 * bad:.1f} % of the Cryptomatte ids are not in the manifest: the EXR was resampled "
                  "(bilinear blends ids at part edges, which shrinks every mask). Warp it with warp_exr.py", file=sys.stderr)
    parts = part_masks(ch, hdr, [x for x in a.exclude.split(",") if x], a.min_px, a.parts.split(",") if a.parts else None)
    if not parts:
        sys.exit("no part has --min-px pixels in the render")
    obj = object_mask(ch, hdr, [x for x in a.exclude.split(",") if x]) & (ch["CryptoObject00.G"] > 0.5)   # whole object
    ys, xs = np.nonzero(obj); extent = float(max(np.ptp(xs), np.ptp(ys)))
    try:
        segs = segment(photo, parts)
    except ImportError as e:
        sys.exit(f"needs torch and transformers for SAM 2.1 ({e}): see Setup in photo_mask.py")
    rows = table(parts, segs, extent)
    os.makedirs(a.out, exist_ok=True)
    json.dump(dict(photo=a.photo, exr=a.exr, object_extent_px=extent, parts=rows), open(os.path.join(a.out, "parts.json"), "w"), indent=1)
    sheet(photo, parts, segs).save(os.path.join(a.out, "parts_sheet.png"))
    crops(photo, parts, segs, a.out)
    print(f"{'part':28s} {'IoU':>5s} {'offset px':>9s} {'% size':>6s} {'area x':>6s} {'score':>5s}   edges photo-render px (top bottom left right)")
    for r in rows:
        e = r["edges_px"] or {}
        print(f"{r['part'][:28]:28s} {r['IoU']:5.2f} {r['offset_px']:9.1f} {r['offset_pct']:6.2f} {r['area_ratio']:6.2f} {r['sam_score']:5.2f}   "
              + " ".join(f"{e.get(k, 0):+4d}" for k in ("top", "bottom", "left", "right")))
    print(f"wrote {os.path.join(a.out, 'parts.json')}, parts_sheet.png and one crop_<part>.png per part")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Where and how much two renders of the same frame differ, as a viewer would see it (NVIDIA FLIP).

    python3 flip_diff.py REF.png TEST.png --out diff/        # map + numbers + boxes to crop

REF and TEST are the same frame (same camera and size): a reference at many spp and a denoised
render; the previous version and the new one; one frame rendered with two seeds. Prints:
  - FLIP mean over the frame and over the object (alpha > 0.5 of REF, or --mask), 0 = identical;
  - PSNR (8-bit sRGB) and the mean / p99 absolute difference in levels of 255, on the object;
  - the --top boxes with the highest FLIP (full-size px), to crop and open;
and writes diff/flip.png (magma error map, key printed in the image) and diff/flip.json.
FLIP is a map of where to look, not a verdict: open the crops it points to.

Self-test: python3 flip_diff.py --self-test

Setup, once (CPU, no weights, no download):
    python3 -m venv ~/.venvs/jolteon-post
    ~/.venvs/jolteon-post/bin/pip install flip-evaluator numpy pillow

Licence: FLIP / flip-evaluator BSD-3-Clause (NVIDIA). No non-commercial or military-use clause.
"""
import argparse
import json
import os
import sys


def load(path):
    import numpy as np
    from PIL import Image
    im = Image.open(path)
    rgba = np.asarray(im.convert("RGBA"), np.float32) / 255.0
    has_alpha = im.mode in ("RGBA", "LA") or "transparency" in im.info
    return rgba[..., :3], (rgba[..., 3] if has_alpha else None)


def compare(ref, test, mask=None, top=6, win=None):
    """ref, test: float32 (H,W,3) sRGB in [0,1]. Returns (error map, stats dict)."""
    import numpy as np
    try:
        import flip_evaluator as flip
    except ImportError:
        sys.exit("needs flip-evaluator: see Setup at the top of " + __file__)
    e, mean, _ = flip.evaluate(np.ascontiguousarray(ref, np.float32), np.ascontiguousarray(test, np.float32), "LDR", applyMagma=False)
    e = e[..., 0] if e.ndim == 3 else e
    m = mask if mask is not None and mask.any() else np.ones(e.shape, bool)
    d = np.abs(ref - test)[m] * 255.0
    mse = float(np.mean((ref - test)[m] ** 2))
    st = dict(flip_mean_frame=round(float(mean), 5), flip_mean_object=round(float(e[m].mean()), 5),
              psnr_object_db=round(10 * np.log10(1.0 / mse), 2) if mse > 0 else float("inf"),
              mean_abs_levels_object=round(float(d.mean()), 3), p99_abs_levels_object=round(float(np.percentile(d, 99)), 2),
              object_px=int(m.sum()))
    H, W = e.shape; w = win or max(16, min(H, W) // 8)
    boxes, em = [], np.where(m, e, 0).astype(np.float64)
    c = np.pad(em, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    s = c[w:, w:] - c[:-w, w:] - c[w:, :-w] + c[:-w, :-w]          # sum of FLIP in each w x w window
    for _ in range(top):
        if s.max() <= 0:
            break
        y, x = np.unravel_index(np.argmax(s), s.shape)
        boxes.append(dict(box=[int(x), int(y), int(x + w), int(y + w)], flip_mean=round(float(s[y, x] / (w * w)), 4)))
        s[max(0, y - w):y + w, max(0, x - w):x + w] = 0              # next box elsewhere
    st["top_boxes"] = boxes
    return e, st


def save_map(e, boxes, path):
    import numpy as np
    from PIL import Image, ImageDraw
    vmax = float(max(np.percentile(e, 99.9), 0.02))      # stretch: typical render differences are far below 1
    t = np.clip(e / vmax, 0, 1)
    # magma-like ramp: black -> purple -> orange -> pale yellow
    k = np.array([[0, 0, 4], [80, 18, 123], [182, 54, 121], [251, 136, 97], [252, 253, 191]], float)
    x = t * (len(k) - 1); i = np.minimum(x.astype(int), len(k) - 2); f = (x - i)[..., None]
    rgb = (k[i] * (1 - f) + k[i + 1] * f).astype(np.uint8)
    im = Image.fromarray(rgb); H = im.height
    T = 36
    out = Image.new("RGB", (im.width, H + T), "white"); out.paste(im, (0, T)); dr = ImageDraw.Draw(out)
    for n, b in enumerate(boxes):
        x0, y0, x1, y1 = b["box"]; dr.rectangle([x0, y0 + T, x1, y1 + T], outline=(0, 255, 120)); dr.text((x0 + 2, y0 + T + 2), str(n), fill=(0, 255, 120))
    dr.text((4, 3), f"FLIP 0 (black) .. {vmax:.3f} (yellow), purple/orange between", fill="black")
    dr.text((4, 19), "green boxes: highest FLIP, numbered as printed", fill="black")
    out.save(path)


def self_test():
    import numpy as np
    rng = np.random.default_rng(0)
    y, x = np.mgrid[0:96, 0:128] / 96.0
    ref = np.stack([0.3 + 0.4 * x, 0.5 + 0.2 * np.sin(6 * y), 0.4 + 0 * x], -1).astype(np.float32)
    _, s0 = compare(ref, ref)
    small = np.clip(ref + rng.normal(0, 0.01, ref.shape), 0, 1).astype(np.float32)
    big = np.clip(ref + rng.normal(0, 0.05, ref.shape), 0, 1).astype(np.float32)
    patch = ref.copy(); patch[60:80, 90:110] = 0.0
    _, s1 = compare(ref, small); _, s2 = compare(ref, big); _, s3 = compare(ref, patch, top=1, win=20)
    print(f"identical {s0['flip_mean_frame']}, noise 1% {s1['flip_mean_frame']}, noise 5% {s2['flip_mean_frame']}, "
          f"black patch found at {s3['top_boxes'][0]['box']}")
    assert s0["flip_mean_frame"] == 0 and 0 < s1["flip_mean_frame"] < s2["flip_mean_frame"]
    bx = s3["top_boxes"][0]["box"]; assert abs(bx[0] - 90) <= 4 and abs(bx[1] - 60) <= 4
    print("self-test OK")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ref", nargs="?"); ap.add_argument("test", nargs="?")
    ap.add_argument("--out", help="folder for flip.png and flip.json")
    ap.add_argument("--mask", help="'alpha' (default when REF has alpha), 'none', or a PNG (white = object)")
    ap.add_argument("--top", type=int, default=6, help="how many highest-FLIP boxes to list")
    ap.add_argument("--win", type=int, help="box size in px (default: 1/8 of the shorter side)")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        sys.exit("needs numpy and pillow: see Setup at the top of " + __file__)
    if a.self_test:
        return self_test()
    if not (a.ref and a.test):
        ap.error("REF and TEST are required (or --self-test)")
    ref, ra = load(a.ref); test, _ = load(a.test)
    if ref.shape != test.shape:
        sys.exit(f"{a.ref} {ref.shape[1::-1]} and {a.test} {test.shape[1::-1]}: not the same size")
    if a.mask in (None, "alpha"):
        mask = (ra > 0.5) if ra is not None and (ra < 0.5).any() else None
    elif a.mask == "none":
        mask = None
    else:
        mask = np.asarray(Image.open(a.mask).convert("L").resize(ref.shape[1::-1], Image.NEAREST)) > 127
    e, st = compare(ref, test, mask, a.top, a.win)
    st.update(ref=a.ref, test=a.test, mask=a.mask or ("alpha" if mask is not None else "none"))
    print(json.dumps(st, indent=1))
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        save_map(e, st["top_boxes"], os.path.join(a.out, "flip.png"))
        json.dump(st, open(os.path.join(a.out, "flip.json"), "w"), indent=1)
        print(f"wrote {os.path.join(a.out, 'flip.png')} and flip.json")


if __name__ == "__main__":
    main()

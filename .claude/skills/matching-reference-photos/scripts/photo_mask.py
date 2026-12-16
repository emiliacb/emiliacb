#!/usr/bin/env python3
"""Silhouette of the object in an aligned photo, prompted by the aligned render's silhouette.

    python3 photo_mask.py --photo p.png --exr r.exr --exclude set,floor --out p_mask.png

The box around the render's object pixels (from its EXR, grown 2 %) is the prompt for SAM 2.1
(segment-anything, the tiny model). SAM follows the object's edges in the photo where a
brightness threshold follows the paint and the sky. Writes:
  p_mask.png        white = object in the photo, same size as the photo;
  p_mask_check.png  the photo with the mask's edge in red and the render's in cyan. Open it and
                    look before you use the mask: gaps, sky or ground taken in, a thin part missed.
Prints the IoU with the render's silhouette (small camera error: most of 1 - IoU is the outline
difference you are looking for, not SAM's error).
quadrants.py and depth_compare.py take the mask with --photo-mask.

Measured on 4 aligned photo-render pairs of an aircraft (IoU with the render silhouette):
                         view 1  view 2  view 3     view 4
    threshold (Otsu)     0.544   0.403   0.763      0.224
    SAM 2.1-tiny         0.602   0.826   0.816      0.745     8-11 s per photo on CPU
Checked over the photos: thin and protruding parts were followed; small gaps next to thin
parts and glass; on one photo a dark area under the object was taken in.

Without the model (no torch/transformers, or --method threshold) it falls back to that Otsu
threshold inside the same box, with the polarity that best matches the render, and says so.

Setup (same environment as depth_estimate.py; CPU is fine, Apple MPS is used when present):
    .venv-depth/bin/pip install torch transformers numpy pillow scipy
The first run downloads facebook/sam2.1-hiera-tiny (~150 MB) to the Hugging Face cache
(~/.cache/huggingface; set HF_HOME to move it, never inside the repository).
Self-test: photo_mask.py --self-test   (threshold path always; SAM too when installed)

Licence: SAM 2.1 code and weights Apache-2.0 (Meta); no non-commercial or military-use clause.
(SAM 3 is under Meta's SAM License, which bans military, warfare and ITAR uses: not used here.)
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SAM_ID = "facebook/sam2.1-hiera-tiny"
_sam = None


def box_of(mask, pad=0.02):
    import numpy as np
    ys, xs = np.nonzero(mask); H, W = mask.shape; p = pad * max(H, W)
    return [max(xs.min() - p, 0), max(ys.min() - p, 0), min(xs.max() + p, W - 1), min(ys.max() + p, H - 1)]


def otsu_mask(photo, box, ref=None):
    """Otsu threshold of the grey photo inside box; polarity: the one closer to ref (else darker)."""
    import numpy as np
    g = np.asarray(photo.convert("L"))
    h, _ = np.histogram(g, 256, (0, 256)); p = h / h.sum(); w = np.cumsum(p); mu = np.cumsum(p * np.arange(256))
    t = int(np.argmax((mu[-1] * w - mu) ** 2 / np.maximum(w * (1 - w), 1e-12)))
    inbox = np.zeros(g.shape, bool); x0, y0, x1, y1 = (int(round(v)) for v in box); inbox[y0:y1 + 1, x0:x1 + 1] = True
    cands = [(g < t) & inbox, (g >= t) & inbox]
    return max(cands, key=lambda c: iou(c, ref)) if ref is not None else cands[0]


def sam_mask(photo, box):
    """SAM 2.1-tiny with a box prompt; the candidate mask with the highest predicted IoU."""
    global _sam
    import numpy as np
    import torch
    from transformers import AutoProcessor, Sam2Model
    if _sam is None:
        dev = "mps" if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available() else "cpu"
        print(f"loading {SAM_ID} (downloads ~150 MB on first use)", file=sys.stderr)
        _sam = (AutoProcessor.from_pretrained(SAM_ID), Sam2Model.from_pretrained(SAM_ID).to(dev).eval(), dev)
    proc, model, dev = _sam
    inp = proc(images=photo.convert("RGB"), input_boxes=[[[float(v) for v in box]]], return_tensors="pt").to(dev)
    with torch.no_grad():
        out = model(**inp, multimask_output=True)
    masks = proc.post_process_masks(out.pred_masks.cpu(), inp["original_sizes"].cpu())[0][0].numpy() > 0
    return masks[int(np.argmax(out.iou_scores[0, 0].float().cpu().numpy()))]


def iou(a, b):
    return float((a & b).sum() / max((a | b).sum(), 1))


def make_mask(photo, box, method="sam", ref=None):
    """(mask, method used). Falls back to the threshold when SAM can't be loaded."""
    if method == "sam":
        try:
            return sam_mask(photo, box), "sam2.1-tiny"
        except ImportError as e:
            print(f"warning: SAM not available ({e}); using a threshold mask, which fails where light paint meets "
                  "a light sky: check it over the photo", file=sys.stderr)
    return otsu_mask(photo, box, ref), "threshold"


def check_image(photo, mask, ref=None):
    import numpy as np
    from PIL import Image, ImageDraw
    from scipy import ndimage as ndi
    a = np.asarray(photo.convert("RGB")).copy()
    for m, col in ((ref, (40, 220, 230)), (mask, (235, 40, 40))):
        if m is not None:
            a[m & ~ndi.binary_erosion(m, iterations=2)] = col
    im = Image.fromarray(a); out = Image.new("RGB", (im.width, im.height + 20), "white"); out.paste(im, (0, 20))
    ImageDraw.Draw(out).text((4, 4), "red = edge of the photo mask, cyan = edge of the render's silhouette", fill="black")
    return out


def self_test():
    import numpy as np
    from PIL import Image
    H, W = 200, 300; y, x = np.mgrid[0:H, 0:W]
    obj = ((x - 150) / 90.0) ** 2 + ((y - 100) / 45.0) ** 2 < 1
    img = np.stack([200 - 0.2 * y] * 3, -1); img[obj] = [60, 70, 80]
    img = np.clip(img + np.random.default_rng(0).normal(0, 4, img.shape), 0, 255).astype(np.uint8)
    photo = Image.fromarray(img); box = box_of(obj)
    m, _ = make_mask(photo, box, "threshold", obj)
    print(f"threshold IoU {iou(m, obj):.3f}"); assert iou(m, obj) > 0.9
    try:
        import torch, transformers  # noqa: F401
    except ImportError:
        print("SAM not installed: threshold path only"); print("self-test OK"); return
    m, how = make_mask(photo, box, "sam")
    print(f"{how} IoU {iou(m, obj):.3f}"); assert iou(m, obj) > 0.9
    print("self-test OK")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--photo"); ap.add_argument("--out", help="mask PNG to write")
    ap.add_argument("--exr", help="aligned render's EXR (Jolteon --exr): its silhouette gives the box prompt")
    ap.add_argument("--exclude", default="", help="Cryptomatte names (prefixes) that are not the object: set,floor")
    ap.add_argument("--box", help="x0,y0,x1,y1 prompt instead of the render's silhouette")
    ap.add_argument("--method", default="sam", choices=["sam", "threshold"])
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    try:
        import numpy as np
        from PIL import Image
        import scipy  # noqa: F401
    except ImportError:
        sys.exit("needs numpy, pillow and scipy: see Setup at the top of " + __file__)
    if a.self_test:
        return self_test()
    if not (a.photo and a.out and (a.exr or a.box)):
        ap.error("--photo, --out and --exr or --box are required (or --self-test)")
    photo = Image.open(a.photo).convert("RGB")
    ref = None
    if a.exr:
        from depth_compare import read_exr, object_mask
        ch, hdr = read_exr(a.exr); Z = ch["Z"]
        ref = object_mask(ch, hdr, [x for x in a.exclude.split(",") if x]) & np.isfinite(Z) & (Z > 0) & (Z < 1e9)
        if ref.shape != (photo.height, photo.width):
            sys.exit(f"photo {photo.size} and EXR {ref.shape[::-1]} must be the same size and aligned (camera.md, 4a)")
    box = [float(v) for v in a.box.split(",")] if a.box else box_of(ref)
    mask, how = make_mask(photo, box, a.method, ref)
    Image.fromarray((mask * 255).astype(np.uint8)).save(a.out)
    chk = os.path.splitext(a.out)[0] + "_check.png"; check_image(photo, mask, ref).save(chk)
    msg = f"{a.photo} -> {a.out} ({how}, box {[round(v) for v in box]}), check: {chk}"
    if ref is not None:
        msg += f"; IoU with the render silhouette {iou(mask, ref):.3f}"
    print(msg)


if __name__ == "__main__":
    main()

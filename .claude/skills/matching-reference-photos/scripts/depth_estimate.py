#!/usr/bin/env python3
"""Monocular depth from one image: the only file that knows which model is used.

To change the model, edit MODEL (or set DEPTH_MODEL) and keep estimate()'s contract:
    estimate(image: PIL.Image) -> float32 array (H, W), same size as the image,
    RELATIVE INVERSE DEPTH (larger = closer), unknown scale and offset.
Callers fit scale and offset themselves (depth_compare.py does, against a render's true Z).

Setup, once (CPU is fine; ~1-4 s per image):
    python3 -m venv .venv-depth
    .venv-depth/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
    .venv-depth/bin/pip install transformers numpy pillow
On a Mac: plain `pip install torch` (Metal is used automatically).

Usage:
    .venv-depth/bin/python depth_estimate.py IMAGE [IMAGE ...] --out DIR
    -> DIR/<name>.invdepth.npy for each image

Measured against true Z on 5 path-traced renders (aircraft and a moka pot), median depth error
as % of the object's depth range / median normal error (4 px blur):
    Depth-Anything-V2-Large 1.8 % / 11 deg   (CC-BY-NC-4.0: non-commercial)
    Depth-Anything-V2-Base  2.4 % / 11 deg   (CC-BY-NC-4.0)
    Depth-Anything-V2-Small 2.3 % / 13 deg   (Apache-2.0)
    Depth Pro 2 S           4.3 % / 24 deg   (research only)
"""
import argparse
import os
import sys

MODEL = os.environ.get("DEPTH_MODEL", "depth-anything/Depth-Anything-V2-Large-hf")

_pipe = None


def _device():
    import torch
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def estimate(image):
    """Relative inverse depth (larger = closer), float32, same size as `image`."""
    global _pipe
    import numpy as np
    from PIL import Image
    if _pipe is None:
        from transformers import pipeline
        _pipe = pipeline("depth-estimation", model=MODEL, device=_device())
    im = image.convert("RGB")
    d = _pipe(im)["predicted_depth"].squeeze().float().cpu().numpy().astype(np.float32)
    if d.shape != (im.height, im.width):
        d = np.asarray(Image.fromarray(d).resize(im.size, Image.BICUBIC), np.float32)
    return d


def _check_deps():
    missing = []
    for mod in ("numpy", "PIL", "torch", "transformers"):
        try:
            __import__(mod)
        except ImportError:
            missing.append(mod)
    if missing:
        sys.exit(f"missing: {', '.join(missing)}. Set up the environment as described at the top of {__file__}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("images", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    _check_deps()
    import numpy as np
    from PIL import Image
    os.makedirs(a.out, exist_ok=True)
    for p in a.images:
        d = estimate(Image.open(p))
        dst = os.path.join(a.out, os.path.splitext(os.path.basename(p))[0] + ".invdepth.npy")
        np.save(dst, d)
        print(f"{p} -> {dst} ({MODEL})")


if __name__ == "__main__":
    main()

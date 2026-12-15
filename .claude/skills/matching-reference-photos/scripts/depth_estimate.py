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
The first run downloads the model weights (~1.3 GB) to the Hugging Face cache (~/.cache by
default). To keep them inside the project, set HF_HOME=<project>/.cache/hf before running.

Usage:
    .venv-depth/bin/python depth_estimate.py IMAGE [IMAGE ...] --out DIR
    -> DIR/<name>.invdepth.npy for each image

Measured against true Z on 5 path-traced renders (aircraft and a moka pot), median depth error
as % of the object's depth range / median normal error (4 px blur):
    Depth-Anything-V2-Large 1.8 % / 11 deg   (CC-BY-NC-4.0: non-commercial)
    Depth-Anything-V2-Base  2.4 % / 11 deg   (CC-BY-NC-4.0)
    Depth-Anything-V2-Small 2.3 % / 13 deg   (Apache-2.0)
    Depth Pro 2 S           4.3 % / 24 deg   (research only)

Preparing the input (measured with the default model on the same 5 renders; lower is better).
Common advice for these models (crop to the subject, feed a larger input, average with a
mirrored copy, grayscale or contrast-stretch to fight paint, denoise) was tested here:
                                   whole object       part-sized windows (30, 22 % of object)
    whole frame, native input      1.80 % / 10.8 deg   2.45 % /  9.8 deg   <- default
    cropped to the object          2.12 % / 13.0 deg
    mirrored copy averaged         2.12 % / 12.5 deg   (2x time)
    grayscale                      2.34 % / 13.6 deg
    contrast stretch (1 %)         2.11 % / 12.9 deg
    input 2x larger (1036 px)      3.14 % / 18.5 deg   3.40 % / 13.6 deg   (10x time)
    2x input fused as detail       -                   2.45 % / 10.5 deg
    window + 1 window of context   -                   3.10 % / 12.1 deg
    window alone (tight crop)      -                   5.53 % / 20.6 deg
  Photo-like damage (800 px wide, JPEG q70, noise) costs ~0.1 point; a median-3 denoise
  does not recover it.
So: give estimate() the whole aligned frame as it is, the photo and the render prepared
identically, and do not upscale, sharpen, denoise, recolour or mirror it. The exception is a
part that fills a large share of the frame (one test window of 35 % of the frame was better
cropped), which is why depth_compare.py picks the framing per window against the render's
true depth instead of assuming one.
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

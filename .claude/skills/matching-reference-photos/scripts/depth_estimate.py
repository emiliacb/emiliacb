#!/usr/bin/env python3
"""Monocular depth from one image: the only file that knows which model is used.

To change the model, set DEPTH_MODEL (a Hugging Face id) and keep estimate()'s contract:
    estimate(image: PIL.Image) -> float32 array (H, W), same size as the image,
    RELATIVE INVERSE DEPTH (larger = closer), unknown scale and offset.
Callers fit scale and offset themselves (depth_compare.py does, against a render's true Z).

Default: depth-anything/DA3MONO-LARGE (Depth Anything 3, monocular, 334 M parameters).
Licence: weights and code Apache-2.0 (ByteDance); no non-commercial or military-use clause.
Chosen by measurement (below) over Depth-Anything-V2-Small (Apache-2.0), the only other
commercial-use model measured. The non-commercial Depth-Anything-V2-Large (CC-BY-NC-4.0)
is still available behind --non-commercial (or DEPTH_MODEL=... plus DEPTH_ALLOW_NC=1); it
prints its licence on every run.

Setup, once (CPU is fine; Apple MPS is used when present):
    python3 -m venv .venv-depth
    .venv-depth/bin/pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
    .venv-depth/bin/pip install transformers numpy pillow safetensors huggingface_hub \
        einops addict omegaconf opencv-python-headless imageio
    .venv-depth/bin/pip install --no-deps --ignore-requires-python depth-anything-3==0.1.1
On a Mac: plain `pip install torch torchvision` (Metal is used automatically). The DA3 package is
installed without its dependencies (they pull open3d, xformers, pycolmap, moviepy, numpy<2):
only its network code is used, and the two modules that need those are stubbed here.
The first run downloads the weights to the Hugging Face cache (~/.cache/huggingface; set
HF_HOME to put it elsewhere, never inside the repository): DA3MONO-LARGE 1.34 GB,
Depth-Anything-V2-Small 99 MB, Depth-Anything-V2-Large 1.3 GB.
Self-test (downloads the default model on first use): depth_estimate.py --self-test

Usage:
    .venv-depth/bin/python depth_estimate.py IMAGE [IMAGE ...] --out DIR
    -> DIR/<name>.invdepth.npy for each image

Measured against true Z on 4 aligned renders of an aircraft (views 1-4: two 3/4, one from
below, one low side; 800-1600 px wide), median depth error as % of the object's depth range / median
normal error (4 px blur, mask eroded 6 px), CPU seconds per image on a loaded 4-core machine:
                             licence        view 1       view 2       view 3       view 4       mean           s/image
    DA3MONO-LARGE            Apache-2.0     2.84 / 12.1  4.75 / 12.4  3.82 / 15.5  5.08 / 13.2  4.12 % / 13.3   60-140  <- default
    Depth-Anything-V2-Small  Apache-2.0     3.57 / 20.6  3.20 / 18.8  6.49 / 39.2  5.21 / 21.7  4.62 % / 25.1   ~12
    Depth-Anything-V2-Base   CC-BY-NC-4.0   2.73 / 16.0  3.72 / 16.3  4.91 / 19.0  5.16 / 16.0  4.13 % / 16.8   ~128
  DA3MONO-LARGE has the lower normal error on every view (the curvature that 4d reads) and the
  lower depth error on 3 of 4. It is slow on CPU (load ~10 s, then 60-140 s per whole frame here;
  depth_compare.py caches the whole-frame estimate). For a quick look, DEPTH_MODEL=
  depth-anything/Depth-Anything-V2-Small-hf.
Earlier, on 5 path-traced renders (aircraft and a moka pot), same metrics:
    Depth-Anything-V2-Large 1.8 % / 11 deg   (CC-BY-NC-4.0: non-commercial)
    Depth-Anything-V2-Base  2.4 % / 11 deg   (CC-BY-NC-4.0)
    Depth-Anything-V2-Small 2.3 % / 13 deg   (Apache-2.0)
    Depth Pro 2 S           4.3 % / 24 deg   (research only)

Preparing the input (measured with Depth-Anything-V2-Large on those 5 renders; lower is better).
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

DEFAULT = "depth-anything/DA3MONO-LARGE"
NC_MODEL = "depth-anything/Depth-Anything-V2-Large-hf"
LICENCES = {"depth-anything/DA3MONO-LARGE": "Apache-2.0",
            "depth-anything/Depth-Anything-V2-Small-hf": "Apache-2.0",
            "depth-anything/Depth-Anything-V2-Base-hf": "CC-BY-NC-4.0 (non-commercial)",
            "depth-anything/Depth-Anything-V2-Large-hf": "CC-BY-NC-4.0 (non-commercial)"}
MODEL = os.environ.get("DEPTH_MODEL", DEFAULT)

_pipe = None
_checked = False


def use_model(name=None, allow_nc=False):
    """Pick the model; a non-commercial one only when asked for explicitly. Prints its licence."""
    global MODEL, _pipe, _checked
    if name:
        MODEL, _pipe = name, None
    _checked = True
    allow_nc = allow_nc or os.environ.get("DEPTH_ALLOW_NC") == "1"
    lic = LICENCES.get(MODEL, "unknown: check the model card before using it")
    if "non-commercial" in lic and not allow_nc:
        sys.exit(f"{MODEL} is {lic}. Pass --non-commercial (or DEPTH_ALLOW_NC=1) only if your use is non-commercial.")
    print(f"depth model: {MODEL} (licence {lic})", file=sys.stderr)
    return MODEL


class _DA3:
    """Depth Anything 3 through its own package (installed with --no-deps, see Setup)."""

    def __init__(self, name, device):
        import types
        import torch
        for mod, attr in (("depth_anything_3.utils.export", "export"), ("depth_anything_3.utils.pose_align", "align_poses_umeyama")):
            if mod not in sys.modules:        # need moviepy/open3d/evo; not used for one-image depth
                stub = types.ModuleType(mod); setattr(stub, attr, None); sys.modules[mod] = stub
        os.environ.setdefault("DA3_LOG_LEVEL", "WARN")
        try:
            from depth_anything_3.api import DepthAnything3
        except ImportError as e:
            sys.exit(f"Depth Anything 3 is not installed ({e}): see Setup at the top of {__file__}")
        self.m = DepthAnything3.from_pretrained(name).to(device).eval()
        if device == "cpu":                   # its forward() autocasts to float16; keep float32 on CPU
            net = self.m.model
            self.m.forward = lambda image, *a, **k: torch.no_grad()(net)(image, *a)

    def __call__(self, im):
        import numpy as np
        depth = self.m.inference([im], process_res=504).depth[0].astype(np.float32)
        return 1.0 / np.maximum(depth, 1e-6)  # the mono model gives relative depth: invert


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
        if not _checked:
            use_model()                       # licence check for callers that import estimate() directly
        if "DA3" in MODEL.upper():
            _pipe = _DA3(MODEL, _device())
        else:
            from transformers import pipeline
            hf = pipeline("depth-estimation", model=MODEL, device=_device())
            _pipe = lambda im: hf(im)["predicted_depth"].squeeze().float().cpu().numpy()
    im = image.convert("RGB")
    d = np.asarray(_pipe(im), np.float32)
    if d.shape != (im.height, im.width):
        d = np.asarray(Image.fromarray(d).resize(im.size, Image.BICUBIC), np.float32)
    return d


def self_test():
    """A shaded sphere in front of a plane: the sphere's centre must come out closer than the plane."""
    import numpy as np
    from PIL import Image
    H, W = 240, 320; y, x = np.mgrid[0:H, 0:W]; r2 = ((x - 160) ** 2 + (y - 120) ** 2) / 70.0 ** 2
    shade = np.where(r2 < 1, 40 + 200 * np.sqrt(np.clip(1 - r2, 0, 1)), 90 + 0.2 * y)
    d = estimate(Image.fromarray(np.stack([shade] * 3, -1).astype(np.uint8)))
    centre, plane = float(np.median(d[110:130, 150:170])), float(np.median(d[5:30, 5:60]))
    print(f"{MODEL}: inverse depth sphere centre {centre:.3f}, background {plane:.3f}, shape {d.shape}")
    assert d.shape == (H, W) and centre > plane, "the sphere should be closer (larger inverse depth)"
    print("self-test OK")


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
    ap.add_argument("images", nargs="*")
    ap.add_argument("--out")
    ap.add_argument("--non-commercial", action="store_true",
                    help=f"use {NC_MODEL} (CC-BY-NC-4.0: non-commercial use only)")
    ap.add_argument("--self-test", action="store_true", help="estimate a synthetic sphere and check its ordering")
    a = ap.parse_args()
    _check_deps()
    use_model(NC_MODEL if a.non_commercial else None, a.non_commercial)
    if a.self_test:
        return self_test()
    if not (a.images and a.out):
        ap.error("IMAGE ... and --out are required (or --self-test)")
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

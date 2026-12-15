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
    depth_estimate.py IMAGE ... --out DIR --backend nano-banana-3     (remote, paid: see below)

Measured against true Z on 4 aligned renders of an aircraft (views 1-4: two 3/4, one from
below, one low side; 800-1600 px wide), median depth error as % of the object's depth range / median
normal error (4 px blur, mask eroded 6 px), CPU seconds per image on a loaded 4-core machine:
                             licence        view 1       view 2       view 3       view 4       mean           s/image
    DA3MONO-LARGE            Apache-2.0     2.84 / 12.1  4.75 / 12.4  3.82 / 15.5  5.08 / 13.2  4.12 % / 13.3   60-140  <- default
    Depth-Anything-V2-Small  Apache-2.0     3.57 / 20.6  3.20 / 18.8  6.49 / 39.2  5.21 / 21.7  4.62 % / 25.1   ~12
    Depth-Anything-V2-Base   CC-BY-NC-4.0   2.73 / 16.0  3.72 / 16.3  4.91 / 19.0  5.16 / 16.0  4.13 % / 16.8   ~128
    nano-banana-3 (remote)   see below      1.40 /  6.3  0.84 /  6.3  2.47 /  9.1  1.48 /  6.8  1.55 % /  7.1   12-24 (1 paid call)
      second run                            1.72 /  6.1  0.94 /  5.7  1.39 /  8.3  1.60 /  7.1  1.41 % /  6.8
      outline drift against the EXR mask: IoU 0.979-0.990, edge distance mean 0.4-0.5 px, p95 1 px, best
      shift (0, 0) on all 8 outputs: pixel-aligned at the scale of the camera errors (4-13 px).
  Of the local models, DA3MONO-LARGE has the lower normal error on every view (the curvature that 4d reads) and the
  lower depth error on 3 of 4. It is slow on CPU (load ~10 s, then 60-140 s per whole frame here;
  depth_compare.py caches the whole-frame estimate). For a quick look, DEPTH_MODEL=
  depth-anything/Depth-Anything-V2-Small-hf.

Remote backend: Google Nano Banana 3 (Gemini) through ComfyUI's partner node GeminiNanoBanana3.
    DEPTH_MODEL=nano-banana-3, or depth_estimate.py --backend nano-banana-3 (depth_compare.py reads
    DEPTH_MODEL). It asks the image model to redraw the frame as a grayscale depth map (near white, far
    dark, background black) at exactly the input's size, and returns that gray as inverse depth.
  Measured: lower error than the default on every view, both runs (table above). Its normals derived
    from that depth beat its own direct normal maps: asked for a normal map it gave 10.6 / 19.7 / 21.8 /
    7.6 deg (mean 14.9, worse than the default) and flipped the sign of red between views, so ask for
    depth only. Not measured: real photos (no true depth). On 2 photos the outline stayed put
    (IoU 0.976 against the photo's SAM mask, edge mean 0.5 px), but a generative model can smooth or
    invent small parts (on a photo it rounded a canopy frame); check the relief against the photo.
    Through depth_compare.py on a drop tank in view 1 (a 160 x 100 px box; "window" framing chosen):
    error floor median 0.12 m / p90 0.66 m against 0.17 / 0.75 m with the default, but the output is
    8-bit gray, so a part that spans few gray levels comes out terraced, and the photo's paint stripe
    showed as relief (as with any estimator: the render needs the same markings).
  Not the default because: every call costs credits (~US$0.08 at Comfy's price badge: custom size
    0.072 + MEDIUM thinking 0.011), it needs a running ComfyUI and a key, the image leaves the machine
    (Comfy, then Google Vertex AI), and it is not deterministic: two runs of the same frame differ by
    0.1-1.1 points, so the render and the photo do not share one estimator's bias the way a local
    model's do. depth_compare.py makes ~3-5 calls per part (whole frame cached per file).
  How it reaches the API: start ComfyUI headless (its own venv; CPU-only torch is enough because the
    partner node runs remotely):   python main.py --cpu --listen 127.0.0.1
    This file uploads the image to COMFY_URL (default http://127.0.0.1:8188), POSTs an API-format
    workflow to /prompt with "extra_data": {"api_key_comfy_org": $COMFY_API_KEY} (ComfyUI sends it as
    X-API-KEY to api.comfy.org) and reads the result from /history and /view. The key is never printed.
    Where a network proxy injects the real key, set COMFY_API_KEY to any placeholder.
    Only the standard library and numpy/pillow are needed on this side (no torch).
  Licence and terms (checked 15 Dec 2026; re-check before relying on them):
    - Comfy Terms of Service (effective 13 May 2026): the customer retains all right, title and interest
      in inputs and outputs; Comfy does not train on them; use of Partner Nodes is subject to the
      provider's terms. Comfy's partner-node table (docs.comfy.org/tutorials/partner-nodes/
      model-providers) lists Google as verified, commercial licence confirmed for Cloud and for Local.
    - Google Cloud Service Specific Terms s.20(a): Generated Output is Customer Data and Google asserts
      no ownership of new IP in it; s.18: no training on Customer Data without permission; s.20(c): the
      Generative AI Prohibited Use Policy applies (last modified 17 Dec 2024; nothing on depicting
      military vehicles; a revision takes effect 5 Jan 2027); s.20(d): not to be used as part of an
      online service directed at or likely accessed by under-18s (this is an offline asset-pipeline
      tool; the depth maps are not shipped). No clause bars commercial game use.
    - ComfyUI itself is GPL-3.0; it runs as a separate server and is not distributed with the skill.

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
import json
import os
import sys

DEFAULT = "depth-anything/DA3MONO-LARGE"
NC_MODEL = "depth-anything/Depth-Anything-V2-Large-hf"
LICENCES = {"depth-anything/DA3MONO-LARGE": "Apache-2.0",
            "depth-anything/Depth-Anything-V2-Small-hf": "Apache-2.0",
            "depth-anything/Depth-Anything-V2-Base-hf": "CC-BY-NC-4.0 (non-commercial)",
            "depth-anything/Depth-Anything-V2-Large-hf": "CC-BY-NC-4.0 (non-commercial)"}
REMOTE = "nano-banana-3"
LICENCES[REMOTE] = ("remote paid API, Comfy ToS + Google Cloud terms: outputs are yours, commercial use "
                    "allowed; the image is sent to Comfy and Google (see docstring)")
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


class _NanoBanana3:
    """Depth as an image edit by Google Nano Banana 3, through a headless ComfyUI (see docstring)."""
    PROMPT = ("Convert this image into a depth map of the same scene. Output a grayscale depth map with exactly the "
              "same framing, size and camera: every pixel of the object must stay exactly where it is in the input, "
              "same outline, same position, same scale. Near surfaces are bright white, farther surfaces "
              "progressively darker, the empty background is pure black. Encode only distance from the camera: no "
              "lighting, no shading, no texture, no edges or outlines, smooth continuous gradients across curved "
              "surfaces. Do not move, crop, rescale, rotate or redraw the object.")   # best of 3 wordings tried
    MAX_PX, MIN_SIDE, STEP = 2048 * 2048, 512, 32                                  # the node's custom-size limits

    def __init__(self):
        self.url = os.environ.get("COMFY_URL", "http://127.0.0.1:8188").rstrip("/")
        self.key = os.environ.get("COMFY_API_KEY")
        if not self.key:
            sys.exit("nano-banana-3: set COMFY_API_KEY (a Comfy API key; any placeholder where a proxy injects it)")
        self.timeout = float(os.environ.get("COMFY_TIMEOUT", "300"))
        try:
            self._get("/object_info/GeminiNanoBanana3")
        except OSError as e:
            sys.exit(f"nano-banana-3: no ComfyUI at {self.url} ({e}). Start it: python main.py --cpu --listen 127.0.0.1")

    def _get(self, path):
        import urllib.request
        with urllib.request.urlopen(self.url + path, timeout=60) as r:
            return r.read()

    def _post(self, path, body, ctype):
        import urllib.request
        req = urllib.request.Request(self.url + path, body, {"Content-Type": ctype})
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read()

    def _upload(self, png, name):
        b = "----nb3" + uuid_hex()
        body = (f"--{b}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n"
                f"--{b}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{name}\"\r\n"
                f"Content-Type: image/png\r\n\r\n").encode() + png + f"\r\n--{b}--\r\n".encode()
        return json.loads(self._post("/upload/image", body, f"multipart/form-data; boundary={b}"))["name"]

    def __call__(self, im):
        import numpy as np
        rgb = self.edit(im, self.PROMPT)
        return rgb @ np.array([0.299, 0.587, 0.114], np.float32)  # bright = near: already inverse-depth-like

    def edit(self, im, prompt, label="depth"):
        """One paid image edit: `im` redrawn by the model as `prompt` asks, float32 RGB in [0, 1], same size as `im`.
        photo_clay.py uses it for its clay edit."""
        import hashlib
        import io
        import time
        import urllib.parse
        import numpy as np
        from PIL import Image
        w, h = im.size
        if max(w, h) > 8 * min(w, h):
            sys.exit(f"nano-banana-3: aspect ratio of {w}x{h} is over 8:1")
        pad = lambda n: max(self.MIN_SIDE, -(-n // self.STEP) * self.STEP)
        s = 1.0
        while pad(int(w * s)) * pad(int(h * s)) > self.MAX_PX:     # too big: scale down to fit, back up after
            s *= 0.99
        sw, sh = max(1, int(w * s)), max(1, int(h * s))
        a = np.asarray(im.resize((sw, sh), Image.LANCZOS) if s < 1 else im, np.uint8)
        W, H = pad(sw), pad(sh)
        py, px = (H - sh) // 2, (W - sw) // 2                        # pad by edge copies: the content is not resampled
        a = np.pad(a, ((py, H - sh - py), (px, W - sw - px), (0, 0)), mode="edge")
        buf = io.BytesIO(); Image.fromarray(a).save(buf, "PNG"); png = buf.getvalue()
        name = self._upload(png, f"{label}_in_{hashlib.sha1(png).hexdigest()[:16]}.png")
        wf = {"1": {"class_type": "LoadImage", "inputs": {"image": name}},
              "2": {"class_type": "GeminiNanoBanana3", "inputs": {
                  "images.image_1": ["1", 0], "prompt": prompt, "resolution": "custom",
                  "resolution.width": W, "resolution.height": H, "background": "opaque",
                  "thinking_level": "MEDIUM", "seed": int(time.time() * 1000) % 2 ** 31, "response_modalities": "IMAGE"}},
              "3": {"class_type": "SaveImage", "inputs": {"images": ["2", 0], "filename_prefix": "depth_estimate/nb3" if label == "depth" else f"{label}/nb3"}}}
        body = json.dumps({"prompt": wf, "client_id": uuid_hex(), "extra_data": {"api_key_comfy_org": self.key}})
        try:
            pid = json.loads(self._post("/prompt", body.encode(), "application/json"))["prompt_id"]
        except Exception as e:                                       # validation errors come back as HTTP 400
            detail = getattr(e, "read", lambda: b"")().decode(errors="replace")[:500]
            sys.exit(f"nano-banana-3: ComfyUI refused the workflow: {e} {detail}")
        t0 = time.time()
        while True:
            time.sleep(2)
            hist = json.loads(self._get(f"/history/{pid}")).get(pid)
            if hist and hist.get("status", {}).get("completed") is not None:
                break
            if time.time() - t0 > self.timeout:
                sys.exit(f"nano-banana-3: no result after {self.timeout:.0f} s (prompt {pid})")
        st = hist["status"]
        if st.get("status_str") == "error":
            msg = [m[1].get("exception_message", "") for m in st.get("messages", []) if m[0] == "execution_error"]
            msg = (msg[0] if msg else str(st))[:500]
            hint = " (401/403: check the key, wait a minute, retry once)" if any(c in msg for c in ("401", "403")) else ""
            sys.exit(f"nano-banana-3: the call failed: {msg}{hint}")
        out = hist["outputs"]["3"]["images"][0]
        q = urllib.parse.urlencode({"filename": out["filename"], "subfolder": out["subfolder"], "type": out["type"]})
        res = Image.open(io.BytesIO(self._get(f"/view?{q}"))).convert("RGB")
        if res.size != (W, H):                                        # never seen; a resize can move edges
            print(f"nano-banana-3: asked {W}x{H}, got {res.size[0]}x{res.size[1]}; resized, check alignment", file=sys.stderr)
            res = res.resize((W, H), Image.BICUBIC)
        g = np.asarray(res, np.float32)[py:py + sh, px:px + sw] / 255.0
        if s < 1:
            g = np.stack([np.asarray(Image.fromarray(g[..., c]).resize((w, h), Image.BICUBIC), np.float32)
                          for c in range(3)], -1)
        return g


def uuid_hex():
    import uuid
    return uuid.uuid4().hex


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
        if MODEL == REMOTE:
            _pipe = _NanoBanana3()
        elif "DA3" in MODEL.upper():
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
    for mod in ("numpy", "PIL") + (() if MODEL == REMOTE else ("torch", "transformers")):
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
    ap.add_argument("--backend", choices=[REMOTE],
                    help="remote, paid image-model backend through a headless ComfyUI (same as DEPTH_MODEL=%s)" % REMOTE)
    ap.add_argument("--self-test", action="store_true", help="estimate a synthetic sphere and check its ordering")
    a = ap.parse_args()
    global MODEL
    if a.backend:
        MODEL = a.backend
    _check_deps()
    use_model(NC_MODEL if a.non_commercial else (a.backend or None), a.non_commercial)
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

#!/usr/bin/env python3
"""Draw over a photo and over its render with Clipen, then lay the two drawings on each other.

Drawing makes you commit to a shape: where an edge runs, how it curves, where shading turns. Draw on the PHOTO first, without looking at the render; then draw the same lines on
the RENDER; then compare the two drawings (matching-reference-photos methods.md, method 5 "Drawing").

A drawing is a Clipen-Pipe script in the image's pixel coordinates (x right, y down, origin
top-left: the same pixels you see). Leave out artboard(): this script adds one the size of the
image. Draw lines, not fills, for example:
    edge  = curve_through([(412,233),(398,260),(401,301),(420,330)]) | no_fill() | stroke("#ff3030", width=2)
    shade = sketch([(430,250),(445,262),(447,300),(431,318)], closed=true) | no_fill() | stroke("#ffd000", width=1.5, dash=[5,3])
    note  = callout("edge turns here", target=(405,280), elbow=(360,250), shoulder=40) | stroke("#ffffff", width=1)
Run `clipen spec` for every primitive.

Usage:
    python3 draw_overlay.py --image photo.png --draw photo.clipen --out photo_drawn.png
    python3 draw_overlay.py --image render.png --draw render.clipen --out render_drawn.png
    python3 draw_overlay.py --pair photo.png render.png --draws photo.clipen render.clipen --out both.png
        -> photo | render, each with BOTH drawings (photo's in red, render's in cyan), plus the
           two drawings alone on black: where red and cyan part, the shapes differ.
    --box x0,y0,x1,y1 crops every output to a window (coordinates stay those of the full image).
    Each single drawing records the pixels it was drawn on (DRAW.drawn_on.json); --pair refuses a
    drawing made on other pixels (a render of an earlier model, a re-aligned photo) and one with no
    record: redraw it on the current image. --allow-stale pairs anyway and marks the sheet STALE.
    python3 draw_overlay.py --self-test   -> draws known lines at 6 aspects and checks where they land.

Clipen: set CLIPEN to the binary, or have `clipen` on PATH, or build it once:
    If clipen is already built on this machine, point CLIPEN at the binary. Otherwise build it
    (git clone https://github.com/wrong-nebula/clipen && cd clipen && cargo build --release -p clipen-cli)
    or ask whoever runs you where it is.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile


def clipen_bin():
    for c in (os.environ.get("CLIPEN"), shutil.which("clipen"),
              os.path.expanduser("~/src/clipen/target/release/clipen"),
              os.path.expanduser("~/.local/bin/clipen")):
        if c and os.path.exists(c):
            return c
    sys.exit("clipen not found: set CLIPEN or install it (see the top of this file)")


def recolour(src, colour):
    """Force every stroke/fill colour in a drawing to one colour (for the two-drawing overlay)."""
    return re.sub(r'"#[0-9a-fA-F]{3,8}"', f'"{colour}"', src)


def render_drawing(src, size, colour=None):
    """Clipen script -> RGBA layer the size of the image."""
    from PIL import Image
    w, h = size
    if re.search(r"^\s*artboard\(", src, re.M):
        sys.exit("leave artboard() out of the drawing: this script sets it to the image size")
    if colour:
        src = recolour(src, colour)
    with tempfile.TemporaryDirectory() as d:
        # Clipen rasterises at --size (800x600 by default) and letterboxes the artboard into it:
        # without --size, a drawing on an image that is not 4:3 lands shifted and stretched.
        r = subprocess.run([clipen_bin(), "eval", "--size", f"{w}x{h}", "--out", "png", "--out-dir", d],
                           input=f'artboard(w={w}, h={h}, bg="none");\n' + src,
                           capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit("clipen failed:\n" + r.stdout + r.stderr)
        pngs = [f for f in os.listdir(d) if f.endswith(".png")]
        if not pngs:
            sys.exit("clipen wrote no png:\n" + r.stdout + r.stderr)
        layer = Image.open(os.path.join(d, pngs[0])).convert("RGBA")
    return unletterbox(layer, size)


def unletterbox(layer, size):
    """If Clipen gave a raster of another size, cut the artboard out of its letterbox, then scale."""
    from PIL import Image
    W, H = layer.size
    w, h = size
    if (W, H) == (w, h):
        return layer
    k = min(W / w, H / h)
    x0, y0 = (W - w * k) / 2, (H - h * k) / 2
    return layer.crop((round(x0), round(y0), round(x0 + w * k), round(y0 + h * k))).resize(size, Image.LANCZOS)


def self_test():
    """Draw a diagonal from (10,10) to (w-10,h-10) on images of several aspects and check the ink."""
    import numpy as np
    ok = True
    for w, h in [(800, 600), (1600, 900), (400, 300), (300, 500), (1280, 720), (1000, 1000)]:
        src = f'l = line((10,10),({w-10},{h-10})) | stroke("#ff0000", width=3);\n'
        a = np.array(render_drawing(src, (w, h)))[..., 3] > 0
        ys, xs = np.nonzero(a)
        err = max(abs(xs.min() - 10), abs(xs.max() - (w - 10)), abs(ys.min() - 10), abs(ys.max() - (h - 10)))
        # the ink's ends at 3 px width sit within ~3 px of the endpoints when the drawing is not stretched
        good = err <= 4
        ok &= good
        print(f"{w}x{h}: ink x {xs.min()}-{xs.max()} y {ys.min()}-{ys.max()}, max end error {err} px  {'ok' if good else 'FAIL'}")
    # letterboxed raster (as Clipen's default 800x600 gives) must be cut back to the artboard
    from PIL import Image
    lb = Image.new("RGBA", (800, 600), (0, 0, 0, 0)); lb.paste((255, 0, 0, 255), (0, 75, 800, 525))
    u = np.array(unletterbox(lb, (1600, 900)))[..., 3]
    good = u.min() == 255
    ok &= good
    print(f"unletterbox 800x600 -> 1600x900: artboard fills the layer  {'ok' if good else 'FAIL'}")
    # a drawing made on one render is stale on the next
    with tempfile.TemporaryDirectory() as d:
        img, drw = os.path.join(d, "r.png"), os.path.join(d, "r.clipen")
        Image.new("RGB", (40, 30), (90, 90, 90)).save(img); open(drw, "w").write("")
        no_rec = staleness(drw, img) is not None
        write_stamp(drw, img); fresh = staleness(drw, img) is None
        Image.new("RGB", (40, 30), (91, 90, 90)).save(img); stale = staleness(drw, img) is not None
        good = no_rec and fresh and stale
        ok &= good
        print(f"stale check: unrecorded {no_rec}, same pixels fresh {fresh}, changed pixels stale {stale}  {'ok' if good else 'FAIL'}")
    print("SELF-TEST", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


def image_hash(path):
    import hashlib
    from PIL import Image
    im = Image.open(path).convert("RGB")
    return hashlib.sha256(im.tobytes() + repr(im.size).encode()).hexdigest()


def stamp_path(draw):
    return draw + ".drawn_on.json"


def write_stamp(draw, image):
    """Record which image (its pixels) a drawing was made on."""
    import json
    json.dump(dict(image=os.path.abspath(image), sha256=image_hash(image)), open(stamp_path(draw), "w"), indent=1)


def staleness(draw, image):
    """None if `draw` was drawn on these pixels, else a reason it can't be trusted on `image`."""
    import json
    sp = stamp_path(draw)
    if not os.path.exists(sp):
        return f"{draw} has no record of the image it was drawn on (draw it with --image {image} --draw {draw} first)"
    st = json.load(open(sp))
    if st["sha256"] != image_hash(image):
        return (f"{draw} was drawn on another image ({st['image']}), not on the current {image}: the model or the "
                "render changed since. Redraw it on the current image, without copying the old drawing")
    return None


def over(img, layer):
    from PIL import Image
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def crop(im, box):
    return im.crop(box) if box else im


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--image"); ap.add_argument("--draw")
    ap.add_argument("--pair", nargs=2, metavar=("PHOTO", "RENDER"))
    ap.add_argument("--draws", nargs=2, metavar=("PHOTO_DRAW", "RENDER_DRAW"))
    ap.add_argument("--box"); ap.add_argument("--out")
    ap.add_argument("--allow-stale", action="store_true", help="pair even if a drawing was made on another image (marked STALE)")
    ap.add_argument("--self-test", action="store_true", help="check that drawings land on the right pixels at several aspects")
    a = ap.parse_args()
    if a.self_test:
        self_test()
    if not a.out:
        sys.exit("--out is required")
    from PIL import Image, ImageDraw
    box = tuple(map(int, a.box.split(","))) if a.box else None

    if a.image and a.draw:
        im = Image.open(a.image).convert("RGB")
        crop(over(im, render_drawing(open(a.draw).read(), im.size)), box).save(a.out)
        write_stamp(a.draw, a.image)
        print(a.out); return
    if not (a.pair and a.draws):
        sys.exit("use --image/--draw, or --pair/--draws")
    stale = [r for r in (staleness(d, i) for d, i in zip(a.draws, a.pair)) if r]
    for r in stale:
        print("STALE:", r)
    if stale and not a.allow_stale:
        sys.exit("not paired: a drawing made on an earlier render shows differences that may be gone and hides new "
                 "ones. Redraw (or pass --allow-stale for your own look; never give such a pair to a reviewer)")
    P, R = (Image.open(x).convert("RGB") for x in a.pair)
    if P.size != R.size:
        sys.exit("photo and render must be the same size and aligned")
    lp = render_drawing(open(a.draws[0]).read(), P.size, "#ff3030")
    lr = render_drawing(open(a.draws[1]).read(), P.size, "#30e0ff")
    both = Image.alpha_composite(lp, lr)
    black = Image.new("RGBA", P.size, (0, 0, 0, 255))
    panels = [crop(over(P, both), box), crop(over(R, both), box), crop(Image.alpha_composite(black, both).convert("RGB"), box)]
    w, h = panels[0].size
    out = Image.new("RGB", (3 * w + 20, h + 24), "white"); dr = ImageDraw.Draw(out)
    tag = "  STALE DRAWING: not for review" if stale else ""
    for i, (pn, nm) in enumerate(zip(panels, ["photo + both drawings" + tag, "render + both drawings" + tag,
                                              "drawings: photo red, render cyan" + tag])):
        out.paste(pn, (i * (w + 10), 24)); dr.text((i * (w + 10) + 4, 5), nm, fill="black")
    out.save(a.out); print(a.out)


if __name__ == "__main__":
    main()

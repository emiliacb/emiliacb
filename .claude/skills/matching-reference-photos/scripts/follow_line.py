#!/usr/bin/env python3
"""Follow one edge, crease, highlight or shadow line as far as it goes, in a photo and its render.

Where a large surface ends is read from its boundary lines (methods.md, method 5 "Extents
first"). By eye, a low-contrast boundary (dark on dark, a soft crease, a faint highlight line)
seems to fade out long before it does. This script follows the line with no fixed length, using
the multi-scale ridge tracing and noise floor of quadrants.py --trace: at each step it looks for
the line at 1, 2, 4 and 8 px of smoothing; it bridges stretches where the line is lost at every
smoothing, and it stops only when the line stays lost for longer than --max-gap px, or it meets
another line, the object's outline, or the frame. It prints where the line ends and why, and the
line's contrast along the way against the image's own noise.

Seeds (full-size photo px; heading in deg on screen, 0 = right, 90 = up), ';' between lines:
    "x,y,heading"              start at x,y where the line is clear, follow it both ways
    "x,y,heading,rx,ry"        the same line starts at rx,ry in the render (camera error)
    "x1,y1,x2,y2"              two points on the line (heading from the first to the second)
    "x1,y1,x2,y2,rx,ry"        two points, and the render's start
Pick the seed where the line is clearest and well away from where it meets another line.

Usage:
    python3 follow_line.py --photo p.png --render r.png --photo-mask p_mask.png --exr r.exr \
        --seed "520,262,0" --out follow/
    python3 follow_line.py --photo p.png --seed "520,262,0;600,330,180" --out follow/   # photo only
    python3 follow_line.py --self-test

Writes follow/line_NN.png (photo | render, both paths on both, each end marked and zoomed, the
contrast along each path; key printed in the image) and follow/lines.json. Each end is one of:
    lost         no line at any smoothing for more than --max-gap px past this point
    met line     the line ends on another line that runs across it (a T: a surface meets another)
    met outline  the line reaches the object's outline (needs --photo-mask / --exr / --render-mask)
    left frame   the line runs out of the image (it goes on: the photo doesn't show its end)
Open each line_NN.png: where a path jumps onto another line (a kink, a sudden turn, the zoom
shows two lines), the reported end is not that line's end; move the seed and run again.
Needs numpy and pillow; reuses quadrants.py (same folder).
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quadrants as Q  # noqa: E402  (box_blur, ridge_field, noise_sigma, read_mask, TRACE_SMOOTH)

ANG_TOL = 30.0      # a ridge pixel belongs to the followed line if it runs within this of the heading (deg)
TURN = 20.0         # max turn of the heading within 10 px of path (deg); sharper is a corner or another line
SNAP = 2.0          # how far across the line a step may snap (full-size px)


def _smooth(a, r):
    """The smoothing of quadrants._smooth_grad: three box passes over about r px."""
    rb = max(1, int(round(r / 1.7)))
    for _ in range(3):
        a = Q.box_blur(a, rb)
    return a


def _derivs(b):
    """First and second derivatives of a smoothed image (image axes, y down)."""
    import numpy as np
    bx = np.zeros_like(b); by = np.zeros_like(b); bxx = np.zeros_like(b); byy = np.zeros_like(b); bxy = np.zeros_like(b)
    bx[:, 1:-1] = (b[:, 2:] - b[:, :-2]) / 2; by[1:-1] = (b[2:] - b[:-2]) / 2
    bxx[:, 1:-1] = b[:, 2:] - 2 * b[:, 1:-1] + b[:, :-2]; byy[1:-1] = b[2:] - 2 * b[1:-1] + b[:-2]
    bxy[1:-1] = (bx[2:] - bx[:-2]) / 2
    return bx, by, bxx, byy, bxy


def _channels(b):
    """(gradient magnitude, its across-direction in rad), (largest |second derivative|, its
    across-direction): the first finds steps (an edge, a shadow edge), the second thin lines (a
    highlight or dark line) and creases where only the slope of the shading changes."""
    import numpy as np
    bx, by, bxx, byy, bxy = _derivs(b)
    G = np.hypot(bx, by); tg = np.arctan2(by, bx)
    th = 0.5 * np.arctan2(2 * bxy, bxx - byy)          # eigenvector of the larger eigenvalue
    m, q = 0.5 * (bxx + byy), np.hypot(0.5 * (bxx - byy), bxy)
    lp, lm = m + q, m - q
    Hm = np.maximum(np.abs(lp), np.abs(lm))
    th = np.where(np.abs(lm) > np.abs(lp), th + np.pi / 2, th)
    return (G, tg), (Hm, th)


def line_field(big, r, unit_noise, sigma):
    """(line angle 0..180 deg on screen, line mask, strength) of an enlarged grey image smoothed
    over about r px, as quadrants.ridge_field (same smoothing, same 3-sigma noise floor measured
    on unit noise enlarged like the image), with two changes for following a line a long way:
    a second-derivative channel next to the gradient one (creases where only the slope of the
    shading changes, and thin lines), and a ridge must stand out of its own values at +-r px
    across the line by more than the floor, so smooth shading and a smooth background (flat
    fields) are not lines; strength is that standing-out over the floor."""
    import numpy as np
    b = _smooth(big, r)
    chans = _channels(b)
    nch = _channels(_smooth(unit_noise, r))
    H, W = b.shape
    yy, xx = np.mgrid[:H, :W]
    off = max(2.0, r)
    best_s = np.zeros((H, W)); best_a = np.zeros((H, W)); mask = np.zeros((H, W), bool)
    for (v, t), (nv, _) in zip(chans, nch):
        floor = 3 * max(sigma, 0.5) * float(np.median(nv)) + 1e-9
        dx, dy = np.cos(t), np.sin(t)

        def at(o):
            return v[np.clip(np.round(yy + o * dy).astype(int), 0, H - 1), np.clip(np.round(xx + o * dx).astype(int), 0, W - 1)]
        prom = v - np.maximum(at(off), at(-off))   # how far the ridge stands out of what is around it
        ridge = (v >= at(1.0)) & (v >= at(-1.0)) & (prom > floor)
        st = prom / floor
        take = ridge & (st > best_s)
        best_s = np.where(take, st, best_s)
        best_a = np.where(take, (-np.degrees(t) + 90.0) % 180.0, best_a)   # across (image) -> line angle on screen, y up
        mask |= ridge
    return best_a, mask, best_s


class Fields:
    """Line fields of one image at each smoothing (line_field), on the image enlarged `scale`
    times; noise floor from the image's own per-pixel noise."""

    def __init__(self, im, smooths=Q.TRACE_SMOOTH, mask=None):
        import numpy as np
        from PIL import Image
        g = np.asarray(im.convert("L"), float)
        H, W = g.shape
        self.W, self.H = W, H
        self.scale = 2 if max(W, H) <= 2000 else 1
        s = self.scale
        if mask is not None and mask.any():
            ys, xs = np.nonzero(mask)
            sub = g[max(ys.min(), 0):ys.max() + 1, max(xs.min(), 0):xs.max() + 1]
            self.sigma = Q.noise_sigma(sub) if min(sub.shape) > 8 else Q.noise_sigma(g)
        else:
            self.sigma = Q.noise_sigma(g)
        big = im.convert("L").resize((W * s, H * s), Image.LANCZOS) if s > 1 else im.convert("L")
        n = 160
        un = np.random.default_rng(0).normal(0, 1, (n, n)).astype(np.float32)
        un = np.asarray(Image.fromarray(un, "F").resize((n * s, n * s), Image.LANCZOS), float) if s > 1 else un.astype(float)
        self.smooths = list(smooths)
        self.f = []
        bg = np.asarray(big, float)
        for sm in self.smooths:
            self.f.append(line_field(bg, sm * s, un, self.sigma))
        self.grey = g
        self.blur = {sm: Q.box_blur(Q.box_blur(Q.box_blur(g, max(1, int(round(sm / 1.7)))), max(1, int(round(sm / 1.7)))),
                                    max(1, int(round(sm / 1.7)))) for sm in self.smooths}

    def snap(self, k, q, h, reach):
        """Nearest ridge pixel of smoothing k to big-px point q, across the heading h, running
        within ANG_TOL of h. Returns (point, line angle) or None."""
        import numpy as np
        ang, m, _ = self.f[k]
        Hb, Wb = m.shape
        n = np.array([-h[1], h[0]])
        hd = math.degrees(math.atan2(-h[1], h[0])) % 180.0
        best = None
        for t in np.arange(-reach, reach + 0.5, 1.0):
            r = q + t * n
            xi, yi = int(round(r[0])), int(round(r[1]))
            if 0 <= xi < Wb and 0 <= yi < Hb and m[yi, xi]:
                da = abs(((ang[yi, xi] - hd) + 90) % 180 - 90)
                sc = abs(t) / self.scale + da / 10.0   # closest to the predicted point, then straightest
                if da <= ANG_TOL and (best is None or sc < best[0]):
                    best = (sc, r, ang[yi, xi])
        return None if best is None else (best[1], best[2])

    def across(self, k, p, h):
        """(contrast in levels across the line, strength over the 3-sigma floor) at big-px p."""
        import numpy as np
        sm = self.smooths[k]
        s = self.scale
        x, y = p[0] / s, p[1] / s
        n = np.array([-h[1], h[0]])
        d = max(2.0, 1.5 * sm)
        b = self.blur[sm]

        def at(px, py):
            return float(b[min(self.H - 1, max(0, int(round(py)))), min(self.W - 1, max(0, int(round(px))))])
        A, B, C = at(x + d * n[0], y + d * n[1]), at(x - d * n[0], y - d * n[1]), at(x, y)
        A2, B2 = at(x + 2 * d * n[0], y + 2 * d * n[1]), at(x - 2 * d * n[0], y - 2 * d * n[1])
        # levels the line stands out of smooth shading: a step (minus what a plain ramp gives) or
        # a thin line / crease (the middle off the mean of the two sides)
        c = max(2 * abs(A - B) - abs(A2 - B2), abs(A + B - 2 * C), 0.0)
        st = self.f[k][2]
        st_v = float(st[min(st.shape[0] - 1, int(round(p[1]))), min(st.shape[1] - 1, int(round(p[0])))])
        return c, st_v


def follow(F, seed, heading, max_gap=12.0, mask=None, edge=None):
    """Follow the line from seed (full px) along heading (deg on screen, y up) until it is lost
    at every smoothing for more than max_gap px, meets another line, the outline or the frame.
    Returns a dict: path (full px), per-point smoothing / contrast / strength, end, reason."""
    import numpy as np
    s = F.scale
    h = np.array([math.cos(math.radians(heading)), -math.sin(math.radians(heading))])
    q0 = np.array([seed[0] * s, seed[1] * s], float)
    start = None
    for k in range(len(F.smooths)):   # finest smoothing that has the line within 3 px of the seed
        for o in (0, 1, -1, 2, -2, 3, -3):
            r = F.snap(k, q0 + o * s * h, h, 3 * s)
            if r is not None:
                start = (k, r[0])
                break
        if start is not None:
            break
    if start is None:
        return {"path": [], "reason": "no line at the seed", "end": list(seed), "length": 0.0}
    k, p = start
    pts, ks, cs, sts, bridged = [p.copy()], [k], [], [], []
    c, st = F.across(k, p, h); cs.append(c); sts.append(st)
    gap, reason, step = 0.0, None, float(s)
    inside0 = None
    if mask is not None:
        inside0 = _in(mask, p / s) and not _in(edge, p / s)
    walk = p.copy()
    max_steps = int(6 * (F.W + F.H))
    hist = [h.copy()]                       # heading at each path point: a snap that turns the line
    for _ in range(max_steps):              # more than TURN deg within 10 px is another line's
        q = walk + step * h
        if not (2 * s <= q[0] < F.W * s - 2 * s and 2 * s <= q[1] < F.H * s - 2 * s):
            reason = "left frame"
            break
        order = [k] + [j for j in range(len(F.smooths)) if j != k]
        hb = hist[max(0, len(hist) - 10)]
        hit = None
        for j in order:
            r = F.snap(j, q, h, (SNAP + 0.25 * gap) * s)   # reach a little wider after each px lost
            if r is not None:
                d = np.array([math.cos(math.radians(r[1])), -math.sin(math.radians(r[1]))])
                d = d if d @ h >= 0 else -d
                hn = 0.85 * h + 0.15 * d; hn /= np.linalg.norm(hn)
                if (math.degrees(math.acos(max(-1.0, min(1.0, float(hn @ hb))))) > TURN
                        or math.degrees(math.acos(min(1.0, abs(float(d @ hb))))) > TURN):
                    continue   # the pixel runs another way than the line did 10 px back: a branch or a corner
                hit = (j, r, hn)
                break
        if hit is None:
            walk = q; gap += 1.0
            if gap > max_gap:
                reason = "lost"
                break
            continue
        j, (r, a), hn = hit
        if gap > 0:
            bridged.append([len(pts) - 1, len(pts), gap])
        gap = 0.0
        h = hn
        walk = r.copy(); k = j
        pts.append(r.copy()); ks.append(j); hist.append(h.copy())
        c, st = F.across(j, r, h); cs.append(c); sts.append(st)
        if mask is not None and inside0 and (not _in(mask, r / s) or _in(edge, r / s)):
            reason = "met outline"
            break
        if len(pts) > 40:   # closed on itself
            P = np.array(pts[:-30])
            if np.min(np.hypot(*(P - r).T)) < 1.0 * s:
                reason = "closed on itself"
                break
    else:
        reason = "step limit"
    if reason in ("lost", "left frame", "met outline") and len(pts) > 12:
        # an abrupt end is where the line's strength falls to half of what it had just before;
        # the smoothed field runs on a few px past it
        ref = float(np.median(sts[max(0, len(sts) - 60):max(1, len(sts) - 15)]))
        while len(pts) > 2 and sts[-1] < 0.5 * ref and reason == "lost":
            pts.pop(); ks.pop(); cs.pop(); sts.pop(); hist.pop()
        bridged = [b for b in bridged if b[1] < len(pts)]
    h = hist[-1]
    end = pts[-1]
    met = None
    if reason == "lost":
        if mask is not None and inside0 and _near(edge, end / s, max_gap + 4):
            reason = "met outline"   # the outline's own edge hides the last px: carry the end on to it
            for t in range(1, int((max_gap + 5) * s)):
                e2 = end + t * h
                if not _in(mask, e2 / s) or _in(edge, e2 / s):
                    pts.append(e2); ks.append(ks[-1]); cs.append(cs[-1]); sts.append(sts[-1]); hist.append(h.copy())
                    bridged.append([len(pts) - 2, len(pts) - 1, t / s])
                    break
        else:
            met = _crossing(F, end, h, max_gap)
            if met is not None:
                reason = "met line"
    path = [(float(x / s), float(y / s)) for x, y in pts]
    L = float(sum(math.hypot(path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1]) for i in range(len(path) - 1)))
    out = {"path": [[round(x, 2), round(y, 2)] for x, y in path], "smoothing": [F.smooths[j] for j in ks],
           "contrast": [round(v, 2) for v in cs], "strength": [round(v, 2) for v in sts],
           "bridged": [[a, b, round(g, 1)] for a, b, g in bridged], "end": [round(path[-1][0], 1), round(path[-1][1], 1)],
           "reason": reason, "length": round(L, 1), "heading_at_end": round(math.degrees(math.atan2(-h[1], h[0])), 1)}
    if met is not None:
        out["met_line_at"] = [round(met[0], 1), round(met[1], 1)]
        out["met_line_angle"] = round(met[2], 1)
    ch = _change(out)
    if ch is not None:
        out["changes_at"] = ch
    return out


def _change(r, w=20):
    """Where the followed line changes character: its contrast halves or doubles, or it is held
    only at 4x the smoothing it had, over w px on each side. A path that crosses onto another
    line (a soft shading line next to a crease, say) shows this; a line that only fades does too,
    so it is a place to look at, not an end. Returns the strongest such place or None."""
    import numpy as np
    c, sm, P = r["contrast"], r["smoothing"], r["path"]
    n = len(c)
    if n < 3 * w:
        return None
    best = None
    for i in range(w, n - w):
        cb, ca = float(np.median(c[i - w:i])), float(np.median(c[i:i + w]))
        sb, sa = float(np.median(sm[i - w:i])), float(np.median(sm[i:i + w]))
        rc = math.log2(max(ca, 0.3) / max(cb, 0.3)); rs = math.log2(sa / sb)
        score = max(abs(rc), rs / 2)
        if score >= 1.0 and (best is None or score > best[0]):
            best = (score, i, cb, ca, sb, sa)
    if best is None:
        return None
    _, i, cb, ca, sb, sa = best
    return {"at": [round(P[i][0], 1), round(P[i][1], 1)], "index": i, "contrast": [round(cb, 1), round(ca, 1)], "smoothing": [sb, sa]}


def _in(mask, p):
    if mask is None:
        return False
    x, y = int(round(p[0])), int(round(p[1]))
    return 0 <= y < mask.shape[0] and 0 <= x < mask.shape[1] and bool(mask[y, x])


def _near(mask, p, r):
    """Any mask pixel within r px of p (full px)."""
    if mask is None:
        return False
    x, y, r = int(round(p[0])), int(round(p[1])), int(math.ceil(r))
    return bool(mask[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1].any())


def _crossing(F, end, h, max_gap):
    """A line running across h (more than 35 deg off) within max_gap px ahead of the
    end, that itself runs on for max(12, 4 x smoothing) px or more (the rounded tip of the
    followed line is shorter): the followed line ends on it. Big px in, full px out."""
    import numpy as np
    s = F.scale
    hd = math.degrees(math.atan2(-h[1], h[0])) % 180.0
    n = np.array([-h[1], h[0]])
    for k, (ang, m, st) in enumerate(F.f):
        need = max(12.0, 4 * F.smooths[k]) * s
        for t in np.arange(0, (max_gap + 3) * s, 1.0):
            for u in np.arange(-(SNAP + F.smooths[k]) * s, (SNAP + F.smooths[k]) * s + 0.5, 1.0):
                r = end + t * h + u * n
                xi, yi = int(round(r[0])), int(round(r[1]))
                if not (0 <= yi < m.shape[0] and 0 <= xi < m.shape[1] and m[yi, xi]):
                    continue
                a0 = float(ang[yi, xi])
                if abs(((a0 - hd) + 90) % 180 - 90) <= 35:
                    continue
                if _span(ang, m, r, a0, need) >= need:
                    return (r[0] / s, r[1] / s, a0)
    return None


def _span(ang, m, p, a0, need):
    """How far (big px) the line through p running at a0 deg goes on, both ways together."""
    import numpy as np
    c = np.array([math.cos(math.radians(a0)), -math.sin(math.radians(a0))])
    n = np.array([-c[1], c[0]])
    tot = 0.0
    for sg in (1, -1):
        miss, t = 0, 0
        while miss <= 2 and tot < need:
            t += 1
            ok = False
            for u in (-1, 0, 1):
                q = p + sg * t * c + u * n
                xi, yi = int(round(q[0])), int(round(q[1]))
                if 0 <= yi < m.shape[0] and 0 <= xi < m.shape[1] and m[yi, xi] and abs(((ang[yi, xi] - a0) + 90) % 180 - 90) <= 20:
                    ok = True
                    break
            if ok:
                tot += 1; miss = 0
            else:
                miss += 1
    return tot


def follow_both(F, seed, heading, max_gap, mask, edge, both=True):
    fw = follow(F, seed, heading, max_gap, mask, edge)
    res = {"forward": fw}
    if both and fw["path"]:
        res["backward"] = follow(F, seed, heading + 180.0, max_gap, mask, edge)
    return res


def summary(r, sigma):
    if not r["path"]:
        return "no line found at the seed"
    c = sorted(r["contrast"])
    st = sorted(r["strength"])
    br = sum(g for _, _, g in r["bridged"])
    tail = r["contrast"][-max(3, len(c) // 10):]
    return (f"ends at ({r['end'][0]:.0f},{r['end'][1]:.0f}) after {r['length']:.0f} px: {r['reason']}"
            + (f" (at {r['met_line_at'][0]:.0f},{r['met_line_at'][1]:.0f}, running {r['met_line_angle']:.0f} deg)" if "met_line_at" in r else "")
            + f"; contrast median {c[len(c) // 2]:.1f} levels, last 10 % {sorted(tail)[len(tail) // 2]:.1f} (noise {sigma:.1f}/px),"
            f" strength median {st[len(st) // 2]:.1f}x floor; {len(r['bridged'])} gaps bridged ({br:.0f} px)"
            + (f"; CHANGES at ({r['changes_at']['at'][0]:.0f},{r['changes_at']['at'][1]:.0f}): contrast {r['changes_at']['contrast'][0]}"
               f" -> {r['changes_at']['contrast'][1]} levels, smoothing {r['changes_at']['smoothing'][0]:.0f} -> {r['changes_at']['smoothing'][1]:.0f} px"
               " (another line from here, or the line fading: look at the sheet)" if "changes_at" in r else ""))


def masks(m):
    """(mask, outline band 2 px wide inside it) from a bool array."""
    import numpy as np
    if m is None:
        return None, None
    er = Q.box_blur(m.astype(float), 2) > 0.999
    return m, m & ~er


def draw_sheet(P, R, res_p, res_r, seed, rseed, sig_p, sig_r, fn, title, notes=()):
    import numpy as np
    from PIL import Image, ImageDraw
    W, H = P.size
    ds = 1.0
    if W < 700:
        ds = 700 / W
    if W * ds > 1300:
        ds = 1300 / W
    size = (int(W * ds), int(H * ds))
    ims = [P.resize(size, Image.LANCZOS)] + ([R.resize(size, Image.LANCZOS)] if R is not None else [])
    RED, CYAN, YEL = (235, 50, 50), (40, 220, 230), (255, 220, 0)
    runs = [(res_p, RED, "photo")] + ([(res_r, CYAN, "render")] if res_r is not None else [])

    def paths(res):
        return [res[k] for k in ("forward", "backward") if k in res and res[k]["path"]]
    for im in ims:
        d = ImageDraw.Draw(im)
        for res, col, _ in runs:
            for r in paths(res):
                pl = [(x * ds, y * ds) for x, y in r["path"]]
                if len(pl) > 1:
                    d.line(pl, fill=col, width=2)
                for a, b, _g in r["bridged"]:   # bridged gaps: white
                    d.line([pl[a], pl[b]], fill=(255, 255, 255), width=2)
                ex, ey = pl[-1]
                d.line([(ex - 7, ey - 7), (ex + 7, ey + 7)], fill=col, width=3); d.line([(ex - 7, ey + 7), (ex + 7, ey - 7)], fill=col, width=3)
                if "changes_at" in r:   # where the line changes character: look there for a jump onto another line
                    cx, cy = r["changes_at"]["at"][0] * ds, r["changes_at"]["at"][1] * ds
                    d.ellipse([cx - 9, cy - 9, cx + 9, cy + 9], outline=(255, 0, 255), width=2)
        for sx, sy in ([seed] + ([rseed] if R is not None else [])):
            d.ellipse([sx * ds - 6, sy * ds - 6, sx * ds + 6, sy * ds + 6], outline=YEL, width=2)
    # row 2: zooms on every end, in its own image
    zooms = []
    for (res, col, nm), im0 in zip(runs, [P, R]):
        for kk in ("forward", "backward"):
            if kk in res and res[kk]["path"]:
                r = res[kk]; ex, ey = r["end"]; half = 40; z = 4
                box = (int(ex) - half, int(ey) - half, int(ex) + half, int(ey) + half)
                c = im0.crop(box).resize((2 * half * z, 2 * half * z), Image.LANCZOS)
                # stretch the contrast of the zoom so a faint line shows
                a = np.asarray(c, float); lo, hi = np.percentile(a, 1), np.percentile(a, 99)
                c = Image.fromarray(np.clip((a - lo) / max(hi - lo, 1) * 255, 0, 255).astype(np.uint8))
                dz = ImageDraw.Draw(c)
                pl = [((x - box[0]) * z, (y - box[1]) * z) for x, y in r["path"] if abs(x - ex) < half + 5 and abs(y - ey) < half + 5]
                if len(pl) > 1:
                    dz.line(pl, fill=col, width=2)
                dz.rectangle([0, 0, c.size[0], 16], fill=(0, 0, 0))
                dz.text((4, 3), f"{nm} {kk} end ({ex:.0f},{ey:.0f}): {r['reason']}  (x{z}, contrast stretched)", fill=YEL)
                zooms.append(c)
    # row 3: contrast along each path
    pw, ph = size[0] * len(ims) + 10 * (len(ims) - 1), 170
    plot = Image.new("RGB", (pw, ph), (25, 25, 25)); dp = ImageDraw.Draw(plot)
    allc = [v for res, _, _ in runs for r in paths(res) for v in r["contrast"]] + [1.0]
    cmax = max(4 * max(sig_p, sig_r or 0), np.percentile(allc, 98)) * 1.1
    xs_tot = max([len(r["contrast"]) for res, _, _ in runs for r in paths(res)] + [2])
    for res, col, _ in runs:
        for r in paths(res):
            v = r["contrast"]
            pl = [(10 + (pw - 20) * i / (xs_tot - 1), ph - 20 - (ph - 40) * min(c, cmax) / cmax) for i, c in enumerate(v)]
            if len(pl) > 1:
                dp.line(pl, fill=col, width=1)
    for sg, col in ((sig_p, RED), (sig_r, CYAN)):
        if sg:
            y = ph - 20 - (ph - 40) * sg / cmax
            for x in range(10, pw - 10, 12):
                dp.line([(x, y), (x + 6, y)], fill=col)
    dp.text((10, 4), f"contrast across the line along each path: x = px from the seed (each path starts at the left), y = 0..{cmax:.0f} levels; dashed = each image's noise per px "
                     f"(photo {sig_p:.1f}" + (f", render {sig_r:.1f}" if sig_r else "") + ")", fill=(230, 230, 230))
    zw = max([z.size[0] for z in zooms] + [1]); zrow = (zw + 10) * len(zooms)
    Wt = max(pw, zrow)
    zh = zooms[0].size[1] if zooms else 0
    top = 76 + 16 * len(notes)
    out = Image.new("RGB", (Wt, top + size[1] + 10 + zh + 10 + ph), "white")
    dr = ImageDraw.Draw(out)
    dr.text((4, 4), title, fill="black")
    dr.text((4, 20), "key: red = photo's line, cyan = render's line (both drawn on both images); X = where each stops; yellow circle = seed; "
                     "white = a gap lost at every smoothing and bridged", fill="black")
    dr.text((4, 36), "magenta circle = where the line changes (its contrast halves or doubles, or it needs 4x the smoothing): "
                     "look there for a jump onto another line", fill="black")
    dr.text((4, 52), "left: photo" + ("   right: render" if R is not None else "") + "   |   row 2: each end enlarged; row 3: contrast along the paths", fill="black")
    for i, t in enumerate(notes):
        dr.text((4, 68 + 16 * i), t, fill=(150, 0, 0) if t.startswith("photo") else (0, 110, 120) if t.startswith("render") else "black")
    for i, im in enumerate(ims):
        out.paste(im, (i * (size[0] + 10), top))
    for i, z in enumerate(zooms):
        out.paste(z, (i * (zw + 10), top + size[1] + 10))
    out.paste(plot, (0, top + size[1] + 10 + zh + 10))
    out.save(fn)


def parse_seed(t):
    v = [float(u) for u in t.split(",")]
    if len(v) in (3, 5):
        x, y, hd = v[:3]
        rs = (v[3], v[4]) if len(v) == 5 else (x, y)
    elif len(v) in (4, 6):
        x, y = v[0], v[1]
        hd = math.degrees(math.atan2(-(v[3] - v[1]), v[2] - v[0]))
        rs = (v[4], v[5]) if len(v) == 6 else (x, y)
    else:
        raise ValueError(f"seed '{t}': give x,y,heading[,rx,ry] or x1,y1,x2,y2[,rx,ry]")
    return (x, y), hd, rs


def self_test():
    """Synthetic lines with known ends, in noise of 1.5 levels per px: each must end where it
    really ends (within 4 px, along the line), for the right reason."""
    import numpy as np
    from PIL import Image
    rng = np.random.default_rng(5)
    H, W = 260, 480
    yy, xx = np.mgrid[:H, :W].astype(float)

    def step(y0, soft=0.0, x0=60, x1=400, slope=0.0):   # a step edge along y = y0 + slope*(x-x0), from x0 to x1
        d = yy - (y0 + slope * (xx - x0))
        e = 0.5 * (1 + np.tanh(d / (2 * soft))) if soft else (d > 0).astype(float)
        e = e * ((xx >= x0) & (xx <= x1))
        return e

    def ridge(y0, w=1.5, x0=60, x1=400):   # a thin bright line (a highlight on a crease)
        return np.exp(-((yy - y0) / w) ** 2 / 2) * ((xx >= x0) & (xx <= x1))

    def img(a, base=30.0, n=1.5):
        return Image.fromarray(np.clip(base + a + rng.normal(0, n, (H, W)), 0, 255).astype(np.uint8)).convert("RGB")
    cases = []
    cases.append(("sharp 10-level highlight line, ends at x=400", img(10 * ridge(130)), (120, 130, 0), (400, 130), "lost"))
    cases.append(("faint 3-level highlight line dark on dark (base 20), ends at x=400",
                  img(3 * ridge(130), base=20), (120, 130, 0), (400, 130), "lost"))
    cases.append(("4-level highlight line dark on dark, fading to nothing over x=370..410",
                  img(4 * ridge(130, x1=W) * np.clip((410 - xx) / 40, 0, 1), base=20), (120, 130, 0), (390, 130), "lost"))
    cases.append(("6-level line with an 8 px gap at x=250..258, ends at x=400", img(6 * ridge(130) * ~((xx > 250) & (xx < 258))),
                  (120, 130, 0), (400, 130), "lost"))
    cases.append(("6-level line with a 40 px gap at x=250..290: lost at the gap", img(6 * ridge(130) * ~((xx > 250) & (xx < 290))),
                  (120, 130, 0), (250, 130), "lost"))
    vert = lambda x0: np.exp(-((xx - x0) / 1.5) ** 2 / 2) * (yy > 40) * (yy < 220)
    cases.append(("6-level line ending on an 8-level line across it at x=330 (a T)", img(6 * ridge(130, x1=330) + 8 * vert(332)),
                  (120, 130, 0), (330, 130), "met line"))
    cases.append(("6-level line crossed by an 8-level line at x=250 (an X): goes on to x=400", img(6 * ridge(130) + 8 * vert(250)),
                  (120, 130, 0), (400, 130), "lost"))
    br = np.exp(-((yy - (130 - 0.577 * (xx - 250))) / 1.5) ** 2 / 2) * (xx > 250) * (xx < 400)
    cases.append(("6-level line with a branch leaving at 30 deg from x=250: keeps to the line, ends at x=400",
                  img(np.maximum(6 * ridge(130), 6 * br)), (120, 130, 0), (400, 130), "lost"))
    m = (xx > 30) & (xx < 360) & (yy > 40) & (yy < 220)
    cases.append(("5-level step inside an object whose outline is at x=360", img(5 * step(130, x1=470) * m + 40 * m, base=10),
                  (120, 130, 0), (360, 130), "met outline", m))
    cases.append(("8-level step running out of the frame", img(8 * step(130, x1=480)), (120, 130, 0), (W - 3, 130), "left frame"))
    cases.append(("6-level step bounding a region that ends at x=400 (its corner)", img(6 * step(130)), (120, 130, 0), (400, 130), "met line"))
    below = 0.5 * np.clip((xx - 400) / 40, 0, 1)        # slope below the crease: 0, rising to the slope above over x=400..440
    kink = np.where(yy < 130, 0.5, below) * (130 - yy)
    cases.append(("crease in shading (slope 0.5 levels/px above, flat below) dark on dark, fading over x=400..440",
                  img(kink, base=40), (120, 130, 0), (420, 130), "lost"))
    r0 = 160.0
    rr = np.hypot(xx - 240, yy - 250)
    th = np.degrees(np.arctan2(250 - yy, xx - 240))
    arc = np.exp(-((rr - r0) / 1.5) ** 2 / 2) * (th > 30) * (th < 150)
    cases.append(("6-level arc (radius 160 px) from 150 to 30 deg", img(6 * arc), (240, 90, 0),
                  (240 + r0 * math.cos(math.radians(30)), 250 - r0 * math.sin(math.radians(30))), "lost"))
    ok = True
    for c in cases:
        name, im, sd, want, why = c[:5]
        mk = c[5] if len(c) > 5 else None
        mask, edge = masks(mk)
        F = Fields(im, mask=mask)
        r = follow(F, sd[:2], sd[2], 12.0, mask, edge)
        e = r["end"] if r["path"] else [float("nan")] * 2
        hv = (math.cos(math.radians(r.get("heading_at_end", 0))), -math.sin(math.radians(r.get("heading_at_end", 0))))
        along = abs((e[0] - want[0]) * hv[0] + (e[1] - want[1]) * hv[1])
        err = math.hypot(e[0] - want[0], e[1] - want[1])
        tol = 12.0 if "fading" in name else 6.0 if why == "met line" else 4.0   # a fading line has no sharp end; a junction is as wide as the smoothing
        good = bool(r["path"]) and along <= tol and err <= tol + 3 and r["reason"] == why
        ok &= good
        print(f"{name}: ends at ({e[0]:.0f},{e[1]:.0f}) [{r['reason']}], true ({want[0]:.0f},{want[1]:.0f}) [{why}], off {along:.1f} px along the line, {err:.1f} px in all: "
              f"{'ok' if good else 'FAILED'}")
    print("self-test", "OK" if ok else "FAILED")
    sys.exit(0 if ok else 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--photo"); ap.add_argument("--render")
    ap.add_argument("--seed", help="'x,y,heading[,rx,ry]' or 'x1,y1,x2,y2[,rx,ry]', ';' between lines (full-size photo px)")
    ap.add_argument("--photo-mask", help="photo_mask.py PNG (white = object): an end on its outline is reported as 'met outline'")
    ap.add_argument("--exr", help="render EXR (Jolteon --exr): the render's object mask")
    ap.add_argument("--render-mask", help="render's object mask PNG instead of --exr")
    ap.add_argument("--max-gap", type=float, default=12.0, help="stop when the line is lost at every smoothing for longer than this (full px)")
    ap.add_argument("--one-way", action="store_true", help="follow only along the heading (default: both ways from the seed)")
    ap.add_argument("--out", default="follow")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test()
    if not (a.photo and a.seed):
        ap.error("--photo and --seed are required (or --self-test)")
    import numpy as np
    from PIL import Image
    P = Image.open(a.photo).convert("RGB")
    R = Image.open(a.render).convert("RGB") if a.render else None
    if R is not None and R.size != P.size:
        sys.exit(f"photo {P.size} and render {R.size} must be the same size and aligned (camera.md, 4a)")
    pm = np.asarray(Image.open(a.photo_mask).convert("L")) > 127 if a.photo_mask else None
    rm = None
    if a.exr:
        rm = Q.read_mask(a.exr)
    elif a.render_mask:
        rm = np.asarray(Image.open(a.render_mask).convert("L")) > 127
    for m, nm in ((pm, "--photo-mask"), (rm, "render mask")):
        if m is not None and m.shape != (P.size[1], P.size[0]):
            sys.exit(f"{nm} {m.shape[::-1]} must be the photo's size {P.size}")
    pm, pe = masks(pm); rm, re_ = masks(rm)
    os.makedirs(a.out, exist_ok=True)
    FP = Fields(P, mask=pm)
    FR = Fields(R, mask=rm) if R is not None else None
    allres = []
    for n, t in enumerate(a.seed.split(";")):
        sd, hd, rs = parse_seed(t)
        rp = follow_both(FP, sd, hd, a.max_gap, pm, pe, not a.one_way)
        rr = follow_both(FR, rs, hd, a.max_gap, rm, re_, not a.one_way) if FR is not None else None
        print(f"line {n:02d}  seed ({sd[0]:.0f},{sd[1]:.0f}) heading {hd:.0f} deg" + (f", render seed ({rs[0]:.0f},{rs[1]:.0f})" if R is not None else ""))
        notes = []

        def say(t):
            notes.append(t); print("  " + t)
        for kk in ("forward", "backward"):
            if kk not in rp and (rr is None or kk not in rr):
                continue
            lbl = "along the heading" if kk == "forward" else "against it"
            if kk in rp:
                say(f"photo  {kk:8s} ({lbl}): {summary(rp[kk], FP.sigma)}")
            if rr is not None and kk in rr:
                say(f"render {kk:8s} ({lbl}): {summary(rr[kk], FR.sigma)}")
            if rr is not None and kk in rp and kk in rr and rp[kk]["path"] and rr[kk]["path"]:
                dl = rp[kk]["length"] - rr[kk]["length"]
                de = math.hypot(rp[kk]["end"][0] - rr[kk]["end"][0], rp[kk]["end"][1] - rr[kk]["end"][1])
                flag = "  ENDS DIFFER" if de > 10 else ""
                say(f"-> ends {de:.0f} px apart; photo's line {'longer' if dl > 0 else 'shorter'} by {abs(dl):.0f} px{flag}")
        if rr is not None and all(not v["path"] for v in rr.values()) and any(v["path"] for v in rp.values()):
            say("no line in the render within 3 px of its seed (where the shapes differ, the photo's seed misses the "
                "render's line): find the render's own start first (follow_line.py --photo <render> --seed on its line) "
                "and pass it as x,y,heading,rx,ry")
        fn = os.path.join(a.out, f"line_{n:02d}.png")
        title = f"follow_line: line {n:02d} from ({sd[0]:.0f},{sd[1]:.0f}) heading {hd:.0f} deg; max gap {a.max_gap:.0f} px"
        draw_sheet(P, R, rp, rr, sd, rs, FP.sigma, FR.sigma if FR else None, fn, title, notes)
        allres.append({"line": n, "seed": list(sd), "heading": hd, "render_seed": list(rs) if R is not None else None,
                       "photo": rp, "render": rr, "noise_photo": round(FP.sigma, 2), "noise_render": round(FR.sigma, 2) if FR else None,
                       "sheet": fn})
        print(f"  wrote {fn}")
    json.dump({"photo": a.photo, "render": a.render, "max_gap": a.max_gap, "lines": allres}, open(os.path.join(a.out, "lines.json"), "w"), indent=1)
    print(f"wrote {os.path.join(a.out, 'lines.json')}")


if __name__ == "__main__":
    main()

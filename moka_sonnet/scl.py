"""Tiny helpers that emit Sculta-Pipe text.  All coordinates in mm (script starts with units("mm"))."""
import math

C8 = math.cos(math.pi / 8)          # octagon: circumradius = apothem / C8
OCT_ROT = 22.5                      # revolve(segs=8) puts a vertex on +X; rotate so FLATS face +-X/+-Y


def n(x):
    """6-decimal number (skill: emit coordinates with 6 decimals vs GRAZING_GAP)."""
    s = f"{x:.6f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def v3(x, y, z):
    return f"({n(x)}, {n(y)}, {n(z)})"


def pts2(points):
    return "[" + ", ".join(f"({n(a)}, {n(b)})" for a, b in points) + "]"


def pts3(points):
    return "[" + ", ".join(v3(*p) for p in points) + "]"


def rev8(profile_az):
    """Octagonal revolve from (apothem, z) pairs.  Flats face +-X/+-Y."""
    pr = [(a / C8, z) for a, z in profile_az]
    return f"revolve({pts2(pr)}, segs=8) | rot(0, 0, {n(OCT_ROT)})"


def rev(profile_rz, segs=64):
    return f"revolve({pts2(profile_rz)}, segs={segs})"


def cylz(r, h, z0, segs=64, at=(0, 0)):
    return f"cyl({n(r)}, {n(h)}, segs={segs}, z0={n(z0)}, at=({n(at[0])}, {n(at[1])}, {n(z0)}))"


def lerp(x0, y0, x1, y1, x):
    return y0 + (y1 - y0) * (x - x0) / (x1 - x0)


def smooth_path(ctrl, segs_per=10):
    """Catmull-Rom through control points -> dense polyline (list of tuples)."""
    pts = [ctrl[0]] + list(ctrl) + [ctrl[-1]]
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        for k in range(segs_per):
            t = k / segs_per
            t2, t3 = t * t, t * t * t
            out.append(tuple(
                0.5 * ((2 * b) + (-a + c) * t + (2 * a - 5 * b + 4 * c - d) * t2 + (-a + 3 * b - 3 * c + d) * t3)
                for a, b, c, d in zip(p0, p1, p2, p3)))
    out.append(tuple(ctrl[-1]))
    return out


class Script:
    """Collects statements; keeps parts in order; names stay stable across variants."""

    def __init__(self):
        self.lines = ['units("mm")']
        self.parts = []

    def comment(self, text):
        self.lines.append(f"# {text}")

    def raw(self, text):
        self.lines.append(text)

    def helper(self, name, expr):
        assert name.startswith("_")
        self.lines.append(f"{name} = {expr}")

    def part(self, name, expr):
        assert not name.startswith("_")
        self.parts.append(name)
        self.lines.append(f"{name} = {expr}")

    def text(self):
        return "\n".join(self.lines) + "\n"

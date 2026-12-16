"""Small helpers that emit Sculta-Pipe text from Python numbers."""
import math


def f(v):
    """6-decimal coordinates (modeling-with-sculta: avoids GRAZING_GAP from rounding)."""
    s = f"{v:.6f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def t3(p):
    return f"({f(p[0])},{f(p[1])},{f(p[2])})"


def t2(p):
    return f"({f(p[0])},{f(p[1])})"


def l2(pts):
    return "[" + ",".join(t2(p) for p in pts) + "]"


def l3(pts):
    return "[" + ",".join(t3(p) for p in pts) + "]"


def rounded_octagon(a, rc, n_arc, phase_deg=0.0):
    """Octagon with apothem `a`, facet normals at phase+k*45 deg, corner radius rc."""
    rc = max(rc, 0.05)
    pts = []
    d = (a - rc) / math.cos(math.radians(22.5))
    for k in range(8):
        th0 = math.radians(phase_deg + 45.0 * k)
        mid = th0 + math.radians(22.5)
        cx, cy = d * math.cos(mid), d * math.sin(mid)
        for i in range(n_arc + 1):
            ph = th0 + math.radians(45.0) * i / n_arc
            pts.append((cx + rc * math.cos(ph), cy + rc * math.sin(ph)))
    return pts


def oct_frustum_sections(z0, z1, a0, a1, rc, rbot, rtop, nround=4):
    """(z, apothem, corner radius) sections of an octagonal frustum whose bottom and
    top edges are rounded with radii rbot / rtop (quarter-circle approximation)."""
    def a_lin(z):
        return a0 + (a1 - a0) * (z - z0) / (z1 - z0)
    secs = []
    if rbot > 0:
        for i in range(nround + 1):
            ph = math.radians(90.0 * i / nround)
            z = z0 + rbot * (1 - math.cos(ph))
            inset = rbot * (1 - math.sin(ph))
            secs.append((z, a_lin(z0 + rbot) - inset, rc - inset))
    else:
        secs.append((z0, a_lin(z0), rc))
    if rtop > 0:
        for i in range(nround + 1):
            ph = math.radians(90.0 * i / nround)
            z = z1 - rtop + rtop * math.sin(ph)
            inset = rtop * (1 - math.cos(ph))
            secs.append((z, a_lin(z1 - rtop) - inset, rc - inset))
    else:
        secs.append((z1, a_lin(z1), rc))
    return secs


def oct_loft(sections, n_arc, phase_deg=0.0):
    body = ",".join(f"({f(z)},{l2(rounded_octagon(a, rc, n_arc, phase_deg))})"
                    for z, a, rc in sections)
    return f"loft([{body}])"


def hex_grid(pitch, rmax, rmin=0.0):
    """Hexagonal hole pattern inside an annulus."""
    pts = []
    rows = int(rmax / (pitch * 0.866)) + 2
    for j in range(-rows, rows + 1):
        y = j * pitch * 0.8660254
        off = 0.5 * pitch if j % 2 else 0.0
        cols = int(rmax / pitch) + 2
        for i in range(-cols, cols + 1):
            x = i * pitch + off
            r = math.hypot(x, y)
            if rmin <= r <= rmax:
                pts.append((x, y))
    return pts


def facet_frame(az_deg, a0, a1, z0, z1, z):
    """Point on an octagon facet (normal at az) at height z, plus the facet's unit
    outward normal (tilted by the taper) -> (point, normal)."""
    az = math.radians(az_deg)
    a = a0 + (a1 - a0) * (z - z0) / (z1 - z0)
    slope = (a1 - a0) / (z1 - z0)          # da/dz
    nz = -slope
    nr = 1.0
    L = math.hypot(nr, nz)
    n = (math.cos(az) * nr / L, math.sin(az) * nr / L, nz / L)
    p = (a * math.cos(az), a * math.sin(az), z)
    return p, n


def smooth_closed(pts, iters=2):
    """Chaikin corner cutting on a closed 2D polygon (rounds an angular outline)."""
    for _ in range(iters):
        out = []
        n = len(pts)
        for i in range(n):
            p, q = pts[i], pts[(i + 1) % n]
            out.append((0.75 * p[0] + 0.25 * q[0], 0.75 * p[1] + 0.25 * q[1]))
            out.append((0.25 * p[0] + 0.75 * q[0], 0.25 * p[1] + 0.75 * q[1]))
        pts = out
    return pts


def ccw(pts):
    """Return the polygon in counter-clockwise order."""
    area = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        area += x0 * y1 - x1 * y0
    return pts if area > 0 else list(reversed(pts))

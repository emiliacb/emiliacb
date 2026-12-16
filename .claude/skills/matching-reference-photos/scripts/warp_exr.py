#!/usr/bin/env python3
"""Warp a Jolteon EXR onto the photo's pixels with the same affine you used for the render's PNG,
keeping every channel's exact bits (nearest neighbour) and the header, so the Cryptomatte ids and
manifest survive and part_masks.py, depth_compare.py and fitting-light-to-photos' fit_light.py still see each part.

    python3 warp_exr.py --exr raw.exr --affine a,b,c,d,e,f --size W,H --out aligned.exr

--affine is PIL's Image.transform(AFFINE) data: the output pixel (x, y) takes the input pixel
(a*x + b*y + c, d*x + e*y + f). Pass the same six numbers your PNG warp uses. Pixels that land
outside the input get 0 in every channel (no object). Bilinear resampling would blend the
Cryptomatte ids of two parts into an id that belongs to neither, so it is never used here.

Checked on a Jolteon EXR (640x400, scale 0.93, roll 3 deg): the same ids as PIL's NEAREST transform
on all but 2 of 228000 pixels (ties on pixel edges), manifest kept, and part_masks.py reads it.
Reads and writes uncompressed scanline OpenEXR, which is what Jolteon --exr writes. Needs numpy.
Self-test: --self-test
"""
import argparse
import os
import struct
import sys
import tempfile


def read_raw(path):
    """-> (list of (name, type, bytes) header attributes, [(channel, pixel type)], {channel: array}, W, H)."""
    import numpy as np
    d = open(path, "rb").read()
    if d[:4] != b"v/1\x01":
        sys.exit(f"{path} is not an OpenEXR file")
    p, attrs = 8, []
    while d[p] != 0:
        e = d.index(b"\0", p); name = d[p:e].decode(); p = e + 1
        e = d.index(b"\0", p); typ = d[p:e].decode(); p = e + 1
        sz = struct.unpack_from("<i", d, p)[0]; p += 4
        attrs.append((name, typ, d[p:p + sz])); p += sz
    p += 1
    A = {n: v for n, _, v in attrs}
    if A["compression"][0] != 0:
        sys.exit("only uncompressed EXR is supported (Jolteon --exr writes it)")
    v, chans, q = A["channels"], [], 0
    while v[q] != 0:
        e = v.index(b"\0", q); n = v[q:e].decode(); q = e + 1
        chans.append((n, struct.unpack_from("<i", v, q)[0])); q += 16
    x0, y0, x1, y1 = struct.unpack("<4i", A["dataWindow"]); W, H = x1 - x0 + 1, y1 - y0 + 1
    dt = {0: np.uint32, 1: np.uint16, 2: np.uint32}   # raw bits: half as uint16, float and uint as uint32
    out = {n: np.zeros((H, W), dt[t]) for n, t in chans}
    for o in struct.unpack_from(f"<{H}Q", d, p):
        y = struct.unpack_from("<i", d, o)[0]; q = o + 8
        for n, t in chans:
            w = 2 if t == 1 else 4
            out[n][y - y0] = np.frombuffer(d, dt[t], W, q); q += w * W
    return attrs, chans, out, W, H


def write_raw(path, attrs, chans, data, W, H):
    """Uncompressed scanline EXR with the given attributes, data and display windows set to W x H."""
    win = struct.pack("<4i", 0, 0, W - 1, H - 1)
    hdr = b"v/1\x01" + struct.pack("<i", 2)
    for name, typ, val in attrs:
        if name in ("dataWindow", "displayWindow"):
            val = win
        hdr += name.encode() + b"\0" + typ.encode() + b"\0" + struct.pack("<i", len(val)) + val
    hdr += b"\0"
    rows = []
    for y in range(H):
        rows.append(struct.pack("<ii", y, sum((2 if t == 1 else 4) * W for _, t in chans)) + b"".join(data[n][y].tobytes() for n, _ in chans))
    off, table = len(hdr) + 8 * H, []
    for r in rows:
        table.append(off); off += len(r)
    open(path, "wb").write(hdr + struct.pack(f"<{H}Q", *table) + b"".join(rows))


def warp(arr, aff, W, H):
    import numpy as np
    a, b, c, d, e, f = aff
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float64) + 0.5
    sx, sy = a * xx + b * yy + c, d * xx + e * yy + f
    ix, iy = np.floor(sx).astype(int), np.floor(sy).astype(int)
    ok = (ix >= 0) & (iy >= 0) & (ix < arr.shape[1]) & (iy < arr.shape[0])
    out = np.zeros((H, W), arr.dtype)
    out[ok] = arr[iy[ok], ix[ok]]
    return out


def run(src, aff, W, H, dst):
    attrs, chans, data, w0, h0 = read_raw(src)
    names = [n for n, _ in chans]
    order = sorted(chans, key=lambda c: c[0])   # EXR stores channels in alphabetical order
    write_raw(dst, attrs, order, {n: warp(data[n], aff, W, H) for n in names}, W, H)
    print(f"{src} ({w0}x{h0}) -> {dst} ({W}x{H}), channels {', '.join(names)}")


def self_test():
    import numpy as np
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from depth_compare import read_exr
    d = tempfile.mkdtemp(); src, dst = os.path.join(d, "a.exr"), os.path.join(d, "b.exr")
    ids = np.zeros((40, 60), np.float32); ids[10:20, 10:30] = np.uint32(0x1234abcd).view(np.float32)
    z = np.full((40, 60), 5.0, np.float32)
    attrs = [("channels", "chlist", b"".join(n.encode() + b"\0" + struct.pack("<i", 2) + b"\0\0\0\0" + struct.pack("<ii", 1, 1) for n in ("CryptoObject00.R", "Z")) + b"\0"),
             ("compression", "compression", b"\0"), ("dataWindow", "box2i", struct.pack("<4i", 0, 0, 59, 39)),
             ("displayWindow", "box2i", struct.pack("<4i", 0, 0, 59, 39)), ("lineOrder", "lineOrder", b"\0"),
             ("pixelAspectRatio", "float", struct.pack("<f", 1)), ("screenWindowCenter", "v2f", struct.pack("<2f", 0, 0)),
             ("screenWindowWidth", "float", struct.pack("<f", 1)), ("cryptomatte/abc/manifest", "string", b'{"part":"1234abcd"}')]
    write_raw(src, attrs, [("CryptoObject00.R", 2), ("Z", 2)], {"CryptoObject00.R": ids.view(np.uint32), "Z": z.view(np.uint32)}, 60, 40)
    run(src, (1, 0, 5, 0, 1, 3), 50, 30, dst)          # shift by (5, 3), crop to 50 x 30
    ch, hdr = read_exr(dst)
    got = ch["CryptoObject00.R"].view(np.uint32)
    assert got.shape == (30, 50) and (got[7:17, 5:25] == 0x1234abcd).all() and got[0, 0] == 0, "ids moved wrongly or changed"
    assert "cryptomatte/abc/manifest" in hdr
    print("self-test OK")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exr"); ap.add_argument("--affine", help="a,b,c,d,e,f as for PIL Image.transform(AFFINE)")
    ap.add_argument("--size", help="W,H of the photo"); ap.add_argument("--out"); ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    try:
        import numpy  # noqa: F401
    except ImportError:
        sys.exit("needs numpy")
    if a.self_test:
        return self_test()
    if not (a.exr and a.affine and a.size and a.out):
        ap.error("--exr, --affine, --size and --out are required (or --self-test)")
    aff = [float(v) for v in a.affine.split(",")]; W, H = (int(v) for v in a.size.split(","))
    if len(aff) != 6:
        ap.error("--affine needs six numbers")
    run(a.exr, aff, W, H, a.out)


if __name__ == "__main__":
    main()

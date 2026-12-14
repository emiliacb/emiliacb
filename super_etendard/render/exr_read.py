"""Minimal reader for Jolteon's uncompressed scanline OpenEXR (Z depth + Cryptomatte).

read_exr(path) -> (channels: dict name -> HxW float32 array, header: dict)
crypto_ids(ch, header) -> HxW array of part names index + list of names (rank-0 object)
"""
import json
import struct

import numpy as np


def read_exr(path):
    d = open(path, "rb").read()
    assert d[:4] == b"v/1\x01", "not an OpenEXR file"
    p, hdr = 8, {}
    while d[p] != 0:
        e = d.index(b"\0", p); name = d[p:e].decode(); p = e + 1
        e = d.index(b"\0", p); typ = d[p:e].decode(); p = e + 1
        sz = struct.unpack_from("<i", d, p)[0]; p += 4
        hdr[name] = (typ, d[p:p + sz]); p += sz
    p += 1
    v = hdr["channels"][1]
    chans, q = [], 0
    while v[q] != 0:
        e = v.index(b"\0", q); n = v[q:e].decode(); q = e + 1
        pt = struct.unpack_from("<i", v, q)[0]; q += 16
        chans.append((n, pt))
    assert hdr["compression"][1][0] == 0, "only uncompressed EXR is supported"
    x0, y0, x1, y1 = struct.unpack("<4i", hdr["dataWindow"][1])
    W, H = x1 - x0 + 1, y1 - y0 + 1
    offs = struct.unpack_from(f"<{H}Q", d, p)
    out = {n: np.zeros((H, W), np.float32) for n, _ in chans}
    for o in offs:
        y, size = struct.unpack_from("<ii", d, o)
        q = o + 8
        for n, pt in chans:
            if pt == 1:
                a = np.frombuffer(d, np.float16, W, q).astype(np.float32); q += 2 * W
            elif pt == 2:
                a = np.frombuffer(d, np.float32, W, q); q += 4 * W
            else:
                a = np.frombuffer(d, np.uint32, W, q).astype(np.float32); q += 4 * W
            out[n][y - y0] = a
    meta = {k: v for k, v in hdr.items()}
    return out, meta


def crypto_ids(ch, meta):
    """rank-0 object id per pixel as an index into the returned name list (-1 = background)."""
    man_key = [k for k in meta if k.endswith("/manifest")][0]
    man = json.loads(meta[man_key][1].decode())
    names = list(man)
    lut = {np.uint32(int(h, 16)).view(np.float32).item(): i for i, h in enumerate(man.values())}
    idf = ch["CryptoObject00.R"]
    cov = ch["CryptoObject00.G"]
    flat = idf.ravel()
    ids = np.full(flat.shape, -1, np.int32)
    uniq = np.unique(flat)
    for u in uniq:
        i = lut.get(float(u))
        if i is not None:
            ids[flat == u] = i
    ids = ids.reshape(idf.shape)
    ids[cov <= 0.0] = -1
    return ids, names

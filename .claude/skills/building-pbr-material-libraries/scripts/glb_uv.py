#!/usr/bin/env python3
"""Add box-projected TEXCOORD_0 + TANGENT to chosen nodes of a GLB, one texture atlas per group.

Sculta GLBs carry no UVs unless a part uses `| unwrap()`. This pass gives a group of nodes one
shared atlas at a fixed texel density (PX_PER_M), so a painting script can work in metres.
Geometry is unchanged: positions and normals are copied as they are.

Frame: Jolteon world (Z up). A GLB point (x, y, z) is (x, -z, y) there; node T.R.S is applied
(no node hierarchy, as Sculta writes it). Each triangle goes to the region of its face normal's
dominant axis (+X -X +Y -Y +Z -Z) and is projected orthographically onto that plane:
  +-X: u=y v=z   +-Y: u=x v=z   +-Z: u=x v=y      (v grows towards image row 0)
Regions are stacked vertically in the atlas. Triangles are un-indexed (each keeps 3 own
vertices) so no vertex sits in two regions. Every node in a group gets its own mesh copy, so
instanced meshes do not share the new UVs. Surfaces that face the same way and overlap in
projection share texels: the bake (bake_textures.py) gives those texels to the outermost one.

Tangent frame written: T = +u, bitangent (sign w) = direction of increasing image row.
A normal map baked with n = (-dh/du, -dh/drow, 1) matches it (bake_textures.py does this).

Writes OUT.glb and a layout JSON that bake_textures.py reads.

  glb_uv.py in.glb out.glb --layout atlas.json --group body:300:hull,deck --group fin:400:fin_l,fin_r
  glb_uv.py --list in.glb          # node names
  glb_uv.py --self-test
"""
import argparse
import json
import os
import struct
import sys
import tempfile

import numpy as np

REGIONS = {"+X": (1, 2), "-X": (1, 2), "+Y": (0, 2), "-Y": (0, 2), "+Z": (0, 1), "-Z": (0, 1)}
AXIS = {"X": 0, "Y": 1, "Z": 2}


# ---------------------------------------------------------------- GLB io
def read_glb(path):
    d = open(path, "rb").read()
    if d[:4] != b"glTF":
        raise SystemExit(f"{path}: not a GLB")
    jlen = struct.unpack_from("<I", d, 12)[0]
    g = json.loads(d[20:20 + jlen])
    off = 20 + jlen
    binb = b""
    if off < len(d):
        blen = struct.unpack_from("<I", d, off)[0]
        binb = d[off + 8: off + 8 + blen]
    return g, binb


def write_glb(path, g, binb):
    js = json.dumps(g, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    binb = bytes(binb) + b"\0" * ((4 - len(binb) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(binb)
    out = struct.pack("<III", 0x46546C67, 2, total)
    out += struct.pack("<II", len(js), 0x4E4F534A) + js
    out += struct.pack("<II", len(binb), 0x004E4942) + binb
    open(path, "wb").write(out)


def node_matrix(node):
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(4, 4).T
    t = node.get("translation", [0, 0, 0])
    x, y, z, w = node.get("rotation", [0, 0, 0, 1])
    sc = node.get("scale", [1, 1, 1])
    r = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m = np.eye(4)
    m[:3, :3] = r * np.array(sc, float)[None, :]
    m[:3, 3] = t
    return m


def accessor(g, binb, i):
    acc = g["accessors"][i]
    bv = g["bufferViews"][acc["bufferView"]]
    ncomp = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[acc["type"]]
    dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[acc["componentType"]]
    isz = np.dtype(dt).itemsize
    stride = bv.get("byteStride", ncomp * isz)
    off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    raw = np.frombuffer(binb, dtype=np.uint8, count=stride * (acc["count"] - 1) + ncomp * isz, offset=off)
    out = np.lib.stride_tricks.as_strided(raw, shape=(acc["count"], ncomp * isz), strides=(stride, 1)).copy()
    return out.view(dt).reshape(acc["count"], ncomp)


class Blob:
    """Appends arrays to the GLB binary chunk as new bufferViews + accessors."""

    def __init__(self, g, binb):
        self.g, self.buf = g, bytearray(binb)
        g.setdefault("bufferViews", [])
        g.setdefault("accessors", [])
        if not g.get("buffers"):
            g["buffers"] = [{"byteLength": 0}]

    def add(self, arr, target=34962, minmax=False):
        arr = np.ascontiguousarray(arr)
        while len(self.buf) % 4:
            self.buf.append(0)
        off = len(self.buf)
        self.buf += arr.tobytes()
        self.g["bufferViews"].append({"buffer": 0, "byteOffset": off, "byteLength": arr.nbytes, "target": target})
        ct = {np.float32: 5126, np.uint32: 5125}[arr.dtype.type]
        acc = {"bufferView": len(self.g["bufferViews"]) - 1, "componentType": ct, "count": int(arr.shape[0]),
               "type": {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4"}[1 if arr.ndim == 1 else arr.shape[1]]}
        if minmax:
            acc["min"] = arr.min(0).tolist()
            acc["max"] = arr.max(0).tolist()
        self.g["accessors"].append(acc)
        return len(self.g["accessors"]) - 1

    def finish(self):
        self.g["buffers"][0]["byteLength"] = len(self.buf)
        return bytes(self.buf)


def glb_to_world(v):
    """GLB Y-up -> Jolteon world Z-up: (x, y, z) -> (x, -z, y). Works for points and directions."""
    return np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1)


def world_to_glb(v):
    return np.stack([v[:, 0], v[:, 2], -v[:, 1]], 1)


# ---------------------------------------------------------------- projection
def region_of(fn):
    """face normals (world) -> region name per face."""
    a = np.abs(fn)
    k = np.argmax(a, 1)
    names = np.array(["X", "Y", "Z"])[k]
    sign = np.where(fn[np.arange(len(fn)), k] >= 0, "+", "-")
    return np.char.add(sign, names)


def mesh_nodes(g):
    return {n["name"]: n for n in g.get("nodes", []) if "mesh" in n and "name" in n}


def world_tris(g, binb, node, prim):
    """un-indexed per-corner positions/normals: local GLB, world (Jolteon) and the node matrix."""
    m = node_matrix(node)
    M3 = m[:3, :3]
    V = accessor(g, binb, prim["attributes"]["POSITION"]).astype(np.float64)
    if "NORMAL" not in prim["attributes"]:
        raise SystemExit(f"{node['name']}: primitive has no NORMAL")
    N = accessor(g, binb, prim["attributes"]["NORMAL"]).astype(np.float64)
    if "indices" in prim:
        idx = accessor(g, binb, prim["indices"]).reshape(-1).astype(np.int64)
    else:
        idx = np.arange(len(V))
    if prim.get("mode", 4) != 4:
        raise SystemExit(f"{node['name']}: only triangle primitives are supported")
    v, n = V[idx], N[idx]
    vw = glb_to_world(v @ M3.T + m[:3, 3])
    nw = glb_to_world(n @ np.linalg.inv(M3))
    nw /= np.linalg.norm(nw, axis=1, keepdims=True) + 1e-20
    return v, n, vw, nw, M3, idx


def add_uvs(g, binb, groups, pad=6):
    """groups: list of (name, px_per_m, [node names]). Returns (new binary, layout dict)."""
    blob = Blob(g, binb)
    byname = mesh_nodes(g)
    layout = {}
    seen = set()
    for gname, ppm, parts in groups:
        missing = [p for p in parts if p not in byname]
        if missing:
            raise SystemExit(f"group {gname}: nodes not in the GLB: {missing} (see --list)")
        dup = seen.intersection(parts)
        if dup:
            raise SystemExit(f"group {gname}: nodes already in another group: {sorted(dup)}")
        seen.update(parts)
        tri = []
        for pn in parts:
            node = byname[pn]
            prims = json.loads(json.dumps(g["meshes"][node["mesh"]]["primitives"]))
            g["meshes"].append({"name": pn, "primitives": prims})
            node["mesh"] = len(g["meshes"]) - 1
            for p in prims:
                v, n, vw, nw, M3, idx = world_tris(g, binb, node, p)
                fn = nw.reshape(-1, 3, 3).mean(1)
                reg = np.repeat(region_of(fn), 3)
                extra = {}
                for k, ai in p["attributes"].items():
                    if k.startswith(("COLOR_", "TEXCOORD_")) and k != "TEXCOORD_0":
                        acc = g["accessors"][ai]
                        a = accessor(g, binb, ai).astype(np.float32)[idx]
                        if acc["componentType"] != 5126:       # normalized integers -> 0..1 floats
                            a /= {5121: 255.0, 5123: 65535.0}.get(acc["componentType"], 1.0)
                        extra[k] = a
                    elif k.startswith(("JOINTS_", "WEIGHTS_")):
                        raise SystemExit(f"{pn}: skinned meshes are not supported")
                tri.append((p, v, n, vw, nw, reg, M3, extra))
        allw = np.concatenate([t[3] for t in tri])
        lo, hi = allw.min(0) - 2.0 / ppm, allw.max(0) + 2.0 / ppm
        regs, y0, W = {}, 0, 0
        for rn, (ua, va) in REGIONS.items():
            if not any((t[5] == rn).any() for t in tri):
                continue
            w = int(np.ceil((hi[ua] - lo[ua]) * ppm)) + 2 * pad
            h = int(np.ceil((hi[va] - lo[va]) * ppm)) + 2 * pad
            regs[rn] = dict(u_axis=ua, v_axis=va, x0=0, y0=y0, w=w, h=h,
                            u_lo=float(lo[ua]), v_hi=float(hi[va]))
            y0 += h
            W = max(W, w)
        H = y0
        if W * H > 16384 * 16384:
            raise SystemExit(f"group {gname}: atlas {W}x{H} too large; lower PX_PER_M or split the group")
        for p, v, n, vw, nw, reg, M3, extra in tri:
            uv = np.zeros((len(v), 2))
            Tw = np.zeros((len(v), 3))
            Bw = np.zeros((len(v), 3))
            for rn, R in regs.items():
                s = reg == rn
                ua, va = R["u_axis"], R["v_axis"]
                px = R["x0"] + pad + (vw[s, ua] - R["u_lo"]) * ppm
                py = R["y0"] + pad + (R["v_hi"] - vw[s, va]) * ppm
                uv[s, 0], uv[s, 1] = px / W, py / H
                Tw[s, ua] = 1.0
                Bw[s, va] = -1.0          # image rows run towards -v
            Tn = Tw - nw * np.sum(Tw * nw, 1, keepdims=True)
            bad = np.linalg.norm(Tn, axis=1) < 1e-4
            Tn[bad] = Bw[bad] - nw[bad] * np.sum(Bw[bad] * nw[bad], 1, keepdims=True)
            Tn /= np.linalg.norm(Tn, axis=1, keepdims=True) + 1e-20
            wsign = np.sign(np.sum(np.cross(nw, Tn) * Bw, 1))
            wsign[wsign == 0] = 1.0
            Tl = world_to_glb(Tn) @ np.linalg.inv(M3).T      # world direction -> node-local
            Tl /= np.linalg.norm(Tl, axis=1, keepdims=True) + 1e-20
            if np.linalg.det(M3) < 0:
                wsign = -wsign
            tan = np.concatenate([Tl, wsign[:, None]], 1).astype(np.float32)
            keep = {k: blob.add(a) for k, a in extra.items()}
            p["attributes"] = dict(keep,
                                   POSITION=blob.add(v.astype(np.float32), minmax=True),
                                   NORMAL=blob.add(n.astype(np.float32)),
                                   TEXCOORD_0=blob.add(uv.astype(np.float32)),
                                   TANGENT=blob.add(tan))
            p["indices"] = blob.add(np.arange(len(v), dtype=np.uint32), target=34963)
            p.pop("targets", None)
        layout[gname] = dict(ppm=ppm, W=W, H=H, pad=pad, regions=regs, parts=parts)
        print(f"{gname}: atlas {W}x{H} px at {ppm} px/m, regions {list(regs)}, {len(parts)} nodes")
    return blob.finish(), layout


def parse_group(s):
    try:
        name, ppm, nodes = s.split(":", 2)
        return name, float(ppm), [n for n in nodes.split(",") if n]
    except ValueError:
        raise SystemExit(f"--group {s!r}: expected NAME:PX_PER_M:node[,node...]")


# ---------------------------------------------------------------- self-test
def cube_glb(path, nodes):
    """write a GLB with unit-ish cubes: nodes = [(name, translation, rotation_xyzw, scale)]."""
    P, N, I = [], [], []
    for ax in range(3):
        for sg in (-1, 1):
            nrm = np.zeros(3); nrm[ax] = sg
            a, b = [k for k in range(3) if k != ax]
            quad = []
            for da, db in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                p = np.zeros(3); p[ax] = sg * 0.5; p[a] = da * 0.5; p[b] = db * 0.5
                quad.append(p)
            base = len(P)
            P += quad; N += [nrm] * 4
            t = [(0, 1, 2), (0, 2, 3)]
            for tt in t:
                q = [base + k for k in tt]
                e = np.cross(P[q[1]] - P[q[0]], P[q[2]] - P[q[0]])
                I += q if e @ nrm > 0 else [q[0], q[2], q[1]]
    g = {"asset": {"version": "2.0"}, "scenes": [{"nodes": []}], "scene": 0, "nodes": [], "meshes": [],
         "materials": [{"name": "m0", "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": 0.5}}]}
    blob = Blob(g, b"")
    prim = {"attributes": {"POSITION": blob.add(np.array(P, np.float32), minmax=True),
                           "NORMAL": blob.add(np.array(N, np.float32))},
            "indices": blob.add(np.array(I, np.uint32), target=34963), "material": 0}
    g["meshes"].append({"name": "cube", "primitives": [prim]})
    for name, t, r, s in nodes:
        g["nodes"].append({"name": name, "mesh": 0, "translation": list(t), "rotation": list(r), "scale": list(s)})
        g["scenes"][0]["nodes"].append(len(g["nodes"]) - 1)
    write_glb(path, g, blob.finish())


def self_test():
    with tempfile.TemporaryDirectory() as d:
        src, dst = os.path.join(d, "in.glb"), os.path.join(d, "out.glb")
        q = np.sin(np.radians(15)), np.cos(np.radians(15))
        cube_glb(src, [("a", (0, 0.5, 0), (0, 0, 0, 1), (1, 1, 1)),
                       ("b", (2, 0.4, 0.3), (0, q[0], 0, q[1]), (0.8, 0.8, -0.8))])   # rotated, mirrored
        g, binb = read_glb(src)
        nb, layout = add_uvs(g, binb, [("t", 64.0, ["a", "b"])])
        write_glb(dst, g, nb)
        g, binb = read_glb(dst)
        assert g["meshes"][g["nodes"][0]["mesh"]] is not g["meshes"][g["nodes"][1]["mesh"]]
        for node in g["nodes"]:
            p = g["meshes"][node["mesh"]]["primitives"][0]
            uv = accessor(g, binb, p["attributes"]["TEXCOORD_0"])
            tan = accessor(g, binb, p["attributes"]["TANGENT"])
            nrm = accessor(g, binb, p["attributes"]["NORMAL"])
            assert uv.min() >= 0 and uv.max() <= 1, "UV outside [0,1]"
            assert np.allclose(np.abs(tan[:, 3]), 1), "tangent w not +-1"
            assert np.allclose(np.linalg.norm(tan[:, :3], axis=1), 1, atol=1e-4)
            m = node_matrix(node)[:3, :3]
            tw, nw = tan[:, :3] @ m.T, nrm @ np.linalg.inv(m)
            cosang = np.abs(np.sum(tw * nw, 1)) / (np.linalg.norm(tw, axis=1) * np.linalg.norm(nw, axis=1))
            assert cosang.max() < 1e-3, "tangent not perpendicular to the normal in world space"
        L = layout["t"]
        assert set(L["regions"]) == set(REGIONS), L["regions"].keys()
        print("glb_uv self-test OK:", f"{L['W']}x{L['H']} atlas, 2 nodes (one rotated and mirrored), 6 regions")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", nargs="?")
    ap.add_argument("dst", nargs="?")
    ap.add_argument("--layout", help="layout JSON to write (default: DST with .atlas.json)")
    ap.add_argument("--group", action="append", default=[], metavar="NAME:PX_PER_M:node,node",
                    help="one atlas; repeat for several. Node names as in the GLB (see --list)")
    ap.add_argument("--pad", type=int, default=6, help="gutter in px around each region (default 6)")
    ap.add_argument("--list", metavar="GLB", help="print mesh node names and exit")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if a.list:
        g, _ = read_glb(a.list)
        print("\n".join(sorted(mesh_nodes(g))))
        return
    if not (a.src and a.dst and a.group):
        ap.error("need SRC DST and at least one --group (or --list / --self-test)")
    g, binb = read_glb(a.src)
    if any("children" in n for n in g.get("nodes", [])):
        raise SystemExit("node hierarchy found: this pass expects flat nodes (as Sculta writes them)")
    nb, layout = add_uvs(g, binb, [parse_group(s) for s in a.group], pad=a.pad)
    write_glb(a.dst, g, nb)
    lay = a.layout or os.path.splitext(a.dst)[0] + ".atlas.json"
    json.dump(layout, open(lay, "w"), indent=1)
    print("wrote", a.dst, "and", lay)


if __name__ == "__main__":
    main()

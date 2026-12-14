#!/usr/bin/env python3
"""GLB gate + material split.

1. Audit: every primitive has a material, every material is in materials.LIB,
   metallic is 0 or 1, node list == generator part list.
2. Split: a node whose mesh carries several materials (hollow parts: paint +
   interior primer/duct/soot) becomes one node per material, named
   <part>__<material>, so Jolteon can override paint without repainting the
   inside (rendering-with-jolteon: `part | mat()` replaces every material).
3. Contact: report the lowest z (tyres) - must be 0 within 0.5 mm.

usage: glb_post.py in.glb out.glb parts.txt
"""
import json
import struct
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from materials import LIB  # noqa: E402


def read_glb(path):
    d = open(path, "rb").read()
    jlen = struct.unpack_from("<I", d, 12)[0]
    g = json.loads(d[20:20 + jlen])
    off = 20 + jlen
    blen = struct.unpack_from("<I", d, off)[0]
    binb = d[off + 8: off + 8 + blen]
    return g, binb


def write_glb(path, g, binb):
    js = json.dumps(g, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    binb += b"\0" * ((4 - len(binb) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(binb)
    out = struct.pack("<III", 0x46546C67, 2, total)
    out += struct.pack("<II", len(js), 0x4E4F534A) + js
    out += struct.pack("<II", len(binb), 0x004E4942) + binb
    open(path, "wb").write(out)


def node_matrix(node):
    import numpy as np
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(4, 4).T
    t = node.get("translation", [0, 0, 0])
    x, y, z, w = node.get("rotation", [0, 0, 0, 1])
    sc = node.get("scale", [1, 1, 1])
    r = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m = np.eye(4)
    m[:3, :3] = r * np.array(sc)[None, :]
    m[:3, 3] = t
    return m


def positions(g, binb, acc_i):
    import numpy as np
    acc = g["accessors"][acc_i]
    bv = g["bufferViews"][acc["bufferView"]]
    off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = bv.get("byteStride", 12)
    raw = np.frombuffer(binb, dtype=np.uint8, count=stride * acc["count"], offset=off)
    return raw.reshape(acc["count"], stride)[:, :12].copy().view(np.float32).reshape(-1, 3)


def min_z(g, binb):
    """lowest world height (glTF +Y = Sculta +Z) over every mesh node (flat hierarchy)."""
    import numpy as np
    zmin, who = 1e9, None
    for node in g["nodes"]:
        assert "children" not in node, node.get("name")
        if "mesh" not in node:
            continue
        m = node_matrix(node)
        for p in g["meshes"][node["mesh"]]["primitives"]:
            v = positions(g, binb, p["attributes"]["POSITION"]).astype(float)
            z = (v @ m[:3, :3].T + m[:3, 3])[:, 1].min()   # glTF is Y-up
            if z < zmin:
                zmin, who = z, node["name"]
    return zmin, who


def main():
    src, dst, parts_txt = sys.argv[1:4]
    g, binb = read_glb(src)
    mats = [m.get("name") for m in g["materials"]]
    errs = []
    for m in g["materials"]:
        if m["name"] not in LIB:
            errs.append(f"material {m['name']} not in LIB")
        mf = m.get("pbrMetallicRoughness", {}).get("metallicFactor", 1.0)
        if mf not in (0, 1):
            errs.append(f"material {m['name']} metallic={mf}")
    expected = {}
    for line in open(parts_txt):
        n, ms = line.rstrip("\n").split("\t")
        expected[n] = set(ms.split(","))
    names = {n["name"] for n in g["nodes"] if "mesh" in n}
    if names != set(expected):
        errs.append(f"node/part mismatch: missing={set(expected) - names} extra={names - set(expected)}")
    per_mat = {}
    new_nodes = []
    for node in g["nodes"]:
        if "mesh" not in node:
            continue
        prims = g["meshes"][node["mesh"]]["primitives"]
        got = set()
        for p in prims:
            if "material" not in p:
                errs.append(f"{node['name']}: primitive without material")
                continue
            got.add(mats[p["material"]])
        if node["name"] in expected and not got <= expected[node["name"]]:
            errs.append(f"{node['name']}: materials {got} not in expected {expected[node['name']]}")
        for mname in got:
            per_mat.setdefault(mname, []).append(node["name"])
        if len(prims) > 1:
            base = node["name"]
            for i, p in enumerate(prims):
                g["meshes"].append({"name": f"{base}__{mats[p['material']]}", "primitives": [p]})
                nn = {k: v for k, v in node.items() if k not in ("mesh", "name")}
                nn["mesh"] = len(g["meshes"]) - 1
                nn["name"] = f"{base}__{mats[p['material']]}"
                if i == 0:
                    node.clear()
                    node.update(nn)
                else:
                    new_nodes.append(nn)
    for nn in new_nodes:
        g["nodes"].append(nn)
        g["scenes"][0]["nodes"].append(len(g["nodes"]) - 1)
    if errs:
        raise SystemExit("GLB gate FAILED:\n  " + "\n  ".join(errs))
    zmin, who = min_z(g, binb)
    print(f"GLB gate ok: {len(names)} parts, {len(mats)} materials; split -> {len(g['nodes'])} nodes")
    for m in sorted(per_mat):
        print(f"  {m:18s} {len(per_mat[m]):3d} parts")
    print(f"contact: lowest z = {zmin * 1000:.3f} mm on {who} (set top z = 0)")
    if abs(zmin) > 0.0005 and "--no-contact" not in sys.argv:
        raise SystemExit("contact check FAILED: tyres not on the floor within 0.5 mm")
    write_glb(dst, g, binb)
    json.dump({n["name"]: mats[g["meshes"][n["mesh"]]["primitives"][0]["material"]]
               for n in g["nodes"] if "mesh" in n},
              open(dst.replace(".glb", ".nodes.json"), "w"), indent=1)


if __name__ == "__main__":
    main()

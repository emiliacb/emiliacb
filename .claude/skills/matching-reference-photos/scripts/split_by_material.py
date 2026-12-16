#!/usr/bin/env python3
"""Split every mesh node with more than one material into one child node per material, named
<node>__<material>, so a renderer's Cryptomatte gives each material region its own id (for
example the inside faces of an opening, given their own material in the model).

    python3 split_by_material.py in.glb out.glb

Geometry, transforms and materials are unchanged: checked with Jolteon, a render of out.glb is
byte-identical to one of in.glb, also with a translated parent node; only the Cryptomatte names
differ. The split node keeps no mesh: a .jolt that names it (body | mat(...)) must name its
children instead. Use out.glb for the comparison renders whose EXR goes to part_masks.py.
Needs only the Python standard library. Self-test: --self-test
"""
import argparse, json, os, struct, sys, tempfile

def read_glb(p):
    d = open(p, "rb").read(); jl = struct.unpack_from("<I", d, 12)[0]
    g = json.loads(d[20:20 + jl]); o = 20 + jl; bl = struct.unpack_from("<I", d, o)[0]
    return g, d[o + 8:o + 8 + bl]

def write_glb(p, g, b):
    js = json.dumps(g, separators=(",", ":")).encode(); js += b" " * (-len(js) % 4); b += b"\0" * (-len(b) % 4)
    out = struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(b))
    out += struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(b), 0x004E4942) + b
    open(p, "wb").write(out)

def main(src, dst):
    g, b = read_glb(src); mats = g.get("materials", []); nodes = g["nodes"]; n0 = len(nodes); split = 0
    for i in range(n0):
        nd = nodes[i]
        if "mesh" not in nd: continue
        prims = g["meshes"][nd["mesh"]]["primitives"]
        if len({p.get("material") for p in prims}) < 2: continue
        name = nd.get("name", f"node{i}"); kids = nd.setdefault("children", [])
        for mi in sorted({p.get("material") for p in prims}, key=lambda m: -1 if m is None else m):
            mname = mats[mi].get("name", f"mat{mi}") if mi is not None else "none"
            g["meshes"].append({"name": f"{name}__{mname}", "primitives": [p for p in prims if p.get("material") == mi]})
            nodes.append({"name": f"{name}__{mname}", "mesh": len(g["meshes"]) - 1}); kids.append(len(nodes) - 1)
        del nd["mesh"]; split += 1
    write_glb(dst, g, b); print(f"split {split} nodes by material -> {dst}")

def self_test():
    g = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "materials": [{"name": "skin"}, {"name": "inside"}],
         "meshes": [{"name": "body", "primitives": [{"attributes": {}, "material": 0}, {"attributes": {}, "material": 1}]}],
         "nodes": [{"name": "body", "mesh": 0, "translation": [1, 2, 3]}]}
    d = tempfile.mkdtemp(); a, b = os.path.join(d, "a.glb"), os.path.join(d, "b.glb")
    write_glb(a, g, b"\0" * 8); main(a, b); h, _ = read_glb(b)
    names = sorted(n["name"] for n in h["nodes"]); assert names == ["body", "body__inside", "body__skin"], names
    assert "mesh" not in h["nodes"][0] and h["nodes"][0]["translation"] == [1, 2, 3]
    print("self-test OK")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", nargs="?"); ap.add_argument("dst", nargs="?"); ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test()
    elif a.src and a.dst:
        main(a.src, a.dst)
    else:
        ap.error("give in.glb out.glb (or --self-test)")

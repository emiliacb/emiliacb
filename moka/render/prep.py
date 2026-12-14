"""Render prep: derive a render GLB from an asset GLB without touching geometry.

Jolteon's `part | mat(...)` replaces EVERY material of an object, so a part that
Sculta exported with several library materials (boiler: satin exterior, as-cast
interior, machined thread) would lose all but one.  Each primitive of such a part
becomes its own node `<part>__<material>`; geometry, normals and the BIN chunk are
byte-identical.  Material names are prefixed with the asset (`moka.coffee`) so
`mat(from=...)` stays unambiguous when several GLBs share a library material.
"""
import copy
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import materials as M  # noqa: E402


def src_name(asset, lib_name):
    return f"{asset}.{lib_name}"


def prep_glb(src, dst, asset):
    """Returns [(object_name, part, library_material)] in node order."""
    gltf, data = M.read_glb(src)
    M.part_materials(src)  # raises on a primitive without / with a foreign material
    mats = gltf["materials"]
    lib_of = {i: m["name"] for i, m in enumerate(mats)}
    for m in mats:
        m["name"] = src_name(asset, m["name"])
    new_nodes, new_meshes, objects = [], [], []
    for node in gltf["nodes"]:
        if "mesh" not in node:
            raise ValueError(f"{src}: unexpected non-mesh node {node.get('name')}")
        mesh = gltf["meshes"][node["mesh"]]
        prims = mesh["primitives"]
        for prim in prims:
            lib = lib_of[prim["material"]]
            name = node["name"] if len(prims) == 1 else f"{node['name']}__{lib}"
            n2 = {k: v for k, v in node.items() if k not in ("mesh", "name")}
            n2["name"] = name
            n2["mesh"] = len(new_meshes)
            new_meshes.append({"name": name, "primitives": [copy.deepcopy(prim)]})
            new_nodes.append(n2)
            objects.append((name, node["name"], lib))
    names = [o[0] for o in objects]
    if len(set(names)) != len(names):
        raise ValueError(f"{src}: duplicate object names after split")
    gltf["nodes"], gltf["meshes"] = new_nodes, new_meshes
    gltf["scenes"] = [{"nodes": list(range(len(new_nodes)))}]
    gltf["scene"] = 0
    # another render may be reading dst right now (the video's passes run side by side):
    # never rewrite it in place -- identical bytes keep it, anything else swaps atomically
    tmp = f"{dst}.{os.getpid()}.tmp"
    M.write_glb(tmp, gltf, data)
    if os.path.exists(dst) and open(dst, "rb").read() == open(tmp, "rb").read():
        os.remove(tmp)
    else:
        os.replace(tmp, dst)
    return objects


if __name__ == "__main__":
    for o in prep_glb(sys.argv[1], sys.argv[2], sys.argv[3]):
        print(*o)

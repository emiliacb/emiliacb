"""Minimal glTF 2.0 binary (.glb) reader and writer, numpy only."""
import json
import struct

import numpy as np

_CT = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}
_NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def read_glb(path):
    data = open(path, "rb").read()
    magic, _ver, _length = struct.unpack_from("<4sII", data, 0)
    assert magic == b"glTF", "not a GLB"
    off, js, binchunk = 12, None, b""
    while off < len(data):
        clen, ctype = struct.unpack_from("<II", data, off)
        chunk = data[off + 8: off + 8 + clen]
        if ctype == 0x4E4F534A:
            js = json.loads(chunk)
        elif ctype == 0x004E4942:
            binchunk = chunk
        off += 8 + clen
    return js, binchunk


def accessor(js, binchunk, idx):
    acc = js["accessors"][idx]
    bv = js["bufferViews"][acc["bufferView"]]
    dt = np.dtype(_CT[acc["componentType"]])
    nc = _NC[acc["type"]]
    start = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = bv.get("byteStride", 0)
    n = acc["count"]
    if stride and stride != dt.itemsize * nc:
        raw = np.frombuffer(binchunk, dtype=np.uint8, count=stride * n, offset=start)
        arr = np.lib.stride_tricks.as_strided(raw, shape=(n, stride), strides=(stride, 1))
        arr = arr[:, : dt.itemsize * nc].copy().view(dt).reshape(n, nc)
    else:
        arr = np.frombuffer(binchunk, dtype=dt, count=n * nc, offset=start).reshape(n, nc)
    return arr


def _quat_mat(q):
    x, y, z, w = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


def _node_matrix(node):
    m = np.eye(4)
    if "matrix" in node:
        return np.array(node["matrix"]).reshape(4, 4).T
    if "scale" in node:
        m = np.diag(list(node["scale"]) + [1.0]) @ m
    if "rotation" in node:
        r = np.eye(4)
        r[:3, :3] = _quat_mat(node["rotation"])
        m = r @ m
    if "translation" in node:
        t = np.eye(4)
        t[:3, 3] = node["translation"]
        m = t @ m
    return m


def world_points(path, glb_y_up=True):
    """All vertex positions in world space, converted to Z-up (x, y, z) metres."""
    js, b = read_glb(path)
    pts_by_node = {}

    def walk(ni, parent):
        node = js["nodes"][ni]
        m = parent @ _node_matrix(node)
        if "mesh" in node:
            for prim in js["meshes"][node["mesh"]]["primitives"]:
                p = accessor(js, b, prim["attributes"]["POSITION"]).astype(np.float64)
                p = (m[:3, :3] @ p.T).T + m[:3, 3]
                pts_by_node.setdefault(node.get("name", str(ni)), []).append(p)
        for c in node.get("children", []):
            walk(c, m)

    scene = js["scenes"][js.get("scene", 0)]
    for ni in scene["nodes"]:
        walk(ni, np.eye(4))
    out = {}
    for k, v in pts_by_node.items():
        p = np.concatenate(v)
        if glb_y_up:      # glTF is Y-up: (x, y, z)_gltf -> (x, -z, y)_zup
            p = np.stack([p[:, 0], -p[:, 2], p[:, 1]], axis=1)
        out[k] = p
    return out


def write_glb(path, meshes):
    """meshes: list of dicts {name, positions (N,3 Z-up), normals (N,3), indices (M,3),
    material: {name, color, roughness, metallic, double_sided}}"""
    def to_gltf(a):  # Z-up -> Y-up
        a = np.asarray(a, dtype=np.float32)
        return np.stack([a[:, 0], a[:, 2], -a[:, 1]], axis=1).astype(np.float32)

    bin_parts, views, accs, gl_meshes, nodes, mats = [], [], [], [], [], []
    offset = 0

    def add_view(arr, target):
        nonlocal offset
        raw = np.ascontiguousarray(arr).tobytes()
        pad = (-len(raw)) % 4
        bin_parts.append(raw + b"\0" * pad)
        views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(raw), "target": target})
        offset += len(raw) + pad
        return len(views) - 1

    for m in meshes:
        pos = to_gltf(m["positions"])
        nrm = to_gltf(m["normals"])
        nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
        idx = np.asarray(m["indices"], dtype=np.uint32).reshape(-1)
        vp = add_view(pos, 34962)
        accs.append({"bufferView": vp, "componentType": 5126, "count": len(pos), "type": "VEC3",
                     "min": pos.min(0).tolist(), "max": pos.max(0).tolist()})
        ap = len(accs) - 1
        vn = add_view(nrm.astype(np.float32), 34962)
        accs.append({"bufferView": vn, "componentType": 5126, "count": len(nrm), "type": "VEC3"})
        an = len(accs) - 1
        vi = add_view(idx, 34963)
        accs.append({"bufferView": vi, "componentType": 5125, "count": len(idx), "type": "SCALAR"})
        ai = len(accs) - 1
        mat = m["material"]
        mats.append({
            "name": mat["name"],
            "pbrMetallicRoughness": {"baseColorFactor": list(mat["color"]) + [1.0],
                                     "metallicFactor": mat.get("metallic", 0.0),
                                     "roughnessFactor": mat.get("roughness", 0.6)},
            "doubleSided": mat.get("double_sided", True),
        })
        gl_meshes.append({"name": m["name"], "primitives": [
            {"attributes": {"POSITION": ap, "NORMAL": an}, "indices": ai, "material": len(mats) - 1}]})
        nodes.append({"name": m["name"], "mesh": len(gl_meshes) - 1})

    binchunk = b"".join(bin_parts)
    js = {"asset": {"version": "2.0", "generator": "exocet/glbio.py"},
          "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}],
          "nodes": nodes, "meshes": gl_meshes, "materials": mats,
          "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(binchunk)}]}
    jb = json.dumps(js, separators=(",", ":")).encode()
    jb += b" " * ((-len(jb)) % 4)
    total = 12 + 8 + len(jb) + 8 + len(binchunk)
    with open(path, "wb") as fh:
        fh.write(struct.pack("<4sII", b"glTF", 2, total))
        fh.write(struct.pack("<II", len(jb), 0x4E4F534A) + jb)
        fh.write(struct.pack("<II", len(binchunk), 0x004E4942) + binchunk)

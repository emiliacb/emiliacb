"""Per-part vertex arrays from a split GLB, in Sculta's Z-up body/world frame."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glb_post import read_glb, node_matrix, positions  # noqa: E402


def part_vertices(path):
    g, binb = read_glb(path)
    out = {}
    for node in g["nodes"]:
        if "mesh" not in node:
            continue
        m = node_matrix(node)
        vs = []
        for p in g["meshes"][node["mesh"]]["primitives"]:
            v = positions(g, binb, p["attributes"]["POSITION"]).astype(float)
            vs.append(v @ m[:3, :3].T + m[:3, 3])
        v = np.concatenate(vs)
        out[node["name"]] = np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1)   # glTF Y-up -> Z-up
    return out

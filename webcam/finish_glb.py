#!/usr/bin/env python3
"""Adds the webcam's lookdev to a Sculta GLB as standard glTF PBR extensions.

Sculta writes base colour, metallic/roughness, transmission, IOR and emission.
This adds clearcoat (piano-black bezel, cover glass), iridescence (lens AR
coating, sensor), and anisotropy (brushed lens trim),
so the look carries into any glTF engine, not only Jolteon.

Usage: python3 finish_glb.py in.glb out.glb
"""
import json
import struct
import sys

EXT = {
    "piano_black": {"KHR_materials_clearcoat": {"clearcoatFactor": 1.0, "clearcoatRoughnessFactor": 0.025}},
    "cover_glass": {"KHR_materials_clearcoat": {"clearcoatFactor": 1.0, "clearcoatRoughnessFactor": 0.0}},
    "lens_glass": {"KHR_materials_iridescence": {"iridescenceFactor": 0.8, "iridescenceIor": 1.38,
                                                 "iridescenceThicknessMinimum": 250, "iridescenceThicknessMaximum": 420},
                   "KHR_materials_dispersion": {"dispersion": 0.2}},
    "sensor_coat": {"KHR_materials_iridescence": {"iridescenceFactor": 1.0, "iridescenceIor": 1.5,
                                                  "iridescenceThicknessMinimum": 300, "iridescenceThicknessMaximum": 600}},
    "anodized_alu": {"KHR_materials_anisotropy": {"anisotropyStrength": 0.6, "anisotropyRotation": 0.0}},
}


def main(src, dst):
    data = open(src, "rb").read()
    magic, version, _ = struct.unpack("<4sII", data[:12])
    assert magic == b"glTF" and version == 2
    jlen, jtype = struct.unpack("<I4s", data[12:20])
    assert jtype == b"JSON"
    gltf = json.loads(data[20:20 + jlen])
    rest = data[20 + jlen:]                      # BIN chunk, unchanged

    used = set(gltf.get("extensionsUsed", []))
    hit = set()
    for mat in gltf.get("materials", []):
        ext = EXT.get(mat.get("name"))
        if ext:
            mat.setdefault("extensions", {}).update(ext)
            used.update(ext)
            hit.add(mat["name"])
    missing = set(EXT) - hit
    if missing:
        sys.exit(f"materials not found in {src}: {sorted(missing)}")
    gltf["extensionsUsed"] = sorted(used)

    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    body = struct.pack("<I4s", len(js), b"JSON") + js + rest
    open(dst, "wb").write(struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body)
    print(f"{dst}: +{len(hit)} materials, extensionsUsed={gltf['extensionsUsed']}")


if __name__ == "__main__":
    main(*sys.argv[1:3])

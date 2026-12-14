#!/usr/bin/env bash
# Rebuild everything from the generators.  ./build.sh            -> models + gates
#                                          ./build.sh --renders  -> + final renders (slow, CPU)
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p out

echo "== material library gate"
python3 materials.py

build() {  # build <name> <generator + args...>
  local name=$1; shift
  "$@" > "out/$name.sculta"
  sculta eval "out/$name.sculta" --strict --scene --out "out/$name.glb" | tee "out/$name.eval.txt" | head -1
  if grep -q "WT=" "out/$name.eval.txt" && grep "WT=" "out/$name.eval.txt" | grep -vq "WT=ok"; then
    echo "!! $name: a part is not watertight"; exit 1
  fi
}

echo "== models"
build moka      python3 gen_moka.py
build moka_open python3 gen_moka.py --lid 100 --coffee     # pose variant for the 2nd shot
build pocillo   python3 gen_pocillo.py
build set       python3 gen_set.py

echo "== lint (allowed: THIN_WALL on the 0.4 mm filter plate and the 1 mm paper, see README)"
for name in moka moka_open pocillo set; do
  sculta lint "out/$name.sculta" --json > "out/${name}_lint.json" 2>/dev/null || true
  python3 - "$name" <<'EOF'
import json, sys
name = sys.argv[1]
d = json.load(open(f"out/{name}_lint.json"))
allowed = {("THIN_WALL", "filter_plate"),   # real part: 0.4 mm perforated sheet
           ("THIN_WALL", "backdrop")}       # set: 1 mm seamless studio paper
bad = [f for f in d.get("findings", []) if (f["code"], f.get("part")) not in allowed]
for f in bad:
    print(f"!! {name}: {f['code']} {f.get('part') or f.get('parts')}: {f['message']}")
if bad:
    sys.exit(1)
print(f"   {name}: lint OK ({len(d.get('findings', []))} allowed findings)")
EOF
done

echo "== glTF extensions Sculta cannot write (KHR_materials_volume) + GLB audit"
python3 - <<'EOF'
import materials as M
import gen_moka as G
import gen_pocillo as C
for p in ("out/moka.glb", "out/moka_open.glb", "out/pocillo.glb", "out/set.glb"):
    M.inject_extensions(p)
print(M.audit_glb("out/moka.glb", expect_parts=G.PARTS, allowed_sets=G.PART_MATERIALS))
print(M.audit_glb("out/moka_open.glb", expect_parts=G.PARTS + ["coffee_upper", "crema_upper"],
                  allowed_sets=G.PART_MATERIALS))
print(M.audit_glb("out/pocillo.glb", expect_parts=C.PARTS))
print(M.audit_glb("out/set.glb", expect_parts=["worktop", "backdrop"]))
EOF

if [[ "${1:-}" == "--renders" ]]; then
  echo "== final renders (strict on; ~15-30 min each on 4 CPU cores)"
  python3 render/make_hero.py
  python3 render/make_open.py
fi
echo "done"

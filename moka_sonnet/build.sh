#!/usr/bin/env bash
# One command from sources to verified assets (and, with --renders, to the final PNGs).
#   ./build.sh              generate -> sculta eval --strict -> lint -> GLB material gate
#   ./build.sh --renders    ... and then every final shot (slow: minutes per image)
#   ./build.sh --previews   ... and the cheap lookdev set instead (960x600, 24 spp)
# Needs: sculta 0.4.6, jolteon (both in ~/.cargo/bin), python3 + numpy + Pillow.
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$HOME/.cargo/bin:$PATH"
mkdir -p out renders

echo "== 1. material library gate"
python3 materials.py --check

gen() {  # gen <label> <generator> [generator flags...]
  local label=$1 gen=$2; shift 2
  python3 "$gen" "$@" --out "out/$label.sculta"
  # --scene: export ALL named parts (default is only the last-modified one); --strict: watertight or fail
  sculta eval --scene --strict --unit mm --out "out/$label.glb" "out/$label.sculta" > "out/$label.eval.txt"
  echo "   $label: $(grep -c 'WT=ok' "out/$label.eval.txt") parts watertight, $(grep -c 'WT=NO\|WT=fail' "out/$label.eval.txt" || true) not"
}

echo "== 2. generate + strict eval of every variant"
gen moka         gen_moka.py
gen moka_open    gen_moka.py --lid 62
gen cup          gen_cup.py
gen cup_filled   gen_cup.py --coffee
gen moka_cut     gen_moka.py --cutaway

echo "== 3. lint (contacts + findings), JSON kept next to the GLBs"
for v in moka cup_filled; do
  sculta lint --unit mm --json "out/$v.sculta" > "out/lint_$v.json" || true
  python3 - "$v" <<'PY'
import json, sys
v = sys.argv[1]
d = json.load(open(f"out/lint_{v}.json"))
f = d.get("findings", [])
c = d.get("contacts", [])
kinds = {}
for x in f:
    kinds[x.get("code", "?")] = kinds.get(x.get("code", "?"), 0) + 1
print(f"   {v}: {len(f)} findings {kinds}  |  {len(c)} contacts  (all justified in README.md)")
PY
done

echo "== 4. GLB audit (every primitive has a LIB material, metallic 0/1, no drift)"
python3 materials.py --check out/moka.glb out/moka_open.glb out/cup.glb out/cup_filled.glb

if [[ "${1:-}" == "--renders" || "${1:-}" == "--previews" ]]; then
  echo "== 5. shots"
  python3 render/make_env.py out/studio.hdr
  python3 render/make_shot.py "${1}"
fi
echo "done."

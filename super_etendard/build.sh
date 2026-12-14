#!/usr/bin/env bash
# Super Etendard build: generator -> Sculta (strict) -> GLB gate/split -> Jolteon scenes
#   ./build.sh            model + GLB + lookdev scenes
#   ./build.sh --renders  also the final renders (slow: ~10-12 min each on 4 cores)
set -euo pipefail
cd "$(dirname "$0")"
BIN=${STACK_BIN:-$HOME/src}
SCULTA=$BIN/sculta/target/release/sculta
JOLT=$BIN/jolteon/target/release/jolteon
mkdir -p out
python3 materials.py
python3 decals/make_decals.py
python3 gen_super_etendard.py --out super_etendard.sculta
$SCULTA eval super_etendard.sculta --strict --scene --out out/super_etendard.glb --render out/preview.png > out/sculta_eval.log
grep -q "^OK" out/sculta_eval.log
$SCULTA lint --json super_etendard.sculta > out/sculta_lint.json || true
python3 render/glb_post.py out/super_etendard.glb out/super_etendard_split.glb super_etendard.parts.txt
for s in hero profile rear cockpit; do python3 render/make_shot.py $s --final; done
if [[ "${1:-}" == "--renders" ]]; then
  for s in hero profile rear cockpit; do
    $JOLT eval render/$s.jolt --out out/final_$s.png | tee out/final_$s.log
  done
fi

#!/usr/bin/env bash
# Super Etendard build: generator -> Sculta (strict) -> GLB gate/split -> Jolteon scenes
#   ./build.sh            model + GLB + lookdev scenes
#   ./build.sh --renders  also the final renders (slow: ~12-25 min each on 4 cores)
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
# reference matching (matching-reference-photos): level variant, 3-view overlays,
# solved-camera photo overlays and the 16-view sweep  -> out/match/
python3 gen_super_etendard.py --level --out out/match/level.sculta > /dev/null
$SCULTA eval out/match/level.sculta --strict --scene --out out/match/level.glb > out/match/level_eval.log
python3 render/glb_post.py out/match/level.glb out/match/level_split.glb out/match/level.parts.txt --no-contact > /dev/null
python3 gen_super_etendard.py --level --gear-up --out out/match/level_gearup.sculta > /dev/null    # in-flight pose (photos with the gear up)
$SCULTA eval out/match/level_gearup.sculta --strict --scene --out out/match/level_gearup.glb > out/match/level_gearup_eval.log
python3 render/glb_post.py out/match/level_gearup.glb out/match/level_gearup_split.glb out/match/level_gearup.parts.txt --no-contact > /dev/null
python3 gen_super_etendard.py --folded --clean --out out/match/parked_fc.sculta > /dev/null    # r4d: parked 3-A-204 (c13): wings folded, no tanks
$SCULTA eval out/match/parked_fc.sculta --strict --scene --out out/match/parked_fc.glb > out/match/parked_fc_eval.log
python3 render/glb_post.py out/match/parked_fc.glb out/match/parked_fc_split.glb out/match/parked_fc.parts.txt > /dev/null
(cd render && python3 make_match.py > /dev/null \
  && for v in side top front rear; do $JOLT eval match_$v.jolt --no-strict --out ../out/match/model_$v.png > ../out/match/model_$v.log 2>&1; done \
  && for i in $(seq -w 0 21); do $JOLT eval sweep_$i.jolt --no-strict --out ../out/match/sweep_$i.png > /dev/null 2>&1; done)
python3 render/compare.py > /dev/null
python3 render/photo_match.py > /dev/null
python3 render/feature_crops.py > /dev/null      # photo | model crops per feature -> out/match/crops/
python3 render/sweep_sheet.py > /dev/null       # sweep views paired with the nearest photo
python3 render/depth_views.py > /dev/null       # r4d: depth relief / normals / contours per critical part (skill 4d)
for s in hero profile rear cockpit; do python3 render/make_shot.py $s --final; done
if [[ "${1:-}" == "--renders" ]]; then
  for s in hero profile rear cockpit; do
    $JOLT eval render/$s.jolt --out out/final_$s.png | tee out/final_$s.log
  done
  python3 render/before_after.py
fi

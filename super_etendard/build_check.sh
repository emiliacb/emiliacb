#!/usr/bin/env bash
# quick iteration: generator -> sculta strict -> GLB gate -> 3-view match sheets
set -euo pipefail
cd "$(dirname "$0")"
BIN=${STACK_BIN:-$HOME/src}
python3 gen_super_etendard.py --out super_etendard.sculta
$BIN/sculta/target/release/sculta eval super_etendard.sculta --strict --scene --out out/super_etendard.glb --render out/preview.png > out/sculta_eval.log 2>&1 || { grep ERR out/sculta_eval.log | head -3; exit 1; }
python3 render/glb_post.py out/super_etendard.glb out/super_etendard_split.glb super_etendard.parts.txt | tail -1
python3 gen_super_etendard.py --level --out out/match/level.sculta > /dev/null
$BIN/sculta/target/release/sculta eval out/match/level.sculta --strict --scene --out out/match/level.glb > out/match/level_eval.log 2>&1
python3 render/glb_post.py out/match/level.glb out/match/level_split.glb out/match/level.parts.txt --no-contact > /dev/null
python3 gen_super_etendard.py --level --gear-up --out out/match/level_gearup.sculta > /dev/null    # in-flight pose (photos with the gear up)
$BIN/sculta/target/release/sculta eval out/match/level_gearup.sculta --strict --scene --out out/match/level_gearup.glb > out/match/level_gearup_eval.log 2>&1
python3 render/glb_post.py out/match/level_gearup.glb out/match/level_gearup_split.glb out/match/level_gearup.parts.txt --no-contact > /dev/null
(cd render && python3 make_match.py >/dev/null && for v in side top front rear; do $BIN/jolteon/target/release/jolteon eval match_$v.jolt --no-strict --out ../out/match/model_$v.png > ../out/match/model_$v.log 2>&1; done)
python3 render/compare.py > /dev/null
echo check ok

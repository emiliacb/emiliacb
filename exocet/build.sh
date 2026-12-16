#!/usr/bin/env bash
# Rebuild the Exocet AM39 assets.  ./build.sh [--renders]   (SPP=192 by default)
set -euo pipefail
cd "$(dirname "$0")"
BIN=${STACK_BIN:-$HOME/src}
SCULTA=$BIN/sculta/target/release/sculta
HULL=$BIN/hullyeah/target/release/hullyeah
JOLT=$BIN/jolteon/target/release/jolteon
mkdir -p out

# 1. model: assembled + exploded kit (Sculta, strict watertight per part)
python3 gen_exocet.py > exocet.sculta
python3 gen_exocet.py --exploded > exocet_exploded.sculta
$SCULTA eval exocet.sculta --strict --scene --critique --out exocet.glb --out exocet.stl \
  --render exocet.png --draw out/exocet_blueprint.svg
$SCULTA eval exocet_exploded.sculta --strict --scene --out exocet_exploded.glb \
  --render exocet_exploded_preview.png --draw out/exocet_exploded_blueprint.svg

# 2. game asset from the solid-exterior variant: LODs, convex hulls, mass properties (Hullyeah)
python3 gen_exocet.py --game > out/exocet_game.sculta
$SCULTA eval out/exocet_game.sculta --strict --scene --out out/exocet_game_in.glb
sed "s|@IN@|exocet_game_in.glb|" game.hull.in > out/game.hull
(cd out && $HULL eval game.hull --glb ../exocet_game.glb --png exocet_game_qc.png)

# 3. rest pose on turf + procedural grass (~11 M triangles, not committed)
python3 gen_grass.py exocet.glb out --cam -2.75,-1.3,1.55
python3 make_decals.py decals

if [[ "${1:-}" == "--renders" ]]; then
  SPP=${SPP:-192}
  python3 render/make_shot.py top ../exocet.glb ../out/grass.glb out/pose.json pt "2400, 1600" "$SPP" > render/top.jolt
  (cd render && $JOLT eval top.jolt --no-strict --out exocet_top_src.png | tee exocet_top.log \
     && python3 fisheye.py exocet_top_src.png exocet_top.png 56 0.6 2160 1440)
  python3 render/make_exploded.py ../exocet_exploded.glb pt "2400, 1200" "$SPP" aft > render/exploded.jolt
  (cd render && $JOLT eval exploded.jolt --no-strict --out exocet_exploded.png | tee exocet_exploded.log)
  python3 render/make_exploded.py ../exocet_exploded.glb pt "2400, 1200" "$SPP" detail > render/exploded_detail.jolt
  (cd render && $JOLT eval exploded_detail.jolt --no-strict --out exocet_exploded_detail.png | tee exocet_exploded_detail.log)
fi

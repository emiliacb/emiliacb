#!/usr/bin/env bash
# Webcam pipeline: Sculta (model) -> glTF PBR extensions -> Hullyeah (game-ready) -> Jolteon (renders)
# Usage: ./build.sh [--renders]   (needs sculta, hullyeah, jolteon built in ~/src/<name>/target/release)
set -euo pipefail
cd "$(dirname "$0")"
BIN=${STACK_BIN:-$HOME/src}
SCULTA=$BIN/sculta/target/release/sculta
HULL=$BIN/hullyeah/target/release/hullyeah
JOLT=$BIN/jolteon/target/release/jolteon
mkdir -p out

python3 gen_webcam.py > webcam.sculta
"$SCULTA" eval --strict --scene --critique --out out/webcam_raw.glb --out webcam.stl \
  --render webcam.png --draw out/webcam_blueprint.svg webcam.sculta | head -1
python3 finish_glb.py out/webcam_raw.glb webcam.glb
rm out/webcam_raw.glb

# game-ready: LOD1 (50%), LOD2 (20%), per-part UCX collision hulls, mass/inertia, stability checks
sed "s#@IN@#webcam.glb#" game.hull.in > out/game.hull
"$HULL" eval --glb webcam_game.glb --png out/webcam_game_qc.png out/game.hull

if [[ "${1:-}" == "--renders" ]]; then
  for shot in hero lens rear; do
    python3 render/make_shot.py "$shot" ../webcam.glb pt "1600, 1200" "${SPP:-512}" > render/$shot.jolt
    "$JOLT" eval render/$shot.jolt --no-strict --out render/webcam_$shot.png | tee render/webcam_$shot.log | head -3
  done
fi

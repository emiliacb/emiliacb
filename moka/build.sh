#!/usr/bin/env bash
# Rebuild everything from the generators.  ./build.sh            -> models + gates
#                                          ./build.sh --renders  -> + final stills (slow, CPU)
#                                          ./build.sh --video    -> + the disassembly video
#                                                  (render_local.sh: Metal, or --backend cpu; resumable)
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p out

echo "== material library gate"
python3 materials.py

build() {  # build <name> <generator + args...>
  local name=$1; shift
  "$@" > "out/$name.sculta"
  # (no `| tee | head -1`: head closing the pipe early kills tee -> SIGPIPE under pipefail)
  sculta eval "out/$name.sculta" --strict --scene --out "out/$name.glb" > "out/$name.eval.txt"
  head -1 "out/$name.eval.txt"
  if grep -q "WT=" "out/$name.eval.txt" && grep "WT=" "out/$name.eval.txt" | grep -vq "WT=ok"; then
    echo "!! $name: a part is not watertight"; exit 1
  fi
}

echo "== models"
build moka      python3 gen_moka.py
build moka_open python3 gen_moka.py --lid 100 --coffee     # pose variant for the 2nd shot
build pocillo   python3 gen_pocillo.py
build set       python3 gen_set.py
build set_deep  python3 gen_set.py --deep     # video: worktop + paper far outside the wide frame

echo "== lint (allowed: THIN_WALL on the 0.4 mm filter plate and the 1 mm paper, see README)"
for name in moka moka_open pocillo set set_deep; do
  sculta lint "out/$name.sculta" --json > "out/${name}_lint.json" 2>/dev/null || true
  python3 - "$name" <<'EOF'
import json, sys
name = sys.argv[1]
d = json.load(open(f"out/{name}_lint.json"))
allowed = {("THIN_WALL", "filter_plate"),   # real part: 0.4 mm perforated sheet
           ("THIN_WALL", "backdrop")}       # set: 1 mm seamless studio paper
if name == "set_deep":   # a 6 x 6 m, 30 mm slab: the size ratio trips the slab heuristics
    allowed |= {("THIN_WALL", "worktop"), ("EXTREME_ASPECT", "worktop")}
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
for p in ("out/moka.glb", "out/moka_open.glb", "out/pocillo.glb", "out/set.glb",
          "out/set_deep.glb"):
    M.inject_extensions(p)
print(M.audit_glb("out/moka.glb", expect_parts=G.PARTS, allowed_sets=G.PART_MATERIALS))
print(M.audit_glb("out/moka_open.glb", expect_parts=G.PARTS + ["coffee_upper", "crema_upper"],
                  allowed_sets=G.PART_MATERIALS))
print(M.audit_glb("out/pocillo.glb", expect_parts=C.PARTS))
print(M.audit_glb("out/set.glb", expect_parts=["worktop", "backdrop"]))
print(M.audit_glb("out/set_deep.glb", expect_parts=["worktop", "backdrop"]))
EOF

echo "== disassembly poses (explode.py, the video's choreography): lint at LINT_TIMES"
# The collector's twist (4 turns, 2.0-6.8 s) is linted only at multiples of 90 deg: at 28
# segments/turn the thread meshes realign every 90 deg, and the chord sag (~0.2 mm) equals
# the design clearance, so in-between angles report boiler<->collector PART_INTERSECTION /
# GRAZING_GAP from faceting alone (see README).  Separations are linted once their gap is past
# Sculta's grazing window (5e-4 x the pair's bbox diagonal): in the first ~0.1 mm of any part
# moving away, lint reports GRAZING_GAP for a real, invisible gap (explode.py LINT_TIMES).
mkdir -p out/explode
rm -f out/explode/moka_x*.sculta      # the directory mirrors the current LINT_TIMES
python3 - <<'EOF'
import json, subprocess
import explode as X
bad = 0
for t in X.LINT_TIMES:
    src = f"out/explode/moka_x{t:05.2f}.sculta"
    with open(src, "w") as fh:
        subprocess.run(["python3", "gen_moka.py", "--explode", f"{t:.6f}"], stdout=fh, check=True)
    r = subprocess.run(["sculta", "lint", src, "--json"], capture_output=True, text=True)
    fs = [f for f in json.loads(r.stdout).get("findings", [])
          if not (f["code"] == "THIN_WALL" and f.get("part") == "filter_plate")]
    for f in fs:
        print(f"!! explode t={t}: {f['code']} {f.get('part') or f.get('parts')}: {f['message']}")
    bad += len(fs)
if bad:
    raise SystemExit(1)
print(f"   explode: {len(X.LINT_TIMES)} poses lint-clean (t = {X.LINT_TIMES})")
EOF

if [[ "${1:-}" == "--renders" ]]; then
  echo "== final renders (strict on; ~15-30 min each on 4 CPU cores)"
  python3 render/make_hero.py
  python3 render/make_open.py
fi
if [[ "${1:-}" == "--video" ]]; then
  # render_local.sh: Metal by default (Mac); on a machine without a GPU build of jolteon pass
  # --backend cpu (~11 h on 4 cores for option A); resumable; encodes + checks at the end
  echo "== disassembly video (./render_local.sh)"
  shift
  ./render_local.sh ${1+"$@"}         # ${1+...}: no "unbound" with set -u on bash 3.2
fi
echo "done"

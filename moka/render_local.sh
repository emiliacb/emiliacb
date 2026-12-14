#!/usr/bin/env bash
# Render del video final de la moka en esta máquina (pensado para un Mac con Metal; también
# corre en Linux), retomable, y al final codifica renders/moka_desarme.mp4 y lo verifica.
#
#   ./render_local.sh                        # Metal (--backend gpu), opción A
#   ./render_local.sh --grain-test           # primero, si querés: prueba de grano (sus cuadros ya cuentan)
#   ./render_local.sh --option B             # más muestras (o C, E = A+E, B+E, C+E)
#   ./render_local.sh --backend cpu          # en la CPU, 2 procesos
#   ./render_local.sh --test --backend cpu   # prueba rápida del camino entero: 3 cuadros a 320x180
#   ./render_local.sh --verify-only          # solo codificar + verificar (con todos los cuadros hechos)
#   ./render_local.sh --plan                 # sub-renders y spp por plano, sin renderizar
#
# Ctrl-C corta en cualquier momento; el mismo comando retoma donde quedó (los cuadros hechos y
# los sub-renders del cuadro a medio hacer se conservan).  Usa rutas relativas a esta carpeta.
if [ -z "${BASH_VERSION:-}" ]; then exec bash "$0" "$@"; fi   # zsh / sh -> bash
set -u

usage() {
  cat <<'EOF'
Uso: ./render_local.sh [opciones]
  --backend gpu|cpu   gpu = Metal en Mac (por defecto), cpu = procesador
  --jobs N            procesos de render en paralelo (por defecto: gpu 1, cpu 2)
  --option X          muestras por plano: A (por defecto), B, C; E = A con 32 sub-renders
                      de desenfoque en el macro S3 (también B+E, C+E)
  --grain-test        solo la prueba de grano: 12 cuadros finales por plano + el del medio con
                      otras semillas; informe en out/video/final_grain_test.txt
  --test              prueba rápida: 3 cuadros a 320x180 en out/video/test/ (no toca renders/)
  --verify-only       solo codificar el MP4 y verificarlo (todos los cuadros ya hechos)
  --plan              mostrar sub-renders y spp por plano, sin renderizar
  -h, --help          esta ayuda
Jolteon: $JOLTEON, o `jolteon` en el PATH, o ~/src/jolteon/target/release/jolteon.
Ctrl-C corta; el mismo comando retoma.
EOF
}

build_help() {
  cat <<'EOF'

Para compilar Jolteon con GPU (Metal), una vez (tarda unos minutos):
  cd ~/src/jolteon && cargo build --release --features gpu --bin jolteon
(si no tenés Rust: brew install rustup && rustup-init -y, y abrí otra terminal)
Después, desde esta carpeta (moka/):
  JOLTEON=~/src/jolteon/target/release/jolteon ./render_local.sh
EOF
}

case "${JOLTEON:-}" in        # a relative $JOLTEON is relative to where the command was typed
  */*) case "$JOLTEON" in /*) ;; *) JOLTEON="$PWD/$JOLTEON" ;; esac ;;
esac
cd "$(dirname "$0")" || exit 1

BACKEND=gpu
JOBS=""
OPTION=A
MODE=final
TEST=0
need_arg() {
  if [ $# -lt 2 ] || [ -z "$2" ]; then
    echo "falta el valor de $1" >&2
    usage >&2
    exit 2
  fi
}
while [ $# -gt 0 ]; do
  case "$1" in
    --backend) need_arg "$@"; BACKEND="$2"; shift 2 ;;
    --backend=*) BACKEND="${1#*=}"; shift ;;
    --jobs) need_arg "$@"; JOBS="$2"; shift 2 ;;
    --jobs=*) JOBS="${1#*=}"; shift ;;
    --option) need_arg "$@"; OPTION="$2"; shift 2 ;;
    --option=*) OPTION="${1#*=}"; shift ;;
    --test) TEST=1; shift ;;
    --grain-test) MODE=grain; shift ;;
    --verify-only) MODE=verify; shift ;;
    --plan) MODE=plan; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "opción desconocida: $1" >&2; usage >&2; exit 2 ;;
  esac
done
case "$BACKEND" in
  gpu|cpu|metal|vulkan|auto) ;;
  *) echo "--backend: gpu o cpu (no '$BACKEND')" >&2; exit 2 ;;
esac
if [ -z "$JOBS" ]; then
  if [ "$BACKEND" = cpu ]; then JOBS=2; else JOBS=1; fi
fi
case "$JOBS" in
  ''|*[!0-9]*|0) echo "--jobs: un número entero >= 1" >&2; exit 2 ;;
esac

# --- herramientas: python3 con numpy + Pillow, ffmpeg + ffprobe con libx264
if [ -x .venv/bin/python3 ]; then
  PY=.venv/bin/python3
else
  PY="$(command -v python3 2>/dev/null || true)"
fi
if [ -z "$PY" ]; then
  echo "Falta python3 (brew install python)." >&2
  exit 1
fi
if ! "$PY" -c "import numpy, PIL.Image" >/dev/null 2>&1; then
  cat >&2 <<EOF
A $PY le faltan numpy y/o Pillow.  Instalalos una vez en un entorno de este proyecto:
  python3 -m venv .venv && .venv/bin/pip install numpy pillow
y volvé a correr el mismo comando (usa .venv/ solo).
EOF
  exit 1
fi
MV=render/make_video.py
COMMON=(--option "$OPTION" --backend "$BACKEND")
TESTF=""
RUN=out/video/final
if [ "$TEST" -eq 1 ]; then
  TESTF=--test
  RUN=out/video/test
fi
if [ "$MODE" = plan ]; then
  exec "$PY" "$MV" --plan "${COMMON[@]}" $TESTF
fi
for t in ffmpeg ffprobe; do
  if ! command -v "$t" >/dev/null 2>&1; then
    echo "Falta $t: brew install ffmpeg" >&2
    exit 1
  fi
done
if ! ffmpeg -hide_banner -encoders 2>/dev/null | grep -q libx264; then
  echo "Este ffmpeg no trae libx264 (el de Homebrew sí: brew install ffmpeg)." >&2
  exit 1
fi

finish() {          # codificar + verificar (o el informe de la prueba de grano)
  if [ "$MODE" = grain ]; then
    "$PY" "$MV" --grain-report "${COMMON[@]}" $TESTF
  else
    "$PY" "$MV" --finalize "${COMMON[@]}" $TESTF
  fi
}

if [ "$MODE" = verify ]; then
  finish
  exit $?
fi

# --- jolteon: $JOLTEON, el del PATH, o ~/src/jolteon/target/release/jolteon; el primero que
# renderice de verdad una escena chica con este backend
J=""
TRIED=""
CANDS=""
if [ -n "${JOLTEON:-}" ]; then
  CANDS="$JOLTEON"
else
  c="$(command -v jolteon 2>/dev/null || true)"
  if [ -n "$c" ]; then CANDS="$c"; fi
  c="$HOME/src/jolteon/target/release/jolteon"
  if [ -x "$c" ]; then CANDS="$CANDS
$c"; fi
fi
while IFS= read -r c; do
  if [ -z "$c" ]; then continue; fi
  if out="$("$PY" "$MV" --probe --backend "$BACKEND" --jolteon "$c" 2>&1)"; then
    J="$c"
    echo "$out"
    break
  fi
  TRIED="$TRIED
  $c: $(printf '%s\n' "$out" | tail -n 1)"
done <<EOF
$CANDS
EOF
if [ -z "$J" ]; then
  if [ -z "$CANDS" ]; then
    echo "No encontré jolteon: ni \$JOLTEON, ni en el PATH, ni ~/src/jolteon/target/release/jolteon." >&2
  else
    echo "Ningún jolteon sirve para --backend $BACKEND:$TRIED" >&2
  fi
  build_help >&2
  exit 1
fi

"$PY" "$MV" --prepare "${COMMON[@]}" $TESTF || exit 1

# --- los procesos de render (cada uno toma los cuadros i con i % JOBS == k)
LOGS="$RUN/logs"
mkdir -p "$LOGS"
if command -v caffeinate >/dev/null 2>&1; then     # macOS: que no se duerma mientras renderiza
  caffeinate -i -w $$ >/dev/null 2>&1 &
fi
MF=--final
if [ "$TEST" -eq 1 ]; then MF=--test; fi
if [ "$MODE" = grain ]; then MF="--grain-test $TESTF"; fi
PIDS=""
stop_workers() {    # (via trap)
  trap - INT TERM HUP
  echo
  echo "Cortando los procesos de render..."
  for p in $PIDS; do kill -TERM "$p" 2>/dev/null; done
  for p in $PIDS; do wait "$p" 2>/dev/null; done
  echo "Cortado.  Lo ya renderizado quedó guardado: corré el mismo comando para retomar."
  exit 130
}
trap stop_workers INT TERM HUP
T0=$(date +%s)
k=0
while [ "$k" -lt "$JOBS" ]; do
  # shellcheck disable=SC2086  # $MF: one or two flags, no spaces inside
  "$PY" "$MV" $MF "${COMMON[@]}" --jolteon "$J" --stride "$k:$JOBS" >>"$LOGS/worker$k.log" 2>&1 &
  PIDS="$PIDS $!"
  k=$((k + 1))
done
echo "Renderizando: $JOBS proceso(s), backend $BACKEND, opción $OPTION ($(date '+%H:%M')).  Detalle en $LOGS/worker*.log"
echo "Ctrl-C corta; el mismo comando retoma."
n=0
while :; do
  alive=0
  for p in $PIDS; do
    if kill -0 "$p" 2>/dev/null; then alive=1; fi
  done
  if [ "$alive" -eq 0 ]; then break; fi
  sleep 5 &
  wait $!
  n=$((n + 1))
  if [ $((n % 12)) -eq 1 ]; then
    "$PY" "$MV" --progress --workers "$JOBS" "${COMMON[@]}" $TESTF 2>/dev/null
  fi
done
trap - INT TERM HUP
fail=0
k=0
for p in $PIDS; do
  if ! wait "$p"; then
    fail=1
    echo "El proceso $k terminó con error; últimas líneas de $LOGS/worker$k.log:" >&2
    tail -n 20 "$LOGS/worker$k.log" >&2
  fi
  k=$((k + 1))
done
if [ "$fail" -ne 0 ]; then
  echo "No codifico.  Corregí el error y corré el mismo comando: retoma donde quedó." >&2
  exit 1
fi
echo "Render terminado en $(( ($(date +%s) - T0) / 60 )) min."
finish
rc=$?
if [ "$rc" -eq 0 ]; then
  if [ "$TEST" -eq 1 ]; then
    echo "Prueba completa: out/video/test/ (renders/ no se tocó)."
  elif [ "$MODE" = grain ]; then
    echo "Prueba de grano lista.  Para el resto del video: el mismo comando sin --grain-test."
  else
    echo "Listo: renders/moka_desarme.mp4 (informe: out/video/final_verify.txt)."
  fi
fi
exit "$rc"

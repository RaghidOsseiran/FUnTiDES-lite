#!/usr/bin/env bash
# Campagnes de mesure PPM (TP3 partie 1) et sismogrammes (TP2), à lancer sur la
# machine de mesure du projet (holtzman), pas sur un portable.
#
#   scripts/campagnes/run_campagnes.sh build     compile build/ en Release (CUDA)
#   scripts/campagnes/run_campagnes.sh test      mini-campagne (~2 min) pour vérifier l'environnement
#   scripts/campagnes/run_campagnes.sh ppm       campagne PPM complète (S, M, L)
#   scripts/campagnes/run_campagnes.sh seismos   campagne sismogrammes complète
#   scripts/campagnes/run_campagnes.sh all       les deux, l'une après l'autre
#   scripts/campagnes/run_campagnes.sh figures   figures des résultats déjà produits
#
# Variables (facultatives) :
#   OUT=...        dossier des résultats (défaut : ~/espaces/travail/campagnes,
#                  le même système de fichiers NFS que les autres campagnes du groupe)
#   PYTHON=...     python avec numpy, pandas, matplotlib (défaut : celui du venv
#                  ~/espaces/travail/venvs/funtides-visu s'il existe, sinon python3)
#   BUILD=...      dossier de build (défaut : build/ à la racine du dépôt)
#   EXTRA=...      options ajoutées aux deux scripts (ex. EXTRA="--configs S M")
#
# Les campagnes reprennent là où elles se sont arrêtées (--resume) : relancer la
# même commande après une coupure ne refait que les runs manquants.
set -euo pipefail

MODE=${1:-}
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
OUT=${OUT:-$HOME/espaces/travail/campagnes}
BUILD=${BUILD:-$REPO/build}
BIN=$BUILD/bin/semproxy
VENV=$HOME/espaces/travail/venvs/funtides-visu
if [[ -z "${PYTHON:-}" ]]; then
  if [[ -x $VENV/bin/python ]]; then PYTHON=$VENV/bin/python; else PYTHON=python3; fi
fi
EXTRA=${EXTRA:-}

usage() { sed -n '2,23p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }

check_env() {
  echo "== machine : $(hostname), dépôt : $REPO ($(git -C "$REPO" rev-parse --short HEAD) sur $(git -C "$REPO" rev-parse --abbrev-ref HEAD))"
  if ! command -v nvidia-smi >/dev/null; then
    echo "ERREUR : pas de nvidia-smi, cette machine n'a pas de GPU NVIDIA" >&2; exit 1
  fi
  nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv,noheader
  local others
  others=$(nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader || true)
  if [[ -n "$others" ]]; then
    echo "ATTENTION : d'autres processus utilisent le GPU, les mesures seront perturbées :"
    echo "$others"
  fi
  echo "charge : $(cat /proc/loadavg)   utilisateurs connectés : $(who | wc -l)"
  if ! "$PYTHON" -c "import numpy, pandas, matplotlib" 2>/dev/null; then
    echo "ERREUR : $PYTHON ne trouve pas numpy, pandas et matplotlib." >&2
    echo "  $PYTHON -m pip install -r $REPO/scripts/campagnes/requirements.txt" >&2
    exit 1
  fi
  if [[ ! -x $BIN ]]; then
    echo "ERREUR : pas de binaire $BIN : lancer d'abord '$0 build'" >&2; exit 1
  fi
  mkdir -p "$OUT"
  echo "résultats dans $OUT ($(df -T "$OUT" | tail -1 | awk '{print $2}'))"
}

run() {  # run <nom> <commande...> : sortie aussi dans $OUT/<nom>.log
  local name=$1; shift
  echo "== $name : $*"
  "$@" 2>&1 | tee -a "$OUT/$name.log"
}

case "$MODE" in
  build)
    # Le dépôt fixe Kokkos 4.1.00, qui ne compile pas avec CUDA >= 13 (signature de
    # cudaMemPrefetchAsync changée). Le groupe compile avec un Kokkos plus récent
    # (4.7.04) : on n'initialise le sous-module que s'il est vide, sans jamais
    # remettre de force le commit du dépôt (ce que fait 'git submodule update').
    KOKKOS=$REPO/external/kokkos
    if [[ ! -f $KOKKOS/CMakeLists.txt ]]; then
      git -C "$REPO" submodule update --init external/kokkos
    fi
    kv=$(sed -n 's/^set(Kokkos_VERSION_\(MAJOR\|MINOR\|PATCH\) \([0-9]*\)).*/\2/p' "$KOKKOS/CMakeLists.txt" | paste -sd.)
    cuda=$(nvcc --version 2>/dev/null | sed -n 's/.*release \([0-9]*\)\..*/\1/p')
    echo "== Kokkos $kv ($(git -C "$KOKKOS" describe --tags --always 2>/dev/null)), nvcc ${cuda:-absent}"
    if [[ -n $cuda && $cuda -ge 13 && ${kv%%.*} -eq 4 && $(echo "$kv" | cut -d. -f2) -lt 7 ]]; then
      echo "ERREUR : Kokkos $kv ne compile pas avec CUDA $cuda. Passer le sous-module en 4.7.04 :" >&2
      echo "  git -C $KOKKOS fetch --tags && git -C $KOKKOS checkout 4.7.04" >&2
      exit 1
    fi
    cmake -S "$REPO" -B "$BUILD" -DCMAKE_BUILD_TYPE=Release -DUSE_KOKKOS=ON -DENABLE_CUDA=ON
    cmake --build "$BUILD" -j "$(nproc)" --target semproxy
    grep -E "^CMAKE_BUILD_TYPE|^Kokkos_ARCH_.*=ON|^Kokkos_ENABLE_CUDA_UVM" "$BUILD/CMakeCache.txt"
    ;;
  test)
    check_env
    OUT=$OUT/test
    mkdir -p "$OUT"
    run test_ppm "$PYTHON" "$REPO/scripts/bench_ppm.py" --semproxy "$BIN" --outdir "$OUT/bench_ppm" \
        --sizes 10 20 --reps 2 --timemax 0.2 --interval 20 $EXTRA
    run test_seismos "$PYTHON" "$REPO/scripts/bench_seismos.py" --semproxy "$BIN" --python "$PYTHON" \
        --outdir "$OUT/bench_seismos" --sizes 10 20 --reps 2 --timemax 0.2 \
        --sweep 64 --sweep-configs 10 --ins-intervals 1 5 20 $EXTRA
    run test_figures "$PYTHON" "$REPO/scripts/plot_campagnes.py" --ppm "$OUT/bench_ppm" --seismos "$OUT/bench_seismos"
    echo "== test OK : regarder $OUT/bench_ppm/summary.md et $OUT/bench_seismos/summary.md"
    ;;
  ppm)
    check_env
    run bench_ppm "$PYTHON" "$REPO/scripts/bench_ppm.py" --semproxy "$BIN" --outdir "$OUT/bench_ppm" --resume $EXTRA
    ;;
  seismos)
    check_env
    run bench_seismos "$PYTHON" "$REPO/scripts/bench_seismos.py" --semproxy "$BIN" --python "$PYTHON" \
        --outdir "$OUT/bench_seismos" --resume $EXTRA
    ;;
  all)
    "$0" ppm
    "$0" seismos
    "$0" figures
    ;;
  figures)
    "$PYTHON" "$REPO/scripts/plot_campagnes.py" --ppm "$OUT/bench_ppm" --seismos "$OUT/bench_seismos"
    ;;
  *) usage ;;
esac

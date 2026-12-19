#!/usr/bin/env bash
# Complete benchmark of the lossless stage (RLE / delta) of the quantized snapshots.
# Replaces rle_campaign.sh. For each mesh size it:
#   1. VERIFIES correctness (not timed): runs each rle / delta configuration and compares
#      its files byte for byte with the numpy reference encoder (quant_tools.py check);
#   2. MEASURES the cost (timed): a warm-up pass, then REPS passes over all the
#      configurations, interleaved (config order rotates) so that a drift of the machine
#      is not attributed to one configuration;
#   3. ANALYSES (offline, on the verification data): ratio per snapshot, traversal orders,
#      combinations (rle_report.py), for the sizes listed in ANALYSIS_SIZES;
#   4. SUMMARIZES: medians, dispersion, slowdown, bytes (rle_summary.py).
# Timed runs write NO raw snapshot: only the quantized output under test, so that each
# cost is measured alone, against a run without any output ("none").
#
# DISK USAGE (what changed compared to the previous version):
#   - Each verification run is deleted as soon as it has been checked (raw + quant),
#     so at most one raw set exists at a time (plus the one kept for the analysis).
#     The raw snapshots always come from the SAME run as the quantized ones: a GPU run
#     is not bit-reproducible (atomic adds), so a shared reference run gives false MISMATCH.
#   - The whole verify/ folder is deleted at the end of the size (KEEP_VERIFY=1 to keep it).
#   - Timed runs: the quant output is kept only for pass 1 (needed for the byte counts),
#     and its size is recorded in quant_bytes.txt before any deletion.
#   - Optional guard MAX_OUT_GB: the script stops cleanly if OUT_DIR grows beyond it.
#   - RESUME=1: runs / verifications already done are skipped, so a stopped campaign
#     can be restarted with the same command.
#
# Usage:  scripts/rle_bench.sh OUT_DIR [REPS]
# Environment (defaults in brackets):
#   BIN         path of semproxy                          [build/bin/semproxy]
#   SIZES       "label:elements_per_axis ..."             ["S:30 M:50 L:80"]  -> your S, M, L
#   WHERES      quant-where values to measure             ["host"]  ("gpu host" on a GPU node)
#   KINDS       quantizations                             ["uint8 uint12 uint16 float16"]
#   TIMEMAX, DT, ORDER, SNAPINT                           [1.5, 0.001, 2, 100]
#   EXTRA       extra semproxy options for every run      [""]  e.g. "--boundaries-size 200"
#   WARMUP      1 = one discarded pass before measuring   [1]
#   VERIFY      1 = run the byte-for-byte verification    [1]
#   VERIFY_REF  same = raw snapshots of the same run (needs LayoutLeft, i.e. a CUDA build);
#               f32 = one reference run quantized to float32 and decoded (CPU builds,
#               where saveSnapshotBin is wrong; needs a deterministic run)   [same]
#   ANALYSIS_SIZES  labels analysed offline               [first label]  ("" = none)
#   DROP_CACHES 1 = drop the page cache before each run (needs root)  [0]
#   MAX_OUT_GB  stop if OUT_DIR exceeds this many GB (0 = no guard)   [0]
#   KEEP_VERIFY 1 = keep verify/ (raw + quant) at the end             [0]
#   RESUME      1 = skip what is already done                         [1]
# All paths may be relative to the directory where you start the script.
set -uo pipefail

OUT=${1:?usage: rle_bench.sh OUT_DIR [REPS]}; REPS=${2:-3}
OUT=$(realpath -m "$OUT")
HERE=$(dirname "$(realpath "$0")"); ROOT=$(dirname "$HERE")
BIN=$(realpath -m "${BIN:-build/bin/semproxy}")
SIZES=${SIZES:-"S:30 M:50 L:80"}; WHERES=${WHERES:-host}
KINDS=${KINDS:-"uint8 uint12 uint16 float16"}
TIMEMAX=${TIMEMAX:-1.5}; DT=${DT:-0.001}; ORDER=${ORDER:-2}; SNAPINT=${SNAPINT:-100}
EXTRA=${EXTRA:-}; WARMUP=${WARMUP:-1}; VERIFY=${VERIFY:-1}; VERIFY_REF=${VERIFY_REF:-same}
DROP_CACHES=${DROP_CACHES:-0}
MAX_OUT_GB=${MAX_OUT_GB:-0}; KEEP_VERIFY=${KEEP_VERIFY:-0}; RESUME=${RESUME:-1}
FIRST_LABEL=$(echo $SIZES | cut -d: -f1)
ANALYSIS_SIZES=${ANALYSIS_SIZES-$FIRST_LABEL}
[ -x "$BIN" ] || { echo "semproxy not found: $BIN (set BIN=...)"; exit 1; }
export OMP_NUM_THREADS=${OMP_NUM_THREADS:-1}
mkdir -p "$OUT"

# ---------------------------------------------------------------- environment record
{
  echo "{"
  echo "  \"date\": \"$(date -Is)\", \"host\": \"$(hostname)\","
  echo "  \"git\": \"$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null)\","
  echo "  \"gpu\": \"$(nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null | head -1)\","
  echo "  \"cpu\": \"$(grep -m1 'model name' /proc/cpuinfo 2>/dev/null | cut -d: -f2 | xargs)\","
  echo "  \"sizes\": \"$SIZES\", \"wheres\": \"$WHERES\", \"kinds\": \"$KINDS\", \"reps\": $REPS,"
  echo "  \"timemax\": $TIMEMAX, \"dt\": $DT, \"order\": $ORDER, \"snapint\": $SNAPINT,"
  echo "  \"extra\": \"$EXTRA\", \"warmup\": $WARMUP, \"verify_ref\": \"$VERIFY_REF\","
  echo "  \"omp_num_threads\": \"$OMP_NUM_THREADS\""
  echo "}"
} > "$OUT/environment.json"

# ---------------------------------------------------------------- helpers
base_opts() {  # base_opts N DIR
  echo "--ex $1 --ey $1 --ez $1 -o $ORDER --dt $DT --timemax $TIMEMAX --snapshots-interval $SNAPINT" \
       "--snapshots-folder $2/snap --quant-folder $2/quant --metrics-file $2/metrics.json $EXTRA"
}

guard() {  # stop cleanly if OUT grows beyond MAX_OUT_GB
  [ "$MAX_OUT_GB" = 0 ] && return 0
  local used_kb used_gb
  used_kb=$(du -sk "$OUT" 2>/dev/null | cut -f1); used_gb=$(( ${used_kb:-0} / 1048576 ))
  if [ "$used_gb" -ge "$MAX_OUT_GB" ]; then
    echo "!! $OUT uses ${used_gb} GB >= MAX_OUT_GB=$MAX_OUT_GB: stopping (re-run with RESUME=1 after freeing space)"
    exit 2
  fi
}

run() {  # run N DIR [semproxy options...]
  local n=$1 d=$2; shift 2
  guard
  rm -rf "$d"; mkdir -p "$d/snap"
  sync; [ "$DROP_CACHES" = 1 ] && echo 3 > /proc/sys/vm/drop_caches 2>/dev/null
  # shellcheck disable=SC2046
  "$BIN" $(base_opts "$n" "$d") "$@" > "$d/log.txt" 2>&1 \
    || { echo "  FAILED: $d (see $d/log.txt)"; return 1; }
}

opts_of() {  # opts_of STAGE KIND WHERE -> options of the configuration
  local o="--snapshots-quant $2 --quant-bounds symmetric --quant-where $3"
  [ "$1" = rle ] && o="$o --quant-rle"
  [ "$1" = delta ] && o="$o --quant-rle --quant-rle-delta"
  echo "$o"
}

configs() {  # one "name|options" per line, "none" first
  echo "none|"
  for w in $WHERES; do for k in $KINDS; do for s in quant rle delta; do
    echo "$s-$k-$w|$(opts_of $s $k $w)"
  done; done; done
}

# ---------------------------------------------------------------- one size
for item in $SIZES; do
  LABEL=${item%%:*}; N=${item##*:}; D=$OUT/$LABEL; mkdir -p "$D/runs" "$D/verify" "$D/analysis"
  echo "=== size $LABEL (N=$N elements per axis) ==="

  want_analysis=0
  case " $ANALYSIS_SIZES " in *" $LABEL "*) want_analysis=1;; esac

  # ---- 1. correctness
  if [ "$VERIFY" = 1 ]; then
    echo "-- verification (byte for byte against quant_tools.py)"
    [ -f "$D/verify.csv" ] || echo "config,result" > "$D/verify.csv"

    # configurations still to verify (already OK ones are skipped when RESUME=1)
    todo=()
    for w in $WHERES; do for k in $KINDS; do for s in rle delta; do
      name="$s-$k-$w"
      if [ "$RESUME" = 1 ] && grep -q "^$name,OK$" "$D/verify.csv"; then
        echo "  $name: OK (already done)"; continue
      fi
      todo+=("$s $k $w")
    done; done; done

    if [ ${#todo[@]} -gt 0 ]; then
      # VERIFY_REF=f32 only: one shared reference run (CPU builds, deterministic).
      # VERIFY_REF=same: NO shared run. The raw snapshots must come from the very
      # same run as the quantized ones (the GPU solver uses atomic adds, so two runs
      # are not bit-identical and any shared reference would give false MISMATCH).
      ref_ok=1
      if [ "$VERIFY_REF" = f32 ]; then
        w0=${WHERES%% *}
        if run "$N" "$D/verify/ref" --snapshots-quant float32 --quant-where "$w0"; then
          python3 "$ROOT/quant_tools.py" decode "$D/verify/ref/quant" "$D/verify/ref/raw" > /dev/null || ref_ok=0
          rm -rf "$D/verify/ref/quant"          # only the decoded raw is needed
        else ref_ok=0; fi
      fi

      for t in "${todo[@]}"; do
        read -r s k w <<< "$t"
        name="$s-$k-$w"; v="$D/verify/$name"
        sed -i "/^$name,/d" "$D/verify.csv"
        if [ "$ref_ok" != 1 ]; then echo "$name,REF_FAILED" >> "$D/verify.csv"; continue; fi
        if [ "$VERIFY_REF" = f32 ]; then
          run "$N" "$v" $(opts_of $s $k $w) && raw="$D/verify/ref/raw" \
            || { echo "$name,RUN_FAILED" >> "$D/verify.csv"; rm -rf "$v"; continue; }
        else
          run "$N" "$v" --use-snapshots --snapshots-use-headers $(opts_of $s $k $w) \
            && raw="$v/snap" \
            || { echo "$name,RUN_FAILED" >> "$D/verify.csv"; rm -rf "$v"; continue; }
        fi
        res=$(python3 "$ROOT/quant_tools.py" check "$raw" "$v/quant" 2>&1 | tail -1)
        if echo "$res" | grep -q "identical to the reference encoder"; then r=OK; else r=MISMATCH; fi
        echo "  $name: $r"; echo "$name,$r" >> "$D/verify.csv"
        # keep the details of a failure for diagnosis (one line is not enough to debug)
        [ "$r" = MISMATCH ] && python3 "$ROOT/quant_tools.py" check "$raw" "$v/quant" \
          2>&1 | head -40 > "$D/verify_${name}_check.txt"
        # free the disk right away; keep only what the offline analysis needs
        if [ "$KEEP_VERIFY" = 1 ] || { [ "$want_analysis" = 1 ] && [ "$name" = "rle-uint8-$w" ]; }; then :
        else rm -rf "$v/snap" "$v/quant"; fi
      done
    fi
    grep -q "MISMATCH\|RUN_FAILED\|REF_FAILED" "$D/verify.csv" && echo "  !! verification problems, see $D/verify.csv"
  fi

  # ---- 2. cost (timed)
  echo "-- timed runs: $([ "$WARMUP" = 1 ] && echo "1 warm-up pass + ")$REPS pass(es)"
  mapfile -t CFG < <(configs)
  total=${#CFG[@]}
  first_rep=1
  if [ "$WARMUP" = 1 ]; then
    first_rep=0
    # no new warm-up when resuming a size whose pass 1 already started
    if [ "$RESUME" = 1 ] && compgen -G "$D/runs/*_r1" > /dev/null; then first_rep=1; fi
  fi
  for rep in $(seq "$first_rep" "$REPS"); do
    shift_by=$(( rep % total ))                         # rotate the order at each pass
    for i in $(seq 0 $((total - 1))); do
      line=${CFG[$(( (i + shift_by) % total ))]}
      name=${line%%|*}; opts=${line#*|}
      tag="${name}_r${rep}"; [ "$rep" = 0 ] && tag="warmup_${name}"
      if [ "$rep" != 0 ] && [ "$RESUME" = 1 ] && [ -f "$D/runs/$tag/metrics.json" ]; then
        continue
      fi
      run "$N" "$D/runs/$tag" $opts
      if [ "$rep" = 0 ]; then rm -rf "$D/runs/$tag"; continue; fi
      # no raw snapshot is needed after a timed run
      rm -rf "$D/runs/$tag/snap"
      # quant output: record its size, keep it only for pass 1 (byte counts), drop it otherwise
      if [ -d "$D/runs/$tag/quant" ]; then
        du -sb "$D/runs/$tag/quant" > "$D/runs/$tag/quant_bytes.txt" 2>/dev/null
        [ "$rep" != 1 ] && rm -rf "$D/runs/$tag/quant"
      fi
    done
    echo "  pass $rep done"
  done

  # ---- 3. offline analysis (on the verification data, no timing involved)
  if [ "$want_analysis" = 1 ]; then
    echo "-- analysis (rle_report.py)"
    for w in $WHERES; do
      qd="$D/verify/rle-uint8-$w/quant"
      [ -d "$qd" ] || continue
      python3 "$HERE/rle_report.py" curve "$qd" --csv "$D/analysis/curve_uint8_$w.csv" \
        > "$D/analysis/curve_uint8_$w.txt" 2>&1
      raw="$D/verify/rle-uint8-$w/snap"; [ "$VERIFY_REF" = f32 ] && raw="$D/verify/ref/raw"
      if [ -d "$raw" ]; then
        python3 "$HERE/rle_report.py" orders "$raw" "$qd/quant-header.json" --kind uint8 \
          > "$D/analysis/orders_uint8.txt" 2>&1
        python3 "$HERE/rle_report.py" combos "$raw" "$qd/quant-header.json" --kinds $KINDS \
          > "$D/analysis/combos.txt" 2>&1
      fi
      break
    done
  fi

  # ---- the verification data (raw + quant) is the biggest thing on disk: drop it
  [ "$KEEP_VERIFY" = 1 ] || rm -rf "$D/verify"
  echo "  disk used by $LABEL: $(du -sh "$D" 2>/dev/null | cut -f1)"
done

# ---------------------------------------------------------------- 4. summary
dirs=(); for item in $SIZES; do dirs+=("$OUT/${item%%:*}"); done
python3 "$HERE/rle_summary.py" "${dirs[@]}" --csv "$OUT/summary.csv" | tee "$OUT/summary.txt"
echo "results in $OUT (summary.csv, summary.txt, environment.json, <size>/verify.csv, <size>/analysis/)"
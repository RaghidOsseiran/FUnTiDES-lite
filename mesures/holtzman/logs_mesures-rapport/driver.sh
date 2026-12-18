#!/usr/bin/env bash
# Enchaîne les campagnes C1..C4 (+ nsys optionnel) du PROMPT_agent_holtzman.md.
set -u
cd ~/espaces/travail/funtides-mesures
export PATH=/usr/local/cuda/bin:$PATH
OUT=~/espaces/travail/mesures
REC=scripts/bench/receiver_positions.txt
PY=~/espaces/travail/venvs/funtides-visu/bin/python
LOG=$OUT/logs
mkdir -p "$LOG"
ST=$LOG/status.txt

note() { echo "$(date '+%F %T') $*" | tee -a "$ST"; }

# Attend que le GPU soit libre (aucun process de calcul) et que la machine ne
# soit pas chargée par quelqu'un d'autre, puis enregistre nvidia-smi et who.
wait_free() {
  local apps load others
  while :; do
    apps=$(nvidia-smi --query-compute-apps=pid,process_name --format=csv,noheader)
    load=$(cut -d' ' -f1 /proc/loadavg)
    others=$(who | awk '$1!="raosseiran" && $1!="lightdm"' | tr '\n' ';')
    if [[ -z $apps ]] && awk -v l="$load" 'BEGIN{exit !(l<4)}'; then break; fi
    note "machine occupée, j'attends : gpu=[$apps] load=$load who=[$others]"
    sleep 120
  done
  echo "== $(date)"; nvidia-smi; echo "== who"; who; echo "== uptime"; uptime
}

# camp <nom> <commande...> : précontrôle, dry-run, puis run réel.
camp() {
  local name=$1; shift
  note "== $name : précontrôle"
  wait_free > "$LOG/$name.precheck.txt" 2>&1
  if ! "$@" --dry-run > "$LOG/$name.dryrun.txt" 2>&1; then
    note "$name : ÉCHEC du dry-run (voir $LOG/$name.dryrun.txt)"; return 1
  fi
  note "$name : dry-run : $(grep -E 'runs|peak' "$LOG/$name.dryrun.txt" | tr '\n' ' ')"
  note "$name : lancement"
  "$@" > "$LOG/$name.log" 2>&1
  local rc=$?
  note "$name : terminé, code $rc"
  return $rc
}

note "=== début, commit $(git rev-parse HEAD) sur $(git rev-parse --abbrev-ref HEAD)"

# ---------- C1 : formats ad hoc ----------
for f in bin bin-header; do
  camp C1_$f $PY scripts/bench/bench_slices.py --outdir $OUT/bench_adhoc_formats/$f \
      --snap-format $f --variants none snap --no-visu --receivers $REC
done
note "place avant CSV : quota=[$(quota -s 2>&1 | tr '\n' ' ')] df=[$(df -h ~/espaces/travail | tail -1)]"
avail_gb=$(df -BG --output=avail ~/espaces/travail | tail -1 | tr -dc 0-9)
for f in csv-header csv; do
  if (( avail_gb >= 50 )); then
    camp C1_$f $PY scripts/bench/bench_slices.py --outdir $OUT/bench_adhoc_formats/$f \
        --snap-format $f --variants none snap --no-visu --receivers $REC --max-gb 45
  else
    note "C1_$f : seulement ${avail_gb} Go libres, S M puis L en 1 répétition"
    camp C1_${f}_SM $PY scripts/bench/bench_slices.py --outdir $OUT/bench_adhoc_formats/$f \
        --snap-format $f --variants none snap --no-visu --receivers $REC --configs S M
    camp C1_${f}_L $PY scripts/bench/bench_slices.py --outdir $OUT/bench_adhoc_formats/${f}_L \
        --snap-format $f --variants none snap --no-visu --receivers $REC --configs L --reps 1 --max-gb 45
  fi
  avail_gb=$(df -BG --output=avail ~/espaces/travail | tail -1 | tr -dc 0-9)
done

# ---------- C2 : référence brute float32 ----------
camp C2_float32 $PY scripts/bench/bench_quant.py --outdir $OUT/bench_quant_float32 \
    --kinds float32 --where gpu host --receivers $REC

# ---------- C3 : accès hôte selon la taille ----------
camp C3_host_sizes $PY scripts/bench/bench_quant.py --outdir $OUT/bench_quant_host_sizes \
    --sizes 50 75 100 125 150 175 200 --kinds uint8 --where gpu host --no-raw \
    --reps 3 --receivers $REC

# ---------- C4 : slices tous les 10 pas ----------
camp C4_slices_interval10 $PY scripts/bench/bench_slices.py --outdir $OUT/bench_slices_interval10 \
    --configs M L --interval 10 --variants none slice --no-visu --receivers $REC

# ---------- C3 optionnel : nsys (en dernier pour ne pas retarder C4) ----------
if command -v nsys >/dev/null; then
  BIN=$PWD/build/bin/semproxy
  for s in 100 200; do
    note "== nsys uint8_host $s : précontrôle"
    wait_free > "$LOG/nsys_$s.precheck.txt" 2>&1
    D=$OUT/nsys/run_$s; mkdir -p "$D"
    nsys profile --cuda-um-cpu-page-faults=true --cuda-um-gpu-page-faults=true \
        --force-overwrite=true -o $OUT/nsys/uint8_host_$s \
      $BIN --ex $s --ey $s --ez $s -o 2 --timemax 1.5 --dt 0.001 --snapshots-interval 100 \
        --seismograms-folder $D/seismos --metrics-file $D/metrics.json \
        --receiver-positions-file $PWD/$REC \
        --snapshots-quant uint8 --quant-where host --quant-bounds snapshot --quant-folder $D/quant \
        > "$LOG/nsys_$s.log" 2>&1
    note "nsys $s : code $?"
    rm -rf "$D/quant"
  done
else
  note "nsys absent : profilage sauté"
fi

note "=== FIN"

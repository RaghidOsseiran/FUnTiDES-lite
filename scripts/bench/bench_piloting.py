#!/usr/bin/env python3
"""Benchmark of the PILOTING time of FUnTiDES-lite.

For every size, piloting file and repetition this script runs the proxy in three variants
  none        no piloting                               (baseline)
  pilot       --piloting --piloting-file <file>         (piloting enabled)
  pilot_spam  same as pilot, while repeatedly launching `pilote --file <file> --freq`
              in parallel; each invocation alternates between frequency 10 and 20.
All variants run in the SAME campaign (rotated order inside each repetition) so they
can be compared. It records:
  piloting_s    column holding the piloting time read from the metrics file key
                "piloting_time" (the quantity of interest; change with --metric-key).
                The stdout line "Elapsed Piloting Time : x" is a fallback.
  loop / total  time loop, total run, computation, init, seismogram write
and derives
  loop overhead      loop(pilot) - loop(none)       what piloting really costs the run
  total overhead     total(pilot) - total(none)
  piloting share     piloting_s / loop(pilot)
  gap                loop overhead - piloting_s     ~0 if piloting_s is the whole cost;
                     > 0: hidden cost (e.g. page migration, sync); < 0: overlap or noise
  per step           piloting_s / number of steps (plain average: the metrics give
                     one total per run, not a per-step series)

Results go to OUTDIR:
  runs.csv       one row per run (rewritten after every run: an interrupted campaign
                 keeps its data). Every numeric metrics key containing "pilot" is kept.
  summary.csv/md medians over repetitions, one column per (size, piloting file)
  piloting_time.png  bars of the piloting time
  simulation_*.png   French bar plots comparing simulation timings and overhead
  env/           command, machine, filesystem, build, pip freeze
  runs/<size>_<variant>[-label]_r<rep>/  stdout, stderr, metrics.json, command

The piloting file is COPIED into every run directory and the copy is passed to the
proxy, so a proxy that writes to it cannot disturb other runs (its final size is
recorded). If the path given does not exist it is passed as a fresh file name inside
the run directory (case: --piloting-file is an output).

Sizes are the project's reference configurations S, M, L (50, 100, 200 elements per
direction, order 2, dt 0.001, timemax 1.5). Same machine, same configs, always.

Examples
  python scripts/bench/bench_piloting.py --outdir bench_piloting --dry-run
  python scripts/bench/bench_piloting.py --outdir bench_piloting --piloting-files pilot.txt
  python scripts/bench/bench_piloting.py --outdir bench_piloting --configs S M \\
         --piloting-files pilot_a.txt pilot_b.txt --reps 5
  python scripts/bench/bench_piloting.py --outdir bench_piloting --piloting-files pilot.txt \\
         --metric-key piloting_s -- --use-snapshots --snapshots-interval 100
"""

import argparse
import csv
import json
import platform
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

try:
    import numpy as np
except ImportError:
    np = None

HERE = Path(__file__).resolve().parent   # scripts/bench/
REPO = HERE.parents[1]
CONFIGS = {"S": 50, "M": 100, "L": 200}  # keep in sync with the other benchmarks
METRIC_KEYS = ["time_loop_s", "compute_s", "compute_steps", "compute_after_output_s",
               "compute_after_output_steps", "snapshot_write_s", "snapshot_count",
               "snapshot_bytes", "seismo_bytes", "nodes"]
STDOUT_TIMERS = {"init_s": "Elapsed Initial Time",
                 "compute_total_s": "Elapsed Compute Time",
                 "seismo_write_s": "Elapsed Saving Seismos Time",
                 "total_exe_s": "Elapsed TotalExe Time",
                 "piloting_stdout_s": "Elapsed Piloting Time"}


# ----------------------------------------------------------------------------
# Plan
# ----------------------------------------------------------------------------
def num_steps(timemax, dt):
    """Same as the proxy: int(timemax / dt) computed in float32."""
    if np is not None:
        return int(np.float32(timemax) / np.float32(dt))
    return int(timemax / dt)


def plan_runs(args):
    """Rotate variants within each repetition; spam alternation happens inside each run."""
    base = [("none", "", None)]
    for lab in args.pilot_labels:
        base.append(("pilot", lab, None))
        base.append(("pilot_spam", lab, None))
    runs = []
    for size in args.sizes:
        for rep in range(1, args.reps + 1):
            entries = list(base)
            shift = (rep - 1) % len(entries)
            for pos, (variant, lab, freq) in enumerate(entries[shift:] + entries[:shift], 1):
                if variant == "none":
                    tag = "none"
                elif variant == "pilot":
                    tag = f"pilot-{lab}"
                else:
                    tag = f"pilot-spam-alternating-{lab}"
                runs.append({"config": args.labels[size], "size": size, "variant": variant,
                             "pilot_file": lab, "pilot_freq": freq, "rep": rep,
                             "position": pos, "name": f"{size}_{tag}_r{rep}"})
    return runs


def pilot_path(run, rundir, args):
    """Path of the piloting file for this run (a per-run copy)."""
    src = args.pilot_files[run["pilot_file"]]
    return rundir / (src.name if src.is_file() else "piloting_out.txt")


def proxy_command(run, rundir, args):
    s = str(run["size"])
    cmd = [str(args.semproxy), "--ex", s, "--ey", s, "--ez", s, "-o", str(args.order),
           "--timemax", str(args.timemax), "--dt", str(args.dt),
           "--seismograms-folder", str(rundir / "seismos"),
           "--metrics-file", str(rundir / "metrics.json")]
    if args.receivers:
        cmd += ["--receiver-positions-file", str(args.receivers)]
    if run["variant"] in ("pilot", "pilot_spam"):
        cmd += ["--piloting", "--piloting-file", str(pilot_path(run, rundir, args))]
    return cmd + args.extra


def spam_command(run, rundir, args):
    """Concurrent external piloting load process for pilot_spam runs."""
    return [str(args.pilote_binary), "--file", str(pilot_path(run, rundir, args))]


# ----------------------------------------------------------------------------
# One run
# ----------------------------------------------------------------------------
def sh(cmd):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True,
                              timeout=60).stdout.strip()
    except Exception as e:  # noqa: BLE001
        return f"<{cmd!r} failed: {e}>"


def find_piloting_key(metrics, wanted):
    """Name of the metrics key holding the piloting time (a single number per run)."""
    if wanted:
        return wanted if wanted in metrics else None
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)  # noqa: E731
    for k in ("piloting_s", "piloting_time_s", "time_piloting_s", "piloting_time",
              "time_piloting", "piloting"):
        if num(metrics.get(k)):
            return k
    cands = [k for k, v in metrics.items() if "pilot" in k.lower() and num(v)]
    cands.sort(key=lambda k: not ("time" in k.lower() or k.endswith("_s")))
    return cands[0] if cands else None


def do_run(run, args):
    rundir = args.outdir / "runs" / run["name"]
    if rundir.exists():
        shutil.rmtree(rundir)
    (rundir / "seismos").mkdir(parents=True)
    if run["variant"] in ("pilot", "pilot_spam"):
        src = args.pilot_files[run["pilot_file"]]
        if src.is_file():
            shutil.copy(src, pilot_path(run, rundir, args))
    cmd = proxy_command(run, rundir, args)
    (rundir / "command.txt").write_text(" ".join(cmd) + "\n")

    spam_proc = None
    spam_rc = ""
    t0 = time.perf_counter()
    try:
        with open(rundir / "stdout.txt", "w") as out, open(rundir / "stderr.txt", "w") as err:
            if run["variant"] == "pilot_spam":
                spam_base = spam_command(run, rundir, args)
                (rundir / "pilote_command.txt").write_text(
                    "Alternance répétée pendant toute l'exécution :\n"
                    + "\n".join(" ".join(spam_base + ["--freq", str(f)]) for f in (10, 20)) + "\n")
                spam_out = open(rundir / "pilote_stdout.txt", "a")
                spam_err = open(rundir / "pilote_stderr.txt", "a")
                proxy_proc = None
                current_pilote = None
                next_freq = 10
                launches = 0
                pilote_codes = []
                try:
                    # Start the classical run, then continuously relaunch pilote alongside it.
                    proxy_proc = subprocess.Popen(cmd, stdout=out, stderr=err, cwd=rundir)
                    while proxy_proc.poll() is None:
                        if current_pilote is None or current_pilote.poll() is not None:
                            if current_pilote is not None:
                                pilote_codes.append(current_pilote.returncode)
                            spam_cmd = spam_base + ["--freq", str(next_freq)]
                            with open(rundir / "pilote_invocations.log", "a") as log:
                                log.write(f"launch {launches + 1}: freq={next_freq}\n")
                            current_pilote = subprocess.Popen(
                                spam_cmd, stdout=spam_out, stderr=spam_err, cwd=rundir)
                            launches += 1
                            next_freq = 20 if next_freq == 10 else 10
                        time.sleep(0.01)
                    rc = proxy_proc.returncode
                finally:
                    if proxy_proc is not None and proxy_proc.poll() is None:
                        proxy_proc.terminate()
                        try:
                            proxy_proc.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            proxy_proc.kill()
                            proxy_proc.wait()
                    if current_pilote is not None:
                        if current_pilote.poll() is None:
                            current_pilote.terminate()
                            try:
                                current_pilote.wait(timeout=5)
                            except subprocess.TimeoutExpired:
                                current_pilote.kill()
                                current_pilote.wait()
                        pilote_codes.append(current_pilote.returncode)
                    spam_out.close()
                    spam_err.close()
                spam_rc = pilote_codes
                spam_launches = launches
            else:
                rc = subprocess.run(cmd, stdout=out, stderr=err, cwd=rundir).returncode
    except FileNotFoundError as e:
        row = dict(run, wall_s=time.perf_counter() - t0,
                   status=f"missing executable: {e.filename}")
        return row

    row = dict(run, wall_s=time.perf_counter() - t0, status="ok" if rc == 0 else f"exit {rc}")
    if run["variant"] == "pilot_spam":
        row["pilote_launches"] = spam_launches
        row["pilote_freq_sequence"] = "10,20 alternés"
        row["pilote_exit_codes"] = ";".join(map(str, spam_rc))
    if rc != 0:
        return row

    m = json.loads((rundir / "metrics.json").read_text())
    row.update({k: m.get(k, "") for k in METRIC_KEYS})
    for k, v in m.items():
        if "pilot" in k.lower() and isinstance(v, (int, float, str)) and not isinstance(v, bool):
            row[f"m_{k}"] = v
    stdout = (rundir / "stdout.txt").read_text()
    for key, label in STDOUT_TIMERS.items():
        hit = re.search(label + r" : ([0-9.eE+-]+)", stdout)
        row[key] = float(hit.group(1)) if hit else ""

    if run["variant"] in ("pilot", "pilot_spam"):
        key = find_piloting_key(m, args.metric_key)
        if key is not None:
            row["piloting_s"] = float(m[key])
            row["piloting_key"] = key
        elif row.get("piloting_stdout_s") not in ("", None):
            row["piloting_s"] = row["piloting_stdout_s"]
            row["piloting_key"] = "stdout"
            row["note"] = "piloting time taken from stdout (no metrics key found)"
        else:
            row["note"] = ("WARNING: no piloting time found in metrics.json "
                           f"(keys: {sorted(m)}); use --metric-key")
        pf = pilot_path(run, rundir, args)
        row["piloting_file_bytes"] = pf.stat().st_size if pf.is_file() else ""
    return row


# ----------------------------------------------------------------------------
# Summary
# ----------------------------------------------------------------------------
def med(rows, key):
    vals = [float(r[key]) for r in rows if r.get(key) not in ("", None)]
    return statistics.median(vals) if vals else None


def spread_pct(rows, key):
    vals = [float(r[key]) for r in rows if r.get(key) not in ("", None)]
    if len(vals) < 2 or statistics.median(vals) == 0:
        return None
    return 100 * (max(vals) - min(vals)) / statistics.median(vals)


def div(a, b):
    return a / b if a is not None and b not in (None, 0) else None


def sub(a, b):
    return a - b if a is not None and b is not None else None


def pct(a, b):
    d = div(a, b)
    return None if d is None else 100 * d


def summarise(rows, args):
    ok = [r for r in rows if r["status"] == "ok"]
    out = []
    steps = num_steps(args.timemax, args.dt)
    for size in args.sizes:
        none = [r for r in ok if r["size"] == size and r["variant"] == "none"]
        for lab in args.pilot_labels:
            pil = [r for r in ok if r["size"] == size and r["variant"] == "pilot"
                   and r["pilot_file"] == lab]
            spam = [r for r in ok if r["size"] == size and r["variant"] == "pilot_spam"
                    and r["pilot_file"] == lab]
            s = {"config": args.labels[size], "size": size, "pilot_file": lab,
                 "nodes": med(pil or none, "nodes"), "steps": steps, "reps": args.reps}
            # --- the quantity of interest
            s["piloting_s"] = med(pil, "piloting_s")
            s["piloting_min_s"] = min((float(r["piloting_s"]) for r in pil
                                       if r.get("piloting_s") not in ("", None)), default=None)
            s["piloting_max_s"] = max((float(r["piloting_s"]) for r in pil
                                       if r.get("piloting_s") not in ("", None)), default=None)
            s["piloting_spread_pct"] = spread_pct(pil, "piloting_s")
            s["piloting_per_step_s"] = div(s["piloting_s"], steps)
            s["piloting_file_bytes"] = med(pil, "piloting_file_bytes")
            # --- simulation with / without piloting
            s["total_none_s"] = med(none, "total_exe_s")
            s["total_pilot_s"] = med(pil, "total_exe_s")
            s["loop_none_s"] = med(none, "time_loop_s")
            s["loop_pilot_s"] = med(pil, "time_loop_s")
            s["compute_none_s"] = med(none, "compute_s")
            s["compute_pilot_s"] = med(pil, "compute_s")
            s["loop_spam_alternating_s"] = med(spam, "time_loop_s")
            s["total_spam_alternating_s"] = med(spam, "total_exe_s")
            s["compute_spam_alternating_s"] = med(spam, "compute_s")
            s["loop_none_spread_pct"] = spread_pct(none, "time_loop_s")
            s["loop_pilot_spread_pct"] = spread_pct(pil, "time_loop_s")
            s["loop_overhead_s"] = sub(s["loop_pilot_s"], s["loop_none_s"])
            s["total_overhead_s"] = sub(s["total_pilot_s"], s["total_none_s"])
            s["loop_overhead_pct"] = pct(s["loop_overhead_s"], s["loop_none_s"])
            s["piloting_share_loop_pct"] = pct(s["piloting_s"], s["loop_pilot_s"])
            s["piloting_share_total_pct"] = pct(s["piloting_s"], s["total_pilot_s"])
            # consistency check: the loop overhead should be (about) the piloting time
            s["overhead_gap_s"] = sub(s["loop_overhead_s"], s["piloting_s"])
            s["gap_vs_piloting_pct"] = pct(s["overhead_gap_s"], s["piloting_s"])
            out.append(s)
    return out


def fmt(v, unit=""):
    if v is None:
        return "n/a"
    if unit == "B":
        for u in ("B", "kB", "MB", "GB"):
            if abs(v) < 1000 or u == "GB":
                return f"{v:.3g} {u}"
            v /= 1000
    if unit == "s":
        return f"{v * 1e3:.3g} ms" if abs(v) < 1 else f"{v:.3g} s"
    if unit == "%":
        return f"{v:.2g} %"
    return f"{v:.3g}"


def write_summary(summary, args):
    if not summary:
        return
    with open(args.outdir / "summary.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(summary)
    S = lambda key, unit="": (lambda s: fmt(s[key], unit))  # noqa: E731
    rows = [
        ("nodes / steps", lambda s: f"{fmt(s['nodes'])} / {s['steps']}"),
        ("**PILOTING** time (median)", S("piloting_s", "s")),
        ("min / max", lambda s: f"{fmt(s['piloting_min_s'], 's')} / {fmt(s['piloting_max_s'], 's')}"),
        ("spread", S("piloting_spread_pct", "%")),
        ("average per step (assumes all steps; metrics give one total)", S("piloting_per_step_s", "s")),
        ("piloting file size at end", S("piloting_file_bytes", "B")),
        ("**SIMULATION** total run: none / pilot", lambda s: f"{fmt(s['total_none_s'], 's')} / {fmt(s['total_pilot_s'], 's')}"),
        ("time loop: none / pilot", lambda s: f"{fmt(s['loop_none_s'], 's')} / {fmt(s['loop_pilot_s'], 's')}"),
        ("time loop spread: none / pilot", lambda s: f"{fmt(s['loop_none_spread_pct'], '%')} / {fmt(s['loop_pilot_spread_pct'], '%')}"),
        ("computation (kernels): none / pilot", lambda s: f"{fmt(s['compute_none_s'], 's')} / {fmt(s['compute_pilot_s'], 's')}"),
        ("loop with concurrent pilote (alternating 10/20)", S("loop_spam_alternating_s", "s")),
        ("total with concurrent pilote (alternating 10/20)", S("total_spam_alternating_s", "s")),
        ("computation with concurrent pilote (alternating 10/20)", S("compute_spam_alternating_s", "s")),
        ("**OVERHEAD** on the loop", S("loop_overhead_s", "s")),
        ("loop overhead relative to no-piloting loop", S("loop_overhead_pct", "%")),
        ("on the total run", S("total_overhead_s", "s")),
        ("piloting share of loop / of total run", lambda s: f"{fmt(s['piloting_share_loop_pct'], '%')} / {fmt(s['piloting_share_total_pct'], '%')}"),
        ("check: loop overhead - piloting time (gap) / relative", lambda s: f"{fmt(s['overhead_gap_s'], 's')} / {fmt(s['gap_vs_piloting_pct'], '%')}"),
    ]
    lines = ["# Benchmark du pilotage", "",
             f"Médianes sur {args.reps} répétition(s). Pendant chaque exécution « charge externe », le binaire pilote est relancé en boucle en alternant les fréquences 10 et 20. Temps de pilotage = clé metrics "
             f"'{args.metric_key}'. Gap ~ 0 means piloting_s explains the whole "
             "loop overhead; a clearly positive gap is a hidden cost, a negative one overlap or noise.", ""]
    head = ["quantity"] + [f"{s['config']}, {s['pilot_file']}" for s in summary]
    lines += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for label, f in rows:
        lines.append("| " + " | ".join([label] + [f(s).replace(" | ", " / ") for s in summary]) + " |")
    text = "\n".join(lines) + "\n"
    (args.outdir / "summary.md").write_text(text)
    print("\n" + text)


# ----------------------------------------------------------------------------
def plot_piloting(outdir, log=False):
    """Bars of the piloting time: one group per size, one bar per piloting file.
    Bar = median, black whisker = min..max, dots = individual repetitions, text =
    piloting share of the time loop. Reads summary.csv and runs.csv only."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed: no plot (pip install matplotlib)")
        return
    summ = list(csv.DictReader((outdir / "summary.csv").open()))
    runs = [r for r in csv.DictReader((outdir / "runs.csv").open())
            if r["status"] == "ok" and r["variant"] == "pilot" and r.get("piloting_s")]
    configs = list(dict.fromkeys(r["config"] for r in summ))
    labs = list(dict.fromkeys(r["pilot_file"] for r in summ))
    width = 0.8 / len(labs)
    fig, ax = plt.subplots(figsize=(max(5, 1.6 * len(configs) * len(labs)), 4.5))
    named = set()
    for j, lab in enumerate(labs):
        for i, c in enumerate(configs):
            row = next((r for r in summ if r["config"] == c and r["pilot_file"] == lab), None)
            if row is None or row["piloting_s"] == "":
                continue
            h, mn, mx = (float(row[k]) for k in ("piloting_s", "piloting_min_s", "piloting_max_s"))
            x = i + (j - (len(labs) - 1) / 2) * width
            ax.bar(x, h, width * 0.9, color=f"C{j}", label=None if lab in named else lab)
            named.add(lab)
            ax.errorbar(x, h, yerr=[[h - mn], [mx - h]], color="black", capsize=3, lw=1)
            vals = [float(r["piloting_s"]) for r in runs
                    if r["config"] == c and r["pilot_file"] == lab]
            ax.scatter([x] * len(vals), vals, s=12, color="black", zorder=3)
            if row.get("piloting_share_loop_pct") not in ("", None):
                ax.annotate(f"{float(row['piloting_share_loop_pct']):.2g} % de la boucle", (x, mx),
                            ha="center", va="bottom", fontsize=7, xytext=(0, 3),
                            textcoords="offset points")
    ax.set_xticks(range(len(configs)))
    ax.set_xticklabels(configs)
    ax.set_xlabel("Configuration")
    ax.set_ylabel("Temps consacré au pilotage (s)")
    if log:
        ax.set_yscale("log")
    ax.set_title("Temps consacré au pilotage (médiane, min–max, répétitions)")
    if len(labs) > 1 or labs[0]:
        ax.legend(title="Fichier de pilotage")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    path = outdir / "piloting_time.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print(f"plot: {path}")



def plot_simulation_results(outdir, log=False):
    """Plot simulation timings for none/pilot and the paired loop overhead.

    Bars show medians across repetitions, whiskers show min..max, and dots show
    individual runs. The baseline is repeated for each piloting-file label so
    each label has a directly comparable none/pilot pair.
    """
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed: no simulation plots (pip install matplotlib)")
        return

    runs_path = outdir / "runs.csv"
    if not runs_path.is_file():
        print(f"no runs.csv at {runs_path}: skipping simulation plots")
        return
    with runs_path.open(newline="") as f:
        runs = [r for r in csv.DictReader(f) if r.get("status") == "ok"]
    if not runs:
        print("no successful runs: skipping simulation plots")
        return

    configs = list(dict.fromkeys(r.get("config", r.get("size", "?")) for r in runs))
    labels = list(dict.fromkeys(r.get("pilot_file", "") for r in runs
                                if r.get("variant") == "pilot"))
    if not labels:
        print("no piloting runs in runs.csv: skipping simulation plots")
        return

    metrics = [
        ("time_loop_s", "Temps de la boucle de simulation", "simulation_loop_time.png"),
        ("total_exe_s", "Temps total d’exécution", "simulation_total_time.png"),
        ("compute_s", "Temps de calcul", "simulation_compute_time.png"),
    ]

    def values_for(config, label, variant, key, freq=None):
        selected = [r for r in runs
                    if r.get("config", r.get("size", "?")) == config
                    and r.get("variant") == variant
                    and (variant == "none" or r.get("pilot_file", "") == label)
                    ]
        vals = []
        for r in selected:
            try:
                value = float(r.get(key, ""))
                if value == value:  # discard NaN
                    vals.append((int(r.get("rep") or 0), value))
            except (TypeError, ValueError):
                pass
        return vals

    # Absolute-time comparisons: baseline, pilot, and pilot with repeated alternating pilote calls.
    for key, title, filename in metrics:
        fig, ax = plt.subplots(figsize=(max(6, 1.8 * len(configs) * len(labels)), 4.8))
        pair_width = 0.78 / max(1, len(labels))
        categories = [("none", None, "Sans pilotage"), ("pilot", None, "Avec pilotage"),
                      ("pilot_spam", None, "Pilotage + perturbation")]
        bar_width = pair_width / len(categories) * 0.9
        for i, config in enumerate(configs):
            for j, label in enumerate(labels):
                center = i + (j - (len(labels) - 1) / 2) * pair_width
                for variant_index, (variant, freq, variant_label) in enumerate(categories):
                    vals = values_for(config, label, variant, key, freq=freq)
                    if not vals:
                        continue
                    numbers = [v for _, v in vals]
                    median = statistics.median(numbers)
                    low, high = min(numbers), max(numbers)
                    x = center + (variant_index - (len(categories) - 1) / 2) * bar_width
                    color_index = j if variant in ("none", "pilot") else (j + 1) % 10
                    ax.bar(x, median, bar_width * 0.9,
                           label=(f"{label} : {variant_label}" if i == 0 and j == 0 else None),
                           color=("white" if variant == "none" else f"C{color_index}"),
                           edgecolor=f"C{color_index}")
                    ax.errorbar(x, median,
                                yerr=[[median - low], [high - median]],
                                fmt="none", ecolor="black", capsize=3, lw=1)
                    ax.scatter([x] * len(numbers), numbers, s=14, color="black", zorder=3)
        ax.set_xticks(range(len(configs)))
        ax.set_xticklabels(configs)
        ax.set_xlabel("Configuration")
        ax.set_ylabel("Temps (s)")
        ax.set_title(f"{title} (médiane, min–max, répétitions)")
        if log:
            ax.set_yscale("log")
        ax.grid(axis="y", alpha=0.3)
        ax.legend()
        fig.tight_layout()
        path = outdir / filename
        fig.savefig(path, dpi=150)
        plt.close(fig)
        print(f"plot: {path}")

    # Paired overheads: compare each variant with the baseline from the same repetition.
    fig, ax = plt.subplots(figsize=(max(6, 2.0 * len(configs) * len(labels)), 4.8))
    pair_width = 0.78 / max(1, len(labels))
    for i, config in enumerate(configs):
        for j, label in enumerate(labels):
            none_by_rep = dict(values_for(config, label, "none", "time_loop_s"))
            overhead_categories = [("pilot", None, "Avec pilotage"),
                                   ("pilot_spam", None, "Charge externe")]
            for k, (variant, freq, variant_label) in enumerate(overhead_categories):
                pilot_by_rep = dict(values_for(config, label, variant, "time_loop_s", freq=freq))
                diffs = [pilot_by_rep[rep] - value for rep, value in none_by_rep.items()
                         if rep in pilot_by_rep]
                if not diffs:
                    continue
                median = statistics.median(diffs)
                low, high = min(diffs), max(diffs)
                x = i + (j - (len(labels) - 1) / 2) * pair_width + (k - 1) * pair_width * 0.25
                color = f"C{j}" if variant == "pilot" else f"C{(j + 1) % 10}"
                ax.bar(x, median, pair_width * 0.23, color=color,
                       label=(f"{label} : {variant_label}" if i == 0 else None))
                ax.errorbar(x, median, yerr=[[median - low], [high - median]],
                            fmt="none", ecolor="black", capsize=3, lw=1)
                ax.scatter([x] * len(diffs), diffs, s=14, color="black", zorder=3)
    ax.axhline(0, color="black", lw=0.8)
    ax.set_xticks(range(len(configs)))
    ax.set_xticklabels(configs)
    ax.set_xlabel("Configuration")
    ax.set_ylabel("Temps supplémentaire de boucle (s)")
    ax.set_title("Surcoût boucle par rapport à réfé (répétitions appariées)")
    ax.grid(axis="y", alpha=0.3)
    ax.legend(title="Variante")
    fig.tight_layout()
    path = outdir / "simulation_loop_overhead.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print(f"plot: {path}")


def record_env(args, plan_info):
    env = args.outdir / "env"
    env.mkdir(parents=True, exist_ok=True)
    (env / "command.txt").write_text(" ".join(map(str, sys.argv)) + "\n")
    (env / "plan.json").write_text(json.dumps(plan_info, indent=2, default=str))
    for src in args.pilot_files.values():
        if src.is_file():
            shutil.copy(src, env / src.name)  # the exact piloting input used
    for cand in (args.semproxy.resolve().parent.parent / "build_info.txt",
                 REPO / "install" / "build_info.txt"):
        if cand.is_file():
            shutil.copy(cand, env / "build_info.txt")
            break
    (env / "machine.txt").write_text(
        f"host: {platform.node()}\npython: {sys.version.split()[0]}\n"
        f"gpu:\n{sh('nvidia-smi -L')}\ncpu:\n{sh('lscpu | head -20')}\n")
    (env / "filesystem.txt").write_text(sh(f"df -hT {args.outdir}") + "\n")
    (env / "pip_freeze.txt").write_text(sh(f"{sys.executable} -m pip freeze") + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--outdir", type=Path, required=True,
                    help="where runs and results go")
    ap.add_argument("--configs", nargs="+", default=list(CONFIGS), choices=list(CONFIGS),
                    help="reference configurations (default: all)")
    ap.add_argument("--sizes", type=int, nargs="+",
                    help="other sizes instead of --configs (elements per direction)")
    ap.add_argument("--piloting-files", type=Path, nargs="+",
                    help="one or more files passed to --piloting-file (one column per file). "
                         "A path that does not exist is given to the proxy as a new file name "
                         "in the run directory")
    ap.add_argument("--metric-key", default="piloting_time",
                    help="key of metrics.json with the piloting time (default: %(default)s)")
    ap.add_argument("--reps", type=int, default=5, help="repetitions (default: %(default)s)")
    ap.add_argument("--order", type=int, default=2)
    ap.add_argument("--timemax", type=float, default=1.5)
    ap.add_argument("--dt", type=float, default=0.001)
    default_rcv = HERE / "receiver_positions.txt"
    ap.add_argument("--receivers", type=Path, default=default_rcv if default_rcv.is_file() else None,
                    help="--receiver-positions-file (default: scripts/bench/receiver_positions.txt)")
    ap.add_argument("--no-plot", action="store_true", help="do not draw piloting_time.png")
    ap.add_argument("--plot-log", action="store_true", help="log scale on the plot's y axis")
    ap.add_argument("--plot-only", action="store_true",
                    help="only redraw piloting_time.png from summary.csv / runs.csv in --outdir")
    ap.add_argument("--keep-files", action="store_true", help="keep seismograms of every run")
    ap.add_argument("--no-warmup", action="store_true")
    ap.add_argument("--semproxy", type=Path, default=REPO / "build" / "bin" / "semproxy")
    ap.add_argument("--pilote-binary", type=Path, default=Path("pilote"),
                    help="executable used for concurrent load: pilote --file FILE --freq FREQ")
    ap.add_argument("--dry-run", action="store_true", help="print the plan and the commands only")
    ap.add_argument("extra", nargs="*", help="extra proxy options, after --")
    args = ap.parse_args()

    for name in ("outdir", "semproxy"):
        setattr(args, name, getattr(args, name).expanduser().resolve())
    # Keep a bare executable name (e.g. "pilote") for PATH lookup; resolve explicit paths.
    if args.pilote_binary.parent != Path("."):
        args.pilote_binary = args.pilote_binary.expanduser().resolve()
    if args.plot_only:
        plot_piloting(args.outdir, args.plot_log)
        plot_simulation_results(args.outdir, args.plot_log)
        return
    if not args.piloting_files:
        sys.exit("--piloting-files is required (except with --plot-only)")
    if args.receivers:
        args.receivers = args.receivers.expanduser().resolve()
        if not args.receivers.is_file():
            sys.exit(f"no receiver file at {args.receivers}")
    if args.sizes is None:
        args.sizes = [CONFIGS[c] for c in dict.fromkeys(args.configs)]
    by_size = {v: k for k, v in CONFIGS.items()}
    reference = (args.order, args.timemax, args.dt) == (2, 1.5, 0.001)
    args.labels = {s: by_size[s] if s in by_size and reference else str(s) for s in args.sizes}

    # label of each piloting file (file stem; made unique if two share a name)
    args.pilot_files, seen = {}, {}
    for p in args.piloting_files:
        p = p.expanduser().resolve()
        lab = p.stem
        seen[lab] = seen.get(lab, 0) + 1
        if seen[lab] > 1:
            lab = f"{lab}{seen[lab]}"
        args.pilot_files[lab] = p
    args.pilot_labels = list(args.pilot_files)

    runs = plan_runs(args)
    print(f"{len(runs)} runs ({len(args.sizes)} size(s) x {args.reps} reps; "
          f"none + pilot + pilot_spam per piloting file)")
    print("Concurrent pilote spam: repeated launches, alternating --freq 10 and --freq 20 within each run.")
    if not reference:
        print("NOTE: order/timemax/dt differ from the reference configuration: sizes not labelled S/M/L")
    for lab, p in args.pilot_files.items():
        if not p.is_file():
            print(f"NOTE: {p} does not exist: passed as a new file name in each run directory")

    if args.dry_run:
        for r in runs:
            rundir = args.outdir / "runs" / r["name"]
            print(" ".join(proxy_command(r, rundir, args)))
            if r["variant"] == "pilot_spam":
                print("  CONCURRENT LOOP: " + " ; then alternate --freq 10 / --freq 20 repeatedly until semproxy exits")
        return
    if not args.semproxy.exists():
        sys.exit(f"no proxy binary at {args.semproxy} (use --semproxy)")
    if args.pilote_binary.parent != Path("."):
        if not args.pilote_binary.is_file():
            sys.exit(f"no pilote executable at {args.pilote_binary} (use --pilote-binary)")
    elif shutil.which(str(args.pilote_binary)) is None:
        sys.exit(f"cannot find pilote executable '{args.pilote_binary}' in PATH (use --pilote-binary)")

    args.outdir.mkdir(parents=True, exist_ok=True)
    record_env(args, {"runs": runs,
                      "pilot_files": {k: str(v) for k, v in args.pilot_files.items()},
                      "pilote_binary": str(args.pilote_binary),
                      "pilote_spam_frequency_sequence": [10, 20],
                      "pilote_spam_policy": "relaunch immediately after each pilote process exits, until semproxy exits"})

    if not args.no_warmup:  # first GPU run of a session pays one-off costs
        warm = args.outdir / "warmup"
        warm.mkdir(exist_ok=True)
        subprocess.run([str(args.semproxy), "--ex", "10", "--ey", "10", "--ez", "10",
                        "--timemax", "0.01", "--seismograms-folder", str(warm / "seismos"),
                        "--metrics-file", str(warm / "metrics.json")],
                       cwd=warm, capture_output=True)

    rows, fieldnames = [], None
    for i, run in enumerate(runs, 1):
        print(f"[{i}/{len(runs)}] {run['name']} ...", end=" ", flush=True)
        row = do_run(run, args)
        rows.append(row)
        print(f"{row['status']}, loop {fmt(row.get('time_loop_s') or None, 's')}"
              + (f", piloting {fmt(row.get('piloting_s'), 's')}" if row.get("piloting_s") not in (None, "") else "")
              + (f"  {row['note']}" if row.get("note") else ""))
        if not args.keep_files and row["status"] == "ok":
            shutil.rmtree(args.outdir / "runs" / run["name"] / "seismos", ignore_errors=True)
        # rewrite runs.csv after every run, so an interrupted campaign keeps its data
        fieldnames = list(dict.fromkeys((fieldnames or []) + list(row)))
        with open(args.outdir / "runs.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)

    write_summary(summarise(rows, args), args)
    if not args.no_plot:
        plot_piloting(args.outdir, args.plot_log)
        plot_simulation_results(args.outdir, args.plot_log)
    print(f"results in {args.outdir}")


if __name__ == "__main__":
    main()

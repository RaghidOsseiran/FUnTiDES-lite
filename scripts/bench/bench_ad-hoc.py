#!/usr/bin/env python3
"""Benchmark of the AD-HOC workflow of FUnTiDES-lite (TP2, step 4, ad-hoc column).

Ad-hoc = the simulation writes raw data (snapshots, seismograms), then separate
programs read and analyse them. For every size, snapshot interval and repetition
this script runs the proxy in two variants
  none   no snapshot                               (baseline: pure computation)
  snap   --use-snapshots, every K steps            (ad-hoc workflow)
and, with --insitu, the IN-SITU variants of the same analyses (no file read, nothing
but the seismograms written):
  stats  --ins-compute-stats --ins-interval K       min / max / mean on the GPU
  quart  --ins-compute-quartiles --ins-interval K   quartiles (copy + sort on the GPU)
  stats at K=1 with --insitu-truth: every step, the "true" reference for precision.
All variants run in the SAME campaign (rotated order) so they can be compared.
In-situ time = "Elapsed In Situ Time" of the proxy's stdout; its results are parsed
from the "[local]..." lines (printed with 6 significant digits only).
Then the ad-hoc run is post-processed:
  snapshots   analysis_adhoc.py  (min, max, mean, variance, quartiles; read time
              and analysis time are timed SEPARATELY)
  seismograms read seismogram_recording.csv, per receiver peak |p|, energy and
              peak time (read and analysis timed separately)
and records what the TP asks for: total time, computation time, write time of
snapshots and seismograms, read and analysis time, bytes written.

Workflow cost vs analysis cost (TP2, "fairness"): write_s and read_s are WORKFLOW
costs, what in-situ removes; stats_s, quart_s and the seismogram analysis are
ANALYSIS costs, which in-situ also pays. The summary keeps them apart.

Results go to OUTDIR:
  runs.csv       one row per run (rewritten after every run: an interrupted
                 campaign keeps its data)
  summary.csv/md medians over repetitions, one column per (size, interval)
  precision.csv  error of the max / time-mean when only every K-th snapshot is
                 kept, computed from the run with the finest interval
  env/           command, machine, filesystem, build, pip freeze
  runs/<size>_<variant>[K]_r<rep>/  stdout, stderr, metrics.json, analysis files

Sizes are the project's reference configurations S, M, L (50, 100, 200 elements
per direction, order 2, dt 0.001, timemax 1.5, snapshot every 100 steps), the
same for all benchmarks of the project. Same machine, same configs, always.

Examples
  python scripts/bench/bench_ad-hoc.py --outdir bench_adhoc --dry-run
  python scripts/bench/bench_ad-hoc.py --outdir bench_adhoc                       # S M L, 3 reps
  python scripts/bench/bench_ad-hoc.py --outdir bench_adhoc --configs S --intervals 10 25 50 100 250
  python scripts/bench/bench_ad-hoc.py --outdir bench_adhoc --configs M --receivers scripts/bench/receiver_positions.txt

Pass 1 vs warm: on the group's NFS (holtzman), pass 1 was observed to be a real
cold read (about the network rate, ~110-123 MB/s; only the first file is cached),
passes >= 2 are warm. summary shows the pass-1 read rate (MB/s) so you can check
it: a rate far above the link speed means the files were cached.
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
CONFIGS = {"S": 50, "M": 100, "L": 200}  # keep in sync with bench_slices.py
METRIC_KEYS = ["time_loop_s", "compute_s", "compute_steps", "compute_after_output_s",
               "compute_after_output_steps", "snapshot_write_s",
               "snapshot_count", "snapshot_bytes", "header_bytes", "seismo_bytes"]
SNAP_FORMATS = {"bin": [], "bin-header": ["--snapshots-use-headers"]}
SNAP_BYTES_PER_NODE = {"bin": 16, "bin-header": 4}
STDOUT_TIMERS = {"init_s": "Elapsed Initial Time",
                 "compute_total_s": "Elapsed Compute Time",
                 "seismo_write_s": "Elapsed Saving Seismos Time",
                 "total_exe_s": "Elapsed TotalExe Time",
                 "insitu_s": "Elapsed In Situ Time"}
LOCAL_STATS = re.compile(r"\[local\]mean: ([^,\s]+), \[local\]min: ([^,\s]+), \[local\]max: ([^,\s]+)")
LOCAL_QUART = re.compile(r"\[local\]1st: ([^,\s]+), \[local\]2nd: ([^,\s]+), \[local\]3rd: ([^,\s]+)")


# ----------------------------------------------------------------------------
# Plan
# ----------------------------------------------------------------------------
def num_steps(timemax, dt):
    """Same as the proxy: int(timemax / dt) computed in float32."""
    if np is not None:
        return int(np.float32(timemax) / np.float32(dt))
    return int(timemax / dt)


def predict(size, interval, args):
    n = size * args.order + 1
    nodes = n ** 3
    outputs = len(range(0, num_steps(args.timemax, args.dt), interval))
    snap = outputs * nodes * SNAP_BYTES_PER_NODE[args.snap_format]
    if args.snap_format.endswith("header"):
        snap += nodes * 12
    return {"nodes": nodes, "outputs": outputs, "snap_bytes": snap}


def plan_runs(args):
    """Variants are rotated inside each repetition so that none always runs
    right after a long I/O-bound run."""
    base = [("none", None)] + [("snap", k) for k in args.intervals]
    if args.insitu:
        base += [("stats", k) for k in args.intervals] + [("quart", k) for k in args.intervals]
    if args.insitu_truth:
        base += [("stats", 1)]
    base = list(dict.fromkeys(base))
    runs = []
    for size in args.sizes:
        for rep in range(1, args.reps + 1):
            shift = (rep - 1) % len(base)
            for pos, (variant, k) in enumerate(base[shift:] + base[:shift], 1):
                tag = variant if k is None else f"{variant}{k}"
                runs.append({"config": args.labels[size], "size": size, "variant": variant,
                             "interval": k or "", "rep": rep, "position": pos,
                             "name": f"{size}_{tag}_r{rep}"})
    return runs


def proxy_command(run, rundir, args):
    s = str(run["size"])
    cmd = [str(args.semproxy), "--ex", s, "--ey", s, "--ez", s, "-o", str(args.order),
           "--timemax", str(args.timemax), "--dt", str(args.dt),
           "--seismograms-folder", str(rundir / "seismos"),
           "--metrics-file", str(rundir / "metrics.json")]
    if args.receivers:
        cmd += ["--receiver-positions-file", str(args.receivers)]
    if run["variant"] == "snap":
        cmd += ["--use-snapshots", "--snapshots-interval", str(run["interval"]),
                "--snapshots-folder", str(rundir / "snapshots")]
        cmd += SNAP_FORMATS[args.snap_format]
    elif run["variant"] in ("stats", "quart"):
        flag = "--ins-compute-stats" if run["variant"] == "stats" else "--ins-compute-quartiles"
        cmd += [flag, "--ins-interval", str(run["interval"])]
    if args.sync:
        cmd += ["--sync-writes"]
    return cmd + args.extra


# ----------------------------------------------------------------------------
# Post-processing of one run
# ----------------------------------------------------------------------------
def sh(cmd):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True,
                              timeout=60).stdout.strip()
    except Exception as e:  # noqa: BLE001
        return f"<{cmd!r} failed: {e}>"


def allocated_bytes(path):
    """Space really taken on the filesystem (blocks), not the logical size."""
    return sum(p.stat().st_blocks * 512 for p in path.rglob("*") if p.is_file())


def parse_insitu(stdout, interval):
    """[local] lines of the proxy -> one row per analysis. The k-th analysis happens
    at step k * interval (the proxy analyses when step % interval == 0, from step 0)."""
    stats = [tuple(float(x) for x in m) for m in LOCAL_STATS.findall(stdout)]
    quart = [tuple(float(x) for x in m) for m in LOCAL_QUART.findall(stdout)]
    rows = []
    for i in range(max(len(stats), len(quart))):
        r = {"step": i * interval}
        if i < len(stats):
            r["mean"], r["min"], r["max"] = stats[i]
        if i < len(quart):
            r["q1"], r["q2"], r["q3"] = quart[i]
        rows.append(r)
    return rows


def read_csv_rows(path):
    return list(csv.DictReader(path.open())) if path.is_file() else []


def check_equivalence(args):
    """In-situ results vs ad-hoc results for the same steps (same field, same
    analyses). Difference is divided by max|p| of the snapshot, like an amplitude-
    relative error. The proxy prints 6 significant digits, so ~1e-6 is the floor."""
    out, lines = {}, []
    for size in args.sizes:
        for k in args.intervals:
            adhoc = {int(r["step"]): r for r in read_csv_rows(
                args.outdir / "runs" / f"{size}_snap{k}_r1" / "analysis_adhoc.csv")}
            res = {}
            for tag, cols in (("stats", ("min", "max", "mean")), ("quart", ("q1", "q2", "q3"))):
                ins = {int(r["step"]): r for r in read_csv_rows(
                    args.outdir / "runs" / f"{size}_{tag}{k}_r1" / "insitu_results.csv")}
                worst, n = 0.0, 0
                for st, r in ins.items():
                    a = adhoc.get(st)
                    if a is None or not all(r.get(c) not in (None, "") for c in cols):
                        continue
                    amp = max(abs(float(a["max"])), abs(float(a["min"])))
                    if amp == 0:  # step 0: field is zero
                        continue
                    n += 1
                    worst = max(worst, max(abs(float(r[c]) - float(a[c])) for c in cols) / amp)
                res[tag] = (worst, n) if n else None
            out[(size, k)] = res
            lines.append({"config": args.labels[size], "size": size, "interval": k,
                          "stats_max_diff_over_amplitude": res["stats"][0] if res["stats"] else "",
                          "stats_steps_compared": res["stats"][1] if res["stats"] else "",
                          "quart_max_diff_over_amplitude": res["quart"][0] if res["quart"] else "",
                          "quart_steps_compared": res["quart"][1] if res["quart"] else ""})
    if any(l["stats_steps_compared"] != "" or l["quart_steps_compared"] != "" for l in lines):
        with open(args.outdir / "equivalence.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(lines[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(lines)
    return out


def analyse_seismos(path, dt):
    """Seismogram file -> per receiver peak |p|, energy, peak time.
    Returns (read_s, analysis_s, n_receivers, results)."""
    if np is None or not path.is_file():
        return None
    t0 = time.perf_counter()
    header = path.open().readline().strip().split(",")
    cols = [i for i, h in enumerate(header) if re.fullmatch(r"rcv_\d+", h)]
    data = np.loadtxt(path, delimiter=",", skiprows=1, usecols=cols, ndmin=2)
    t1 = time.perf_counter()
    peak = np.abs(data).max(axis=0)
    energy = (data.astype(np.float64) ** 2).sum(axis=0) * dt
    t_peak = np.abs(data).argmax(axis=0) * dt
    t2 = time.perf_counter()
    return {"seismo_read_s": t1 - t0, "seismo_analysis_s": t2 - t1,
            "seismo_receivers": len(cols), "seismo_peak_max": float(peak.max()),
            "seismo_energy_total": float(energy.sum()),
            "seismo_peak_time_mean": float(t_peak.mean())}


def snapshot_analysis(rundir, args):
    """Run analysis_adhoc.py on the run, return its warm / pass-1 timings."""
    cmd = [args.python, str(args.analysis), str(rundir), "--passes", str(args.analysis_passes),
           "--format", "auto" if args.snap_format == "bin" else "bin-header", "--quiet"]
    log = rundir / "analysis_adhoc.out"
    with open(log, "w") as out:
        rc = subprocess.run(cmd, stdout=out, stderr=subprocess.STDOUT).returncode
    js = rundir / "analysis_adhoc.json"
    if rc != 0 or not js.is_file():
        return {"post_status": f"failed ({rc})"}
    r = json.loads(js.read_text())
    w, p1, ps = r["warm_median"], r["pass1"], r["per_snapshot_warm_median"]
    return {"post_status": "ok", "post_files": r["global"]["snapshots"],
            "post_read_warm_s": w["read_s"], "post_stats_warm_s": w["stats_s"],
            "post_quart_warm_s": w["quart_s"], "post_wall_warm_s": w["wall_s"],
            "post_read_pass1_s": p1["read_s"], "post_wall_pass1_s": p1["wall_s"],
            "post_read_per_snap_s": ps["read_s"], "post_stats_per_snap_s": ps["stats_s"],
            "post_quart_per_snap_s": ps["quart_s"],
            "post_bytes_read": r["bytes_read_total"],
            "post_spread_pct": 100 * r["warm_spread_wall"],
            "adhoc_global_max": r["global"]["global_max"],
            "adhoc_global_mean": r["global"]["global_mean"]}


def do_run(run, args):
    rundir = args.outdir / "runs" / run["name"]
    if rundir.exists():
        shutil.rmtree(rundir)
    (rundir / "snapshots").mkdir(parents=True)  # the proxy refuses a missing folder
    cmd = proxy_command(run, rundir, args)
    (rundir / "command.txt").write_text(" ".join(cmd) + "\n")
    t0 = time.perf_counter()
    with open(rundir / "stdout.txt", "w") as out, open(rundir / "stderr.txt", "w") as err:
        rc = subprocess.run(cmd, stdout=out, stderr=err, cwd=rundir).returncode
    row = dict(run, wall_s=time.perf_counter() - t0, status="ok" if rc == 0 else f"exit {rc}")
    if rc != 0:
        return row

    m = json.loads((rundir / "metrics.json").read_text())
    row.update({k: m.get(k, "") for k in METRIC_KEYS})
    row["nodes"] = m.get("nodes", "")
    stdout = (rundir / "stdout.txt").read_text()
    for key, label in STDOUT_TIMERS.items():
        hit = re.search(label + r" : ([0-9.eE+-]+)", stdout)
        row[key] = float(hit.group(1)) if hit else ""
    row["disk_alloc_bytes"] = allocated_bytes(rundir)
    if run["variant"] in ("stats", "quart"):
        res = parse_insitu(stdout, run["interval"])
        cols = ["step", "min", "max", "mean"] if run["variant"] == "stats" else ["step", "q1", "q2", "q3"]
        with open(rundir / "insitu_results.csv", "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(cols)
            for r in res:
                w.writerow([repr(r[c]) if isinstance(r[c], float) else r[c] for c in cols if c in r])
        row["insitu_analyses"] = len(res)
        if res and row.get("insitu_s") not in ("", None):
            row["insitu_per_analysis_s"] = row["insitu_s"] / len(res)
        else:
            row["post_status"] = "no in-situ output parsed (check stdout.txt and the option names)"

    if not args.no_post:
        row.update(analyse_seismos(rundir / "seismos" / "seismogram_recording.csv",
                                   args.dt) or {})
        if run["variant"] == "snap":
            row.update(snapshot_analysis(rundir, args))
    if not args.keep_files:
        shutil.rmtree(rundir / "snapshots", ignore_errors=True)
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


def add(*xs):
    return None if any(x is None for x in xs) else sum(xs)


def summarise(rows, args):
    ok = [r for r in rows if r["status"] == "ok"]
    equiv = check_equivalence(args) if args.insitu else {}
    out = []
    for size in args.sizes:
        none = [r for r in ok if r["size"] == size and r["variant"] == "none"]
        for k in args.intervals:
            snap = [r for r in ok if r["size"] == size and r["variant"] == "snap"
                    and r["interval"] == k]
            n_out = med(snap, "snapshot_count")
            s = {"config": args.labels[size], "size": size, "interval": k,
                 "nodes": med(snap or none, "nodes"), "outputs": n_out, "reps": args.reps}
            # --- simulation (computation vs output)
            s["total_none_s"] = med(none, "total_exe_s")
            s["total_snap_s"] = med(snap, "total_exe_s")
            s["loop_none_s"] = med(none, "time_loop_s")
            s["loop_snap_s"] = med(snap, "time_loop_s")
            s["compute_none_s"] = med(none, "compute_s")
            s["compute_snap_s"] = med(snap, "compute_s")
            s["sim_overhead_s"] = sub(s["loop_snap_s"], s["loop_none_s"])
            # solver step after an output (UVM page migration) vs a normal step
            s["step_none_s"] = div(med(none, "compute_s"), med(none, "compute_steps"))
            n_after = med(snap, "compute_after_output_steps")
            s["step_after_output_s"] = div(med(snap, "compute_after_output_s"), n_after)
            s["pagemig_total_s"] = (None if None in (s["step_after_output_s"], s["step_none_s"], n_after)
                                    else n_after * (s["step_after_output_s"] - s["step_none_s"]))
            s["loop_snap_spread_pct"] = spread_pct(snap, "time_loop_s")
            s["loop_none_spread_pct"] = spread_pct(none, "time_loop_s")
            # --- volume
            s["snap_bytes_total"] = med(snap, "snapshot_bytes")
            s["snap_bytes_per_output"] = div(s["snap_bytes_total"], n_out)
            s["header_bytes"] = med(snap, "header_bytes")
            s["seismo_bytes"] = med(snap or none, "seismo_bytes")
            s["disk_alloc_bytes"] = med(snap, "disk_alloc_bytes")
            # --- WORKFLOW costs (removed by in-situ)
            s["write_total_s"] = med(snap, "snapshot_write_s")
            s["write_per_output_s"] = div(s["write_total_s"], n_out)
            # consistency check (like the group's report): overhead of the loop should be
            # the sum of the output timers + the page-migration penalty
            s["overhead_predicted_s"] = add(s["write_total_s"], s["pagemig_total_s"])
            s["overhead_gap_s"] = sub(s["sim_overhead_s"], s["overhead_predicted_s"])
            s["write_spread_pct"] = spread_pct(snap, "snapshot_write_s")
            s["read_warm_s"] = med(snap, "post_read_warm_s")
            s["read_per_snap_s"] = med(snap, "post_read_per_snap_s")
            s["read_pass1_s"] = med(snap, "post_read_pass1_s")
            bread = med(snap, "post_bytes_read")
            s["read_pass1_MBps"] = div(bread, s["read_pass1_s"]) and div(bread, s["read_pass1_s"]) / 1e6
            # snapshot_write_s also contains the one-off header write (bin-header): count its bytes
            wbytes = add(s["snap_bytes_total"], s["header_bytes"] or 0)
            s["write_MBps"] = div(wbytes, s["write_total_s"]) and div(wbytes, s["write_total_s"]) / 1e6
            s["volume_total_bytes"] = add(wbytes, s["seismo_bytes"] or 0)
            s["io_total_s"] = add(s["write_total_s"], s["read_warm_s"])
            # --- ANALYSIS costs (paid by in-situ too, different code)
            s["stats_warm_s"] = med(snap, "post_stats_warm_s")
            s["quart_warm_s"] = med(snap, "post_quart_warm_s")
            s["stats_per_snap_s"] = med(snap, "post_stats_per_snap_s")
            s["quart_per_snap_s"] = med(snap, "post_quart_per_snap_s")
            s["analysis_total_s"] = add(s["stats_warm_s"], s["quart_warm_s"])
            s["post_spread_pct"] = spread_pct(snap, "post_wall_warm_s")
            # --- whole ad-hoc workflow
            s["post_total_s"] = med(snap, "post_wall_warm_s")
            s["workflow_s"] = add(s["total_snap_s"], s["post_total_s"])
            s["workflow_extra_s"] = sub(s["workflow_s"], s["total_none_s"])
            s["io_share_pct"] = (None if s["workflow_s"] is None or s["io_total_s"] is None
                                 else 100 * s["io_total_s"] / s["workflow_s"])
            # unit cost of one snapshot: write + read + analysis
            s["unit_cost_snapshot_s"] = add(s["write_per_output_s"], s["read_per_snap_s"],
                                            s["stats_per_snap_s"], s["quart_per_snap_s"])
            # --- seismograms (written in every run, so use all runs of this size)
            sz = [r for r in ok if r["size"] == size]
            s["seismo_write_s"] = med(sz, "seismo_write_s")
            s["seismo_read_s"] = med(sz, "seismo_read_s")
            s["seismo_analysis_s"] = med(sz, "seismo_analysis_s")
            s["seismo_receivers"] = med(sz, "seismo_receivers")
            s["seismo_unit_cost_s"] = add(s["seismo_write_s"], s["seismo_read_s"],
                                          s["seismo_analysis_s"])
            # --- IN-SITU variants (same analyses, computed during the run)
            for tag in ("stats", "quart"):
                ir = [r for r in ok if r["size"] == size and r["variant"] == tag
                      and r["interval"] == k]
                s[f"is_{tag}_total_s"] = med(ir, "total_exe_s")
                s[f"is_{tag}_loop_s"] = med(ir, "time_loop_s")
                s[f"is_{tag}_overhead_s"] = sub(s[f"is_{tag}_loop_s"], s["loop_none_s"])
                s[f"is_{tag}_extra_s"] = sub(s[f"is_{tag}_total_s"], s["total_none_s"])
                s[f"is_{tag}_timer_s"] = med(ir, "insitu_s")
                s[f"is_{tag}_per_analysis_s"] = med(ir, "insitu_per_analysis_s")
                s[f"is_{tag}_spread_pct"] = spread_pct(ir, "time_loop_s")
                s[f"is_{tag}_analyses"] = med(ir, "insitu_analyses")
            s["is_both_timer_s"] = add(s["is_stats_timer_s"], s["is_quart_timer_s"])
            # what each workflow adds to a run without output (stats + quartiles on both sides)
            s["adhoc_vs_insitu_timer"] = div(s["workflow_extra_s"], s["is_both_timer_s"])
            s["adhoc_vs_insitu_loops"] = div(s["workflow_extra_s"],
                                            add(s["is_stats_overhead_s"], s["is_quart_overhead_s"]))
            s["insitu_bytes_written"] = s["seismo_bytes"]
            e = equiv.get((size, k), {})
            s["equiv_stats"] = e["stats"][0] if e.get("stats") else None
            s["equiv_quart"] = e["quart"][0] if e.get("quart") else None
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
        ("nodes / outputs", lambda s: f"{fmt(s['nodes'])} / {fmt(s['outputs'])}"),
        ("**SIMULATION** total run: none / snap", lambda s: f"{fmt(s['total_none_s'], 's')} / {fmt(s['total_snap_s'], 's')}"),
        ("time loop: none / snap", lambda s: f"{fmt(s['loop_none_s'], 's')} / {fmt(s['loop_snap_s'], 's')}"),
        ("time loop spread: none / snap", lambda s: f"{fmt(s['loop_none_spread_pct'], '%')} / {fmt(s['loop_snap_spread_pct'], '%')}"),
        ("computation (kernels): none / snap", lambda s: f"{fmt(s['compute_none_s'], 's')} / {fmt(s['compute_snap_s'], 's')}"),
        ("output overhead on the loop", S("sim_overhead_s", "s")),
        ("step: no output / right after an output", lambda s: f"{fmt(s['step_none_s'], 's')} / {fmt(s['step_after_output_s'], 's')}"),
        ("check: overhead predicted (write + page migration) / gap", lambda s: f"{fmt(s['overhead_predicted_s'], 's')} / {fmt(s['overhead_gap_s'], 's')}"),
        ("**VOLUME** snapshot per output", S("snap_bytes_per_output", "B")),
        ("snapshots total", S("snap_bytes_total", "B")),
        ("coordinates header (once)", S("header_bytes", "B")),
        ("seismograms", S("seismo_bytes", "B")),
        ("total written (snapshots + header + seismograms)", S("volume_total_bytes", "B")),
        ("**WORKFLOW** write total / per snapshot", lambda s: f"{fmt(s['write_total_s'], 's')} / {fmt(s['write_per_output_s'], 's')}"),
        ("write spread / write rate", lambda s: f"{fmt(s['write_spread_pct'], '%')} / {fmt(s['write_MBps'])} MB/s"),
        ("read total warm / per snapshot", lambda s: f"{fmt(s['read_warm_s'], 's')} / {fmt(s['read_per_snap_s'], 's')}"),
        ("read total pass 1 (cold?) / rate", lambda s: f"{fmt(s['read_pass1_s'], 's')} / {fmt(s['read_pass1_MBps'])} MB/s"),
        ("**ANALYSIS** stats total / per snapshot", lambda s: f"{fmt(s['stats_warm_s'], 's')} / {fmt(s['stats_per_snap_s'], 's')}"),
        ("quartiles total / per snapshot", lambda s: f"{fmt(s['quart_warm_s'], 's')} / {fmt(s['quart_per_snap_s'], 's')}"),
        ("post-processing total (warm) / spread", lambda s: f"{fmt(s['post_total_s'], 's')} / {fmt(s['post_spread_pct'], '%')}"),
        ("**AD-HOC WORKFLOW** sim + post", S("workflow_s", "s")),
        ("extra vs no-output run", S("workflow_extra_s", "s")),
        ("I/O share (write + read) of workflow", S("io_share_pct", "%")),
        ("unit cost of one snapshot (write+read+analysis)", S("unit_cost_snapshot_s", "s")),
        ("**IN-SITU stats** loop overhead / spread", lambda s: f"{fmt(s['is_stats_overhead_s'], 's')} / {fmt(s['is_stats_spread_pct'], '%')}"),
        ("stats: own timer / per analysis", lambda s: f"{fmt(s['is_stats_timer_s'], 's')} / {fmt(s['is_stats_per_analysis_s'], 's')}"),
        ("**IN-SITU quartiles** loop overhead / spread", lambda s: f"{fmt(s['is_quart_overhead_s'], 's')} / {fmt(s['is_quart_spread_pct'], '%')}"),
        ("quartiles: own timer / per analysis", lambda s: f"{fmt(s['is_quart_timer_s'], 's')} / {fmt(s['is_quart_per_analysis_s'], 's')}"),
        ("in-situ total run: stats / quartiles", lambda s: f"{fmt(s['is_stats_total_s'], 's')} / {fmt(s['is_quart_total_s'], 's')}"),
        ("bytes written in-situ (seismograms only)", S("insitu_bytes_written", "B")),
        ("**AD-HOC vs IN-SITU** extra time ratio (own timers)", S("adhoc_vs_insitu_timer")),
        ("extra time ratio (loop overheads, noisy if tiny)", S("adhoc_vs_insitu_loops")),
        ("in-situ vs ad-hoc results: stats / quartiles (max diff / amplitude)", lambda s: f"{fmt(s['equiv_stats'])} / {fmt(s['equiv_quart'])}"),
        ("**SEISMOGRAMS** receivers", S("seismo_receivers")),
        ("write / read / analysis", lambda s: f"{fmt(s['seismo_write_s'], 's')} / {fmt(s['seismo_read_s'], 's')} / {fmt(s['seismo_analysis_s'], 's')}"),
        ("unit cost of the seismograms", S("seismo_unit_cost_s", "s")),
    ]
    lines = ["# Ad-hoc workflow benchmark", "",
             f"Medians over {args.reps} repetition(s). Snapshot format: {args.snap_format}. "
             f"Post-processing timed on files just written (warm OS cache, passes >= 2). "
             "WORKFLOW = write + read (removed by in-situ); ANALYSIS = compute once data is in memory.", ""]
    head = ["quantity"] + [f"{s['config']}, K={s['interval']}" for s in summary]
    lines += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for label, f in rows:
        lines.append("| " + " | ".join([label] + [f(s).replace(" | ", " / ") for s in summary]) + " |")
    text = "\n".join(lines) + "\n"
    (args.outdir / "summary.md").write_text(text)
    print("\n" + text)


def write_precision(args):
    """Error of temporal analyses when keeping every K-th snapshot only.
    Uses the analysis CSV of the run with the finest interval (needs several
    --intervals that are multiples of the finest one, and the snapshot analysis).
    Quantities: max |p| and the step where it occurs, time-mean of the mean
    (~0 for a wave: a poor indicator), time-mean of the variance (energy-like)."""
    ks = sorted(args.intervals)
    k0 = ks[0]
    rows = []
    for size in args.sizes:
        csv_path = args.outdir / "runs" / f"{size}_snap{k0}_r1" / "analysis_adhoc.csv"
        if not csv_path.is_file():
            continue
        data = list(csv.DictReader(csv_path.open()))
        steps = [int(r["step"]) for r in data]
        amax = [max(float(r["max"]), -float(r["min"])) for r in data]
        mean = [float(r["mean"]) for r in data]
        var = [float(r["var"]) for r in data]
        truth = read_csv_rows(args.outdir / "runs" / f"{size}_stats1_r1" / "insitu_results.csv")
        t_amax = [max(abs(float(r["min"])), abs(float(r["max"]))) for r in truth]
        t_mean = statistics.fmean(float(r["mean"]) for r in truth) if truth else None
        t_i = max(range(len(truth)), key=lambda i: t_amax[i]) if truth else None
        ref_i = max(range(len(data)), key=lambda i: amax[i])
        ref_max, ref_mean, ref_var = amax[ref_i], statistics.fmean(mean), statistics.fmean(var)
        for k in [k for k in ks if k % k0 == 0]:
            keep = [i for i, st in enumerate(steps) if st % k == 0]
            i_best = max(keep, key=lambda i: amax[i])
            tm, tv = statistics.fmean(mean[i] for i in keep), statistics.fmean(var[i] for i in keep)
            rows.append({"config": args.labels[size], "size": size, "interval": k,
                         "snapshots_kept": len(keep),
                         "max_abs": amax[i_best], "max_abs_ref": ref_max,
                         "max_abs_rel_err": (ref_max - amax[i_best]) / ref_max if ref_max else "",
                         "peak_step": steps[i_best], "peak_step_ref": steps[ref_i],
                         "time_mean": tm, "time_mean_ref": ref_mean,
                         "time_mean_abs_err": abs(tm - ref_mean),
                         "time_mean_var": tv, "time_mean_var_ref": ref_var,
                         "time_mean_var_rel_err": abs(tv - ref_var) / ref_var if ref_var else "",
                         # reference = in-situ at EVERY step (stats, K=1), when that run exists
                         "max_abs_truth": t_amax[t_i] if truth else "",
                         "peak_step_truth": int(truth[t_i]["step"]) if truth else "",
                         "max_abs_err_vs_truth": ((t_amax[t_i] - amax[i_best]) / t_amax[t_i]
                                                  if truth and t_amax[t_i] else ""),
                         "time_mean_truth": t_mean if truth else "",
                         "time_mean_abs_err_vs_truth": abs(tm - t_mean) if truth else "",
                         "reference": f"every {k0} steps (ad-hoc), not in-situ every step"})
    if rows:
        with open(args.outdir / "precision.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        print(f"precision study: {args.outdir / 'precision.csv'}")
        for r in rows:
            if r["max_abs_err_vs_truth"] != "":
                print(f"  {r['config']} K={r['interval']:>4}: vs IN-SITU every step: max|p| err "
                      f"{100 * r['max_abs_err_vs_truth']:.3g} % (true peak at step {r['peak_step_truth']})")
            print(f"  {r['config']} K={r['interval']:>4}: max|p| err {100 * r['max_abs_rel_err']:.3g} % "
                  f"(peak step {r['peak_step']} vs {r['peak_step_ref']}), "
                  f"mean var err {100 * r['time_mean_var_rel_err']:.3g} %")


# ----------------------------------------------------------------------------
def record_env(args, plan_info):
    env = args.outdir / "env"
    env.mkdir(parents=True, exist_ok=True)
    (env / "command.txt").write_text(" ".join(map(str, sys.argv)) + "\n")
    (env / "plan.json").write_text(json.dumps(plan_info, indent=2, default=str))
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
    return sh(f"df -T {args.outdir} | tail -1 | awk '{{print $2}}'")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--outdir", type=Path, required=True,
                    help="where runs and results go; its filesystem is what the write times measure")
    ap.add_argument("--configs", nargs="+", default=list(CONFIGS), choices=list(CONFIGS),
                    help="reference configurations (default: all)")
    ap.add_argument("--sizes", type=int, nargs="+",
                    help="other sizes instead of --configs (elements per direction)")
    ap.add_argument("--intervals", type=int, nargs="+", default=[100],
                    help="snapshot intervals K in steps (default: 100, i.e. 15 snapshots). "
                         "Several values: sweep, and precision.csv")
    ap.add_argument("--reps", type=int, default=3, help="repetitions (default: %(default)s)")
    ap.add_argument("--analysis-passes", type=int, default=3,
                    help="passes of analysis_adhoc.py per run (default: %(default)s)")
    ap.add_argument("--snap-format", default="bin-header", choices=list(SNAP_FORMATS),
                    help="bin-header (default) is the fair baseline: coordinates written once. "
                         "bin (TP1 format) repeats x,y,z in every snapshot (4x the bytes)")
    ap.add_argument("--insitu", action="store_true",
                    help="also run the in-situ variants (stats, quartiles) at every --intervals value")
    ap.add_argument("--insitu-truth", action="store_true",
                    help="also run in-situ stats at EVERY step (K=1): the reference for precision")
    ap.add_argument("--sync", action="store_true", help="--sync-writes (forces data to disk)")
    ap.add_argument("--order", type=int, default=2)
    ap.add_argument("--timemax", type=float, default=1.5)
    ap.add_argument("--dt", type=float, default=0.001)
    default_rcv = HERE / "receiver_positions.txt"
    ap.add_argument("--receivers", type=Path, default=default_rcv if default_rcv.is_file() else None,
                    help="--receiver-positions-file (default: scripts/bench/receiver_positions.txt)")
    ap.add_argument("--no-post", action="store_true", help="skip all post-processing timing")
    ap.add_argument("--keep-files", action="store_true", help="keep the snapshot files")
    ap.add_argument("--max-gb", type=float, default=20.0,
                    help="refuse to start if the predicted disk use exceeds this (default: %(default)s)")
    ap.add_argument("--no-warmup", action="store_true")
    ap.add_argument("--semproxy", type=Path, default=REPO / "build" / "bin" / "semproxy")
    ap.add_argument("--analysis", type=Path, default=REPO / "scripts" / "analyse" / "analysis_adhoc.py")
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--dry-run", action="store_true", help="print the plan and the commands only")
    ap.add_argument("--precision-only", action="store_true",
                    help="only recompute precision.csv from existing runs in --outdir (no run)")
    ap.add_argument("extra", nargs="*", help="extra proxy options, after --")
    args = ap.parse_args()

    for name in ("outdir", "semproxy", "analysis"):
        setattr(args, name, getattr(args, name).expanduser().resolve())
    if args.receivers:
        args.receivers = args.receivers.expanduser().resolve()
        if not args.receivers.is_file():
            sys.exit(f"no receiver file at {args.receivers}")
    args.intervals = sorted(dict.fromkeys(args.intervals))
    if args.sizes is None:
        args.sizes = [CONFIGS[c] for c in dict.fromkeys(args.configs)]
    by_size = {v: k for k, v in CONFIGS.items()}
    reference = (args.order, args.timemax, args.dt) == (2, 1.5, 0.001)
    args.labels = {s: by_size[s] if s in by_size and reference else str(s) for s in args.sizes}

    if args.precision_only:
        write_precision(args)
        return
    runs = plan_runs(args)
    pred = {(s, k): predict(s, k, args) for s in args.sizes for k in args.intervals}
    per_run = [pred[(r["size"], r["interval"])]["snap_bytes"] if r["variant"] == "snap" else 0
               for r in runs]
    peak = sum(per_run) if args.keep_files else max(per_run)
    print(f"{len(runs)} runs")
    for (s, k), p in pred.items():
        print(f"  {args.labels[s]} (size {s}), K={k}: {p['nodes']:,} nodes, {p['outputs']} snapshots, "
              f"{fmt(p['snap_bytes'], 'B')} per run")
    print(f"predicted peak disk use: {fmt(peak, 'B')} "
          f"({'all runs kept' if args.keep_files else 'largest run, snapshots deleted after each'})")
    if not reference:
        print("NOTE: order/timemax/dt differ from the reference configuration: sizes not labelled S/M/L")
    if len(args.intervals) > 1 and args.intervals[0] > 1 and any(
            k % args.intervals[0] for k in args.intervals):
        print(f"NOTE: precision.csv only uses intervals that are multiples of {args.intervals[0]}")

    if args.dry_run:
        for r in runs:
            print(" ".join(proxy_command(r, args.outdir / "runs" / r["name"], args)))
        return
    if peak > args.max_gb * 1e9:
        sys.exit(f"predicted {fmt(peak, 'B')} > --max-gb {args.max_gb}: reduce sizes, raise the "
                 "interval, or raise --max-gb if you checked your quota")
    if not args.semproxy.exists():
        sys.exit(f"no proxy binary at {args.semproxy} (use --semproxy)")
    if not args.no_post:
        if np is None:
            sys.exit("numpy is needed for the post-processing (or use --no-post)")
        if not args.analysis.exists():
            sys.exit(f"no analysis script at {args.analysis} (use --analysis)")

    args.outdir.mkdir(parents=True, exist_ok=True)
    fs = record_env(args, {"runs": runs, "predicted": {f"{k[0]}_{k[1]}": v for k, v in pred.items()}})
    print(f"output filesystem: {fs or 'unknown'}"
          + ("  WARNING: tmpfs lives in RAM, write times will not reflect a disk" if fs == "tmpfs" else ""))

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
              + (f", post {fmt(row.get('post_wall_warm_s'), 's')}" if row.get("post_wall_warm_s") else "")
              + (f"  WARNING: {row['post_status']}" if row.get("post_status", "ok") != "ok" else ""))
        # rewrite runs.csv after every run, so an interrupted campaign keeps its data
        fieldnames = list(dict.fromkeys((fieldnames or []) + list(row)))
        with open(args.outdir / "runs.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)

    write_summary(summarise(rows, args), args)
    if not args.no_post:
        write_precision(args)
    print(f"results in {args.outdir}")


if __name__ == "__main__":
    main()
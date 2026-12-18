#!/usr/bin/env python3
"""Ad-hoc saving benchmark: cost of writing the snapshots to disk.

Runs semproxy for every combination of
    size (S/M/L = 50/100/200 elements per direction)  x  snapshot method
where a method is a file format (bin | csv) combined with headers (on | off),
plus an optional baseline without any snapshot (the reference "no output" cost).

For each run, reads metrics.json, measures the snapshot folder really written on
disk, and writes:
    <OUTPUT_DIR>/runs.csv        one line per run (all repetitions)
    <OUTPUT_DIR>/summary.csv     median / min / max per (size, method)
    <OUTPUT_DIR>/summary.md      the same, as a readable table
    <OUTPUT_DIR>/env/            machine, build, command (from bench_common)

Usage (from the repository root):
    python scripts/bench/bench_snap.py --dry-run          # show the plan and the commands
    python scripts/bench/bench_snap.py                    # S, M, L, 5 repetitions
    python scripts/bench/bench_snap.py --configs S M --reps 7
    python scripts/bench/bench_snap.py --methods bin_headers csv_headers
    python scripts/bench/bench_snap.py --resume           # continue an interrupted campaign
"""

import argparse
import json
import sys
import time
from pathlib import Path

import bench_common as bc

# ============================================================================
# CONSTANTS: edit here
# ============================================================================
OUTPUT_DIR = "~/campagnes/snapshots"   # default output directory (overridable with --outdir)

# (name, use_csv, use_headers); name is used in folders and CSV files
METHODS = [
    ("bin_headers",   False, True),
    ("bin_noheaders", False, False),
    ("csv_headers",   True,  True),
    ("csv_noheaders", True,  False),
]
INCLUDE_BASELINE = True        # also run a case with --use-snapshots=false
BASELINE_NAME = "no_snapshot"

SYNC_WRITES = True             # --sync-writes: fsync each file after writing (timed)
KEEP_SNAPSHOTS = False         # False: delete the snapshots after each run (saves disk;
                               # L in csv can be tens of GB per run)
SNAPSHOTS_SUBFOLDER = "snap"   # snapshot folder inside each run folder
SEISMOS_SUBFOLDER = "seismos"  # must match bench_common.base_command

# Keys copied as-is from metrics.json into runs.csv (missing keys are left empty)
METRIC_KEYS = [
    "nodes", "nx", "ny", "nz",
    "time_loop_s", "compute_s", "compute_steps",
    "compute_after_output_s", "compute_after_output_steps",
    "snapshot_write_s", "snapshot_count",
    "snapshot_bytes", "header_bytes",
    "seismo_record_s", "seismo_write_s", "seismo_fsync_s", "seismo_bytes",
    "wall_s",
]

# Columns summarised (median/min/max over the repetitions) and their display unit
SUMMARY_KEYS = [
    ("time_loop_s", "s"),
    ("compute_s", "s"),
    ("snapshot_write_s", "s"),
    ("compute_after_output_s", "s"),
    ("write_fraction_pct", "%"),
    ("disk_snapshot_bytes", "B"),
    ("write_throughput_MBps", ""),
    ("wall_s", "s"),
]
# ============================================================================


def flag(b):
    return "true" if b else "false"


def build_cases():
    """[(name, use_snapshots, csv, headers)]"""
    cases = [(n, True, c, h) for n, c, h in METHODS]
    if INCLUDE_BASELINE:
        cases.append((BASELINE_NAME, False, False, False))
    return cases


def case_command(args, size, rundir, case):
    _, use_snap, csv_fmt, headers = case
    cmd = bc.base_command(args, size, rundir)
    if not use_snap:
        return cmd + ["--use-snapshots=false"]
    return cmd + [
        "--use-snapshots=true",
        f"--snapshots-use-csv={flag(csv_fmt)}",
        f"--snapshots-use-headers={flag(headers)}",
        f"--snapshots-folder={rundir / SNAPSHOTS_SUBFOLDER}",
        f"--sync-writes={flag(SYNC_WRITES)}",
    ]


def run_case(args, size, case, rep, fs):
    name = case[0]
    label = args.labels[size]
    rundir = args.outdir / "runs" / f"{label}_{name}_rep{rep}"
    cmd = case_command(args, size, rundir, case)

    row = {"size_label": label, "elements_per_dir": size, "method": name,
           "format": "none" if not case[1] else ("csv" if case[2] else "bin"),
           "headers": "" if not case[1] else int(case[3]),
           "rep": rep, "fs": fs}

    t0 = time.time()
    m, status, reused = bc.run_proxy(cmd, rundir, args.resume,
                                     subdirs=(SNAPSHOTS_SUBFOLDER,) if case[1] else ())
    row["status"] = status
    row["reused"] = int(reused)
    if m is None:
        print(f"    FAILED: {status}")
        return row

    for k in METRIC_KEYS:
        row[k] = m.get(k)

    extra = rundir / "extra.json"  # disk usage, kept so --resume works after cleanup
    if reused and extra.is_file():
        row.update(json.loads(extra.read_text()))
    else:
        row["disk_snapshot_bytes"] = bc.allocated_bytes(rundir / SNAPSHOTS_SUBFOLDER)
        row["disk_seismo_bytes"] = bc.allocated_bytes(rundir / SEISMOS_SUBFOLDER)
        extra.write_text(json.dumps({"disk_snapshot_bytes": row["disk_snapshot_bytes"],
                                     "disk_seismo_bytes": row["disk_seismo_bytes"]}))
        if not KEEP_SNAPSHOTS:
            import shutil
            shutil.rmtree(rundir / SNAPSHOTS_SUBFOLDER, ignore_errors=True)

    # derived values
    tl, sw, nsnap = m.get("time_loop_s"), m.get("snapshot_write_s"), m.get("snapshot_count")
    row["write_fraction_pct"] = 100 * sw / tl if tl and sw is not None else None
    row["write_per_snapshot_s"] = sw / nsnap if sw is not None and nsnap else None
    row["write_throughput_MBps"] = (row["disk_snapshot_bytes"] / 1e6 / sw) if sw else None
    row["bytes_per_node_per_snapshot"] = (
        row["disk_snapshot_bytes"] / (m["nodes"] * nsnap) if m.get("nodes") and nsnap else None)
    row["campaign_elapsed_s"] = time.time() - t0
    return row


def summarise(rows, args, cases):
    """One line per (size, method): stats over the successful repetitions."""
    summary = []
    for size in args.sizes:
        label = args.labels[size]
        baseline_med = None
        lines = []
        for case in cases:
            sel = [r for r in rows if r["elements_per_dir"] == size
                   and r["method"] == case[0] and r.get("status") == "ok"]
            line = {"size_label": label, "elements_per_dir": size, "method": case[0],
                    "reps_ok": len(sel)}
            if sel:
                line["nodes"] = sel[0].get("nodes")
            for key, _ in SUMMARY_KEYS:
                bc.add_stats(line, sel, key)
            if case[0] == BASELINE_NAME:
                baseline_med = line.get("time_loop_s_median")
            lines.append(line)
        for line in lines:  # overhead of the method vs the no-snapshot run
            med = line.get("time_loop_s_median")
            line["overhead_vs_baseline_s"] = (
                med - baseline_med if med is not None and baseline_med is not None else None)
            line["overhead_vs_baseline_pct"] = (
                100 * (med - baseline_med) / baseline_med
                if line["overhead_vs_baseline_s"] is not None and baseline_med else None)
        summary += lines
    return summary


def write_summary(summary, outdir):
    bc.write_csv(outdir / "summary.csv", summary)
    header = ["size", "method", "n", "time loop", "snapshot write", "write share",
              "overhead vs baseline", "disk size", "throughput (MB/s)"]
    table = []
    for s in summary:
        table.append([
            s["size_label"], s["method"], s["reps_ok"],
            bc.fmt_range(s, "time_loop_s", "s"),
            bc.fmt_range(s, "snapshot_write_s", "s"),
            bc.fmt_range(s, "write_fraction_pct", "%"),
            "n/a" if s["overhead_vs_baseline_s"] is None else
            f"{bc.fmt(s['overhead_vs_baseline_s'], 's')} ({bc.fmt(s['overhead_vs_baseline_pct'], '%')})",
            bc.fmt_range(s, "disk_snapshot_bytes", "B"),
            bc.fmt_range(s, "write_throughput_MBps", ""),
        ])
    md = ("# Ad-hoc snapshots benchmark\n\nmedian [min, max] over the repetitions\n\n"
          + bc.md_table(header, table) + "\n")
    (outdir / "summary.md").write_text(md)
    print("\n" + md)


def main():
    global METHODS, INCLUDE_BASELINE
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    bc.add_common_args(ap, OUTPUT_DIR)
    ap.add_argument("--methods", nargs="+", choices=[m[0] for m in METHODS],
                    help="subset of the methods (default: all)")
    ap.add_argument("--no-baseline", action="store_true", help="skip the no-snapshot case")
    ap.add_argument("--allow-debug-build", action="store_true")
    args = ap.parse_args()
    bc.finish_common_args(args)

    if args.methods:
        METHODS = [m for m in METHODS if m[0] in args.methods]
    if args.no_baseline:
        INCLUDE_BASELINE = False
    cases = build_cases()

    # plan: every (size, case) pair, run in rotated order for each repetition
    pairs = [(size, case) for size in args.sizes for case in cases]
    plan = {"sizes": {args.labels[s]: s for s in args.sizes},
            "methods": [c[0] for c in cases], "reps": args.reps,
            "reference": args.reference, "sync_writes": SYNC_WRITES,
            "keep_snapshots": KEEP_SNAPSHOTS}
    print(f"{len(pairs)} cases x {args.reps} repetitions = {len(pairs) * args.reps} runs")

    if args.dry_run:
        for rep in range(1, args.reps + 1):
            print(f"\n-- repetition {rep}")
            for size, case in bc.rotated(pairs, rep):
                rundir = args.outdir / "runs" / f"{args.labels[size]}_{case[0]}_rep{rep}"
                print("  " + " ".join(case_command(args, size, rundir, case)))
        return

    bc.check_build(args.semproxy, args.allow_debug_build)
    bc.check_sizes(args)
    args.outdir.mkdir(parents=True, exist_ok=True)
    fs = bc.record_env(args, plan)
    bc.warmup(args)

    log = bc.CsvLog(args.outdir / "runs.csv")
    rows = []
    for rep in range(1, args.reps + 1):
        for i, (size, case) in enumerate(bc.rotated(pairs, rep), 1):
            print(f"[rep {rep}/{args.reps}] ({i}/{len(pairs)}) size {args.labels[size]} / {case[0]}")
            row = run_case(args, size, case, rep, fs)
            rows.append(row)
            log.add(row)

    write_summary(summarise(rows, args, cases), args.outdir)
    print(f"results in {args.outdir}")


if __name__ == "__main__":
    sys.exit(main())

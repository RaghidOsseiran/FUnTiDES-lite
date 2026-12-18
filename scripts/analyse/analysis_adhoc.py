#!/usr/bin/env python3
"""Ad-hoc (post-mortem) analysis of SEM proxy snapshots - TP2, steps 1 and 4.

Reads the snapshots a run wrote to disk and computes, for every snapshot, the
same quantities as the in-situ code (--ins-compute-stats / --ins-compute-quartiles):

  stats      min, max, mean (+ variance, not yet in-situ)
  quartiles  q1, q2, q3, with the SAME index convention as computeInSituQuart:
             sorted[key], sorted[2*key], sorted[3*key] with key = (n-1)//4
             (note: this is not exactly the median for q2; kept on purpose so
             that ad-hoc and in-situ give identical numbers)

and global quantities over the whole run (max over time, pooled mean/variance).

Timings separate what belongs to the WORKFLOW from what belongs to the
ANALYSIS itself (see the "fairness" paragraph of the TP2):
  read_s      file -> numpy array of the pressure (workflow cost, in-situ removes it)
  stats_s     min/max/mean/var once the data is in memory   (analysis cost)
  quart_s     quartiles once the data is in memory          (analysis cost)

The analysis is repeated --passes times. Pass 1 is read just after the run
(files probably in the OS page cache, as in bench_slices.py: use --drop-cache
hint below for a cold read); the median of the later passes is the "warm" time.

Usage
  python scripts/analyse/analysis_adhoc.py RUN_DIR [--format auto|bin|bin-header] [--passes 3]
                           [--every K] [--out-prefix NAME]

  RUN_DIR holds snapshots/ (or is the snapshot folder itself).
  --every K   only analyse every K-th snapshot file (precision study: emulates
              a larger snapshot interval from a run written with a small one).

Outputs, in RUN_DIR
  analysis_adhoc.csv   one row per snapshot: step,min,max,mean,var,q1,q2,q3,
                       read_s,stats_s,quart_s  (separator ',', same columns as
                       the in-situ CSV should have, timings of the LAST pass)
  analysis_adhoc.json  global results + timings of every pass

Cold read (needs root):  sync; echo 3 | sudo tee /proc/sys/vm/drop_caches
"""

import argparse
import csv
import json
import re
import statistics
import sys
import time
from pathlib import Path

import numpy as np

CLOCK = time.perf_counter


# ----------------------------------------------------------------------------
# Reading
# ----------------------------------------------------------------------------
def step_of(path):
    """snap-120.dat -> 120."""
    return int(re.findall(r"\d+", path.stem)[-1])


def find_snapshots(root, fmt):
    """Return (format, sorted file list). Only binary formats are supported."""
    for folder in (root / "snapshots", root):
        files = sorted(folder.glob("snap-*.dat"), key=step_of)  # numeric order
        if not files:
            continue
        has_header = (folder / "headers.dat").exists()
        found = "bin-header" if has_header else "bin"
        if fmt not in ("auto", found):
            continue
        return found, files
    if any(root.rglob("snap-*.csv")):
        sys.exit("CSV snapshots are not supported here (use the binary format, "
                 "it is also the one to benchmark).")
    sys.exit(f"no snap-*.dat found in {root} or {root}/snapshots "
             f"(format '{fmt}'); run the proxy with --use-snapshots")


def guess_dtype(path, fmt):
    """float32 or float64 (USE_DOUBLE). bin: 4 columns, bin-header: 1 column.
    We cannot tell the two apart from the size alone when the node count is
    unknown, so we look at which one gives finite, sensible values."""
    cols = 4 if fmt == "bin" else 1
    for dt in ("<f4", "<f8"):
        size = np.dtype(dt).itemsize * cols
        if path.stat().st_size % size:
            continue
        a = np.fromfile(path, dtype=dt, count=cols * 1000)
        if np.isfinite(a).all() and (cols == 1 or np.abs(a).max() < 1e7):
            return dt
    sys.exit(f"{path}: cannot guess float32/float64")


def read_pressure(path, fmt, dtype):
    """File -> contiguous 1D pressure array. This is the 'read' cost."""
    a = np.fromfile(path, dtype=dtype)
    if fmt == "bin":
        # x,y,z,p per node: keep p. Strided view -> contiguous copy.
        return np.ascontiguousarray(a.reshape(-1, 4)[:, 3])
    return a


# ----------------------------------------------------------------------------
# Analyses (the part that must be identical to the in-situ ones)
# ----------------------------------------------------------------------------
def analyse_stats(p):
    """min, max, mean, variance. Mean/var accumulate in float64."""
    return (float(p.min()), float(p.max()),
            float(p.mean(dtype=np.float64)), float(p.var(dtype=np.float64)))


def analyse_quartiles(p):
    """Same indices as computeInSituQuart (exact, needs all the data)."""
    key = (p.size - 1) // 4
    idx = [key, 2 * key, 3 * key]
    # np.partition is O(n) vs a full sort; the values are identical to sorted[idx]
    part = np.partition(p, idx)
    return float(part[key]), float(part[2 * key]), float(part[3 * key])


def pooled(n_a, mean_a, m2_a, n_b, mean_b, m2_b):
    """Chan et al. parallel combination of two (count, mean, sum of squares)."""
    n = n_a + n_b
    d = mean_b - mean_a
    return n, mean_a + d * n_b / n, m2_a + m2_b + d * d * n_a * n_b / n


# ----------------------------------------------------------------------------
# One pass over all snapshots
# ----------------------------------------------------------------------------
def one_pass(files, fmt, dtype):
    rows = []
    for f in files:
        t0 = CLOCK()
        p = read_pressure(f, fmt, dtype)
        t1 = CLOCK()
        mi, ma, mean, var = analyse_stats(p)
        t2 = CLOCK()
        q1, q2, q3 = analyse_quartiles(p)
        t3 = CLOCK()
        rows.append(dict(step=step_of(f), n=int(p.size), min=mi, max=ma, mean=mean,
                         var=var, q1=q1, q2=q2, q3=q3,
                         read_s=t1 - t0, stats_s=t2 - t1, quart_s=t3 - t2,
                         bytes=f.stat().st_size))
    return rows


def totals(rows):
    return {k: sum(r[k] for r in rows) for k in ("read_s", "stats_s", "quart_s", "bytes")}


def global_results(rows):
    """Quantities over the whole set of analysed snapshots."""
    n, mean, m2 = 0, 0.0, 0.0
    for r in rows:
        n, mean, m2 = pooled(n, mean, m2, r["n"], r["mean"], r["var"] * r["n"]) \
            if n else (r["n"], r["mean"], r["var"] * r["n"])
    peak = max(rows, key=lambda r: r["max"])
    return {
        "snapshots": len(rows),
        "nodes_per_snapshot": rows[0]["n"],
        "global_min": min(r["min"] for r in rows),
        "global_max": peak["max"],
        "step_of_global_max": peak["step"],
        "global_mean": mean,                # mean of all values of all snapshots
        "global_variance": m2 / n,          # pooled (Chan) variance
        "time_mean_of_max": statistics.fmean(r["max"] for r in rows),
        "time_mean_of_mean": statistics.fmean(r["mean"] for r in rows),
    }


# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", type=Path, help="run folder (contains snapshots/) or snapshot folder")
    ap.add_argument("--format", default="auto", choices=["auto", "bin", "bin-header"])
    ap.add_argument("--passes", type=int, default=3,
                    help="repetitions of the whole analysis (default: %(default)s)")
    ap.add_argument("--every", type=int, default=1,
                    help="analyse every K-th snapshot only (default: %(default)s)")
    ap.add_argument("--out-prefix", default="analysis_adhoc",
                    help="output file prefix inside RUN (default: %(default)s)")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    fmt, files = find_snapshots(args.run, args.format)
    files = files[::max(1, args.every)]
    dtype = guess_dtype(files[0], fmt)
    log = (lambda *a: None) if args.quiet else print
    log(f"{len(files)} snapshots, format {fmt}, dtype {dtype}")

    passes = []
    for i in range(args.passes):
        t0 = CLOCK()
        rows = one_pass(files, fmt, dtype)
        wall = CLOCK() - t0
        tot = totals(rows)
        passes.append({"pass": i + 1, "wall_s": wall, **tot})
        log(f"pass {i + 1}: wall {wall:.3f}s  read {tot['read_s']:.3f}s  "
            f"stats {tot['stats_s']:.3f}s  quartiles {tot['quart_s']:.3f}s")

    # per-snapshot CSV: values are identical across passes, timings = last pass
    out_csv = args.run / f"{args.out_prefix}.csv"
    cols = ["step", "min", "max", "mean", "var", "q1", "q2", "q3",
            "read_s", "stats_s", "quart_s"]
    with out_csv.open("w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(cols)
        for r in rows:
            w.writerow([repr(r[c]) if isinstance(r[c], float) else r[c] for c in cols])

    warm = passes[1:] or passes
    med = lambda k: statistics.median(p[k] for p in warm)
    nsnap = len(files)
    result = {
        "format": fmt, "dtype": dtype, "every": args.every, "passes": args.passes,
        "global": global_results(rows),
        "bytes_read_total": passes[0]["bytes"],
        "pass1": passes[0],
        "warm_median": {k: med(k) for k in ("wall_s", "read_s", "stats_s", "quart_s")},
        "warm_spread_wall": ((max(p["wall_s"] for p in warm) - min(p["wall_s"] for p in warm))
                             / med("wall_s")) if len(warm) > 1 else 0.0,
        "per_snapshot_warm_median": {k: med(k) / nsnap
                                     for k in ("read_s", "stats_s", "quart_s")},
        "all_passes": passes,
        "note": "read_s = workflow cost; stats_s/quart_s = analysis cost",
    }
    out_json = args.run / f"{args.out_prefix}.json"
    out_json.write_text(json.dumps(result, indent=2))

    g = result["global"]
    log(f"\nglobal max {g['global_max']:.6g} (step {g['step_of_global_max']}), "
        f"min {g['global_min']:.6g}, mean {g['global_mean']:.6g}")
    log(f"warm per snapshot: read {result['per_snapshot_warm_median']['read_s']*1e3:.2f} ms, "
        f"stats {result['per_snapshot_warm_median']['stats_s']*1e3:.2f} ms, "
        f"quartiles {result['per_snapshot_warm_median']['quart_s']*1e3:.2f} ms")
    log(f"wrote {out_csv} and {out_json}")


if __name__ == "__main__":
    main()
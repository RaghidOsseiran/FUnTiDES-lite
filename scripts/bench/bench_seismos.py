#!/usr/bin/env python3
"""Seismograms: ad-hoc vs in-situ analysis (TP2), on the reference S, M, L.

The analyses are those of scripts/bench/analyse/seismos_adhoc.py (min, max, mean, variance,
|p| peak and its time, per receiver), computed
  adhoc    after the run, by seismos_adhoc.py on the seismogram CSV the proxy
           wrote (read timed cold, i.e. dropped from the page cache, and warm)
  insitu   during the run (--ins-seismos-compute-stats/-peaks, every step),
           only insitu_results.json is written
Both workflows record p at the receivers at every step (seismo_record_s): that
cost is common, it is reported but not counted in the comparison. The proxy
always writes the CSV, also in the insitu runs: its time is a separate timer,
so the in-situ workflow is counted without it.

What the subject and the report ask, and where it is:
  same work in both workflows         ins-interval 1: in-situ sees every step,
                                      like the CSV (same number of samples)
  workflow vs analysis cost           write / fsync / read  vs  stats + peaks
  (Python vs C++)                     (Python/pandas vs C++), separated
  write seen by the app / persisted   --sync both: every case without and with fsync
  volume written                      CSV (+ headers.csv) vs insitu_results.json
  precision                           precision.csv: in-situ vs ad-hoc on the SAME
                                      run's CSV (no GPU non-determinism in between)
  temporal granularity                granularity.csv: in-situ every k steps vs the
                                      full ad-hoc result (--ins-intervals)
  number of receivers                 --sweep: a grid of receivers on S and M
                                      (the data grows with it, the field does not)
  CSV format                          format.csv: the ad-hoc runs again in the other
                                      format (coordinates on every line, 'inline'),
                                      same receivers, sizes and repetitions

Outputs, in --outdir: runs.csv, summary.csv / summary.md, precision.csv,
granularity.csv, format.csv, env/, receivers/, runs/<name>/.

--resume reuses the finished runs and their post-processing results from the
previous runs.csv (the CSV of repetitions 2+ is deleted, it cannot be analysed
again): adding a part, e.g. the format comparison, only runs the new runs.

Example (on the measurement machine, with the venv that has numpy + pandas):
  python scripts/bench/bench_seismos.py --outdir ~/espaces/travail/mesures/bench_seismos
"""

import argparse
import csv
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench_common as bc  # noqa: E402

ANALYSIS = ["--ins-seismos-compute-stats", "--ins-seismos-compute-peaks"]
METRICS = ["min", "max", "mean", "var", "peak_abs", "t_peak"]
ANALYSES = ["stats", "peaks"]  # timed separately on both sides
METRIC_KEYS = ["nodes", "time_loop_s", "compute_s", "compute_steps", "seismo_record_s",
               "seismo_write_s", "seismo_fsync_s", "seismo_bytes", "insitu_seismos_stats_s",
               "insitu_seismos_peaks_s", "insitu_seismos_count", "insitu_seismos_write_s",
               "insitu_seismos_fsync_s", "insitu_seismos_bytes", "steady_clock_now_s", "wall_s"]


# ----------------------------------------------------------------------------
# receivers
# ----------------------------------------------------------------------------
def receiver_sets(args):
    """name -> file. 'ref' is the project's receiver line (same as the other
    campaigns); 'gridN' are k^3 receivers on a regular grid of the domain."""
    folder = args.outdir / "receivers"
    folder.mkdir(parents=True, exist_ok=True)
    sets = {"ref": folder / "ref.csv"}
    shutil.copy(args.receivers, sets["ref"])
    for n in args.sweep:
        k = round(n ** (1 / 3))
        path = folder / f"grid{k ** 3}.csv"
        step = args.domain / k
        with open(path, "w") as f:
            f.write("id,x,y,z\n")
            i = 0
            for a in range(k):
                for b in range(k):
                    for c in range(k):
                        f.write(f"{i},{(c + 0.5) * step:.3f},{(b + 0.5) * step:.3f},"
                                f"{(a + 0.5) * step:.3f}\n")
                        i += 1
        sets[f"grid{k ** 3}"] = path
    return sets


# ----------------------------------------------------------------------------
# plan
# ----------------------------------------------------------------------------
def other_format(fmt):
    return "inline" if fmt == "header" else "header"


def plan_runs(args, sets):
    syncs = {"off": [False], "on": [True], "both": [False, True]}[args.sync]
    runs = []
    for size in args.sizes:
        label = args.labels[size]
        rsets = ["ref"] + ([s for s in sets if s != "ref"] if label in args.sweep_configs else [])
        for rset in rsets:
            base = [(case, sync) for case in ("adhoc", "insitu") for sync in syncs]
            for rep in range(1, args.reps + 1):
                for pos, (case, sync) in enumerate(bc.rotated(base, rep), 1):
                    runs.append({"part": "compare", "config": label, "size": size,
                                 "receivers": rset, "case": case, "sync": sync,
                                 "format": args.seismo_format,
                                 "interval": 1, "rep": rep, "position": pos,
                                 "name": f"{size}_{rset}_{case}{'_sync' if sync else ''}_r{rep}"})
        for k in args.ins_intervals:  # deterministic results: one run each
            runs.append({"part": "granularity", "config": label, "size": size,
                         "receivers": "ref", "case": "insitu", "sync": False,
                         "format": args.seismo_format,
                         "interval": k, "rep": 1, "position": 1,
                         "name": f"{size}_ref_insitu_k{k}"})
        if args.format_compare:  # the ad-hoc runs again, in the other CSV format
            fmt = other_format(args.seismo_format)
            for rset in rsets:
                for rep in range(1, args.reps + 1):
                    for pos, sync in enumerate(bc.rotated(syncs, rep), 1):
                        runs.append({"part": "format", "config": label, "size": size,
                                     "receivers": rset, "case": "adhoc", "sync": sync,
                                     "format": fmt, "interval": 1, "rep": rep, "position": pos,
                                     "name": f"{size}_{rset}_adhoc_{fmt}{'_sync' if sync else ''}_r{rep}"})
    return runs


def command(run, rundir, args, sets):
    cmd = bc.base_command(args, run["size"], rundir)
    cmd += ["--receiver-positions-file", str(sets[run["receivers"]])]
    if run["format"] == "header":
        cmd.append("--seismo-use-header")
    if run["case"] == "insitu":
        cmd += ANALYSIS + ["--ins-interval", str(run["interval"])]
    if run["sync"]:
        cmd.append("--sync-writes")
    return cmd


# ----------------------------------------------------------------------------
# ad-hoc post-processing: scripts/bench/analyse/seismos_adhoc.py
# ----------------------------------------------------------------------------
def adhoc(rundir, args, cold, fmt):
    seis = rundir / "seismos"
    csv_file = seis / "seismogram_recording.csv"
    files = [csv_file] + ([seis / "headers.csv"] if fmt == "header" else [])
    if cold and not bc.drop_from_cache(files):
        return None
    cmd = [args.python, str(args.adhoc_script), "--input-file", str(csv_file),
           "--metrics-file", "../metrics.json"]
    if fmt == "header":
        cmd.append("--header-file")
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        (rundir / "adhoc_stderr.txt").write_text(p.stderr)
        return {"error": (p.stderr.strip().splitlines() or ["?"])[-1]}
    return json.loads((seis / "adhoc_metrics.json").read_text())


def post_process(rundir, args, fmt):
    row = {}
    cold = adhoc(rundir, args, cold=True, fmt=fmt)
    if cold is None:
        row["post_note"] = "no posix_fadvise: no cold pass"
    elif "error" in cold:
        row["post_error"] = cold["error"]
        return row
    else:
        for k in ("read", "stats", "peaks"):
            row[f"post_cold_{k}_s"] = cold.get(k)
    warm = [adhoc(rundir, args, cold=False, fmt=fmt) for _ in range(args.post_passes)]
    for k in ("read", "stats", "peaks"):
        row[f"post_warm_{k}_s"] = sorted(w[k] for w in warm)[len(warm) // 2]
    return row


def compare(adhoc_json, insitu_json, dt):
    """Largest difference per metric over the receivers. Values: normalised by
    the largest |value| of that metric (no pointwise relative error: many
    values are ~0). t_peak: in seconds, and how many receivers have their peak
    at another step (a difference below dt/2 is the float/double rounding of
    the same time: the CSV has the float time, the in-situ JSON the double)."""
    a = {r["rcv"]: r for r in json.loads(adhoc_json.read_text())["receivers"]}
    b = {r["rcv"]: r for r in json.loads(insitu_json.read_text())["receivers"]}
    common = sorted(set(a) & set(b))
    out = {"receivers_compared": len(common)}
    for m in METRICS:
        da = [float(a[r][m]) for r in common]
        db = [float(b[r][m]) for r in common]
        diff = [abs(x - y) for x, y in zip(da, db)]
        if m == "t_peak":
            out["t_peak_max_abs_s"] = max(diff) if diff else None
            out["t_peak_receivers_differing"] = sum(d > dt / 2 for d in diff)
        else:
            scale = max(abs(x) for x in da) if da else 0
            out[f"{m}_max_err_norm"] = (max(diff) / scale) if scale else max(diff, default=None)
    return out


# ----------------------------------------------------------------------------
# summary
# ----------------------------------------------------------------------------
def fsum(r, keys):
    try:
        return sum(float(r[k]) for k in keys)
    except (KeyError, TypeError, ValueError):
        return None


def summarise(rows, args):
    ok = [r for r in rows if r["status"] == "ok" and r["part"] == "compare"]
    out = []
    groups = dict.fromkeys((r["size"], r["receivers"], r["sync"]) for r in ok)
    for size, rset, sync in groups:
        g = {c: [r for r in ok if (r["size"], r["receivers"], r["sync"], r["case"])
                 == (size, rset, sync, c)] for c in ("adhoc", "insitu")}
        ad, ins = g["adhoc"], g["insitu"]
        line = {"config": args.labels[size], "size": size, "receivers": rset,
                "n_receivers": (ad or ins)[0].get("n_receivers"), "sync": sync,
                "runs_adhoc": len(ad), "runs_insitu": len(ins),
                "num_sample": (ad or ins)[0].get("num_sample")}
        for name, grp in (("adhoc", ad), ("insitu", ins)):
            bc.add_stats(line, grp, "time_loop_s", f"loop_{name}")
            bc.add_stats(line, grp, "seismo_record_s", f"record_{name}")
        # ad-hoc: workflow = write CSV (+ fsync) + read; analysis = stats + peaks
        for r in ad:
            r["_write"] = fsum(r, ["seismo_write_s", "seismo_fsync_s"])
            for temp in ("cold", "warm"):
                r[f"_read_{temp}"] = fsum(r, [f"post_{temp}_read_s"])
                r[f"_analysis_{temp}"] = fsum(r, [f"post_{temp}_stats_s", f"post_{temp}_peaks_s"])
                r[f"_total_{temp}"] = fsum(r, ["seismo_write_s", "seismo_fsync_s", f"post_{temp}_read_s",
                                              f"post_{temp}_stats_s", f"post_{temp}_peaks_s"])
        bc.add_stats(line, ad, "_write", "adhoc_write")
        bc.add_stats(line, ad, "seismo_fsync_s", "adhoc_fsync")
        for temp in ("cold", "warm"):
            bc.add_stats(line, ad, f"_read_{temp}", f"adhoc_read_{temp}")
            bc.add_stats(line, ad, f"_analysis_{temp}", f"adhoc_analysis_{temp}")
            bc.add_stats(line, ad, f"_total_{temp}", f"adhoc_total_{temp}")
        line["adhoc_bytes"] = (ad or [{}])[0].get("seismo_bytes")
        # in-situ: analysis = stats + peaks in the loop; workflow = its JSON
        for r in ins:
            r["_analysis"] = fsum(r, ["insitu_seismos_stats_s", "insitu_seismos_peaks_s"])
            r["_write"] = fsum(r, ["insitu_seismos_write_s", "insitu_seismos_fsync_s"])
            r["_total"] = fsum(r, ["insitu_seismos_stats_s", "insitu_seismos_peaks_s",
                                   "insitu_seismos_write_s", "insitu_seismos_fsync_s"])
        bc.add_stats(line, ins, "_analysis", "insitu_analysis")
        bc.add_stats(line, ins, "_write", "insitu_write")
        bc.add_stats(line, ins, "_total", "insitu_total")
        line["insitu_bytes"] = (ins or [{}])[0].get("insitu_seismos_bytes")
        # each analysis on its own: time per run, then per value analysed
        # (samples x receivers) to compare Python/pandas and C++ at equal work,
        # and per step for the in-situ one (to compare with the timer's own cost)
        for metric in ANALYSES:
            for r in ad:
                n = fsum(r, ["num_sample"]) or 0
                t = fsum(r, [f"post_warm_{metric}_s"])
                r[f"_{metric}"] = t
                r[f"_{metric}_per_value"] = None if t is None or not n else t / (n * float(r["n_receivers"]))
            for r in ins:
                n = fsum(r, ["insitu_seismos_count"]) or 0
                t = fsum(r, [f"insitu_seismos_{metric}_s"])
                # a timer around short work also counts about one steady_clock::now()
                # (the end of the first call + the start of the second): remove it
                clock = fsum(r, ["steady_clock_now_s"]) or 0.0
                if t is not None:
                    t = max(t - n * clock, 0.0)
                r[f"_{metric}"] = t
                r[f"_{metric}_per_value"] = None if t is None or not n else t / (n * float(r["n_receivers"]))
                r[f"_{metric}_per_step"] = None if t is None or not n else t / n
            for name, grp in (("adhoc", ad), ("insitu", ins)):
                bc.add_stats(line, grp, f"_{metric}", f"{name}_{metric}")
                bc.add_stats(line, grp, f"_{metric}_per_value", f"{name}_{metric}_per_value")
            bc.add_stats(line, ins, f"_{metric}_per_step", f"insitu_{metric}_per_step")
            a, i = line.get(f"adhoc_{metric}_median"), line.get(f"insitu_{metric}_median")
            line[f"{metric}_ratio"] = None if not a or not i else a / i
        line["steady_clock_now_s"] = bc.stats(ins, "steady_clock_now_s")["median"]
        a, i = line.get("loop_adhoc_median"), line.get("loop_insitu_median")
        line["insitu_loop_overhead_s"] = None if None in (a, i) else i - a
        for temp in ("cold", "warm"):
            t, s = line.get(f"adhoc_total_{temp}_median"), line.get("insitu_total_median")
            line[f"speedup_{temp}"] = None if not t or not s else t / s
        out.append(line)
    return out


def summarise_format(rows, args):
    """Ad-hoc cost per CSV format: the 'compare' ad-hoc runs (args.seismo_format)
    and the 'format' runs (the other format), same sizes, receivers and syncs."""
    ok = [r for r in rows if r["status"] == "ok" and r["case"] == "adhoc"
          and r["part"] in ("compare", "format")]
    out = []
    for size, rset, sync, fmt in dict.fromkeys((r["size"], r["receivers"], r["sync"], r["format"])
                                               for r in ok):
        grp = [r for r in ok if (r["size"], r["receivers"], r["sync"], r["format"]) == (size, rset, sync, fmt)]
        line = {"config": args.labels[size], "size": size, "receivers": rset,
                "n_receivers": grp[0].get("n_receivers"), "sync": sync, "format": fmt, "runs": len(grp)}
        for r in grp:
            r["_write"] = fsum(r, ["seismo_write_s", "seismo_fsync_s"])
        bc.add_stats(line, grp, "seismo_bytes", "bytes")
        bc.add_stats(line, grp, "_write", "write")
        bc.add_stats(line, grp, "seismo_fsync_s", "fsync")
        bc.add_stats(line, grp, "post_cold_read_s", "read_cold")
        bc.add_stats(line, grp, "post_warm_read_s", "read_warm")
        out.append(line)
    # volume and time relative to the default format, same size / receivers / sync
    ref = {(l["size"], l["receivers"], l["sync"]): l for l in out if l["format"] == args.seismo_format}
    for l in out:
        base = ref.get((l["size"], l["receivers"], l["sync"]))
        for k in ("bytes", "write", "read_cold"):
            a, b = l.get(f"{k}_median"), base and base.get(f"{k}_median")
            l[f"{k}_vs_{args.seismo_format}"] = None if not a or not b else a / b
    return sorted(out, key=lambda l: (l["size"], l["receivers"], l["sync"], l["format"] != args.seismo_format))


def write_summary(summary, rows, args):
    bc.write_csv(args.outdir / "summary.csv", summary)
    out = ["# Seismograms: ad-hoc vs in-situ analysis", "",
           f"Median [min, max] over {args.reps} repetitions. Order {args.order}, dt {args.dt} s, "
           f"timemax {args.timemax} s; in-situ every step (--ins-interval 1), so both workflows "
           f"see the same {summary[0]['num_sample'] if summary else '?'} samples. Seismogram format: "
           f"{args.seismo_format}. Ad-hoc read 'cold' = files dropped from the page cache first "
           "(on NFS the server may still hold them), 'warm' = read again right after.", "",
           "Workflow = what in-situ removes (writing, fsync, reading files). Analysis = the "
           "computation once the data is in memory (Python/pandas ad-hoc, C++ in-situ): its "
           "difference comes from the language as much as from the workflow.", ""]
    rows_md = []
    for l in summary:
        name = (f"{l['config']} {l['receivers']} ({l['n_receivers']} rcv)"
                + (" sync" if l["sync"] else ""))
        rows_md.append([
            name,
            bc.fmt(l["adhoc_bytes"] and float(l["adhoc_bytes"]), "B") + " | "
            + bc.fmt(l["insitu_bytes"] and float(l["insitu_bytes"]), "B"),
            bc.fmt_range(l, "adhoc_write"),
            bc.fmt_range(l, "adhoc_read_cold") + " | " + bc.fmt(l.get("adhoc_read_warm_median"), "s"),
            bc.fmt_range(l, "adhoc_analysis_warm"),
            bc.fmt_range(l, "insitu_analysis"),
            bc.fmt_range(l, "insitu_write"),
            bc.fmt(l.get("adhoc_total_cold_median"), "s") + " | " + bc.fmt(l.get("insitu_total_median"), "s"),
            bc.fmt(l.get("speedup_cold")),
            bc.fmt(l.get("insitu_loop_overhead_s"), "s"),
            bc.fmt(l.get("record_adhoc_median"), "s"),
        ])
    out += [bc.md_table(["case", "disk: ad-hoc | in-situ", "ad-hoc write (+fsync)",
                         "ad-hoc read: cold | warm", "ad-hoc analysis (Python)",
                         "in-situ analysis (C++)", "in-situ write (+fsync)",
                         "TOTAL ad-hoc (cold) | in-situ", "ad-hoc / in-situ",
                         "loop: in-situ - ad-hoc run", "recording (common)"], rows_md), ""]

    out += ["Analysis cost per analysis, data already in memory: ad-hoc = scripts/bench/analyse/seismos_adhoc.py "
            "(pandas, median of the warm passes), in-situ = C++ in the time loop. 'stats' = min, max, "
            "mean, variance (in-situ: one Welford pass per sample; pandas: one pass per statistic), "
            "'peaks' = max |p| and its time. Per value = time / (samples x receivers). The in-situ "
            "timers wrap each step's update, which is short: each one also counts about one "
            "steady_clock::now(), measured by the proxy (metrics 'steady_clock_now_s') and "
            "subtracted here. When the 'per step' time is not well above that cost, the in-situ "
            "figure is uncertain: trust the runs with many receivers (sweep) more.", ""]
    rows_md = []
    for l in summary:
        name = (f"{l['config']} {l['receivers']} ({l['n_receivers']} rcv)"
                + (" sync" if l["sync"] else ""))
        cells = [name]
        for metric in ANALYSES:
            cells += [bc.fmt_range(l, f"adhoc_{metric}"), bc.fmt_range(l, f"insitu_{metric}"),
                      bc.fmt(l.get(f"{metric}_ratio")),
                      bc.fmt(l.get(f"adhoc_{metric}_per_value_median"), "s") + " | "
                      + bc.fmt(l.get(f"insitu_{metric}_per_value_median"), "s"),
                      bc.fmt(l.get(f"insitu_{metric}_per_step_median"), "s")]
        cells.append(bc.fmt(l.get("steady_clock_now_s"), "s"))
        rows_md.append(cells)
    header = ["case"]
    for metric in ANALYSES:
        header += [f"{metric}: ad-hoc (Python)", f"{metric}: in-situ (C++)", f"{metric}: ratio",
                   f"{metric} per value: ad-hoc | in-situ", f"{metric}: in-situ per step"]
    header.append("one steady_clock::now()")
    out += [bc.md_table(header, rows_md), ""]
    prec =[r for r in rows if r.get("precision")]
    if prec:
        out += ["Precision (in-situ vs ad-hoc on the same run's CSV): largest difference over "
                "the receivers, divided by the largest |value| of the metric.", ""]
        out += [bc.md_table(["run"] + [f"{m}" for m in METRICS if m != "t_peak"] + ["t_peak diff (s)"],
                            [[r["name"]] + [bc.fmt(r["precision"].get(f"{m}_max_err_norm")) for m in METRICS
                                            if m != "t_peak"] + [bc.fmt(r["precision"].get("t_peak_max_abs_s"))]
                             for r in prec]), ""]
    gran = [r for r in rows if r.get("granularity")]
    if gran:
        out += ["Temporal granularity: in-situ every k steps vs the full ad-hoc result.", ""]
        out += [bc.md_table(["size", "k", "samples"] + [m for m in METRICS if m != "t_peak"]
                            + ["t_peak max diff (s)", "receivers with another t_peak", "in-situ analysis"],
                            [[r["config"], r["interval"], r.get("insitu_seismos_count")]
                             + [bc.fmt(r["granularity"].get(f"{m}_max_err_norm")) for m in METRICS
                                if m != "t_peak"]
                             + [bc.fmt(r["granularity"].get("t_peak_max_abs_s")),
                                r["granularity"].get("t_peak_receivers_differing"),
                                bc.fmt(fsum(r, ["insitu_seismos_stats_s", "insitu_seismos_peaks_s"]), "s")]
                             for r in gran]), ""]
    fmt_lines = summarise_format(rows, args)
    if any(l["format"] != args.seismo_format for l in fmt_lines):
        bc.write_csv(args.outdir / "format.csv", fmt_lines)
        d = args.seismo_format
        out += [f"Ad-hoc CSV format: '{d}' (the campaign's) vs '{other_format(d)}'. header = receiver "
                "coordinates written once in headers.csv; inline = x, y, z repeated on every line. "
                f"Ratios = this format / '{d}', same size, receivers and sync.", ""]
        out += [bc.md_table(["case", "format", "disk", f"disk / {d}", "write (+fsync)", f"write / {d}",
                             "read: cold | warm", f"cold read / {d}"],
                            [[f"{l['config']} {l['receivers']} ({l['n_receivers']} rcv)"
                              + (" sync" if l["sync"] else ""), l["format"],
                              bc.fmt(l.get("bytes_median"), "B"), bc.fmt(l.get(f"bytes_vs_{d}")),
                              bc.fmt_range(l, "write"), bc.fmt(l.get(f"write_vs_{d}")),
                              bc.fmt_range(l, "read_cold") + " | " + bc.fmt(l.get("read_warm_median"), "s"),
                              bc.fmt(l.get(f"read_cold_vs_{d}"))] for l in fmt_lines]), ""]
    text = "\n".join(out) + "\n"
    (args.outdir / "summary.md").write_text(text)
    print("\n" + text)


def previous_rows(args):
    """runs.csv of an earlier campaign in --outdir: name -> its measured and
    post-processing columns (not the plan's, which come from the current plan).
    The precision / granularity results are rebuilt from their flat copies."""
    path = args.outdir / "runs.csv"
    if not path.is_file():
        return {}
    plan_keys = {"part", "config", "size", "receivers", "case", "sync", "format",
                 "interval", "rep", "position", "name", "status"}
    out = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            if r.get("status") != "ok":
                continue
            row = {k: v for k, v in r.items() if k not in plan_keys and v not in ("", None)}
            for key in ("precision", "granularity"):
                flat = {k[len(key) + 1:]: v for k, v in row.items() if k.startswith(key + "_")}
                if flat:
                    row[key] = {k: int(v) if v.lstrip("-").isdigit() else float(v)
                                for k, v in flat.items()}
            out[r["name"]] = row
    return out


# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    bc.add_common_args(ap, "bench_seismos")
    ap.add_argument("--receivers", type=Path, default=bc.REPO / "scripts" / "bench" / "receiver_positions.txt",
                    help="reference receiver file (default: the project's, %(default)s)")
    ap.add_argument("--sweep", type=int, nargs="*", default=[1000],
                    help="receiver counts of the grid sweep, rounded to a cube (default: %(default)s; "
                         "nothing: no sweep)")
    ap.add_argument("--sweep-configs", nargs="*", default=["S", "M"],
                    help="sizes where the sweep runs (default: %(default)s)")
    ap.add_argument("--ins-intervals", type=int, nargs="*", default=[1, 2, 5, 10, 20, 50, 100],
                    help="in-situ intervals of the granularity study (default: %(default)s)")
    ap.add_argument("--domain", type=float, default=2000.0, help="domain size in m (proxy default)")
    ap.add_argument("--seismo-format", default="header", choices=["header", "inline"],
                    help="header: coordinates once in headers.csv (default, the best ad-hoc "
                         "format); inline: x, y, z repeated on every line")
    ap.add_argument("--no-format-compare", dest="format_compare", action="store_false",
                    help="do not run the ad-hoc runs again in the other CSV format (format.csv)")
    ap.add_argument("--sync", default="both", choices=["off", "on", "both"])
    ap.add_argument("--post-passes", type=int, default=3, help="warm passes of the ad-hoc script")
    ap.add_argument("--python", default=sys.executable, help="python with numpy and pandas")
    ap.add_argument("--adhoc-script", type=Path, default=bc.REPO / "scripts" / "bench" / "analyse" / "seismos_adhoc.py")
    ap.add_argument("--allow-debug-build", action="store_true")
    args = ap.parse_args()
    bc.finish_common_args(args)
    args.receivers = args.receivers.expanduser().resolve()
    args.adhoc_script = args.adhoc_script.expanduser().resolve()

    args.outdir.mkdir(parents=True, exist_ok=True)
    sets = receiver_sets(args)
    runs = plan_runs(args, sets)
    print(f"{len(runs)} runs; receiver sets: "
          + ", ".join(f"{k} ({sum(1 for _ in open(v)) - 1})" for k, v in sets.items()))
    if args.dry_run:
        for r in runs:
            print(" ".join(command(r, args.outdir / "runs" / r["name"], args, sets)))
        return
    bc.check_build(args.semproxy, args.allow_debug_build)
    bc.check_sizes(args)
    probe = subprocess.run([args.python, "-c", "import numpy, pandas"], capture_output=True, text=True)
    if probe.returncode != 0:
        sys.exit(f"{args.python} cannot import numpy and pandas (needed by seismos_adhoc.py): "
                 "activate the venv (see scripts/bench/README.md) or pass --python")
    bc.record_env(args, {"runs": runs, "receiver_sets": {k: str(v) for k, v in sets.items()},
                         "args": {k: str(v) for k, v in vars(args).items()}})
    bc.warmup(args)

    old = previous_rows(args) if args.resume else {}
    log = bc.CsvLog(args.outdir / "runs.csv")
    t_start = time.time()
    for i, run in enumerate(runs, 1):
        rundir = args.outdir / "runs" / run["name"]
        m, status, reused = bc.run_proxy(command(run, rundir, args, sets), rundir, args.resume)
        row = dict(run, status=status)
        if m and reused and run["name"] in old:
            # its CSV may be gone (repetitions 2+): keep the results computed then
            row.update(old[run["name"]])
        elif m:
            row.update({k: m.get(k, "") for k in METRIC_KEYS})
            row["num_sample"] = m["options"]["num_sample"]
            row["n_receivers"] = m["options"]["receivers"]
            seis = rundir / "seismos"
            if run["part"] in ("compare", "format") and run["case"] == "adhoc":
                row.update(post_process(rundir, args, run["format"]))
            elif run["case"] == "insitu" and (run["rep"] == 1 or run["part"] == "granularity"):
                # ad-hoc on this run's own CSV, which always has every step: same
                # data, only the computation (and the in-situ sampling) differs
                res = adhoc(rundir, args, cold=False, fmt=run["format"])
                if res and "error" not in res:
                    key = "granularity" if run["part"] == "granularity" else "precision"
                    row[key] = compare(seis / "adhoc_results.json", seis / "insitu_results.json", args.dt)
                    row.update({f"{key}_{k}": v for k, v in row[key].items()})
                elif res:
                    row["post_error"] = res["error"]
            # the CSV can be big: keep the results, drop the raw data (except rep 1)
            if run["rep"] > 1 or run["part"] == "granularity":
                for f in ("seismogram_recording.csv",):
                    (seis / f).unlink(missing_ok=True)
        log.add(row)
        eta = (time.time() - t_start) / i * (len(runs) - i)
        print(f"[{i}/{len(runs)}] {run['name']:<30} {status}"
              + (f", loop {bc.fmt(float(row['time_loop_s']), 's')}" if m else "")
              + (" (reused)" if reused else "") + f"  ~{eta / 60:.0f} min left", flush=True)

    rows = log.rows
    bc.write_csv(args.outdir / "precision.csv",
                 [dict(name=r["name"], size=r["size"], receivers=r["receivers"], **r["precision"])
                  for r in rows if r.get("precision")])
    bc.write_csv(args.outdir / "granularity.csv",
                 [dict(size=r["size"], interval=r["interval"], samples=r.get("insitu_seismos_count"),
                       insitu_analysis_s=fsum(r, ["insitu_seismos_stats_s", "insitu_seismos_peaks_s"]),
                       **r["granularity"]) for r in rows if r.get("granularity")])
    write_summary(summarise(rows, args), rows, args)
    failed = [r for r in rows if r["status"] != "ok"]
    print(f"results in {args.outdir}" + (f"; {len(failed)} run(s) failed, see runs.csv" if failed else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

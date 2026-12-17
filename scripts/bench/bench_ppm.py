#!/usr/bin/env python3
"""Cost of the in-situ visualisation (TP3, part 1) on the reference S, M, L.

What the subject and the report ask, and the case that measures it:
  cost of the treatment vs no treatment      baseline (no output at all)
  P3 vs P6                                    gpu_p6 / gpu_p3, host_p6 / host_p3
  image built on the GPU vs on the host       gpu_* / host_*  (+ step after output:
                                              UVM pages coming back to the GPU)
  plane XY vs YZ (strided nodes)              *_p6_yz
  normalisation: reduction per image or not   gpu_p6 (running) / gpu_p6_fixed
  resampling nodes -> pixels                  gpu_p6 (linear) / _nearest / _gll
  write seen by the app vs persistence        every output case without and with
                                              --sync-writes (--sync both)
  images vs data: what in-situ saves          slice: the raw z-slice of TP2 at the
                                              same plane and interval, then the same
                                              image rendered ad-hoc in Python from
                                              the slice files (cold and warm read)

Every case runs --reps times; inside a repetition the cases are rotated so no
case always runs first. An untimed warm-up run comes first.

Outputs, in --outdir:
  runs.csv             one line per run, every timer of the metrics file
  summary.csv / .md    median [min, max] per (size, case, sync), overheads
  env/                 machine, GPU, file system, build, git commit, command
  runs/<size>_<case>[_sync]_r<rep>/   metrics.json, stdout, command; images of
                                      repetition 1 only (unless --keep-images)

Example (on the measurement machine, outputs on the same file system as the
other campaigns of the project):
  python scripts/bench/bench_ppm.py --outdir ~/espaces/travail/mesures/bench_ppm
"""

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench_common as bc  # noqa: E402

try:
    import numpy as np
except ImportError:
    np = None

RUNNING = ["--ppm-norm", "running"]
# name -> (kind, options). The colour scale bounds are always given, so a case
# does not depend on the proxy's defaults.
CASES = {
    "baseline":       ("none", []),
    "slice":          ("slice", ["--use-slices"]),
    "gpu_p6":         ("ppm", RUNNING + ["--ppm-device", "gpu", "--ppm-format", "p6"]),
    "gpu_p3":         ("ppm", RUNNING + ["--ppm-device", "gpu", "--ppm-format", "p3"]),
    "host_p6":        ("ppm", RUNNING + ["--ppm-device", "host", "--ppm-format", "p6"]),
    "host_p3":        ("ppm", RUNNING + ["--ppm-device", "host", "--ppm-format", "p3"]),
    "gpu_p6_yz":      ("ppm", RUNNING + ["--ppm-device", "gpu", "--ppm-format", "p6", "--ppm-plane", "yz"]),
    "host_p6_yz":     ("ppm", RUNNING + ["--ppm-device", "host", "--ppm-format", "p6", "--ppm-plane", "yz"]),
    "gpu_p6_fixed":   ("ppm", ["--ppm-device", "gpu", "--ppm-format", "p6",
                               "--ppm-norm", "fixed", "--ppm-vmax", "0.15"]),
    "gpu_p6_nearest": ("ppm", RUNNING + ["--ppm-device", "gpu", "--ppm-format", "p6", "--ppm-interp", "nearest"]),
    "gpu_p6_gll":     ("ppm", RUNNING + ["--ppm-device", "gpu", "--ppm-format", "p6", "--ppm-interp", "gll"]),
}
PPM_PHASES = ["extract", "minmax", "render", "transfer", "encode", "write", "fsync"]
METRIC_KEYS = (["nodes", "time_loop_s", "compute_s", "compute_steps", "compute_after_output_s",
                "compute_after_output_steps", "slice_extract_s", "slice_write_s", "slice_count",
                "slice_bytes", "ppm_total_s", "ppm_count", "ppm_image_bytes", "ppm_meta_bytes",
                "wall_s"] + [f"ppm_{p}_s" for p in PPM_PHASES])

# coolwarm table of insitu_ppm.cc (33 samples), for the ad-hoc renderer
COOLWARM = [
    (59, 76, 192), (68, 90, 204), (77, 104, 215), (87, 117, 225), (98, 130, 234),
    (108, 142, 241), (119, 154, 247), (130, 165, 251), (141, 176, 254), (152, 185, 255),
    (163, 194, 255), (174, 201, 253), (184, 208, 249), (194, 213, 244), (204, 217, 238),
    (213, 219, 230), (221, 221, 221), (229, 216, 209), (236, 211, 197), (241, 204, 185),
    (245, 196, 173), (247, 187, 160), (247, 177, 148), (247, 166, 135), (244, 154, 123),
    (241, 141, 111), (236, 127, 99), (229, 112, 88), (222, 96, 77), (213, 80, 66),
    (203, 62, 56), (192, 40, 47), (180, 4, 38)]


# ----------------------------------------------------------------------------
# plan
# ----------------------------------------------------------------------------
def variants(args):
    """(case, sync) pairs of one repetition. The baseline has nothing to sync."""
    syncs = {"off": [False], "on": [True], "both": [False, True]}[args.sync]
    out = []
    for case in args.cases:
        for sync in ([False] if CASES[case][0] == "none" else syncs):
            out.append((case, sync))
    return out


def plan_runs(args):
    runs = []
    base = variants(args)
    for size in args.sizes:
        for rep in range(1, args.reps + 1):
            for pos, (case, sync) in enumerate(bc.rotated(base, rep), 1):
                runs.append({"config": args.labels[size], "size": size, "case": case,
                             "sync": sync, "rep": rep, "position": pos,
                             "name": f"{size}_{case}{'_sync' if sync else ''}_r{rep}"})
    return runs


def command(run, rundir, args):
    kind, opts = CASES[run["case"]]
    cmd = bc.base_command(args, run["size"], rundir)
    # same receivers as the other campaigns: their recording is part of every step
    cmd += ["--receiver-positions-file", str(args.receivers)]
    if kind == "slice":
        cmd += opts + ["--slices-folder", str(rundir / "slices")]
    elif kind == "ppm":
        cmd += ["--use-ppm", "--ppm-folder", str(rundir / "ppm"),
                "--ppm-interval", str(args.interval)] + opts
    if run["sync"]:
        cmd.append("--sync-writes")
    return cmd


# ----------------------------------------------------------------------------
# ad-hoc rendering of the slices (what the in-situ image saves afterwards)
# ----------------------------------------------------------------------------
def linear_weights(coords, n_px, pixel):
    """Index of the left node and weight of the right one for each pixel."""
    pos = coords[0] + pixel * np.arange(n_px)
    i0 = np.clip(np.searchsorted(coords, pos, side="right") - 1, 0, len(coords) - 2)
    w = np.clip((pos - coords[i0]) / (coords[i0 + 1] - coords[i0]), 0.0, 1.0)
    return i0, w


def adhoc_render(slice_dir, out_dir, cold):
    """Python equivalent of gpu_p6: bilinear resampling on square pixels as
    small as the smallest node spacing, running symmetric bounds, coolwarm,
    binary PPM. Returns per-pass totals of read / render / write."""
    hdr = json.loads((slice_dir / "slice-header.json").read_text())
    x = np.asarray(hdr["x"], dtype=np.float64)
    y = np.asarray(hdr["y"], dtype=np.float64)
    nx, ny = hdr["nx"], hdr["ny"]
    pixel = min(np.diff(x).min(), np.diff(y).min())
    width = int(round((x[-1] - x[0]) / pixel)) + 1
    height = int(round((y[-1] - y[0]) / pixel)) + 1
    ix, wx = linear_weights(x, width, (x[-1] - x[0]) / (width - 1))
    iy, wy = linear_weights(y, height, (y[-1] - y[0]) / (height - 1))
    table = np.asarray(COOLWARM, dtype=np.float64)
    pos = np.linspace(0, len(COOLWARM) - 1, 256)
    lut = np.stack([np.interp(pos, np.arange(len(COOLWARM)), table[:, c]) for c in range(3)],
                   axis=1).round().astype(np.uint8)

    files = sorted(slice_dir.glob("slice-*.dat"), key=lambda p: int(p.stem.split("-")[1]))
    if cold and not bc.drop_from_cache(files):
        return None
    out_dir.mkdir(parents=True, exist_ok=True)
    t = {"read": 0.0, "render": 0.0, "write": 0.0}
    amax = 0.0
    for f in files:
        t0 = time.perf_counter()
        a = np.fromfile(f, dtype="<f4").reshape(ny, nx).astype(np.float64)
        t1 = time.perf_counter()
        rows = a[:, ix] * (1 - wx) + a[:, ix + 1] * wx                       # (ny, W)
        img = rows[iy, :] * (1 - wy)[:, None] + rows[iy + 1, :] * wy[:, None]  # (H, W)
        amax = max(amax, float(np.abs(img).max()))
        scale = 127.5 / amax if amax > 0 else 0.0
        idx = np.clip(np.rint(127.5 + img * scale), 0, 255).astype(np.uint8)
        rgb = lut[idx[::-1]]  # y up in the image
        t2 = time.perf_counter()
        with open(out_dir / (f.stem.replace("slice", "ppm") + ".ppm"), "wb") as o:
            o.write(f"P6\n{width} {height}\n255\n".encode())
            o.write(rgb.tobytes())
        t3 = time.perf_counter()
        t["read"] += t1 - t0
        t["render"] += t2 - t1
        t["write"] += t3 - t2
    t["files"] = len(files)
    t["bytes_read"] = sum(f.stat().st_size for f in files)
    return t


def post_process(rundir, args):
    """Cold pass (slices dropped from the page cache) then --post-passes warm ones."""
    if np is None or args.no_post:
        return {}
    row = {}
    cold = adhoc_render(rundir / "slices", rundir / "adhoc_ppm", cold=True)
    if cold is None:
        row["post_note"] = "no posix_fadvise: no cold pass"
    else:
        for k in ("read", "render", "write"):
            row[f"post_cold_{k}_s"] = cold[k]
        row["post_files"] = cold["files"]
        row["post_bytes_read"] = cold["bytes_read"]
    warm = [adhoc_render(rundir / "slices", rundir / "adhoc_ppm", cold=False)
            for _ in range(args.post_passes)]
    for k in ("read", "render", "write"):
        row[f"post_warm_{k}_s"] = sorted(w[k] for w in warm)[len(warm) // 2]
    row["post_files"] = warm[0]["files"]
    return row


# ----------------------------------------------------------------------------
# summary
# ----------------------------------------------------------------------------
def per_output(rows, key, count_key):
    """Column key / count for every run (a per-image or per-output cost)."""
    out = []
    for r in rows:
        try:
            n = float(r.get(count_key) or 0)
            out.append({"v": float(r[key]) / n if n else None})
        except (TypeError, ValueError, KeyError):
            pass
    return out


def summarise(rows, args):
    ok = [r for r in rows if r["status"] == "ok"]
    summary = []
    for size in args.sizes:
        base = [r for r in ok if r["size"] == size and r["case"] == "baseline"]
        base_loop = bc.stats(base, "time_loop_s")["median"]
        base_step = (bc.stats(base, "compute_s")["median"] or 0) / max(
            bc.stats(base, "compute_steps")["median"] or 1, 1)
        for case, sync in variants(args):
            g = [r for r in ok if r["size"] == size and r["case"] == case and r["sync"] == sync]
            if not g:
                continue
            kind = CASES[case][0]
            line = {"config": args.labels[size], "size": size, "case": case, "sync": sync,
                    "runs": len(g), "nodes": g[0].get("nodes")}
            bc.add_stats(line, g, "time_loop_s", "loop")
            for r in g:
                r["_overhead"] = (None if base_loop is None
                                  else float(r["time_loop_s"]) - base_loop)
                r["_step_after"] = (float(r["compute_after_output_s"]) / float(r["compute_after_output_steps"])
                                    if float(r.get("compute_after_output_steps") or 0) else None)
            bc.add_stats(line, g, "_overhead", "overhead")
            line["overhead_pct"] = (None if not base_loop or line["overhead_median"] is None
                                    else 100 * line["overhead_median"] / base_loop)
            line["step_baseline_s"] = base_step
            bc.add_stats(line, g, "_step_after", "step_after_output")
            if kind == "ppm":
                n = float(g[0]["ppm_count"])
                line["outputs"] = n
                line["width"], line["height"] = g[0].get("ppm_width"), g[0].get("ppm_height")
                line["bytes_per_output"] = float(g[0]["ppm_image_bytes"]) / n
                line["meta_bytes"] = g[0].get("ppm_meta_bytes")
                for ph in ["total"] + PPM_PHASES:
                    for r in g:
                        r[f"_{ph}"] = float(r[f"ppm_{ph}_s"]) / n
                    bc.add_stats(line, g, f"_{ph}", f"per_image_{ph}")
            elif kind == "slice":
                n = float(g[0]["slice_count"])
                line["outputs"] = n
                line["bytes_per_output"] = float(g[0]["slice_bytes"]) / n
                for ph in ("extract", "write"):
                    for r in g:
                        r[f"_{ph}"] = float(r[f"slice_{ph}_s"]) / n
                    bc.add_stats(line, g, f"_{ph}", f"per_output_{ph}")
                for temp in ("cold", "warm"):
                    for r in g:
                        try:
                            r[f"_post_{temp}"] = sum(float(r[f"post_{temp}_{k}_s"])
                                                     for k in ("read", "render", "write")) / n
                        except (KeyError, TypeError, ValueError):
                            r[f"_post_{temp}"] = None
                    bc.add_stats(line, g, f"_post_{temp}", f"post_{temp}_per_image")
                    for k in ("read", "render", "write"):
                        for r in g:
                            v = r.get(f"post_{temp}_{k}_s")
                            r[f"_p{k}"] = None if v in (None, "") else float(v) / n
                        bc.add_stats(line, g, f"_p{k}", f"post_{temp}_{k}_per_image")
            summary.append(line)
    return summary


def write_summary(summary, args):
    bc.write_csv(args.outdir / "summary.csv", summary)
    out = ["# In-situ visualisation (PPM): cost per image and overhead on the time loop", "",
           f"Median [min, max] over {args.reps} repetitions. Order {args.order}, dt {args.dt} s, "
           f"timemax {args.timemax} s, one output every {args.interval} steps. "
           "Overhead = time loop of the case - median time loop of the baseline (no output). "
           "'sync' = every file fsync'ed (persistence time, in the fsync column); otherwise "
           "the write time is the one seen by the application (page cache).", ""]
    for size in args.sizes:
        lines = [l for l in summary if l["size"] == size]
        if not lines:
            continue
        label = args.labels[size]
        out += [f"## {label + ' (' + str(size) + ')' if label != str(size) else 'size ' + str(size)}"
                f", {bc.fmt(lines[0]['nodes'])} nodes", ""]
        rows = []
        for l in lines:
            name = l["case"] + (" sync" if l["sync"] else "")
            per = (lambda ph: bc.fmt(l.get(f"per_image_{ph}_median"), "s"))
            if l["case"] == "baseline":
                rows.append([name, bc.fmt_range(l, "loop"), "", "", *[""] * 8, "",
                             bc.fmt(l["step_baseline_s"], "s")])
                continue
            if l["case"] == "slice":
                rows.append([name, bc.fmt_range(l, "loop"), bc.fmt_range(l, "overhead"),
                             bc.fmt(l["overhead_pct"], "%"),
                             bc.fmt((l.get("per_output_extract_median") or 0)
                                    + (l.get("per_output_write_median") or 0), "s"),
                             bc.fmt(l.get("per_output_extract_median"), "s"), "", "", "", "",
                             bc.fmt(l.get("per_output_write_median"), "s"), "",
                             bc.fmt(l["bytes_per_output"], "B"),
                             bc.fmt(l.get("step_after_output_median"), "s")])
                continue
            rows.append([name, bc.fmt_range(l, "loop"), bc.fmt_range(l, "overhead"),
                         bc.fmt(l["overhead_pct"], "%"), per("total")]
                        + [per(ph) for ph in PPM_PHASES]
                        + [bc.fmt(l["bytes_per_output"], "B"),
                           bc.fmt(l.get("step_after_output_median"), "s")])
        out += [bc.md_table(["case", "time loop", "overhead", "overhead %", "per image",
                             "extract", "minmax", "render", "transfer", "encode", "write",
                             "fsync", "bytes / output", "step after output"], rows), ""]

        # images in-situ vs data + ad-hoc rendering
        sl = [l for l in lines if l["case"] == "slice"]
        ip = [l for l in lines if l["case"] == "gpu_p6"]
        if sl and ip:
            out += ["Images in-situ (gpu_p6) vs raw slice + ad-hoc rendering in Python "
                    "(same plane, same interval, same image), per output:", ""]
            rows = []
            for s in sl:
                p = next((x for x in ip if x["sync"] == s["sync"]), None)
                if not p:
                    continue
                sim_slice = s.get("overhead_median")
                sim_ppm = p.get("overhead_median")
                n = s["outputs"]
                rows.append([
                    "sync" if s["sync"] else "no sync",
                    bc.fmt(p["bytes_per_output"], "B") + " | " + bc.fmt(s["bytes_per_output"], "B"),
                    bc.fmt(None if sim_ppm is None else sim_ppm / n, "s") + " | "
                    + bc.fmt(None if sim_slice is None else sim_slice / n, "s"),
                    bc.fmt(s.get("post_cold_per_image_median"), "s") + " | "
                    + bc.fmt(s.get("post_warm_per_image_median"), "s"),
                    " / ".join(bc.fmt(s.get(f"post_cold_{k}_per_image_median"), "s")
                               for k in ("read", "render", "write")),
                ])
            out += [bc.md_table(["", "disk: image | slice",
                                 "loop overhead: image | slice",
                                 "ad-hoc rendering: cold | warm read",
                                 "ad-hoc cold: read / render / write"], rows), ""]
    text = "\n".join(out) + "\n"
    (args.outdir / "summary.md").write_text(text)
    print("\n" + text)


# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    bc.add_common_args(ap, "bench_ppm")
    ap.add_argument("--cases", nargs="+", default=list(CASES), choices=list(CASES))
    ap.add_argument("--sync", default="both", choices=["off", "on", "both"],
                    help="--sync-writes for the output cases (both: each case twice; default)")
    ap.add_argument("--post-passes", type=int, default=3,
                    help="warm passes of the ad-hoc rendering per slice run (default: %(default)s)")
    ap.add_argument("--no-post", action="store_true", help="skip the ad-hoc rendering of the slices")
    ap.add_argument("--keep-images", action="store_true",
                    help="keep images and slices of every repetition (default: repetition 1 only)")
    ap.add_argument("--receivers", type=Path, default=bc.REPO / "scripts" / "bench" / "receiver_positions.txt",
                    help="receiver file, as in the other campaigns (default: %(default)s)")
    ap.add_argument("--allow-debug-build", action="store_true")
    args = ap.parse_args()
    bc.finish_common_args(args)
    args.receivers = args.receivers.expanduser().resolve()
    if not args.receivers.is_file():
        sys.exit(f"no receiver file at {args.receivers}")
    if "baseline" not in args.cases:
        print("WARNING: no baseline case, overheads cannot be computed")

    runs = plan_runs(args)
    print(f"{len(runs)} runs ({len(variants(args))} per repetition, {args.reps} repetitions, "
          f"sizes {', '.join(args.labels[s] + '=' + str(s) for s in args.sizes)})")
    if not args.reference:
        print("NOTE: order/dt/timemax/interval differ from the reference, sizes not labelled S/M/L")
    if args.dry_run:
        for r in runs:
            print(" ".join(command(r, args.outdir / "runs" / r["name"], args)))
        return
    bc.check_build(args.semproxy, args.allow_debug_build)
    bc.check_sizes(args)
    if np is None and "slice" in args.cases and not args.no_post:
        sys.exit("numpy is needed for the ad-hoc rendering of the slices: activate the venv "
                 "(see scripts/bench/README.md) or pass --no-post")
    args.outdir.mkdir(parents=True, exist_ok=True)
    bc.record_env(args, {"runs": runs, "cases": {c: CASES[c] for c in args.cases},
                         "args": {k: str(v) for k, v in vars(args).items()}})
    bc.warmup(args)

    log = bc.CsvLog(args.outdir / "runs.csv")
    t_start = time.time()
    for i, run in enumerate(runs, 1):
        rundir = args.outdir / "runs" / run["name"]
        m, status, reused = bc.run_proxy(command(run, rundir, args), rundir, args.resume)
        row = dict(run, status=status)
        if m:
            row.update({k: m.get(k, "") for k in METRIC_KEYS})
            row["ppm_width"] = m["options"].get("ppm_width")
            row["ppm_height"] = m["options"].get("ppm_height")
            row["disk_alloc_bytes"] = bc.allocated_bytes(rundir)
            if run["case"] == "slice":
                row.update(post_process(rundir, args))
            if not args.keep_images and run["rep"] > 1:
                for sub in ("ppm", "slices", "adhoc_ppm"):
                    shutil.rmtree(rundir / sub, ignore_errors=True)
            shutil.rmtree(rundir / "seismos", ignore_errors=True)
        log.add(row)
        eta = (time.time() - t_start) / i * (len(runs) - i)
        print(f"[{i}/{len(runs)}] {run['name']:<28} {status}"
              + (f", loop {bc.fmt(float(row['time_loop_s']), 's')}" if m else "")
              + (" (reused)" if reused else "") + f"  ~{eta / 60:.0f} min left", flush=True)

    write_summary(summarise(log.rows, args), args)
    failed = [r for r in log.rows if r["status"] != "ok"]
    print(f"results in {args.outdir}" + (f"; {len(failed)} run(s) failed, see runs.csv" if failed else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

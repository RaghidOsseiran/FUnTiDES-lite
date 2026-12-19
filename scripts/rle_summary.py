#!/usr/bin/env python3
"""Summary of scripts/rle_bench.sh: one table per mesh size.

For each configuration (name = <stage>-<kind>-<where>, stage = quant | rle | delta, or
"none" for the run without output) of each size directory, over the repetitions:
  - time_loop_s: median, min, max and standard deviation (the dispersion the
    measurement methodology asks for), and the slowdown of the median against "none";
  - stage_s: time of the quantization stage itself (bounds + encode + RLE + write), per
    snapshot as well, and the share of the RLE alone;
  - bytes written, ratio against raw float32 snapshots, gain of the lossless stage against
    the plain quantized run (same kind, same where), number of snapshots stored raw.

  rle_summary.py SIZE_DIR [SIZE_DIR ...] [--csv F]

SIZE_DIR contains runs/<config>_r<k>/metrics.json (see rle_bench.sh). With few repetitions
on a shared machine the slowdown is noise below a few percent: look at the dispersion.
"""
import argparse
import csv
import json
import re
import statistics as st
import sys
from pathlib import Path


def med(rs, k):
    return st.median(r[k] for r in rs)


def summarize(size_dir):
    groups = {}
    for m in sorted(Path(size_dir, "runs").glob("*_r[0-9]*/metrics.json")):
        name = re.sub(r"_r\d+$", "", m.parent.name)
        groups.setdefault(name, []).append(json.loads(m.read_text()))
    if "none" not in groups:
        sys.exit(f"{size_dir}: no run without output ('none'): nothing to compare with")
    base = med(groups["none"], "time_loop_s")
    base_compute = med(groups["none"], "compute_s")
    nodes = groups["none"][0]["nodes"]
    rows = []
    for name, rs in groups.items():
        loops = [r["time_loop_s"] for r in rs]
        cnt = int(med(rs, "quant_count"))
        quant_bytes = int(med(rs, "quant_bytes"))
        stage = (med(rs, "quant_bounds_s") + med(rs, "quant_encode_s") + med(rs, "quant_rle_s")
                 + med(rs, "quant_write_s"))
        rows.append({
            "size": Path(size_dir).name, "config": name, "nodes": nodes, "runs": len(rs),
            "loop_med_s": st.median(loops), "loop_min_s": min(loops), "loop_max_s": max(loops),
            "loop_std_s": st.pstdev(loops) if len(loops) > 1 else 0.0,
            "compute_med_s": med(rs, "compute_s"),
            "slowdown_pct": 100 * (st.median(loops) - base) / base,
            "snapshots": cnt, "stage_s": stage,
            "stage_per_snap_ms": 1e3 * stage / cnt if cnt else 0.0,
            "rle_s": med(rs, "quant_rle_s"),
            "rle_share_pct": 100 * med(rs, "quant_rle_s") / stage if stage else 0.0,
            "bytes": quant_bytes, "raw_payload_bytes": int(med(rs, "quant_payload_bytes")),
            "ratio_vs_f32": 4 * nodes * cnt / quant_bytes if quant_bytes else float("nan"),
            "fallbacks": int(med(rs, "quant_rle_fallbacks")),
        })
    by_name = {r["config"]: r for r in rows}
    for r in rows:  # gain of the lossless stage against the same quantization without it
        m = re.match(r"(rle|delta)-(.+)", r["config"])
        ref = by_name.get("quant-" + m.group(2)) if m else None
        r["gain_vs_quant"] = ref["bytes"] / r["bytes"] if ref and r["bytes"] else float("nan")
    stage_rank = {"none": 0, "quant": 1, "rle": 2, "delta": 3}

    def key(r):
        p = r["config"].split("-")
        return (p[-1] if len(p) > 1 else "", "-".join(p[1:-1]), stage_rank[p[0]])

    rows.sort(key=key)
    return rows, base, base_compute


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("size_dirs", nargs="+")
    ap.add_argument("--csv")
    args = ap.parse_args()
    all_rows = []
    for d in args.size_dirs:
        rows, base, base_compute = summarize(d)
        all_rows += rows
        print(f"\n=== {Path(d).name}: {rows[0]['nodes']} nodes; run without output: "
              f"loop {base:.3f} s, compute {base_compute:.3f} s ===")
        print(f"{'config':<22} {'n':>2} {'loop med':>9} {'min':>8} {'max':>8} {'std':>7} "
              f"{'slowdown':>9} {'stage/snap':>11} {'rle %':>6} {'bytes':>11} {'x f32':>8} "
              f"{'x quant':>8} {'raw':>4}")
        for r in rows:
            xq = f"{r['gain_vs_quant']:.2f}" if r["gain_vs_quant"] == r["gain_vs_quant"] else "-"
            xf = f"{r['ratio_vs_f32']:.2f}" if r["ratio_vs_f32"] == r["ratio_vs_f32"] else "-"
            print(f"{r['config']:<22} {r['runs']:>2d} {r['loop_med_s']:>9.3f} {r['loop_min_s']:>8.3f} "
                  f"{r['loop_max_s']:>8.3f} {r['loop_std_s']:>7.3f} {r['slowdown_pct']:>8.1f}% "
                  f"{r['stage_per_snap_ms']:>9.2f}ms {r['rle_share_pct']:>6.1f} {r['bytes']:>11d} "
                  f"{xf:>8} {xq:>8} {r['fallbacks']:>4d}")
    print("\nslowdown = median of time_loop_s against 'none'. If it is smaller than the dispersion "
          "(max - min), it is not significant: compare 'stage/snap' instead.")
    if args.csv:
        with open(args.csv, "w", newline="") as f:
            w = csv.DictWriter(f, list(all_rows[0]))
            w.writeheader()
            w.writerows(all_rows)
        print(f"written {args.csv}")


if __name__ == "__main__":
    main()
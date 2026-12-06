#!/usr/bin/env python3
"""Figures of the PPM and seismogram campaigns, for the report.

Reads the summary.csv / granularity.csv written by bench_ppm.py and
bench_seismos.py (no need to rerun anything) and writes PNG figures next to
them, in <campaign>/figures/. Error bars are the [min, max] over the repetitions.

  python scripts/plot_campagnes.py --ppm resultats/bench_ppm --seismos resultats/bench_seismos
"""

import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

PHASES = ["extract", "minmax", "render", "transfer", "encode", "write", "fsync"]


def read(path):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k, v in r.items():
            if v in ("", "None"):
                r[k] = None
            elif v in ("True", "False"):
                r[k] = v == "True"
            else:
                try:
                    r[k] = float(v)
                except ValueError:
                    pass
    return rows


def label(r):
    return r["config"] if isinstance(r["config"], str) else f"{int(r['size'])}"


def err(rows, name, scale=1.0):
    """Medians and [min, max] error bars of a column produced by add_stats."""
    med = [(r.get(f"{name}_median") or 0) * scale for r in rows]
    lo = [m - (r.get(f"{name}_min") or 0) * scale if r.get(f"{name}_min") is not None else 0
          for m, r in zip(med, rows)]
    hi = [(r.get(f"{name}_max") or 0) * scale - m if r.get(f"{name}_max") is not None else 0
          for m, r in zip(med, rows)]
    return med, [lo, hi]


def save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print("wrote", path)


# ----------------------------------------------------------------------------
def plot_ppm(folder):
    rows = read(folder / "summary.csv")
    out = folder / "figures"
    out.mkdir(exist_ok=True)
    sizes = list(dict.fromkeys(label(r) for r in rows))
    img_cases = list(dict.fromkeys(r["case"] for r in rows if r["case"] not in ("baseline", "slice")))

    # 1. cost per image, by phase, without sync (one panel per size)
    fig, axes = plt.subplots(1, len(sizes), figsize=(4.5 * len(sizes), 4), squeeze=False)
    for ax, size in zip(axes[0], sizes):
        sel = [r for r in rows if label(r) == size and r["case"] in img_cases and not r["sync"]]
        bottom = [0.0] * len(sel)
        for ph in PHASES:
            vals = [(r.get(f"per_image_{ph}_median") or 0) * 1e3 for r in sel]
            ax.bar([r["case"] for r in sel], vals, bottom=bottom, label=ph)
            bottom = [b + v for b, v in zip(bottom, vals)]
        ax.set_title(f"{size}: time per image (no fsync)")
        ax.set_ylabel("time per image (ms)")
        ax.tick_params(axis="x", rotation=60)
    axes[0][-1].legend(fontsize=8)
    save(fig, out / "ppm_phases_per_image.png")

    # 2. overhead on the time loop (% of the baseline) vs size
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for case in ["slice"] + img_cases:
        sel = [r for r in rows if r["case"] == case and not r["sync"]]
        if sel:
            ax.plot([label(r) for r in sel], [r.get("overhead_pct") for r in sel], marker="o", label=case)
    ax.axhline(0, color="grey", lw=0.8)
    ax.set_xlabel("configuration")
    ax.set_ylabel("time loop overhead vs no output (%)")
    ax.set_title("Overhead of the in-situ images on the simulation (no fsync)")
    ax.legend(fontsize=7, ncol=2)
    save(fig, out / "ppm_overhead_pct.png")

    # 3. write seen by the application vs persistence (fsync), gpu_p6 and slice
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for case, key in (("gpu_p6", "per_image_write"), ("gpu_p3", "per_image_write")):
        for sync in (False, True):
            sel = [r for r in rows if r["case"] == case and r["sync"] == sync]
            if not sel:
                continue
            w = [(r.get(f"{key}_median") or 0) + (r.get("per_image_fsync_median") or 0) for r in sel]
            ax.plot([label(r) for r in sel], [v * 1e3 for v in w], marker="o" if sync else "s",
                    ls="-" if sync else "--", label=f"{case} write{' + fsync' if sync else ''}")
    ax.set_yscale("log")
    ax.set_xlabel("configuration")
    ax.set_ylabel("time per image (ms, log)")
    ax.set_title("Image write time: page cache vs persisted (fsync)")
    ax.legend(fontsize=8)
    save(fig, out / "ppm_write_vs_fsync.png")

    # 4. image in-situ vs raw slice + ad-hoc rendering, per output
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    for sync in (False, True):
        ip = [r for r in rows if r["case"] == "gpu_p6" and r["sync"] == sync]
        sl = [r for r in rows if r["case"] == "slice" and r["sync"] == sync]
        if not ip or not sl:
            continue
        suffix = " (fsync)" if sync else ""
        axes[0].plot([label(r) for r in ip], [(r["overhead_median"] or 0) / r["outputs"] * 1e3 for r in ip],
                     marker="o", label="in-situ image: loop overhead" + suffix)
        axes[0].plot([label(r) for r in sl],
                     [((r["overhead_median"] or 0) / r["outputs"]
                       + (r.get("post_cold_per_image_median") or 0)) * 1e3 for r in sl],
                     marker="s", label="slice: loop overhead + ad-hoc rendering (cold)" + suffix)
        axes[1].plot([label(r) for r in ip], [r["bytes_per_output"] / 1e3 for r in ip], marker="o",
                     label="PPM image (P6)")
        axes[1].plot([label(r) for r in sl], [r["bytes_per_output"] / 1e3 for r in sl], marker="s",
                     label="raw slice (float32)")
    axes[0].set_ylabel("time per output (ms)")
    axes[0].set_title("Time to get one image")
    axes[0].legend(fontsize=7)
    axes[1].set_ylabel("bytes written per output (kB)")
    axes[1].set_title("Disk space per output")
    handles = {l: h for h, l in zip(*axes[1].get_legend_handles_labels())}
    axes[1].legend(handles.values(), handles.keys(), fontsize=8)
    for ax in axes:
        ax.set_xlabel("configuration")
    save(fig, out / "ppm_vs_slice_adhoc.png")


# ----------------------------------------------------------------------------
def plot_seismos(folder):
    rows = read(folder / "summary.csv")
    out = folder / "figures"
    out.mkdir(exist_ok=True)

    # 1. ad-hoc vs in-situ, workflow and analysis parts, reference receivers
    for sync in (False, True):
        sel = [r for r in rows if r["receivers"] == "ref" and r["sync"] == sync]
        if not sel:
            continue
        fig, ax = plt.subplots(figsize=(8, 4.5))
        x = list(range(len(sel)))
        w = 0.38
        parts_ad = [("adhoc_write", "write CSV" + (" + fsync" if sync else "")),
                    ("adhoc_read_cold", "read (cold)"), ("adhoc_analysis_cold", "analysis (Python)")]
        parts_in = [("insitu_analysis", "analysis (C++, in the loop)"),
                    ("insitu_write", "write JSON" + (" + fsync" if sync else ""))]
        bottom = [0.0] * len(sel)
        for key, name in parts_ad:
            v = [(r.get(f"{key}_median") or 0) * 1e3 for r in sel]
            ax.bar([i - w / 2 for i in x], v, w, bottom=bottom, label="ad-hoc: " + name)
            bottom = [b + c for b, c in zip(bottom, v)]
        bottom = [0.0] * len(sel)
        for key, name in parts_in:
            v = [(r.get(f"{key}_median") or 0) * 1e3 for r in sel]
            ax.bar([i + w / 2 for i in x], v, w, bottom=bottom, label="in-situ: " + name, hatch="//")
            bottom = [b + c for b, c in zip(bottom, v)]
        ax.set_xticks(x, [label(r) for r in sel])
        ax.set_xlabel("configuration (reference receivers)")
        ax.set_ylabel("time per run (ms)")
        ax.set_title("Seismogram analysis: ad-hoc (left) vs in-situ (right)"
                     + (", files fsync'ed" if sync else ""))
        ax.legend(fontsize=7)
        save(fig, out / f"seismos_adhoc_vs_insitu{'_sync' if sync else ''}.png")

    # 1b. each analysis on its own, per value analysed (samples x receivers)
    sel = [r for r in rows if not r["sync"]]
    if sel and "adhoc_stats_per_value_median" in sel[0]:
        fig, ax = plt.subplots(figsize=(8, 4.5))
        x = list(range(len(sel)))
        bars = [("adhoc", "stats", "ad-hoc stats (pandas)"), ("insitu", "stats", "in-situ stats (C++)"),
                ("adhoc", "peaks", "ad-hoc peaks (pandas)"), ("insitu", "peaks", "in-situ peaks (C++)")]
        w = 0.2
        for j, (side, metric, name) in enumerate(bars):
            med, e = err(sel, f"{side}_{metric}_per_value", 1e9)
            ax.bar([i + (j - 1.5) * w for i in x], med, w, yerr=e, capsize=2, label=name,
                   hatch="//" if side == "insitu" else None)
        ax.set_yscale("log")
        ax.set_xticks(x, [f"{label(r)}\n{int(r['n_receivers'])} rcv" for r in sel])
        ax.set_ylabel("time per value analysed (ns, log)")
        ax.set_title("Cost of each analysis, data in memory")
        ax.legend(fontsize=7)
        save(fig, out / "seismos_analysis_per_metric.png")

    # 2. bytes written
    sel = [r for r in rows if not r["sync"]]
    fig, ax = plt.subplots(figsize=(7, 4))
    names = [f"{label(r)}\n{int(r['n_receivers'])} rcv" for r in sel]
    x = list(range(len(sel)))
    ax.bar([i - 0.2 for i in x], [(r["adhoc_bytes"] or 0) / 1e3 for r in sel], 0.4, label="ad-hoc: CSV")
    ax.bar([i + 0.2 for i in x], [(r["insitu_bytes"] or 0) / 1e3 for r in sel], 0.4, label="in-situ: JSON")
    ax.set_yscale("log")
    ax.set_xticks(x, names)
    ax.set_ylabel("bytes written per run (kB, log)")
    ax.set_title("Seismograms: volume written")
    ax.legend()
    save(fig, out / "seismos_bytes.png")

    # 3. number of receivers: recording, ad-hoc and in-situ costs
    sweep = [r for r in rows if not r["sync"]]
    sizes = list(dict.fromkeys(label(r) for r in sweep
                               if any(s["receivers"] != "ref" and label(s) == label(r) for s in sweep)))
    if sizes:
        fig, ax = plt.subplots(figsize=(7, 4.5))
        for size in sizes:
            sel = sorted([r for r in sweep if label(r) == size], key=lambda r: r["n_receivers"])
            n = [r["n_receivers"] for r in sel]
            ax.plot(n, [r["record_adhoc_median"] for r in sel], marker="o", label=f"{size}: recording (common)")
            ax.plot(n, [r["adhoc_total_cold_median"] for r in sel], marker="s", label=f"{size}: ad-hoc total")
            ax.plot(n, [r["insitu_total_median"] for r in sel], marker="^", label=f"{size}: in-situ total")
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlabel("number of receivers")
        ax.set_ylabel("time per run (s, log)")
        ax.set_title("Seismograms: cost vs number of receivers")
        ax.legend(fontsize=7)
        save(fig, out / "seismos_receivers.png")

    # 4. temporal granularity
    gpath = folder / "granularity.csv"
    if gpath.is_file() and any(r["interval"] > 1 for r in read(gpath)):
        g = read(gpath)
        fig, ax = plt.subplots(figsize=(7, 4.5))
        for size in dict.fromkeys(r["size"] for r in g):
            sel = sorted([r for r in g if r["size"] == size and r["interval"] > 1], key=lambda r: r["interval"])
            for m, mk in (("peak_abs", "o"), ("mean", "s"), ("var", "^")):
                ax.plot([r["interval"] for r in sel], [r[f"{m}_max_err_norm"] for r in sel], marker=mk,
                        label=f"size {int(size)}: {m}")
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlabel("in-situ interval k (steps between two analysed samples)")
        ax.set_ylabel("max error / max |value| over receivers")
        ax.set_title("In-situ every k steps vs every step")
        ax.legend(fontsize=7, ncol=2)
        save(fig, out / "seismos_granularity.png")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ppm", type=Path, help="folder of bench_ppm.py")
    ap.add_argument("--seismos", type=Path, help="folder of bench_seismos.py")
    args = ap.parse_args()
    if args.ppm:
        plot_ppm(args.ppm)
    if args.seismos:
        plot_seismos(args.seismos)
    if not (args.ppm or args.seismos):
        ap.error("give --ppm and/or --seismos")


if __name__ == "__main__":
    main()

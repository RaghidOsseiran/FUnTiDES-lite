#!/usr/bin/env python3
"""Figures du rapport : formats ad hoc, statistiques ad hoc contre in situ, slices et compression avec perte.

Lit uniquement les données versionnées de mesures/holtzman/ (runs.csv des
campagnes et CSV de l'étude d'impact) ; aucune valeur n'est recopiée à la main.
Chaque barre est la médiane des répétitions, la barre d'erreur va du minimum au
maximum. Les PDF sont écrits dans --out puis copiés dans figure/plots/ du rapport.

  python scripts/figures/fig_rapport.py                 # toutes les figures
  python scripts/figures/fig_rapport.py adhoc slices    # ou une partie : adhoc | slices | quant | stats

Figures produites :
  adhoc_1_formats.pdf          bench_adhoc_formats/{csv,csv-header,bin,bin-header}
  slices_1 ... slices_5        bench_SML (bin, slices) et bench_SML_bin_header_sync
  quant_3_ecriture_vs_brut.pdf bench_quant_SML et bench_quant_float32
  quant_5, quant_6             quant_impact/impact_worst.csv, impact_thresholds.csv
  quant_7_acces_hote.pdf       bench_quant_host_sizes
  stats_1, stats_2             adhoc_vs_insitu/{bench_cmp, bench_cmp_k, bench_cmp_L}
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "mesures" / "holtzman"

# palette Okabe-Ito, même style que scripts/figures/plot_mesures.py
GREY, VERM, ORANGE, BLUE = "#999999", "#D55E00", "#E69F00", "#0072B2"
GREEN, SKY, PINK, DARK = "#009E73", "#56B4E9", "#CC79A7", "#444444"
INK = "black"
plt.rcParams.update({
    "font.size": 10, "axes.titlesize": 10, "figure.titlesize": 10.5,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": "#e3e3e3", "grid.linewidth": 0.8,
    "axes.axisbelow": True, "legend.frameon": True, "legend.fontsize": 8.5,
    "legend.edgecolor": "#cccccc", "legend.framealpha": 0.95,
    "hatch.linewidth": 0.8, "errorbar.capsize": 3, "savefig.dpi": 200,
})
BAR = {"edgecolor": INK, "linewidth": 0.8}
ERR = {"ecolor": INK, "elinewidth": 1, "capsize": 3}
CONFIGS = ["S", "M", "L"]
ELEMS = {"S": 50, "M": 100, "L": 200}


def xlabels(nodes):
    return [f"{c} ({ELEMS[c]}³ éléments)\n{nodes[c] / 1e6:.1f} M nœuds" for c in CONFIGS]


def runs(campaign):
    df = pd.read_csv(DATA / campaign / "runs.csv")
    df = df[df["status"] == "ok"].copy()
    if "sync" in df:
        df = df[df["sync"].astype(str) != "True"]
    return df


def stat(df, cfg, variant, fn):
    """(médiane, min, max) de fn(ligne) sur les répétitions d'une variante."""
    sub = df[(df["config"] == cfg) & (df["variant"] == variant)]
    if sub.empty:
        raise ValueError(f"pas de run {cfg}/{variant}")
    v = sub.apply(fn, axis=1).astype(float)
    return v.median(), v.min(), v.max()


def bars(ax, x, width, vals, color, hatch=None, fill=True, label=None):
    med = np.array([v[0] for v in vals])
    err = np.array([[v[0] - v[1] for v in vals], [v[2] - v[0] for v in vals]])
    kw = dict(BAR, hatch=hatch, label=label)
    if fill:
        kw["color"] = color
    else:
        kw.update(color="white", edgecolor=color)
    ax.bar(x, med, width, yerr=err, error_kw=ERR, **kw)
    return med


def save(fig, out, name):
    fig.savefig(out / name, bbox_inches="tight")
    plt.close(fig)
    print("  ", out / name)


# fonctions par ligne de runs.csv
def snap_write(r):
    return r["snapshot_write_s"] / r["snapshot_count"]


def slice_write(r):
    return (r["slice_extract_s"] + r["slice_write_s"]) / r["slice_count"]


def step_after(r):
    return r["compute_after_output_s"] / r["compute_after_output_steps"]


def step_plain(r):
    return r["compute_s"] / r["compute_steps"]


def quant_out(r):
    return (r["quant_bounds_s"] + r["quant_encode_s"] + r["quant_write_s"]) / r["quant_count"]


# --------------------------------------------------------------------------- ad hoc
def fig_adhoc(out):
    fmts = [("csv", "CSV sans en-tête", VERM, None),
            ("csv-header", "CSV avec en-tête", VERM, "\\\\"),
            ("bin", "binaire sans en-tête (bin)", BLUE, None),
            ("bin-header", "binaire avec en-tête (bin-header)", BLUE, "\\\\")]
    data = {f: runs(f"bench_adhoc_formats/{f}") for f, *_ in fmts}
    nodes = {c: data["bin"].query("config == @c")["nodes"].iloc[0] for c in CONFIGS}
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.2))
    x, w = np.arange(3), 0.2
    for i, (f, lab, col, hat) in enumerate(fmts):
        d = data[f]
        vol = [stat(d, c, "snap", lambda r: (r["snapshot_bytes"] + r["header_bytes"]) / 1e6)
               for c in CONFIGS]
        bars(a1, x + (i - 1.5) * w, w, vol, col, hat, label=lab)
        hdr = [stat(d, c, "snap", lambda r: r["header_bytes"] / 1e6)[0] for c in CONFIGS]
        if max(hdr) > 0:  # part de headers.dat dans le volume (écrit une seule fois)
            a1.bar(x + (i - 1.5) * w, hdr, w, color="white", edgecolor=col,
                   linewidth=0.8, hatch="..", label="dont headers.dat" if f == "bin-header" else None)
        t = [stat(d, c, "snap", snap_write) for c in CONFIGS]
        bars(a2, x + (i - 1.5) * w, w, t, col, hat)
    a1.set_yscale("log")
    a1.set_ylabel("Mo écrits pour 15 sorties (log)")
    a1.set_title("Volume total des 15 snapshots, en-tête compris")
    a2.set_yscale("log")
    a2.set_ylabel("temps d'écriture par snapshot (s, log)")
    a2.set_title("Temps médian d'écriture d'un snapshot")
    for a in (a1, a2):
        a.set_xticks(x, xlabels(nodes))
    a1.legend(loc="upper left", fontsize=7.5)
    fig.tight_layout()
    save(fig, out, "adhoc_1_formats.pdf")


# --------------------------------------------------------------------------- slices
def fig_slices(out):
    b = runs("bench_SML")
    h = runs("bench_SML_bin_header_sync")
    nodes = {c: b.query("config == @c")["nodes"].iloc[0] for c in CONFIGS}
    x = np.arange(3)

    # 1. temps d'écriture d'une sortie
    fig, ax = plt.subplots(figsize=(7, 4.3))
    w = 0.26
    sb = [stat(b, c, "snap", snap_write) for c in CONFIGS]
    sh = [stat(h, c, "snap", snap_write) for c in CONFIGS]
    # les slices des deux campagnes (mêmes options) sont regroupées : 6 répétitions
    both = pd.concat([b[b["variant"] == "slice"], h[h["variant"] == "slice"]])
    sl = [stat(both, c, "slice", slice_write) for c in CONFIGS]
    mb = bars(ax, x - w, w, [tuple(1e3 * np.array(v)) for v in sb], VERM, "//", label="snapshot bin (16 o/nœud)")
    mh = bars(ax, x, w, [tuple(1e3 * np.array(v)) for v in sh], ORANGE, "\\\\", label="snapshot bin-header (4 o/nœud)")
    ms = bars(ax, x + w, w, [tuple(1e3 * np.array(v)) for v in sl], BLUE, label="slice z (4 o/nœud du plan)")
    for i in range(3):
        ax.text(x[i] - w, mb[i] * 1.12, f"×{mb[i] / ms[i]:.0f}", ha="center", fontsize=8)
        ax.text(x[i], mh[i] * 1.12, f"×{mh[i] / ms[i]:.0f}", ha="center", fontsize=8)
    ax.set_yscale("log")
    ax.set_ylabel("temps d'écriture par sortie (ms, échelle log)")
    ax.set_title("Écriture d'une sortie : snapshot complet contre slice z\n(×N = temps snapshot / temps slice)")
    ax.set_xticks(x, xlabels(nodes))
    ax.legend(loc="upper left")
    save(fig, out, "slices_1_temps_ecriture.pdf")

    # 2. volume par sortie et gain en volume
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10.5, 4))
    nn = np.array([nodes[c] for c in CONFIGS], float)
    vb = np.array([stat(b, c, "snap", lambda r: r["snapshot_bytes"] / r["snapshot_count"])[0] for c in CONFIGS]) / 1e6
    vh = np.array([stat(h, c, "snap", lambda r: r["snapshot_bytes"] / r["snapshot_count"])[0] for c in CONFIGS]) / 1e6
    vs = np.array([stat(b, c, "slice", lambda r: r["slice_bytes"] / r["slice_count"])[0] for c in CONFIGS]) / 1e6
    hd = np.array([stat(h, c, "snap", lambda r: r["header_bytes"])[0] for c in CONFIGS]) / 1e6
    a1.plot(nn, vb, "s-", color=VERM, label="snapshot bin (16 o/nœud)")
    a1.plot(nn, vh, "D-", color=ORANGE, label="snapshot bin-header (4 o/nœud)")
    a1.plot(nn, vs, "o-", color=BLUE, label="slice z (4 o/nœud du plan)")
    a1.plot(nn, hd, "+:", color=ORANGE, label="headers.dat (écrit une seule fois)")
    for i, c in enumerate(CONFIGS):
        a1.annotate(c, (nn[i], vb[i]), textcoords="offset points", xytext=(4, 5))
    a1.set_xscale("log")
    a1.set_yscale("log")
    a1.set_xlabel("nombre de nœuds du maillage")
    a1.set_ylabel("Mo écrits par sortie (log)")
    a1.set_title("Volume par sortie")
    a1.legend(fontsize=7.5)
    n = np.array([2 * ELEMS[c] + 1 for c in CONFIGS], float)
    a2.plot(n, vb / vs, "s", color=VERM, ms=9, label="mesuré : bin / slice")
    a2.plot(n, vh / vs, "D", color=ORANGE, ms=9, label="mesuré : bin-header / slice")
    nt = np.linspace(90, 440, 50)
    a2.plot(nt, 4 * nt, "--", color=VERM, lw=1, label="théorie 4n")
    a2.plot(nt, nt, "--", color=ORANGE, lw=1, label="théorie n")
    for i in range(3):
        a2.annotate(f"{vb[i] / vs[i]:.0f}", (n[i], vb[i] / vs[i]), textcoords="offset points", xytext=(8, -4), fontsize=8)
        a2.annotate(f"{vh[i] / vs[i]:.0f}", (n[i], vh[i] / vs[i]), textcoords="offset points", xytext=(8, -4), fontsize=8)
    a2.set_xlabel("n = nœuds par direction (2e + 1)")
    a2.set_ylabel("rapport de volume snapshot / slice")
    a2.set_title("Gain en volume d'une slice")
    a2.legend(fontsize=7.5)
    fig.tight_layout()
    save(fig, out, "slices_2_volume.pdf")

    # 3. pas de calcul qui suit une sortie
    fig, ax = plt.subplots(figsize=(7, 4.3))
    w = 0.2
    ms_ = lambda vals: [tuple(1e3 * np.array(v)) for v in vals]  # noqa: E731
    bars(ax, x - 1.5 * w, w, ms_([stat(b, c, "none", step_plain) for c in CONFIGS]), GREY, label="sans sortie")
    bars(ax, x - 0.5 * w, w, ms_([stat(b, c, "snap", step_after) for c in CONFIGS]), VERM, "//", label="snapshot bin (16 o/nœud)")
    bars(ax, x + 0.5 * w, w, ms_([stat(h, c, "snap", step_after) for c in CONFIGS]), ORANGE, "\\\\", label="snapshot bin-header (4 o/nœud)")
    bars(ax, x + 1.5 * w, w, ms_([stat(b, c, "slice", step_after) for c in CONFIGS]), BLUE, label="slice z (4 o/nœud du plan)")
    ax.set_yscale("log")
    ax.set_ylabel("durée du pas de calcul (ms, log)")
    ax.set_title("Pas de calcul qui suit une sortie\n(« sans sortie » = pas moyen d'un run sans écriture)")
    ax.set_xticks(x, xlabels(nodes))
    ax.legend(loc="upper left")
    save(fig, out, "slices_3_pas_apres_sortie.pdf")

    # 4. post-traitement par fichier, à froid et cache chaud
    fig, ax = plt.subplots(figsize=(8, 4.5))
    w = 0.13
    series = [(b, "snap", VERM, "//", "snapshot bin (16 o/nœud)"),
              (h, "snap", ORANGE, "\\\\", "snapshot bin-header (4 o/nœud)"),
              (b, "slice", BLUE, None, "slice z (4 o/nœud du plan)")]
    for i, (d, v, col, hat, lab) in enumerate(series):
        cold = [stat(d, c, v, lambda r: 1e3 * r["visu_pass1_total_s"] / r["visu_files"]) for c in CONFIGS]
        warm = [stat(d, c, v, lambda r: 1e3 * r["visu_warm_total_s"] / r["visu_files"]) for c in CONFIGS]
        pos = x + (2 * i - 2.5) * w
        bars(ax, pos, w, cold, col, hat, label=lab)
        bars(ax, pos + w, w, warm, col, "//", fill=False, label="passes 2-3 (cache chaud)" if i == 0 else None)
    ax.set_yscale("log")
    ax.set_ylabel("post-traitement par fichier (ms, log)\nlecture + coupe + statistiques")
    ax.set_title("Lecture dans le viewer : passe 1 (à froid, barres pleines)\ncontre passes 2-3 (cache chaud, barres blanches hachurées)")
    ax.set_xticks(x, xlabels(nodes))
    ax.legend(loc="upper left", ncol=2, fontsize=8)
    save(fig, out, "slices_4_lecture.pdf")

    # 5. chaîne complète : calcul + surcoût d'écriture + post-traitement
    fig, axs = plt.subplots(1, 3, figsize=(11, 4))
    for a, c in zip(axs, CONFIGS):
        for j, (d, v, col, hat, lab) in enumerate([(b, "snap", VERM, "//", "snapshot\nbin"),
                                                   (h, "snap", ORANGE, "\\\\", "snapshot\nbin-header"),
                                                   (b, "slice", BLUE, None, "slice z")]):
            base = stat(d, c, "none", lambda r: r["time_loop_s"])[0]
            loop = stat(d, c, v, lambda r: r["time_loop_s"])[0]
            post = stat(d, c, v, lambda r: r["visu_warm_total_s"])[0]
            a.bar(j, base, 0.6, color=GREY, **BAR, label="calcul (run sans sortie)" if j == 0 else None)
            a.bar(j, loop - base, 0.6, bottom=base, color=col, hatch=hat, **BAR)
            a.bar(j, post, 0.6, bottom=loop, color="white", edgecolor=col, hatch="..",
                  linewidth=0.8, label="post-traitement (viewer)" if j == 0 else None)
            tot = loop + post
            a.text(j, tot * 1.01, f"{tot:.3g} s", ha="center", va="bottom", fontsize=8)
        a.set_xticks(range(3), ["snapshot\nbin", "snapshot\nbin-header", "slice z"])
        a.set_title(f"{c} ({ELEMS[c]}³ éléments), {nodes[c] / 1e6:.1f} M nœuds")
        a.margins(y=0.12)
    axs[0].set_ylabel("temps (s)")
    axs[0].legend(fontsize=7.5)
    fig.suptitle("Chaîne complète : calcul + surcoût d'écriture (couleur de la variante) + post-traitement")
    fig.tight_layout()
    save(fig, out, "slices_5_bilan_chaine.pdf")


# --------------------------------------------------------------------------- quant
def fig_quant(out):
    q = runs("bench_quant_SML")
    f32 = runs("bench_quant_float32")
    nodes = {c: q.query("config == @c")["nodes"].iloc[0] for c in CONFIGS}
    x = np.arange(3)

    # 3. temps d'une sortie et surcoût sur la boucle
    series = [(q, "raw", ORANGE, "\\\\", True, "brut float32 (bin-header, avec headers.dat)"),
              (f32, "float32_gpu", GREY, "//", True, "brut float32 sans headers.dat (GPU)"),
              (q, "uint8_gpu", GREEN, None, True, "uint8 GPU"), (q, "uint8_host", GREEN, "//", False, "uint8 hôte"),
              (q, "uint12_gpu", SKY, "..", True, "uint12 GPU"), (q, "uint12_host", SKY, "//", False, "uint12 hôte"),
              (q, "uint16_gpu", PINK, "xx", True, "uint16 GPU"), (q, "uint16_host", PINK, "//", False, "uint16 hôte"),
              (q, "float16_gpu", DARK, "--", True, "float16 GPU"), (q, "float16_host", DARK, "//", False, "float16 hôte")]
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 7.5), sharex=True)
    w = 0.085
    for i, (d, v, col, hat, fill, lab) in enumerate(series):
        pos = x + (i - 4.5) * w
        fn = snap_write if v == "raw" else quant_out
        bars(a1, pos, w, [tuple(1e3 * np.array(stat(d, c, v, fn))) for c in CONFIGS], col, hat, fill, lab)
        ov = []
        for c in CONFIGS:
            base = stat(d, c, "none", lambda r: r["time_loop_s"])[0]
            ov.append(tuple(np.array(stat(d, c, v, lambda r: r["time_loop_s"])) - base))
        bars(a2, pos, w, ov, col, hat, fill)
    a1.set_yscale("log")
    a1.set_ylabel("ms par sortie (log)\nbornes + encodage + écriture")
    a1.set_title("Temps d'une sortie : snapshot quantifié contre snapshot brut float32")
    a1.legend(ncol=3, fontsize=7.5, loc="upper left")
    a2.set_yscale("log")
    a2.set_ylabel("surcoût sur la boucle (s, log)\n= boucle − boucle sans sortie")
    a2.set_title("Surcoût total des 15 sorties sur la boucle de calcul (inclut le pas qui suit une sortie)")
    a2.set_xticks(x, xlabels(nodes))
    fig.tight_layout()
    save(fig, out, "quant_3_ecriture_vs_brut.pdf")

    # 5. erreur selon le mode de bornes
    wst = pd.read_csv(DATA / "quant_impact" / "impact_worst.csv")
    wst = wst[(wst["snapshots"] == "steps>0") & (wst["family"] == "uint")]
    fig, axs = plt.subplots(1, 3, figsize=(13, 3.8), sharey=True)
    modes = [("snapshot", BLUE, "-", "min/max du snapshot"), ("symmetric", GREEN, "--", "±max|p| (symmetric)"),
             ("fixed", VERM, ":", "±A fixe (fixed)")]
    for a, c in zip(axs, CONFIGS):
        for m, col, ls, _ in modes:
            s = wst[(wst["config"] == c) & (wst["bounds"] == m)].sort_values("bits")
            a.plot(s["bits"], s["rmse"], ls, color=col, marker="o", ms=5)
            a.plot(s["bits"], s["maxerr"], ls, color=col, marker="s", ms=5, mfc="white")
        a.axhline(1e-2, color=INK, ls="--", lw=0.9)
        a.axhline(1e-3, color=INK, ls=":", lw=0.9)
        a.set_yscale("log")
        a.set_xlabel("bits par valeur (uint N)")
        a.set_title(f"{c} ({ELEMS[c]}³ éléments), {nodes[c] / 1e6:.1f} M nœuds")
    axs[0].set_ylabel("pire écart (pas > 0)")
    handles = [plt.Line2D([], [], color=col, ls=ls, label=lab) for _, col, ls, lab in modes]
    handles += [plt.Line2D([], [], color="grey", marker="o", ls="", label="RMSE / max|p|"),
                plt.Line2D([], [], color="grey", marker="s", mfc="white", ls="", label="erreur max / max|p|")]
    fig.legend(handles=handles, loc="lower center", ncol=5, fontsize=8, bbox_to_anchor=(0.5, -0.06))
    fig.suptitle("Erreur selon le mode de bornes (tirets : 1 %, pointillés : 0,1 %)")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    save(fig, out, "quant_5_modes_bornes.pdf")

    # 6. bits minimum pour un écart < 1 %
    th = pd.read_csv(DATA / "quant_impact" / "impact_thresholds.csv", dtype=str)
    th = th[th["snapshots"] == "steps>0"]
    rows = [("rmse", "RMSE / max|p|"), ("maxerr", "erreur max / max|p|"), ("mean", "moyenne"),
            ("q2", "médiane"), ("std", "écart-type (relatif)"), ("energy", "énergie (relative)"),
            ("front", "rayon du front d'onde (relatif)"), ("q1", "1er quartile"), ("q3", "3e quartile"),
            ("l_rmse", "plan z : RMSE / max|p|"), ("l_maxerr", "plan z : erreur max / max|p|"),
            ("l_mean", "plan z : moyenne"), ("l_std", "plan z : écart-type"), ("l_energy", "plan z : énergie")]
    cols = [(c, m) for c in CONFIGS for m in ("snapshot", "symmetric", "fixed")]
    txt = np.empty((len(rows), len(cols)), dtype=object)
    val = np.zeros((len(rows), len(cols)))
    for i, (key, _) in enumerate(rows):
        for j, (c, m) in enumerate(cols):
            s = th[(th["config"] == c) & (th["bounds"] == m) & (th["analysis"] == key)]["bits_1pct"].iloc[0]
            txt[i, j] = s
            val[i, j] = 2 if s.startswith("<=") else 18 if s.startswith(">") else float(s)
    fig, ax = plt.subplots(figsize=(10, 6.5))
    im = ax.imshow(val, cmap="Greys", vmin=0, vmax=20, aspect="auto", alpha=0.85)
    for i in range(len(rows)):
        for j in range(len(cols)):
            ax.text(j, i, "≤2" if txt[i, j].startswith("<=") else txt[i, j], ha="center", va="center",
                    fontsize=8, color="white" if val[i, j] >= 10 else INK)
    for k in (2.5, 5.5):
        ax.axvline(k, color=INK, lw=1.5)
    ax.set_xticks(range(len(cols)), [f"{c}\n{m}" for c, m in cols], fontsize=8)
    ax.set_yticks(range(len(rows)), [r[1] for r in rows])
    ax.grid(False)
    fig.colorbar(im, ax=ax, shrink=0.6, label="bits")
    ax.set_title("Bits minimum (uint N) pour un écart < 1 % sur toutes les sorties (pas > 0)\n"
                 "≤2 : déjà sous 1 % à 2 bits ; >16 : jamais sous 1 % jusqu'à 16 bits")
    save(fig, out, "quant_6_seuils_bits.pdf")

    # 7. accès hôte selon la taille du champ (uint8)
    hs = runs("bench_quant_host_sizes")
    sizes = sorted(hs["size"].unique())
    nn = np.array([hs.query("size == @s")["nodes"].iloc[0] for s in sizes], float)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10.5, 3.8))
    for where, col, mk in (("host", VERM, "s"), ("gpu", BLUE, "o")):
        sub = hs[hs["variant"] == f"uint8_{where}"]
        g = sub.groupby("size")
        bnd = (g.apply(lambda d: (d["quant_bounds_s"] / d["quant_count"]).median()) / nn * 1e9).values
        enc = (g.apply(lambda d: (d["quant_encode_s"] / d["quant_count"]).median()) / nn * 1e9).values
        lab = "hôte" if where == "host" else "GPU"
        a1.plot(nn * 4 / 1e6, bnd, mk + "-", color=col, label=f"bornes, {lab}")
        a1.plot(nn * 4 / 1e6, enc, mk + "--", color=col, mfc="white", label=f"encodage, {lab}")
        pen = g.apply(lambda d: (d["compute_after_output_s"] / d["compute_after_output_steps"]).median()).values
        a2.plot(nn * 4 / 1e6, pen * 1e3, mk + "-", color=col, label=f"pas après sortie, {lab}")
    none = hs[hs["variant"] == "none"].groupby("size").apply(
        lambda d: (d["compute_s"] / d["compute_steps"]).median()).values
    a2.plot(nn * 4 / 1e6, none * 1e3, "^:", color=GREY, label="pas normal (sans sortie)")
    for a in (a1, a2):
        a.set_xscale("log")
        a.set_xlabel("taille du champ de pression (Mo, float32)")
        for k, s in enumerate(sizes):
            a.axvline(nn[k] * 4 / 1e6, color="#dddddd", lw=0.6, zorder=0)
    a1.legend(fontsize=7.5, loc="center left", bbox_to_anchor=(0.0, 0.62))
    a2.legend(fontsize=7.5)
    a1.set_yscale("log")
    a1.set_ylabel("ns par valeur (log)")
    a1.set_title("Coût par valeur des bornes et de l'encodage (uint8)")
    a2.set_yscale("log")
    a2.set_ylabel("durée du pas (ms, log)")
    a2.set_title("Pas de calcul qui suit une sortie (uint8)")
    fig.tight_layout()
    save(fig, out, "quant_7_acces_hote.pdf")


# --------------------------------------------------------------------------- stats
STATS = DATA / "adhoc_vs_insitu"
# S : bench_cmp ; M : bench_cmp_k (K = 100) ; L : bench_cmp_L (5 répétitions, la
# campagne bench_cmp était perturbée en L : boucle sans sortie à 37 s, 39 % de dispersion)
STATS_SRC = {"S": "bench_cmp", "M": "bench_cmp_k", "L": "bench_cmp_L"}


def stats_runs(cfg):
    df = pd.read_csv(STATS / STATS_SRC[cfg] / "runs.csv")
    df = df[(df["status"] == "ok") & (df["config"] == cfg)]
    return df[(df["variant"] == "none") | (df["interval"] == 100)]


def fig_stats(out):
    nodes = {c: stats_runs(c)["nodes"].iloc[0] for c in CONFIGS}
    series = [("snap", lambda r: r["snapshot_write_s"] / r["snapshot_count"], VERM, "//", True, "ad hoc : écriture"),
              ("snap", lambda r: r["post_read_pass1_s"] / r["post_files"], ORANGE, "//", True, "ad hoc : relecture à froid"),
              ("snap", lambda r: r["post_stats_per_snap_s"], GREY, None, True, "ad hoc : min/max/moyenne (Python)"),
              ("snap", lambda r: r["post_quart_per_snap_s"], GREY, "xx", True, "ad hoc : quartiles (Python)"),
              ("stats", lambda r: r["insitu_per_analysis_s"], BLUE, None, True, "in situ : min/max/moyenne (GPU)"),
              ("quart", lambda r: r["insitu_per_analysis_s"], BLUE, "xx", True, "in situ : quartiles (GPU)")]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    x, w = np.arange(3), 0.13
    for i, (v, fn, col, hat, fill, lab) in enumerate(series):
        vals = [tuple(1e3 * np.array(stat(stats_runs(c), c, v, fn))) for c in CONFIGS]
        bars(ax, x + (i - 2.5) * w, w, vals, col, hat, fill, lab)
    ax.set_yscale("log")
    ax.set_ylabel("temps par snapshot analysé (ms, log)")
    ax.set_title("Statistiques d'un snapshot : coût du workflow ad hoc contre calcul in situ\n"
                 "(une analyse tous les 100 pas)")
    ax.set_xticks(x, xlabels(nodes))
    ax.legend(ncol=2, fontsize=7.5, loc="upper left")
    save(fig, out, "stats_1_cout_par_snapshot.pdf")

    pr = pd.read_csv(STATS / "bench_cmp_k" / "precision.csv").sort_values("interval")
    fig, ax = plt.subplots(figsize=(6.5, 3.8))
    ax.plot(pr["interval"], 100 * pr["max_abs_err_vs_truth"], "s-", color=VERM,
            label="max |p| sur la simulation (réf. : in situ à chaque pas)")
    ax.plot(pr["interval"], 100 * pr["time_mean_var_rel_err"].replace(0, np.nan), "o-", color=BLUE,
            label="moyenne temporelle de la variance (réf. : K = 10)")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xticks(pr["interval"], [str(k) for k in pr["interval"]])
    ax.set_xlabel("intervalle K entre deux snapshots (pas)")
    ax.set_ylabel("erreur relative (%, log)")
    ax.set_title("Granularité temporelle : erreur des analyses ad hoc (M)")
    ax.legend(fontsize=7.5)
    save(fig, out, "stats_2_granularite.pdf")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("parts", nargs="*", default=["adhoc", "slices", "quant", "stats"], choices=["adhoc", "slices", "quant", "stats"])
    p.add_argument("--out", type=Path, default=DATA / "figures_rapport")
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    for part in a.parts:
        print(part)
        {"adhoc": fig_adhoc, "slices": fig_slices, "quant": fig_quant, "stats": fig_stats}[part](a.out)


if __name__ == "__main__":
    main()

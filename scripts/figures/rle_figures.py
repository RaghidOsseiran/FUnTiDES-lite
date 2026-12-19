#!/usr/bin/env python3
"""Figures de la section 4.3 (compression sans perte), à partir de summary.csv
produit par scripts/rle_bench.sh (rle_summary.py).

Usage : python3 make_rle_figs.py summary.csv [outdir] [--where gpu|host] [--titres]

Choix graphiques (pour un rapport) :
  - aucune hachure ; une seule teinte (bleu) pour les trois étapes, du clair au foncé
    dans l'ordre du traitement : quantification seule < RLE < différences + RLE ;
    la même couleur désigne la même étape dans toutes les figures ;
  - tailles de maillage (S < M < L) en gris, du clair au foncé ;
  - quadrillage horizontal très discret, pas de cadre, pas de graduations ;
  - pas de titre dans l'image par défaut (il va dans la légende LaTeX) ;
  - sorties PDF (vectoriel, polices embarquées) et PNG.
Les barres d'erreur donnent le min et le max des répétitions ; la barre est la médiane.
"""
import argparse
import csv
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter

ap = argparse.ArgumentParser()
ap.add_argument("csv", nargs="?", default="summary.csv")
ap.add_argument("outdir", nargs="?", default=".")
ap.add_argument("--where", default=None, help="gpu ou host (auto : gpu s'il y en a)")
ap.add_argument("--titres", action="store_true", help="ajoute un titre dans l'image")
args = ap.parse_args()

# ---------------------------------------------------------------------------- style
INK, INK2 = "#191919", "#666666"
GRID, AXIS = "#e7e7e7", "#c2c2c2"
STAGE = {"quant": "#84b9f3", "rle": "#257de0", "delta": "#0e3d7e"}  # rampe bleue (ordinale)
STAGE_LABEL = {"quant": "Quantification seule", "rle": "RLE", "delta": "Différences + RLE"}
SIZE_GRAY = {"S": "#a6a6a6", "M": "#6b6b6b", "L": "#262626"}       # rampe grise (ordinale)

mpl.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Helvetica Neue", "Helvetica", "Arial", "Liberation Sans", "DejaVu Sans"],
    "font.size": 9.5,
    "text.color": INK,
    "axes.labelcolor": INK2,
    "axes.edgecolor": AXIS,
    "axes.linewidth": 0.8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.spines.left": False,
    "axes.grid": True,
    "axes.grid.axis": "y",
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "axes.axisbelow": True,
    "xtick.color": INK2,
    "ytick.color": INK2,
    "xtick.major.size": 0,
    "ytick.major.size": 0,
    "xtick.major.pad": 6,
    "legend.frameon": False,
    "pdf.fonttype": 42,
    "savefig.dpi": 200,
})

OUT = Path(args.outdir)
OUT.mkdir(parents=True, exist_ok=True)
rows = list(csv.DictReader(open(args.csv)))
nan = float("nan")


def fr(v, d=2):
    """Nombre au format français (virgule décimale)."""
    return f"{v:.{d}f}".replace(".", ",") if v == v else "–"


def g(size, cfg, k):
    for r in rows:
        if r["size"] == size and r["config"] == cfg:
            v = r[k]
            return float(v) if v not in ("", "nan") else nan
    return nan


SIZES = [s for s in ("S", "M", "L") if any(r["size"] == s for r in rows)]
WHERE = args.where or ("gpu" if any(r["config"].endswith("-gpu") for r in rows) else "host")
KINDS = [k for k in ("uint8", "uint12", "uint16", "float16")
         if any(r["config"] == f"rle-{k}-{WHERE}" for r in rows)]
NODES = {s: int(g(s, "none", "nodes")) for s in SIZES}
SIZE_TITLE = {s: f"{s} ({fr(NODES[s] / 1e6, 2 if NODES[s] < 1e6 else 1)} M nœuds)" for s in SIZES}
CONFIG_NOTE = f"bornes symmetric, {WHERE.upper() if WHERE == 'gpu' else 'CPU'}"


def cfg(stage, kind):
    return f"{stage}-{kind}-{WHERE}"


def finish(fig, name, title=None):
    if title and args.titres:
        fig.suptitle(title, fontsize=10.5, color=INK, y=1.0, x=0.01, ha="left")
    for ext in ("pdf", "png"):
        fig.savefig(OUT / f"{name}.{ext}", bbox_inches="tight")
    plt.close(fig)


def legend_top(fig, handles, labels, ncol):
    fig.legend(handles, labels, loc="upper center", ncol=ncol, bbox_to_anchor=(0.5, 1.02),
               handlelength=1.0, handleheight=1.0, columnspacing=1.8, fontsize=9, labelcolor=INK2)


def tidy(ax):
    ax.axhline(0, color=AXIS, lw=0.9, zorder=2)
    ax.margins(x=0.04)
    ax.yaxis.set_major_formatter(
        FuncFormatter(lambda v, _: f"{v:g}".replace(".", ",").replace("-", "\u2212")))


# ---------------------------------------------------------------------------
# Figure A : surcoût sur la boucle, un panneau par taille
# ---------------------------------------------------------------------------
fig, axes = plt.subplots(1, len(SIZES), figsize=(3.9 * len(SIZES), 3.5))
axes = np.atleast_1d(axes)
x = np.arange(len(KINDS))
W, GAP = 0.25, 0.03
stages = ["quant", "rle", "delta"]
for ax, size in zip(axes, SIZES):
    base = g(size, "none", "loop_med_s")
    for i, st in enumerate(stages):
        med = np.array([100 * (g(size, cfg(st, k), "loop_med_s") - base) / base for k in KINDS])
        lo = np.array([100 * (g(size, cfg(st, k), "loop_min_s") - base) / base for k in KINDS])
        hi = np.array([100 * (g(size, cfg(st, k), "loop_max_s") - base) / base for k in KINDS])
        err = np.vstack([np.clip(med - lo, 0, None), np.clip(hi - med, 0, None)])
        pos = x + (i - 1) * (W + GAP)
        ax.bar(pos, med, width=W, color=STAGE[st], linewidth=0, zorder=3)
        ax.errorbar(pos, med, yerr=err, fmt="none", ecolor=INK2, elinewidth=0.8,
                    capsize=1.8, capthick=0.8, zorder=4)
    ax.set_xticks(x)
    ax.set_xticklabels(KINDS)
    ax.set_title(SIZE_TITLE[size], loc="left", fontsize=9.5, color=INK, pad=8)
    tidy(ax)
axes[0].set_ylabel("Surcoût sur la boucle (%)")
legend_top(fig, [Patch(color=STAGE[s]) for s in stages], [STAGE_LABEL[s] for s in stages], 3)
fig.tight_layout(rect=[0, 0, 1, 0.92])
finish(fig, "fig_rle_surcout_boucle",
       f"Surcoût des sorties sur la boucle de calcul ({CONFIG_NOTE})")

# ---------------------------------------------------------------------------
# Figure B : taux de compression après RLE (par rapport au float32 brut)
# ---------------------------------------------------------------------------
fig, ax = plt.subplots(figsize=(6.4, 3.6))
x = np.arange(len(KINDS))
W, GAP = 0.25, 0.03
top = 0
for i, size in enumerate(SIZES):
    vals = np.array([g(size, cfg("rle", k), "ratio_vs_f32") for k in KINDS])
    pos = x + (i - (len(SIZES) - 1) / 2) * (W + GAP)
    ax.bar(pos, vals, width=W, color=SIZE_GRAY[size], linewidth=0, zorder=3)
    for xi, v in zip(pos, vals):
        if v == v:
            ax.annotate(fr(v), (xi, v), xytext=(0, 2.5), textcoords="offset points",
                        ha="center", va="bottom", fontsize=7.5, color=INK)
            top = max(top, v)
ax.set_ylim(0, top * 1.12)
ax.set_xticks(x)
ax.set_xticklabels(KINDS)
ax.set_ylabel("Taux de compression (× float32 brut)")
tidy(ax)
ax.legend([Patch(color=SIZE_GRAY[s]) for s in SIZES], [SIZE_TITLE[s] for s in SIZES],
          ncol=len(SIZES), loc="lower left", bbox_to_anchor=(0, 1.0), fontsize=9,
          handlelength=1.0, handleheight=1.0, columnspacing=1.6, labelcolor=INK2)
fig.tight_layout()
finish(fig, "fig_rle_taux_vs_taille",
       f"Taux de compression après RLE, par rapport au float32 brut ({CONFIG_NOTE})")

# ---------------------------------------------------------------------------
# Figure C1 : RLE seul / différences + RLE, gain par rapport à la quantification seule
# ---------------------------------------------------------------------------
fig, axes = plt.subplots(1, len(SIZES), figsize=(3.9 * len(SIZES), 3.4), sharey=True)
axes = np.atleast_1d(axes)
x = np.arange(len(KINDS))
W, GAP = 0.34, 0.03
top = 0
for ax, size in zip(axes, SIZES):
    for i, st in enumerate(("rle", "delta")):
        vals = np.array([g(size, cfg(st, k), "gain_vs_quant") for k in KINDS])
        pos = x + (i - 0.5) * (W + GAP)
        ax.bar(pos, vals, width=W, color=STAGE[st], linewidth=0, zorder=3)
        for xi, v in zip(pos, vals):
            if v == v:
                ax.annotate(fr(v), (xi, v), xytext=(0, 2.5), textcoords="offset points",
                            ha="center", va="bottom", fontsize=7.5, color=INK)
                top = max(top, v)
    ax.set_xticks(x)
    ax.set_xticklabels(KINDS)
    ax.set_title(SIZE_TITLE[size], loc="left", fontsize=9.5, color=INK, pad=8)
    tidy(ax)
axes[0].set_ylim(0, top * 1.12)
axes[0].set_ylabel("Gain vs quantification seule\n(octets quantifiés / octets compressés)")
legend_top(fig, [Patch(color=STAGE[s]) for s in ("rle", "delta")],
           [STAGE_LABEL[s] for s in ("rle", "delta")], 2)
fig.tight_layout(rect=[0, 0, 1, 0.91])
finish(fig, "fig_rle_delta_gain",
       f"RLE seul contre différences + RLE : gain en octets ({CONFIG_NOTE})")

# ---------------------------------------------------------------------------
# Figure C2 : surcoût de calcul de la passe de différences (plus grande taille)
# ---------------------------------------------------------------------------
big = SIZES[-1]
ratio = np.array([g(big, cfg("delta", k), "rle_s") / g(big, cfg("rle", k), "rle_s") for k in KINDS])
fig, ax = plt.subplots(figsize=(4.6, 3.4))
x = np.arange(len(KINDS))
ax.bar(x, ratio, width=0.42, color=STAGE["delta"], linewidth=0, zorder=3)
ax.axhline(1, color=INK2, lw=1.2, ls=(0, (6, 4)), zorder=4)   # référence : même coût que le RLE seul
ax.text(1.015, 1, "= RLE seul", transform=ax.get_yaxis_transform(), ha="left", va="center",
        fontsize=8, color=INK2, clip_on=False)
for xi, v in zip(x, ratio):
    if v == v:
        ax.annotate(f"×{fr(v)}", (xi, v), xytext=(0, 2.5), textcoords="offset points",
                    ha="center", va="bottom", fontsize=8.5, color=INK)
ax.set_ylim(0, np.nanmax(ratio) * 1.15)
ax.set_xticks(x)
ax.set_xticklabels(KINDS)
ax.set_ylabel("Temps de l'étape sans perte\n(différences + RLE / RLE seul)")
tidy(ax)
ax.set_title(f"Taille {SIZE_TITLE[big]}", loc="left", fontsize=9.5, color=INK, pad=8)
fig.tight_layout()
finish(fig, "fig_rle_delta_cout", f"Surcoût de la passe de différences ({CONFIG_NOTE})")

print("figures écrites dans", OUT)
#!/usr/bin/env python3
"""Planche d'exemples PPM : une colonne par normalisation, une ligne par instant.

Style aligné sur les figures du rapport commun (rapport_insitu.pdf) : titres
courts centrés, axes en km, barre de couleur commune, bornes dans chaque image.

Entrée : des dossiers produits par semproxy --use-ppm --ppm-norm <mode>.
Exemple (run S, une image tous les 100 pas) :
  for m in local running fixed; do
    semproxy --ex 50 --ey 50 --ez 50 --timemax 1.4 --use-ppm --ppm-interval 100 \
             --ppm-norm $m $( [ $m = fixed ] && echo --ppm-vmax 0.15 ) --ppm-folder runs/$m/ppm
  done
  python scripts/bench/figures/figure_normalisations.py --out rapport/figures/ppm_normalisations.png \
      local=runs/local/ppm running=runs/running/ppm fixed=runs/fixed/ppm --steps 600 1300
"""
import argparse
import csv
from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import Normalize  # noqa: E402

INK = "black"
plt.rcParams.update({
    "font.size": 10, "axes.titlesize": 10, "axes.titleweight": "normal",
    "figure.titlesize": 10.5, "figure.titleweight": "normal",
    "axes.edgecolor": INK, "axes.labelcolor": INK, "text.color": INK,
    "xtick.color": INK, "ytick.color": INK, "axes.linewidth": 0.8,
    "figure.dpi": 100, "savefig.dpi": 200,
})

# sous-titre de chaque colonne : comment la borne est choisie
MODE = {"local": "bornes de l'image", "running": "max |p| vu jusque-là", "fixed": "bornes fixées"}


def read_ppm(path):
    data = Path(path).read_bytes()
    tokens, i = [], 0
    while len(tokens) < 4:  # magic, largeur, hauteur, maxval (commentaires # ignorés)
        while data[i:i + 1].isspace():
            i += 1
        if data[i:i + 1] == b"#":
            i = data.index(b"\n", i) + 1
            continue
        j = i
        while not data[j:j + 1].isspace():
            j += 1
        tokens.append(data[i:j].decode())
        i = j
    i += 1
    magic, w, h = tokens[0], int(tokens[1]), int(tokens[2])
    if magic == "P6":
        return np.frombuffer(data, np.uint8, 3 * w * h, i).reshape(h, w, 3)
    return np.array(data[i:].split(), dtype=np.uint8).reshape(h, w, 3)


def fr(v, fmt):
    return format(v, fmt).replace(".", ",")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", help="nom=dossier_ppm")
    ap.add_argument("--steps", nargs="+", type=int, default=[600, 1300])
    ap.add_argument("--size-km", type=float, default=2.0, help="côté du domaine (km), pour les axes")
    ap.add_argument("--colormap", default="coolwarm", help="palette de semproxy (--ppm-colormap)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    runs = [r.split("=", 1) for r in a.runs]
    nr, nc = len(a.steps), len(runs)
    fig, axes = plt.subplots(nr, nc, figsize=(2.35 * nc + 0.9, 2.45 * nr + 0.5), squeeze=False,
                             sharex=True, sharey=True, layout="constrained")
    ext = (0, a.size_km, 0, a.size_km)
    for c, (name, folder) in enumerate(runs):
        index = {int(r["step"]): r for r in csv.DictReader(open(Path(folder) / "ppm-index.csv"))}
        for r, step in enumerate(a.steps):
            row = index[step]
            ax = axes[r][c]
            ax.imshow(read_ppm(Path(folder) / row["file"]), interpolation="nearest", extent=ext)
            ax.set_xticks(np.linspace(0, a.size_km, 3))
            ax.set_yticks(np.linspace(0, a.size_km, 3))
            ax.tick_params(labelsize=8.5, length=3)
            ax.text(0.03, 0.97, f"±{fr(float(row['vmax']), '.2g')}", transform=ax.transAxes,
                    ha="left", va="top", fontsize=8.5,
                    bbox={"boxstyle": "round,pad=0.2", "fc": "white", "ec": "#cccccc", "lw": 0.6})
            if r == 0:
                ax.set_title(f"{name}\n({MODE.get(name, name)})")
            if c == 0:
                ax.set_ylabel(f"t = {fr(float(row['time']), '.1f')} s\n\ny (km)")
            if r == nr - 1:
                ax.set_xlabel("x (km)")
    for ax in axes[:-1].flat:
        ax.tick_params(labelbottom=False)
    sm = plt.cm.ScalarMappable(Normalize(-1, 1), cmap=a.colormap)
    cb = fig.colorbar(sm, ax=axes, shrink=0.75, aspect=30, pad=0.02)
    cb.set_ticks([-1, 0, 1], labels=["−borne", "0", "+borne"])
    cb.ax.tick_params(labelsize=8.5)
    cb.set_label("pression")
    cb.outline.set_linewidth(0.8)
    fig.suptitle("Même simulation, trois normalisations de l'échelle de couleur\n"
                 "(S, plan XY passant par la source)")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out)
    print("écrit", a.out)


if __name__ == "__main__":
    main()

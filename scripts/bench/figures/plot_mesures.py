#!/usr/bin/env python3
"""Figures des mesures PPM et sismogrammes, pour le rapport.

Lit les summary.csv / runs.csv / granularity.csv écrits par bench_ppm.py et
bench_seismos.py (rien à relancer) et écrit les figures PNG dans
<dossier de mesures>/figures/. Style aligné sur les figures du rapport commun
(rapport_insitu.pdf) : palette Okabe-Ito, barres bordées de noir, hachures
pour distinguer les variantes, légende encadrée, titre court centré ; les
explications vont dans la légende LaTeX. Valeurs = médianes des répétitions ;
barres d'erreur, quand il y en a = [min, max].

  python scripts/bench/figures/plot_mesures.py --ppm mesures/holtzman/bench_ppm --seismos mesures/holtzman/bench_seismos
"""

import argparse
import csv
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter, NullLocator  # noqa: E402

# palette du rapport (Okabe-Ito) : gris = calcul / référence, vermillon = écriture
GREY, VERM, ORANGE, BLUE = "#999999", "#D55E00", "#E69F00", "#0072B2"
GREEN, SKY, PINK, DARK = "#009E73", "#56B4E9", "#CC79A7", "#444444"
INK = "black"
SIZE_NAME = {50: "S", 100: "M", 200: "L"}
DT = 0.001  # pas de temps des mesures (bench_common.REFERENCE)
CALC = ["extract", "minmax", "render", "transfer", "encode"]

plt.rcParams.update({
    "font.size": 10, "axes.titlesize": 10, "axes.titleweight": "normal",
    "figure.titlesize": 10.5, "figure.titleweight": "normal",
    "axes.edgecolor": INK, "axes.labelcolor": INK, "text.color": INK,
    "xtick.color": INK, "ytick.color": INK,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": "#e3e3e3", "grid.linewidth": 0.8,
    "axes.axisbelow": True,
    "legend.frameon": True, "legend.fontsize": 8.5, "legend.edgecolor": "#cccccc",
    "legend.framealpha": 0.95, "legend.fancybox": True,
    "hatch.linewidth": 0.8, "errorbar.capsize": 3,
    "figure.dpi": 100, "savefig.dpi": 200,
})
BAR = {"edgecolor": INK, "linewidth": 0.8}
ERR = {"ecolor": INK, "elinewidth": 1, "capsize": 3}
LABEL = {"fontsize": 8, "color": INK}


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


def size_label(r):
    if isinstance(r.get("config"), str):
        return r["config"]
    return SIZE_NAME.get(int(r["size"]), str(int(r["size"])))


def size_full(r, sep=", "):
    """'S (50³ éléments), 1.0 M nœuds', comme dans le rapport."""
    n = int(r["size"])
    nn = r.get("nodes") or (2 * n + 1) ** 3
    return f"{size_label(r)} ({n}³ éléments){sep}{nn / 1e6:.1f} M nœuds"


def g(r, key):
    return r.get(key) or 0.0


def fr(txt):
    return txt.replace(".", ",")


def dur(s):
    """Durée lisible : 0.0123 -> '12,3 ms'."""
    if s >= 1:
        txt = f"{s:.2f} s"
    elif s >= 1e-3:
        txt = f"{s * 1e3:.3g} ms"
    else:
        txt = f"{s * 1e6:.3g} µs"
    return fr(txt)


def size_bytes(b):
    return fr(f"{b / 1e6:.3g} Mo" if b >= 1e6 else f"{b / 1e3:.3g} ko")


def save(fig, path):
    fig.savefig(path)
    plt.close(fig)
    print("écrit", path)


def stacked(ax, x, parts, width, horizontal=False):
    """parts = [(valeurs, couleur, hachure, nom)] empilés ; renvoie les totaux."""
    base = [0.0] * len(x)
    for vals, color, hatch, name in parts:
        if horizontal:
            ax.barh(x, vals, width, left=base, color=color, hatch=hatch, label=name, **BAR)
        else:
            ax.bar(x, vals, width, bottom=base, color=color, hatch=hatch, label=name, **BAR)
        base = [b + v for b, v in zip(base, vals)]
    return base


def legend_below(fig, ax, ncol):
    h, l = ax.get_legend_handles_labels()
    keep = [(hh, ll) for hh, ll in zip(h, l) if ll and not ll.startswith("_")]
    fig.legend([k[0] for k in keep], [k[1] for k in keep], loc="outside lower center", ncol=ncol)


# ----------------------------------------------------------------------------
# PPM
# ----------------------------------------------------------------------------
def find(rows, size, case, sync=False):
    for r in rows:
        if size_label(r) == size and r["case"] == case and bool(r["sync"]) == sync:
            return r
    return None


def ppm_cost_per_image(rows, sizes, out):
    """1. Où part le temps d'une image ? Calcul vs écriture du fichier.

    Légende possible : l'écriture du fichier fait 86 à 97 % du temps ; construire
    l'image (même sur l'hôte) est négligeable.
    """
    cases = [("gpu_p6", "GPU, P6 (binaire)"), ("host_p6", "hôte, P6"), ("gpu_p3", "GPU, P3 (texte)")]
    fig, axes = plt.subplots(1, len(sizes), figsize=(4 * len(sizes), 3.1), squeeze=False,
                             layout="constrained")
    for ax, size in zip(axes[0], sizes):
        sel = [(find(rows, size, c), name) for c, name in cases]
        sel = [(r, name) for r, name in sel if r]
        y = list(range(len(sel)))[::-1]
        calc = [sum(g(r, f"per_image_{p}_median") for p in CALC) * 1e3 for r, _ in sel]
        write = [(g(r, "per_image_write_median") + g(r, "per_image_fsync_median")) * 1e3 for r, _ in sel]
        tot = stacked(ax, y, [(calc, GREY, "", "calcul de l'image (extraction, min/max, rendu, "
                                                "transfert, encodage)"),
                              (write, VERM, "//", "écriture du fichier")], 0.6, horizontal=True)
        for yi, t, w in zip(y, tot, write):
            ax.text(t, yi, fr(f" {t:.1f} ms\n ({100 * w / t:.0f} % écriture)"), va="center", **LABEL)
        ax.set_yticks(y, [name for _, name in sel])
        ax.set_xlim(0, max(tot) * 1.6)
        ax.set_xlabel("temps par image (ms)")
        ax.set_title(size_full(sel[0][0]))
        ax.grid(axis="y", visible=False)
    for ax in axes[0][1:]:
        ax.tick_params(labelleft=False)
    fig.suptitle("Temps d'une image in situ : calcul de l'image et écriture du fichier\n"
                 "(médiane par image, sans fsync)")
    legend_below(fig, axes[0][0], 2)
    save(fig, out / "ppm_1_temps_par_image.png")


def ppm_overhead(rows, sizes, out):
    """2. De combien l'image ralentit-elle la simulation ?

    Légende possible : le calcul croît comme N³ et une image comme N² : le surcoût
    relatif baisse quand le maillage grossit (L : moins de 2 %).
    """
    cases = [("gpu_p6", "image P6 (3 o/pixel)", GREEN, ""), ("gpu_p3", "image P3 (texte)", PINK, "\\\\"),
             ("slice", "slice brute (4 o/nœud du plan)", BLUE, "")]
    fig, ax = plt.subplots(figsize=(6.4, 4.2), layout="constrained")
    x = list(range(len(sizes)))
    w = 0.26
    top = 0
    for i, (case, name, color, hatch) in enumerate(cases):
        sel = [find(rows, s, case) for s in sizes]
        if not all(sel):
            continue
        base = [g(r, "loop_median") - g(r, "overhead_median") for r in sel]
        pct = [100 * g(r, "overhead_median") / b for r, b in zip(sel, base)]
        lo = [max(p - 100 * g(r, "overhead_min") / b, 0) for p, r, b in zip(pct, sel, base)]
        hi = [max(100 * g(r, "overhead_max") / b - p, 0) for p, r, b in zip(pct, sel, base)]
        xs = [xi + (i - 1) * w for xi in x]
        ax.bar(xs, pct, w, yerr=[lo, hi], color=color, hatch=hatch, label=name, error_kw=ERR, **BAR)
        for xi, p, h in zip(xs, pct, hi):
            ax.text(xi, p + h, fr(f"{p:.1f}"), ha="center", va="bottom", **LABEL)
        top = max(top, max(p + h for p, h in zip(pct, hi)))
    ax.set_xticks(x, [size_full(find(rows, s, "baseline"), "\n") for s in sizes])
    ax.set_ylim(0, top * 1.35)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g} %"))
    ax.set_ylabel("surcoût sur la boucle\n(% du temps sans sortie)")
    ax.legend(loc="upper right")
    ax.set_title("Surcoût des sorties sur la boucle en temps\n"
                 "(15 sorties sur 1500 pas, sans fsync)")
    save(fig, out / "ppm_2_surcout_boucle.png")


def ppm_device_plane(rows, sizes, out):
    """3. GPU ou hôte, plan XY ou YZ.

    Légende possible : sur l'hôte, le plan YZ lit des nœuds dispersés en mémoire :
    beaucoup de pages de mémoire unifiée migrent vers l'hôte, puis reviennent sur
    le GPU au pas suivant (×1 = aucun effet).
    """
    cases = [("gpu_p6", "GPU, plan XY", GREEN, ""), ("gpu_p6_yz", "GPU, plan YZ", GREEN, "//"),
             ("host_p6", "hôte, plan XY", ORANGE, ""), ("host_p6_yz", "hôte, plan YZ", ORANGE, "//")]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
    x = list(range(len(sizes)))
    w = 0.2
    for i, (case, name, color, hatch) in enumerate(cases):
        sel = [find(rows, s, case) for s in sizes]
        if not all(sel):
            continue
        xs = [xi + (i - 1.5) * w for xi in x]
        t = [g(r, "per_image_total_median") * 1e3 for r in sel]
        ratio = [g(r, "step_after_output_median") / g(r, "step_baseline_s") for r in sel]
        a1.bar(xs, t, w, color=color, hatch=hatch, label=name, **BAR)
        a2.bar(xs, ratio, w, color=color, hatch=hatch, label=name, **BAR)
        for xi, v in zip(xs, t):
            a1.text(xi, v, f"{v:.0f}" if v >= 10 else fr(f"{v:.1f}"), ha="center", va="bottom",
                    fontsize=7.5)
        for xi, v in zip(xs, ratio):
            a2.text(xi, v, fr(f"×{v:.1f}"), ha="center", va="bottom", fontsize=7.5)
    a1.set_ylabel("temps par image (ms)")
    a1.set_title("Coût d'une image")
    a1.legend(loc="upper left")
    a2.axhline(1, color=INK, lw=1, ls="--")
    a2.set_ylabel("pas qui suit une image\n/ pas sans sortie")
    a2.set_title("Effet sur le pas de calcul suivant (×1 = aucun effet)")
    for ax in (a1, a2):
        ax.set_xticks(x, [size_full(find(rows, s, "baseline"), "\n") for s in sizes])
        ax.set_ylim(top=ax.get_ylim()[1] * 1.08)
    fig.suptitle("Image construite sur le GPU ou sur l'hôte, plan XY ou YZ (sans fsync)")
    save(fig, out / "ppm_3_gpu_hote_plan.png")


def ppm_vs_adhoc(rows, sizes, out):
    """4. Une image par sortie : in situ ou slice + rendu après coup ?

    Légende possible : même plan, même intervalle, même image (écart ≤ 1/255
    vérifié). L'in situ fait le même travail dans la boucle, mais supprime toute
    l'étape d'après.
    """
    fig, axes = plt.subplots(1, len(sizes), figsize=(3.6 * len(sizes), 3.9), squeeze=False,
                             layout="constrained")
    for ax, size in zip(axes[0], sizes):
        ip, sl = find(rows, size, "gpu_p6"), find(rows, size, "slice")
        if not ip or not sl:
            continue
        loop_i = g(ip, "overhead_median") / ip["outputs"] * 1e3
        loop_s = g(sl, "overhead_median") / sl["outputs"] * 1e3
        rd, rn, wr = (g(sl, f"post_cold_{p}_per_image_median") * 1e3 for p in ("read", "render", "write"))
        tot = stacked(ax, [0, 1], [([loop_i, loop_s], GREY, "", "surcoût dans la boucle (par sortie)"),
                                   ([0, rd], VERM, "//", "lecture de la slice depuis le disque"),
                                   ([0, rn], ORANGE, "\\\\", "rendu en Python"),
                                   ([0, wr], BLUE, "", "écriture de l'image")], 0.55)
        for xi, t in enumerate(tot):
            ax.text(xi, t, fr(f"{t:.1f} ms") + (fr(f"\n×{t / tot[0]:.1f}") if xi else ""),
                    ha="center", va="bottom", **LABEL)
        ax.set_xticks([0, 1], [f"image in situ\n{ip['bytes_per_output'] / 1e3:.0f} ko écrits",
                               f"slice + rendu\n{sl['bytes_per_output'] / 1e3:.0f} ko écrits"])
        ax.set_ylim(0, max(tot) * 1.22)
        ax.set_title(size_full(ip))
        ax.grid(axis="x", visible=False)
    axes[0][0].set_ylabel("temps pour obtenir une image (ms)")
    fig.suptitle("Une image par sortie : in situ, ou slice écrite puis rendue après coup\n"
                 "(par sortie, sans fsync, slice relue depuis le disque)")
    legend_below(fig, axes[0][0], 4)
    save(fig, out / "ppm_4_insitu_vs_posttraitement.png")


def ppm_fsync(rows, sizes, out):
    """5. Que coûte la persistance (fsync) ?

    Légende possible : sur NFS, fermer le fichier envoie déjà les données au
    serveur : avec ou sans fsync, le temps total est presque le même. Il dépend
    surtout de la taille du fichier (P3 ≈ 4 × P6).
    """
    fig, axes = plt.subplots(1, len(sizes), figsize=(3.6 * len(sizes), 3.6), squeeze=False,
                             layout="constrained")
    bars = [("gpu_p6", False, "P6"), ("gpu_p6", True, "P6\n+ fsync"),
            ("gpu_p3", False, "P3"), ("gpu_p3", True, "P3\n+ fsync")]
    for ax, size in zip(axes[0], sizes):
        sel = [(find(rows, size, c, s), name) for c, s, name in bars]
        sel = [(r, n) for r, n in sel if r]
        x = list(range(len(sel)))
        tot = stacked(ax, x, [([g(r, "per_image_write_median") * 1e3 for r, _ in sel], VERM, "//",
                               "écriture + fermeture du fichier"),
                              ([g(r, "per_image_fsync_median") * 1e3 for r, _ in sel], DARK, "",
                               "fsync")], 0.6)
        for xi, t in zip(x, tot):
            ax.text(xi, t, fr(f"{t:.1f}"), ha="center", va="bottom", **LABEL)
        ax.set_xticks(x, [n for _, n in sel])
        ax.set_ylim(0, max(tot) * 1.15)
        ax.set_title(size_full(sel[0][0]))
        ax.grid(axis="x", visible=False)
    axes[0][0].set_ylabel("temps d'écriture par image (ms)")
    fig.suptitle("Persistance des images : écriture avec ou sans fsync (NFS)")
    legend_below(fig, axes[0][0], 2)
    save(fig, out / "ppm_5_fsync.png")


def plot_ppm(folder):
    rows = read(folder / "summary.csv")
    out = folder / "figures"
    out.mkdir(exist_ok=True)
    sizes = list(dict.fromkeys(size_label(r) for r in rows))
    ppm_cost_per_image(rows, sizes, out)
    ppm_overhead(rows, sizes, out)
    ppm_device_plane(rows, sizes, out)
    ppm_vs_adhoc(rows, sizes, out)
    ppm_fsync(rows, sizes, out)


# ----------------------------------------------------------------------------
# Sismogrammes
# ----------------------------------------------------------------------------
def seismos_workflow(rows, out):
    """1. Ad hoc ou in situ : coût total de l'analyse.

    Légende possible : sans l'enregistrement des récepteurs, commun aux deux
    (figure 3). Presque tout le coût ad hoc vient de l'écriture du CSV.
    """
    sets = [rs for rs in ("ref", "grid1000") if any(r["receivers"] == rs for r in rows)]
    fig, axes = plt.subplots(1, len(sets), figsize=(5.2 * len(sets), 4), squeeze=False,
                             layout="constrained")
    for ax, rs in zip(axes[0], sets):
        sel = [r for r in rows if r["receivers"] == rs and not r["sync"]]
        n = len(sel)
        xa = [2 * i for i in range(n)]
        xi = [2 * i + 0.8 for i in range(n)]
        parts = [("adhoc_write", VERM, "//", "écriture des fichiers"),
                 ("adhoc_read_cold", ORANGE, "\\\\", "relecture depuis le disque"),
                 ("adhoc_analysis_cold", BLUE, "", "calcul de l'analyse")]
        ta = stacked(ax, xa, [([g(r, f"{k}_median") * 1e3 for r in sel], c, h, name)
                              for k, c, h, name in parts], 0.7)
        ti = stacked(ax, xi, [([g(r, "insitu_write_median") * 1e3 for r in sel], VERM, "//", "_"),
                              ([g(r, "insitu_analysis_median") * 1e3 for r in sel], BLUE, "", "_")], 0.7)
        # étiquettes : médiane des totaux par run (comme summary.md), pas somme des médianes
        tot_a = [g(r, "adhoc_total_cold_median") for r in sel]
        tot_i = [g(r, "insitu_total_median") for r in sel]
        for x, t, v in zip(xa, ta, tot_a):
            ax.text(x, t, dur(v), ha="center", va="bottom", **LABEL)
        for x, t, v, a in zip(xi, ti, tot_i, tot_a):
            ax.text(x, t, f"{dur(v)}\n÷{a / v:.0f}", ha="center", va="bottom", **LABEL)
        ticks = sorted(zip(xa + xi, [f"{size_label(r)} ad hoc\n{size_bytes(r['adhoc_bytes'])}" for r in sel]
                           + [f"{size_label(r)} in situ\n{size_bytes(r['insitu_bytes'])}" for r in sel]))
        ax.set_xticks([t[0] for t in ticks], [t[1] for t in ticks], fontsize=8)
        ax.set_ylim(0, max(ta) * 1.2)
        ax.set_ylabel("temps par exécution (ms)")
        ax.set_title(f"{int(sel[0]['n_receivers'])} récepteurs")
        ax.grid(axis="x", visible=False)
    fig.suptitle("Analyse des sismogrammes : ad hoc (fichier puis Python) ou in situ (C++ dans la boucle)\n"
                 "(par exécution, sans fsync ; sous chaque barre, volume écrit)")
    legend_below(fig, axes[0][0], 3)
    save(fig, out / "seismos_1_adhoc_vs_insitu.png")


def seismos_analysis(rows, out):
    """2. À données égales, pandas ou C++ ?

    Légende possible : avec 19 récepteurs, pandas paie surtout son coût fixe, et
    la mesure in situ est proche du coût du chronomètre : la comparaison fiable
    est à 1000 récepteurs.
    """
    sel = [r for r in rows if not r["sync"]]
    sets = [rs for rs in ("ref", "grid1000") if any(r["receivers"] == rs for r in sel)]
    groups = [(m, rs) for m in ("stats", "peaks") for rs in sets]
    fig, ax = plt.subplots(figsize=(7, 4.2), layout="constrained")
    x = list(range(len(groups)))
    w = 0.36
    ad = []
    for j, (side, name, color, hatch) in enumerate([("adhoc", "pandas (ad hoc)", ORANGE, "\\\\"),
                                                    ("insitu", "C++ (in situ)", BLUE, "")]):
        vals = []
        for m, rs in groups:
            v = [r[f"{side}_{m}_per_value_median"] for r in sel
                 if r["receivers"] == rs and r.get(f"{side}_{m}_per_value_median")]
            vals.append(statistics.median(v) * 1e9 if v else 0)
        xs = [xi + (j - 0.5) * w for xi in x]
        ax.bar(xs, vals, w, color=color, hatch=hatch, label=name, **BAR)
        if side == "adhoc":
            ad = vals
        else:
            for xi, a, c in zip(xs, ad, vals):
                if c:
                    ax.text(xi, c, f"÷{a / c:.0f}", ha="center", va="bottom", **LABEL)
    names = {"stats": "statistiques", "peaks": "pic (max |p|, instant)"}
    nrcv = {rs: int(next(r["n_receivers"] for r in sel if r["receivers"] == rs)) for rs in sets}
    ax.set_xticks(x, [f"{names[m]}\n{nrcv[rs]} récepteurs" for m, rs in groups], fontsize=8.5)
    ax.set_ylabel("temps par valeur analysée (ns)")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper right")
    ax.set_title("Coût par valeur des statistiques (min, max, moyenne, variance) et du pic\n"
                 "(temps / (échantillons × récepteurs), données en mémoire, médiane sur S, M, L)")
    save(fig, out / "seismos_2_cout_par_analyse.png")


def seismos_recording(runs, out):
    """3. Ce que coûte l'enregistrement des récepteurs sur GPU.

    Légende possible : l'hôte lit le champ en mémoire unifiée à chaque pas : les
    pages migrent vers l'hôte, puis reviennent sur le GPU, ce qui ralentit aussi le
    calcul.
    """
    main = [r for r in runs if r["part"] == "compare" and r["case"] == "adhoc" and not r["sync"]]
    sizes = sorted({int(r["size"]) for r in main if r["receivers"] == "grid1000"})
    if not sizes:
        return
    fig, axes = plt.subplots(1, len(sizes), figsize=(3.9 * len(sizes), 3.8), squeeze=False,
                             layout="constrained")
    for ax, size in zip(axes[0], sizes):
        bars = []
        for rs in ("ref", "grid1000"):
            sel = [r for r in main if int(r["size"]) == size and r["receivers"] == rs]
            if sel:
                bars.append((int(sel[0]["n_receivers"]),
                             statistics.median(r["compute_s"] for r in sel),
                             statistics.median(r["seismo_record_s"] for r in sel), sel[0]))
        x = list(range(len(bars)))
        tot = stacked(ax, x, [([b[1] for b in bars], GREY, "", "pas du solveur"),
                              ([b[2] for b in bars], VERM, "//", "lecture des récepteurs à chaque pas")],
                      0.55)
        for xi, t in zip(x, tot):
            ax.text(xi, t, dur(t) + (fr(f"\n×{t / tot[0]:.1f}") if xi else ""),
                    ha="center", va="bottom", **LABEL)
        ax.set_xticks(x, [f"{b[0]} récepteurs" for b in bars])
        ax.set_ylim(0, max(tot) * 1.22)
        ax.set_title(size_full(bars[0][3]))
        ax.grid(axis="x", visible=False)
    axes[0][0].set_ylabel("temps de la boucle (s)")
    fig.suptitle("Boucle en temps selon le nombre de récepteurs\n"
                 "(exécutions ad hoc, identiques en in situ ; médianes)")
    legend_below(fig, axes[0][0], 2)
    save(fig, out / "seismos_3_enregistrement.png")


def seismos_granularity(g_rows, out):
    """4. In situ tous les k pas : que perd-on ?

    Légende possible : comparé à l'analyse à chaque pas (k = 1), pire récepteur.
    Sur la ligne pointillée, l'instant n'est faux que de la résolution de
    l'échantillonnage ; au-dessus, l'analyse a retenu un autre pic.
    """
    g_rows = [r for r in g_rows if r["interval"] > 1]
    if not g_rows:
        return
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
    ks = sorted({int(r["interval"]) for r in g_rows})
    styles = [(BLUE, "o", "-"), (VERM, "s", "--"), (GREEN, "^", ":"), (PINK, "D", "-.")]
    for size, (color, marker, ls) in zip(sorted({int(r["size"]) for r in g_rows}), styles):
        sel = sorted([r for r in g_rows if int(r["size"]) == size], key=lambda r: r["interval"])
        k = [r["interval"] for r in sel]
        name = size_full({"size": size})
        kw = {"color": color, "marker": marker, "ls": ls, "ms": 5, "lw": 1.5, "label": name}
        a1.plot(k, [100 * r["peak_abs_max_err_norm"] for r in sel], **kw)
        a2.plot(k, [1e3 * r["t_peak_max_abs_s"] for r in sel], **kw)
    a1.set_yscale("log")
    a1.axhline(1, color=INK, lw=0.8, ls="--")
    a1.text(ks[0], 1, " 1 %", va="bottom", fontsize=8)
    a1.yaxis.set_major_formatter(FuncFormatter(lambda v, _: fr(f"{v:g} %")))
    a1.set_ylabel("erreur max sur l'amplitude du pic\n(% du pic le plus fort)")
    a1.set_title("Amplitude du pic")
    a1.legend(loc="lower right")
    a2.plot(ks, [1e3 * k * DT / 2 for k in ks], color=INK, lw=0.8, ls=":", label="_")
    km = ks[len(ks) // 2]  # k = 20 pour la série complète
    a2.annotate("résolution k·dt/2", (km, 1e3 * km * DT / 2), xytext=(-4, 4),
                textcoords="offset points", ha="right", va="bottom", fontsize=8)
    a2.set_yscale("log")
    a2.yaxis.set_major_formatter(FuncFormatter(lambda v, _: fr(f"{v:g} ms")))
    a2.set_ylabel("erreur max sur l'instant du pic")
    a2.set_title("Instant du pic")
    for ax in (a1, a2):
        ax.set_xscale("log")
        ax.set_xticks(ks, [str(k) for k in ks])
        ax.xaxis.set_minor_locator(NullLocator())
        ax.set_xlabel("analyse in situ un pas sur k")
    fig.suptitle("Erreur de l'analyse in situ faite un pas sur k (référence : k = 1, pire récepteur)")
    save(fig, out / "seismos_4_granularite.png")


def plot_seismos(folder):
    rows = read(folder / "summary.csv")
    out = folder / "figures"
    out.mkdir(exist_ok=True)
    seismos_workflow(rows, out)
    seismos_analysis(rows, out)
    if (folder / "runs.csv").is_file():
        seismos_recording(read(folder / "runs.csv"), out)
    if (folder / "granularity.csv").is_file():
        seismos_granularity(read(folder / "granularity.csv"), out)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ppm", type=Path, help="dossier de bench_ppm.py")
    ap.add_argument("--seismos", type=Path, help="dossier de bench_seismos.py")
    args = ap.parse_args()
    if args.ppm:
        plot_ppm(args.ppm)
    if args.seismos:
        plot_seismos(args.seismos)
    if not (args.ppm or args.seismos):
        ap.error("donner --ppm et/ou --seismos")


if __name__ == "__main__":
    main()

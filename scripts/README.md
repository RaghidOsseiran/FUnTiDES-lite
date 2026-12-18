# Scripts de mesure, d'analyse et de figures

Toutes les mesures se lancent **sur holtzman**, pour que les résultats restent
comparables entre eux. Les résultats sont rangés dans `mesures/holtzman/`.

## Les scripts

Tous les scripts sont sous `scripts/` :

```
scripts/
  bench/       lancer les mesures (bench_*.py, run_mesures.sh, quant_cremi/)
  analyse/     exploiter les résultats hors ligne (tableaux, erreurs)
  figures/     produire les figures
  quant_tools.py, visualise_snapshots.py, requirements*.txt
```

| Script | Ce qu'il fait |
|---|---|
| `bench/bench_slices.py` | coût des sorties : aucune, snapshots complets, slices |
| `bench/bench_quant.py` | coût des snapshots compressés (float16, uint8, …), sur GPU ou sur l'hôte |
| `bench/bench_ppm.py` | coût des images PPM produites pendant la simulation |
| `bench/bench_seismos.py` | sismogrammes : analyse après coup (fichiers CSV) ou pendant la simulation |
| `bench/bench_snap.py` | coût d'écriture des snapshots par format (bin, csv) avec ou sans en-têtes, `--sync-writes` |
| `bench/bench_ad-hoc.py` | flux ad hoc (snapshots + analyse après coup) contre in situ (`--ins-compute-*`) ; résultats dans `mesures/holtzman/adhoc_vs_insitu/` |
| `bench/run_mesures.sh` | compile, puis lance `bench_ppm.py` et `bench_seismos.py` de bout en bout |
| `bench/receiver_positions.txt` | positions des récepteurs utilisées par toutes les campagnes |
| `analyse/quant_impact.py` | erreur due à la compression, hors ligne |
| `analyse/impact_tables.py` | tableaux récapitulatifs de `quant_impact.py` |
| `analyse/timing_table.py` | tableau des temps de `bench/quant_cremi/test_timing.sh` |
| `analyse/analysis_adhoc.py` | analyse après coup des snapshots (min, max, moyenne, variance, quartiles), lancée par `bench_ad-hoc.py` |
| `analyse/rle_report.py` | gain du codage RLE (`--quant-rle`) sur des snapshots compressés |
| `figures/plot_mesures.py` | figures des mesures PPM et sismogrammes |
| `figures/fig_rapport.py` | figures du rapport : formats ad hoc, statistiques ad hoc contre in situ, slices, compression avec perte |
| `figures/figure_normalisations.py` | planche d'exemples d'images PPM |
| `visualise_snapshots.py` | visualiseur des snapshots et slices (aussi chronométré par `bench_slices.py`) |
| `quant_tools.py` | lecture et encodeur de référence des snapshots compressés |

`bench/bench_common.py`, `quant_tools.py` et `analyse/seismos_adhoc.py` sont
utilisés par les autres scripts : on ne les lance pas directement.

`bench/quant_cremi/` contient les scripts shell de la compression tels qu'ils
ont tourné. Leurs chemins pointent vers un dossier personnel sur le CREMI : il
faut les adapter avant de les relancer.

Les figures des formats ad hoc, des slices et de la quantification sont
produites par `figures/fig_rapport.py`, qui lit les `runs.csv` et les CSV de
`mesures/holtzman/quant_impact/` (aucune valeur recopiée à la main) et écrit
les PDF dans `mesures/holtzman/figures_rapport/` :

```bash
python scripts/figures/fig_rapport.py                # toutes les figures
python scripts/figures/fig_rapport.py adhoc slices   # ou une partie : adhoc | stats | slices | quant
```

Tous les scripts Python ont une aide (`--help`). Les scripts `bench_*.py`
acceptent aussi `--dry-run`, qui affiche ce qui serait lancé sans rien lancer.

## Préparer holtzman

1. Récupérer le code (la branche doit être poussée) :
   ```bash
   ssh holtzman
   cd ~/espaces/travail
   git clone git@github.com:RaghidOsseiran/FUnTiDES-lite.git funtides-mesures   # ou git pull
   cd funtides-mesures && git switch <ta-branche>
   ```
2. Compiler :
   ```bash
   export PATH=/usr/local/cuda/bin:$PATH   # nvcc n'est pas dans le PATH par défaut sur holtzman
   scripts/bench/run_mesures.sh build
   ```
   Sans `nvcc` dans le PATH, la configuration de Kokkos échoue
   (« Invalid compiler for CUDA »).
   Le dépôt fixe Kokkos 4.7.04 (holtzman a CUDA 13). Dans un ancien clone
   resté en 4.1.00, le script dit que Kokkos est trop vieux : lancer la
   commande qu'il affiche, puis recompiler.
3. Installer les paquets Python dans le venv du groupe :
   ```bash
   ~/espaces/travail/venvs/funtides-visu/bin/python -m pip install -r scripts/requirements.txt
   ```

## Mesures PPM et sismogrammes

```bash
scripts/bench/run_mesures.sh test      # essai rapide (~2 min) pour vérifier que tout marche
scripts/bench/run_mesures.sh ppm       # mesures PPM (~1 h 30 à 2 h)
scripts/bench/run_mesures.sh seismos   # mesures sismogrammes (~30 à 45 min)
scripts/bench/run_mesures.sh all       # les deux, puis les figures
scripts/bench/run_mesures.sh figures   # seulement les figures
```

- Lancer les mesures dans `tmux` pour qu'elles continuent si la connexion SSH
  coupe (`tmux new -s mesures`, `Ctrl-b d` pour se détacher,
  `tmux attach -t mesures` pour revenir).
- Vérifier avant que personne d'autre n'utilise la machine (`nvidia-smi`, `who`).
  Ne pas lancer deux mesures en même temps.
- Après une coupure, relancer la même commande : seuls les runs manquants sont
  refaits.
- Variables utiles : `OUT=...` pour le dossier de sortie (par défaut
  `~/espaces/travail/mesures`), `EXTRA="--configs S M"` pour se limiter à
  certaines tailles.

Les anciennes mesures sont dans `~/espaces/travail/campagnes`. Pour les
reprendre, renommer ce dossier en `mesures` ou lancer avec
`OUT=~/espaces/travail/campagnes`.

## Autres mesures

Ces scripts se lancent directement :

```bash
python scripts/bench/bench_slices.py --outdir ~/espaces/travail/bench_slices \
    --receivers scripts/bench/receiver_positions.txt
python scripts/bench/bench_quant.py --outdir ~/espaces/travail/bench_quant \
    --receivers scripts/bench/receiver_positions.txt
```

`--configs S M` limite les tailles et `--reps N` fixe le nombre de répétitions.

## Récupérer les résultats

Copier les résultats sur sa machine, sans les images ni les gros fichiers bruts :

```bash
rsync -av --exclude 'ppm/' --exclude 'slices/' --exclude 'adhoc_ppm/' \
      --exclude 'seismogram_recording.csv' --exclude 'warmup/' \
      holtzman:espaces/travail/mesures/ mesures/holtzman/
```

Puis refaire les figures en local :

```bash
python scripts/figures/plot_mesures.py --ppm mesures/holtzman/bench_ppm --seismos mesures/holtzman/bench_seismos
```

Les figures sont écrites dans le dossier `figures/` de chaque série de mesures.

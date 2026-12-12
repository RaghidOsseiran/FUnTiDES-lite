# Campagnes de mesure : visualisation in-situ (PPM) et sismogrammes

Deux campagnes, à lancer **sur holtzman** (RTX 4000 Ada 20 Go, sorties sur le NFS
`/travail`). C'est la machine et le système de fichiers des autres campagnes du
groupe (`bench_SML`, `bench_SML_bin_header_sync`, `tp3-quant`) : le rapport exige
la même machine et les mêmes configurations du début à la fin. Les mesures PPM du
17/11 faites sur un portable (RTX 4050) ne sont donc pas comparables aux autres.

| Script | Ce qu'il mesure | Sujet / rapport |
|---|---|---|
| `scripts/bench_ppm.py` | coût des images PPM in-situ (S, M, L) | TP3 partie 1, rapport §3 « Visualisation » |
| `scripts/bench_seismos.py` | sismogrammes ad-hoc vs in-situ, précision, granularité, nombre de récepteurs | TP2 étapes 2 et 4, rapport §2 |
| `scripts/plot_campagnes.py` | figures à partir des résultats (rien à relancer) | figures du rapport |
| `scripts/campagnes/run_campagnes.sh` | lanceur : build, test, campagnes, figures | |

Configurations : celles du projet (`bench_slices.py`), c'est-à-dire ordre 2,
dt = 0,001 s, timemax = 1,5 s (1499 pas), une sortie tous les 100 pas (15 sorties),
et 50 / 100 / 200 éléments par direction pour S / M / L. Il y a 5 répétitions
par cas, et les cas sont tournés d'une répétition à l'autre pour ne pas mesurer
une dérive de la machine. Un run de chauffe non mesuré passe en premier. Les
résultats sont donnés en médiane [min, max].

## Ce que mesure chaque campagne

### PPM (`bench_ppm.py`, 315 runs)

| Cas | Question du sujet |
|---|---|
| `baseline` | référence : simulation sans aucune sortie (surcoût = boucle du cas − boucle de référence) |
| `gpu_p6` / `gpu_p3`, `host_p6` / `host_p3` | P3 vs P6 ; image construite sur le GPU vs sur l'hôte |
| `*_p6_yz` | plan YZ (nœuds non contigus) vs XY |
| `gpu_p6_fixed` | normalisation fixe : pas de réduction min/max par image |
| `gpu_p6_nearest` / `gpu_p6_gll` | rééchantillonnage nœuds → pixels (défaut : linéaire) |
| `slice` | images vs données : la slice brute du TP2 (même plan, même intervalle), puis **la même image rendue en Python** à partir des fichiers (lecture à froid et à chaud) = le post-traitement que l'in-situ évite |

Chaque cas de sortie est lancé **sans et avec `--sync-writes`** : le temps
d'écriture vu par l'application et le temps de persistance (`fsync`), comme
l'exige l'annexe §3. C'était la campagne manquante.

La colonne « step after output » donne le temps du pas de calcul qui suit une
sortie. Sur l'hôte, les pages lues doivent revenir sur le GPU (annexe §2), ce qui
se voit dans cette colonne.

### Sismogrammes (`bench_seismos.py`, 171 runs)

- **ad-hoc** : le proxy écrit le CSV (avec `--seismo-use-header` : les coordonnées
  sont écrites une seule fois dans `headers.csv`, c'est le meilleur format ad-hoc). Ensuite
  `scripts/seismos_adhoc.py` le relit et l'analyse : lecture à froid (fichier
  retiré du cache avec `posix_fadvise`), puis à chaud.
- **in-situ** : `--ins-seismos-compute-stats --ins-seismos-compute-peaks` à chaque
  pas (`--ins-interval 1`). Les deux workflows voient donc exactement les mêmes
  1499 échantillons.
- Le résumé sépare **le workflow** (écriture, fsync, lecture : ce que l'in-situ
  supprime) et **le calcul d'analyse** (Python/pandas vs C++), comme le demande le
  sujet pour une comparaison équitable.
- **Coût de chaque analyse** (`stats` = min, max, moyenne, variance ; `peaks` =
  max |p| et son instant), ad-hoc (pandas) vs in-situ (C++). Il est donné par run
  et par valeur analysée (échantillons × récepteurs), pour comparer les deux
  langages à travail égal. L'in-situ calcule les quatre statistiques en une
  passe (Welford), alors que pandas fait une passe par statistique : c'est pour
  ça que la comparaison se fait par analyse et pas par statistique.
- Les timers in-situ entourent un travail très court à chaque pas (~0,1 µs avec
  19 récepteurs). Chacun compte en plus environ un appel à `steady_clock::now()`.
  Le proxy mesure ce coût (`steady_clock_now_s` dans `metrics.json`, ~40 ns en
  local) et le résumé le retranche. Avec 19 récepteurs, la valeur in-situ reste
  donc approximative : la comparaison fiable est celle à 1000 récepteurs.
- `precision.csv` : écart in-situ / ad-hoc calculé sur le CSV **du même run**
  (normalisé par max |valeur|, pas d'erreur relative point par point).
- `granularity.csv` : in-situ tous les k pas (k = 1…100) comparé au résultat
  complet. Cela répond à la question du sujet « sont-ils échantillonnés de la
  même façon ? ».
- Balayage du nombre de récepteurs (grille de 1000 récepteurs sur S et M). Le
  volume de données croît avec ce nombre, alors que le champ ne change pas. Sur
  GPU, l'enregistrement lui-même coûte : l'hôte lit `pnGlobal` à chaque pas en
  mémoire unifiée (mesuré en local : ~5 ms par pas pour 1000 récepteurs en
  taille 50).

- **Format du CSV** (`format.csv`, 50 runs) : les runs ad-hoc sont refaits dans
  l'autre format (`inline` : x, y, z répétés à chaque ligne, sans
  `--seismo-use-header`), mêmes tailles, récepteurs, répétitions, avec et sans
  fsync. Le résumé donne le volume, l'écriture et la relecture, et leur rapport
  au format `header`. `--no-format-compare` saute cette partie.

Le proxy enregistre maintenant ces temps dans `metrics.json` (steady_clock) :
`seismo_record_s`, `seismo_write_s`, `seismo_fsync_s`, `insitu_seismos_write_s`,
`insitu_seismos_fsync_s`, `insitu_seismos_bytes`. Avec `--sync-writes`, il fait
aussi un `fsync` des fichiers de sismogrammes.

## Mode d'emploi sur holtzman

Durée estimée : 1 h 30 à 2 h pour la campagne PPM et 30 à 45 min pour les
sismogrammes. L'essentiel du temps part dans les runs L. Ces durées sont
extrapolées des temps de `bench_SML` et ne sont pas mesurées.

1. **Récupérer le code.** La branche doit être poussée (ou copiée avec `rsync`) :
   ```bash
   ssh holtzman
   cd ~/espaces/travail
   git clone git@github.com:RaghidOsseiran/FUnTiDES-lite.git funtides-campagnes   # ou git pull si déjà cloné
   cd funtides-campagnes && git switch <ta-branche>
   ```
2. **Compiler en Release avec CUDA** (les scripts refusent un build sans `-O`) :
   ```bash
   scripts/campagnes/run_campagnes.sh build
   ```
   Le dépôt fixe Kokkos 4.1.00, qui ne compile pas avec le CUDA 13 du CREMI. Il
   faut Kokkos 4.7.04 dans `external/kokkos`. Le script ne touche pas au
   sous-module s'il est déjà là, et s'arrête avec la commande à lancer s'il est
   trop vieux :
   ```bash
   git -C external/kokkos fetch --tags && git -C external/kokkos checkout 4.7.04
   ```
   La version de Kokkos utilisée est écrite dans `env/build.txt`.
3. **Python.** Le venv du groupe (`~/espaces/travail/venvs/funtides-visu`) a numpy et
   matplotlib, mais pas pandas (nécessaire à `seismos_adhoc.py`) :
   ```bash
   ~/espaces/travail/venvs/funtides-visu/bin/python -m pip install -r scripts/campagnes/requirements.txt
   ```
4. **Vérifier l'environnement** avec une mini-campagne (~2 min, tailles 10 et 20).
   Le script vérifie le GPU, le build et les paquets Python, puis lance les deux
   bancs et les figures :
   ```bash
   scripts/campagnes/run_campagnes.sh test
   ```
5. **Lancer les campagnes dans `tmux`.** Elles survivent ainsi à une déconnexion SSH :
   ```bash
   tmux new -s campagnes
   scripts/campagnes/run_campagnes.sh all
   # Ctrl-b d pour se détacher ; tmux attach -t campagnes pour revenir
   ```
   Avant de lancer, vérifier que personne d'autre n'utilise le GPU ni la machine
   (`nvidia-smi`, `who`, `uptime`). Le script avertit si c'est le cas et l'écrit
   dans `env/machine.txt`. Ne pas lancer deux campagnes en même temps.
   Après une coupure, relancer la même commande : `--resume` saute les runs déjà
   faits, et reprend leurs résultats de post-traitement dans l'ancien `runs.csv`
   (le CSV des répétitions 2 et suivantes est supprimé : il ne peut pas être
   réanalysé).

   **Ajouter la comparaison des formats à une campagne déjà faite** : mettre à
   jour les scripts sur holtzman (`git pull`), puis relancer
   `scripts/campagnes/run_campagnes.sh seismos` sur le même `OUT`. Seuls les
   50 runs `*_adhoc_inline*` tournent (environ 10 min, surtout les runs L) ;
   les 121 autres sont repris tels quels. Ne pas recompiler entre-temps.
6. **Rapatrier les résultats** sans les images et les CSV bruts, trop lourds pour git :
   ```bash
   rsync -av --exclude 'ppm/' --exclude 'slices/' --exclude 'adhoc_ppm/' \
         --exclude 'seismogram_recording.csv' --exclude 'warmup/' \
         holtzman:espaces/travail/campagnes/ campagnes/holtzman/
   ```
   Le rapport exige que les données brutes (`runs.csv`, `summary.csv`, `env/`,
   `runs/*/metrics.json`) et les scripts de figures soient versionnés : commiter
   `campagnes/holtzman/`. Garder à part quelques images d'exemple pour le rapport.
7. **Figures**, en local ou sur holtzman :
   ```bash
   python scripts/plot_campagnes.py --ppm campagnes/holtzman/bench_ppm --seismos campagnes/holtzman/bench_seismos
   ```

Options utiles : `OUT=...` change le dossier de sortie (garder le même système
de fichiers que les autres campagnes). `EXTRA="--configs S M"` restreint les
tailles. `--dry-run` affiche le plan et les commandes sans rien lancer.

## Limites à signaler dans le rapport

- **Lecture « à froid » sur NFS.** `posix_fadvise(DONTNEED)` vide le cache du
  client. Le serveur NFS peut encore avoir les données en mémoire : c'est donc
  une lecture à froid côté client seulement.
- **Langage.** L'analyse ad-hoc est en Python/pandas, l'analyse in-situ en C++.
  L'écart sur le calcul vient autant du langage que du workflow : comparer
  surtout la partie « workflow ».
- **Rendu ad-hoc des slices.** C'est une implémentation numpy du même rendu que
  `gpu_p6` (même palette, mêmes bornes, même taille d'image). Vérifié en local :
  au plus 1 niveau d'écart sur 255 par rapport à l'image in-situ.
- **Mode `host` de la PPM** : la boucle est séquentielle, sans OpenMP.

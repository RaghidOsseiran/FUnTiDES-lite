# Quantized snapshots: none vs raw float32 vs quantized (gpu / host)

Medians over the repetitions (3 asked). Bounds: snapshot. Output filesystem: nfs. No --sync-writes. Times per output are run totals divided by the number of outputs; spread = (max - min) / median over repetitions.

## S (50 elements, 1.03e+06 nodes, 15 outputs)

| variant | MB/output | ratio vs raw | bounds ms | encode ms | write ms | total ms/output | spread % | first output ms | median other outputs ms | MB/s | step after output ms | other steps ms | loop s | loop spread % | overhead s | overhead % | gain vs raw s | gain vs raw % | check: outputs s | check: after-output penalty s | check: unexplained s | (other steps drift s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| none | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 0.21 | 0.3286 | 5.8 | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| uint8_gpu | 1.03 | 4 | 0.0664 | 0.62 | 16.6 | 17.2 | 18 | 14.3 | 17.4 | 59.75 | 0.289 | 0.224 | 0.6226 | 7 | 0.294 | 89 | n/a | n/a | 0.2587 | 0.001183 | 0.03419 | 0.02094 |
| uint8_host | 1.03 | 4 | 9.69 | 0.986 | 13.6 | 24.5 | 2.2 | 17 | 26 | 42.02 | 2.81 | 0.227 | 0.7675 | 1 | 0.4389 | 1.3e+02 | n/a | n/a | 0.3678 | 0.03906 | 0.03205 | 0.0254 |

## 75 (75 elements, 3.443e+06 nodes, 15 outputs)

| variant | MB/output | ratio vs raw | bounds ms | encode ms | write ms | total ms/output | spread % | first output ms | median other outputs ms | MB/s | step after output ms | other steps ms | loop s | loop spread % | overhead s | overhead % | gain vs raw s | gain vs raw % | check: outputs s | check: after-output penalty s | check: unexplained s | (other steps drift s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| none | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 0.804 | 1.233 | 0.25 | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| uint8_gpu | 3.443 | 4 | 0.12 | 2.01 | 41 | 43.2 | 0.35 | 34.5 | 45.3 | 79.79 | 0.909 | 0.809 | 1.895 | 0.4 | 0.6614 | 54 | n/a | n/a | 0.6473 | 0.001566 | 0.01258 | 0.006808 |
| uint8_host | 3.443 | 4 | 31 | 3.34 | 33.9 | 68.4 | 6.1 | 41.6 | 76.1 | 50.3 | 6.85 | 0.815 | 2.372 | 3 | 1.139 | 92 | n/a | n/a | 1.027 | 0.09076 | 0.02145 | 0.01657 |

## M (100 elements, 8.121e+06 nodes, 15 outputs)

| variant | MB/output | ratio vs raw | bounds ms | encode ms | write ms | total ms/output | spread % | first output ms | median other outputs ms | MB/s | step after output ms | other steps ms | loop s | loop spread % | overhead s | overhead % | gain vs raw s | gain vs raw % | check: outputs s | check: after-output penalty s | check: unexplained s | (other steps drift s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| none | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 1.91 | 2.966 | 0.45 | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| uint8_gpu | 8.121 | 4 | 0.532 | 4.25 | 94.5 | 99.3 | 1.2 | 79.5 | 105 | 81.8 | 2.01 | 1.9 | 4.451 | 1.1 | 1.485 | 50 | n/a | n/a | 1.489 | 0.001552 | -0.005293 | -0.00834 |
| uint8_host | 8.121 | 4 | 71.3 | 7.94 | 76.6 | 156 | 4 | 95.5 | 177 | 52.18 | 14.1 | 1.91 | 5.483 | 1.4 | 2.517 | 85 | n/a | n/a | 2.334 | 0.1829 | 1.034e-05 | 0.002392 |

## 125 (125 elements, 1.581e+07 nodes, 15 outputs)

| variant | MB/output | ratio vs raw | bounds ms | encode ms | write ms | total ms/output | spread % | first output ms | median other outputs ms | MB/s | step after output ms | other steps ms | loop s | loop spread % | overhead s | overhead % | gain vs raw s | gain vs raw % | check: outputs s | check: after-output penalty s | check: unexplained s | (other steps drift s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| none | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 3.76 | 5.719 | 1.1 | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| uint8_gpu | 15.81 | 4 | 0.312 | 2.39 | 150 | 153 | 1.3 | 150 | 152 | 103.6 | 3.91 | 3.77 | 7.995 | 0.61 | 2.276 | 40 | n/a | n/a | 2.291 | 0.002173 | -0.01687 | 0.006885 |
| uint8_host | 15.81 | 4 | 18.6 | 15.5 | 146 | 180 | 0.21 | 182 | 180 | 87.79 | 10.2 | 3.77 | 8.527 | 0.039 | 2.808 | 49 | n/a | n/a | 2.702 | 0.09728 | 0.00876 | 0.005535 |

## 150 (150 elements, 2.727e+07 nodes, 15 outputs)

| variant | MB/output | ratio vs raw | bounds ms | encode ms | write ms | total ms/output | spread % | first output ms | median other outputs ms | MB/s | step after output ms | other steps ms | loop s | loop spread % | overhead s | overhead % | gain vs raw s | gain vs raw % | check: outputs s | check: after-output penalty s | check: unexplained s | (other steps drift s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| none | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 6.46 | 9.766 | 0.66 | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| uint8_gpu | 27.27 | 4 | 0.469 | 3.99 | 254 | 259 | 0.66 | 258 | 258 | 105.5 | 6.63 | 6.43 | 13.61 | 1.5 | 3.842 | 39 | n/a | n/a | 3.878 | 0.002474 | -0.03799 | -0.04855 |
| uint8_host | 27.27 | 4 | 32 | 26.7 | 247 | 306 | 4.2 | 310 | 306 | 89.17 | 17.1 | 6.46 | 14.52 | 1 | 4.753 | 49 | n/a | n/a | 4.587 | 0.1601 | 0.00508 | -0.002218 |

## 175 (175 elements, 4.324e+07 nodes, 15 outputs)

| variant | MB/output | ratio vs raw | bounds ms | encode ms | write ms | total ms/output | spread % | first output ms | median other outputs ms | MB/s | step after output ms | other steps ms | loop s | loop spread % | overhead s | overhead % | gain vs raw s | gain vs raw % | check: outputs s | check: after-output penalty s | check: unexplained s | (other steps drift s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| none | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 10.2 | 15.34 | 2.5 | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| uint8_gpu | 43.24 | 4 | 0.678 | 6.22 | 403 | 410 | 1 | 408 | 409 | 105.6 | 10.2 | 10 | 21.35 | 0.54 | 6.008 | 39 | n/a | n/a | 6.145 | -0.0001856 | -0.1373 | -0.1995 |
| uint8_host | 43.24 | 4 | 51.1 | 42.5 | 390 | 484 | 0.32 | 488 | 483 | 89.36 | 25.9 | 10.3 | 22.98 | 1.9 | 7.647 | 50 | n/a | n/a | 7.259 | 0.2353 | 0.1527 | 0.1487 |

## L (200 elements, 6.448e+07 nodes, 15 outputs)

| variant | MB/output | ratio vs raw | bounds ms | encode ms | write ms | total ms/output | spread % | first output ms | median other outputs ms | MB/s | step after output ms | other steps ms | loop s | loop spread % | overhead s | overhead % | gain vs raw s | gain vs raw % | check: outputs s | check: after-output penalty s | check: unexplained s | (other steps drift s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| none | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 15 | 22.54 | 0.16 | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| uint8_gpu | 64.48 | 4 | 0.918 | 8.91 | 599 | 609 | 0.5 | 602 | 608 | 106 | 15.1 | 14.9 | 31.62 | 0.25 | 9.08 | 40 | n/a | n/a | 9.128 | 0.002549 | -0.05084 | -0.04692 |
| uint8_host | 64.48 | 4 | 76 | 63.4 | 582 | 722 | 1.1 | 733 | 720 | 89.34 | 39.4 | 15 | 33.8 | 0.76 | 11.26 | 50 | n/a | n/a | 10.83 | 0.367 | 0.06693 | 0.06386 |


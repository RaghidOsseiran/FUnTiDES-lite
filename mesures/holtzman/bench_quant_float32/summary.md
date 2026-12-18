# Quantized snapshots: none vs raw float32 vs quantized (gpu / host)

Medians over the repetitions (3 asked). Bounds: snapshot. Output filesystem: nfs. No --sync-writes. Times per output are run totals divided by the number of outputs; spread = (max - min) / median over repetitions.

## S (50 elements, 1.03e+06 nodes, 15 outputs)

| variant | MB/output | ratio vs raw | bounds ms | encode ms | write ms | total ms/output | spread % | first output ms | median other outputs ms | MB/s | step after output ms | other steps ms | loop s | loop spread % | overhead s | overhead % | gain vs raw s | gain vs raw % | check: outputs s | check: after-output penalty s | check: unexplained s | (other steps drift s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| none | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 0.212 | 0.3304 | 3.8 | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| raw | 4.121 | 1 | n/a | n/a | 64.3 | 64.3 | 13 | 186 | 54.2 | 64.14 | 3.04 | 0.232 | 1.414 | 9.6 | 1.083 | 3.3e+02 | 0 | 0 | 0.9639 | 0.04242 | 0.07688 | 0.02952 |
| float32_gpu | 4.121 | 1 | 0.111 | 2.29 | 52.7 | 55.1 | 6.8 | 43.7 | 55.9 | 74.76 | 0.292 | 0.244 | 1.218 | 2.6 | 0.888 | 2.7e+02 | 0.1952 | 14 | 0.8269 | 0.001204 | 0.05987 | 0.04743 |
| float32_host | 4.121 | 1 | 9.77 | 0.299 | 43.7 | 53.6 | 11 | 44.2 | 54.9 | 76.91 | 3.11 | 0.243 | 1.235 | 8.3 | 0.9046 | 2.7e+02 | 0.1786 | 13 | 0.8038 | 0.04341 | 0.05733 | 0.04621 |

## M (100 elements, 8.121e+06 nodes, 15 outputs)

| variant | MB/output | ratio vs raw | bounds ms | encode ms | write ms | total ms/output | spread % | first output ms | median other outputs ms | MB/s | step after output ms | other steps ms | loop s | loop spread % | overhead s | overhead % | gain vs raw s | gain vs raw % | check: outputs s | check: after-output penalty s | check: unexplained s | (other steps drift s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| none | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 1.91 | 2.963 | 2.3 | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| raw | 32.48 | 1 | n/a | n/a | 433 | 433 | 1.3 | 1.31e+03 | 388 | 74.96 | 14.3 | 1.92 | 9.659 | 0.79 | 6.695 | 2.3e+02 | 0 | 0 | 6.5 | 0.1864 | 0.00888 | 0.02596 |
| float32_gpu | 32.48 | 1 | 0.528 | 8.17 | 364 | 373 | 11 | 305 | 358 | 87.13 | 2.1 | 1.9 | 8.551 | 6.6 | 5.588 | 1.9e+02 | 1.108 | 11 | 5.592 | 0.002865 | -0.007308 | -0.00318 |
| float32_host | 32.48 | 1 | 68 | 2.64 | 294 | 367 | 1.3 | 309 | 386 | 88.46 | 14.6 | 1.91 | 8.702 | 1.3 | 5.739 | 1.9e+02 | 0.9566 | 9.9 | 5.508 | 0.1907 | 0.04029 | 0.005197 |

## L (200 elements, 6.448e+07 nodes, 15 outputs)

| variant | MB/output | ratio vs raw | bounds ms | encode ms | write ms | total ms/output | spread % | first output ms | median other outputs ms | MB/s | step after output ms | other steps ms | loop s | loop spread % | overhead s | overhead % | gain vs raw s | gain vs raw % | check: outputs s | check: after-output penalty s | check: unexplained s | (other steps drift s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| none | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 15.2 | 22.81 | 1.6 | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a |
| raw | 257.9 | 1 | n/a | n/a | 2.9e+03 | 2.9e+03 | 0.033 | 1.03e+04 | 2.37e+03 | 88.91 | 40 | 15.3 | 66.96 | 0.54 | 44.15 | 1.9e+02 | 0 | 0 | 43.51 | 0.3725 | 0.2647 | 0.2567 |
| float32_gpu | 257.9 | 1 | 0.924 | 24.3 | 2.38e+03 | 2.4e+03 | 0.21 | 2.39e+03 | 2.4e+03 | 107.3 | 16 | 15.2 | 58.95 | 0.52 | 36.14 | 1.6e+02 | 8.009 | 12 | 36.04 | 0.01316 | 0.08344 | 0.01009 |
| float32_host | 257.9 | 1 | 75.8 | 20.5 | 2.31e+03 | 2.41e+03 | 0.027 | 2.41e+03 | 2.4e+03 | 107.2 | 40.5 | 15.2 | 59.29 | 0.53 | 36.49 | 1.6e+02 | 7.664 | 11 | 36.08 | 0.3803 | 0.02603 | 0.02135 |


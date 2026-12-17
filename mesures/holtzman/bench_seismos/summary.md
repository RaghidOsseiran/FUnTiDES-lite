# Seismograms: ad-hoc vs in-situ analysis

Median [min, max] over 5 repetitions. Order 2, dt 0.001 s, timemax 1.5 s; in-situ every step (--ins-interval 1), so both workflows see the same 1500 samples. Seismogram format: header. Ad-hoc read 'cold' = files dropped from the page cache first (on NFS the server may still hold them), 'warm' = read again right after.

Workflow = what in-situ removes (writing, fsync, reading files). Analysis = the computation once the data is in memory (Python/pandas ad-hoc, C++ in-situ): its difference comes from the language as much as from the workflow.

| case | disk: ad-hoc / in-situ | ad-hoc write (+fsync) | ad-hoc read: cold / warm | ad-hoc analysis (Python) | in-situ analysis (C++) | in-situ write (+fsync) | TOTAL ad-hoc (cold) / in-situ | ad-hoc / in-situ | loop: in-situ - ad-hoc run | recording (common) |
|---|---|---|---|---|---|---|---|---|---|---|
| S ref (19 rcv) | 428 kB / 5.05 kB | 14.6 ms [13.5 ms, 16.4 ms] | 9.52 ms [9.44 ms, 11 ms] / 5.55 ms | 718 µs [714 µs, 732 µs] | 78.3 µs [78 µs, 78.8 µs] | 1.73 ms [1.61 ms, 2.75 ms] | 25.3 ms / 1.81 ms | 14 | 181 µs | 12.8 ms |
| S ref (19 rcv) sync | 428 kB / 5.04 kB | 16 ms [15.2 ms, 17.9 ms] | 9.68 ms [9.47 ms, 9.8 ms] / 5.63 ms | 715 µs [711 µs, 742 µs] | 80.1 µs [77.8 µs, 82.1 µs] | 2.74 ms [1.85 ms, 2.89 ms] | 26.5 ms / 2.82 ms | 9.4 | 397 µs | 12.2 ms |
| S grid1000 (1000 rcv) | 19 MB / 259 kB | 335 ms [332 ms, 336 ms] | 210 ms [206 ms, 229 ms] / 84.2 ms | 7.81 ms [7.76 ms, 7.99 ms] | 2.69 ms [2.57 ms, 2.75 ms] | 11.1 ms [9.21 ms, 14 ms] | 552 ms / 13.7 ms | 40.2 | 4.07 s | 1.61 s |
| S grid1000 (1000 rcv) sync | 19 MB / 259 kB | 339 ms [335 ms, 362 ms] | 210 ms [209 ms, 423 ms] / 84.1 ms | 8.3 ms [7.72 ms, 8.65 ms] | 2.55 ms [2.47 ms, 2.74 ms] | 11.4 ms [10 ms, 13.4 ms] | 557 ms / 13.9 ms | 40 | 1.39 s | 2.45 s |
| M ref (19 rcv) | 411 kB / 5.05 kB | 13.6 ms [13.4 ms, 16.2 ms] | 9.56 ms [9.3 ms, 15.7 ms] / 5.57 ms | 717 µs [716 µs, 729 µs] | 123 µs [117 µs, 127 µs] | 1.98 ms [1.6 ms, 4.21 ms] | 24.6 ms / 2.11 ms | 11.7 | -2.13 ms | 106 ms |
| M ref (19 rcv) sync | 411 kB / 5.05 kB | 15.6 ms [14.5 ms, 16.2 ms] | 10.3 ms [9.33 ms, 26.2 ms] / 5.52 ms | 730 µs [714 µs, 750 µs] | 115 µs [109 µs, 125 µs] | 2.06 ms [1.8 ms, 2.63 ms] | 27.2 ms / 2.18 ms | 12.5 | 1.52 ms | 107 ms |
| M grid1000 (1000 rcv) | 17 MB / 259 kB | 311 ms [309 ms, 314 ms] | 193 ms [189 ms, 237 ms] / 79.4 ms | 7.79 ms [7.64 ms, 8.22 ms] | 2.73 ms [2.69 ms, 2.76 ms] | 11.7 ms [8.9 ms, 12.1 ms] | 511 ms / 14.4 ms | 35.5 | 13 ms | 1.78 s |
| M grid1000 (1000 rcv) sync | 17 MB / 259 kB | 313 ms [311 ms, 316 ms] | 191 ms [190 ms, 201 ms] / 79.1 ms | 7.74 ms [7.67 ms, 8.37 ms] | 2.66 ms [2.58 ms, 2.77 ms] | 9.9 ms [8.97 ms, 10.9 ms] | 515 ms / 12.7 ms | 40.7 | -17.5 ms | 1.77 s |
| L ref (19 rcv) | 393 kB / 5.04 kB | 17.8 ms [14.2 ms, 18.4 ms] | 8.98 ms [8.72 ms, 12 ms] / 5.69 ms | 715 µs [713 µs, 725 µs] | 123 µs [120 µs, 126 µs] | 2.23 ms [1.65 ms, 2.49 ms] | 27.5 ms / 2.35 ms | 11.7 | -4.71 ms | 74.4 ms |
| L ref (19 rcv) sync | 393 kB / 5.05 kB | 15 ms [14.2 ms, 37.1 ms] | 8.98 ms [8.8 ms, 11.7 ms] / 5.58 ms | 717 µs [711 µs, 729 µs] | 129 µs [117 µs, 145 µs] | 2.4 ms [1.99 ms, 7.76 ms] | 26.2 ms / 2.52 ms | 10.4 | 8.32 ms | 74.5 ms |

Analysis cost per analysis, data already in memory: ad-hoc = scripts/seismos_adhoc.py (pandas, median of the warm passes), in-situ = C++ in the time loop. 'stats' = min, max, mean, variance (in-situ: one Welford pass per sample; pandas: one pass per statistic), 'peaks' = max |p| and its time. Per value = time / (samples x receivers). The in-situ timers wrap each step's update, which is short: each one also counts about one steady_clock::now(), measured by the proxy (metrics 'steady_clock_now_s') and subtracted here. When the 'per step' time is not well above that cost, the in-situ figure is uncertain: trust the runs with many receivers (sweep) more.

| case | stats: ad-hoc (Python) | stats: in-situ (C++) | stats: ratio | stats per value: ad-hoc / in-situ | stats: in-situ per step | peaks: ad-hoc (Python) | peaks: in-situ (C++) | peaks: ratio | peaks per value: ad-hoc / in-situ | peaks: in-situ per step | one steady_clock::now() |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S ref (19 rcv) | 427 µs [425 µs, 435 µs] | 18.9 µs [18.6 µs, 19.5 µs] | 22.6 | 0.015 µs / 0.000663 µs | 0.0126 µs | 292 µs [283 µs, 297 µs] | 28.2 µs [27.3 µs, 28.6 µs] | 10.4 | 0.0102 µs / 0.000989 µs | 0.0188 µs | 0.0105 µs |
| S ref (19 rcv) sync | 425 µs [422 µs, 443 µs] | 20 µs [18.8 µs, 22.4 µs] | 21.3 | 0.0149 µs / 0.000701 µs | 0.0133 µs | 292 µs [286 µs, 299 µs] | 28.4 µs [27.5 µs, 30.2 µs] | 10.3 | 0.0102 µs / 0.000997 µs | 0.0189 µs | 0.0104 µs |
| S grid1000 (1000 rcv) | 4.31 ms [4.29 ms, 4.45 ms] | 759 µs [619 µs, 797 µs] | 5.68 | 0.00288 µs / 0.000506 µs | 0.506 µs | 3.49 ms [3.47 ms, 3.54 ms] | 1.91 ms [1.9 ms, 1.92 ms] | 1.83 | 0.00232 µs / 0.00127 µs | 1.27 µs | 0.0117 µs |
| S grid1000 (1000 rcv) sync | 4.33 ms [4.31 ms, 4.89 ms] | 611 µs [573 µs, 799 µs] | 7.09 | 0.00289 µs / 0.000407 µs | 0.407 µs | 3.77 ms [3.41 ms, 3.99 ms] | 1.9 ms [1.86 ms, 1.91 ms] | 1.98 | 0.00251 µs / 0.00127 µs | 1.27 µs | 0.0114 µs |
| M ref (19 rcv) | 425 µs [424 µs, 437 µs] | 41.9 µs [41.5 µs, 42.9 µs] | 10.2 | 0.0149 µs / 0.00147 µs | 0.0279 µs | 291 µs [289 µs, 293 µs] | 50.5 µs [44.3 µs, 53.2 µs] | 5.77 | 0.0102 µs / 0.00177 µs | 0.0337 µs | 0.0104 µs |
| M ref (19 rcv) sync | 435 µs [423 µs, 444 µs] | 41.2 µs [40.5 µs, 43.8 µs] | 10.6 | 0.0153 µs / 0.00144 µs | 0.0275 µs | 295 µs [289 µs, 306 µs] | 42.6 µs [37.2 µs, 50.3 µs] | 6.93 | 0.0104 µs / 0.0015 µs | 0.0284 µs | 0.0104 µs |
| M grid1000 (1000 rcv) | 4.26 ms [4.21 ms, 4.34 ms] | 938 µs [923 µs, 956 µs] | 4.54 | 0.00284 µs / 0.000626 µs | 0.626 µs | 3.5 ms [3.43 ms, 4 ms] | 1.76 ms [1.74 ms, 1.77 ms] | 1.99 | 0.00233 µs / 0.00117 µs | 1.17 µs | 0.0115 µs |
| M grid1000 (1000 rcv) sync | 4.28 ms [4.22 ms, 4.35 ms] | 873 µs [805 µs, 961 µs] | 4.9 | 0.00285 µs / 0.000582 µs | 0.582 µs | 3.46 ms [3.45 ms, 4.03 ms] | 1.76 ms [1.74 ms, 1.79 ms] | 1.97 | 0.00231 µs / 0.00118 µs | 1.18 µs | 0.0113 µs |
| L ref (19 rcv) | 424 µs [421 µs, 433 µs] | 45.2 µs [43.2 µs, 45.6 µs] | 9.39 | 0.0149 µs / 0.00158 µs | 0.0301 µs | 292 µs [290 µs, 294 µs] | 46.8 µs [45.6 µs, 49.1 µs] | 6.24 | 0.0102 µs / 0.00164 µs | 0.0312 µs | 0.0105 µs |
| L ref (19 rcv) sync | 426 µs [423 µs, 429 µs] | 45 µs [41.9 µs, 67.3 µs] | 9.47 | 0.015 µs / 0.00158 µs | 0.03 µs | 293 µs [287 µs, 301 µs] | 46.6 µs [42.4 µs, 53.8 µs] | 6.28 | 0.0103 µs / 0.00164 µs | 0.0311 µs | 0.0105 µs |

Precision (in-situ vs ad-hoc on the same run's CSV): largest difference over the receivers, divided by the largest |value| of the metric.

| run | min | max | mean | var | peak_abs | t_peak diff (s) |
|---|---|---|---|---|---|---|
| 50_ref_insitu_r1 | 1.55e-09 | 3.67e-10 | 1.32e-08 | 1.4e-10 | 1.55e-09 | 2.72e-08 |
| 50_ref_insitu_sync_r1 | 5.09e-10 | 3.48e-09 | 1.56e-09 | 3.15e-11 | 5.09e-10 | 2.72e-08 |
| 50_grid1000_insitu_r1 | 1.94e-09 | 4.22e-09 | 3.69e-09 | 3.64e-10 | 1.94e-09 | 5.91e-08 |
| 50_grid1000_insitu_sync_r1 | 1.98e-09 | 3.89e-09 | 2.91e-09 | 3.08e-10 | 1.98e-09 | 5.91e-08 |
| 100_ref_insitu_r1 | 2.25e-10 | 1.39e-09 | 1.25e-08 | 5.09e-12 | 2.25e-10 | 2.48e-08 |
| 100_ref_insitu_sync_r1 | 3.52e-10 | 1.39e-09 | 2.26e-08 | 1.98e-12 | 3.52e-10 | 2.48e-08 |
| 100_grid1000_insitu_r1 | 1.98e-09 | 4.11e-09 | 4.15e-09 | 6.18e-10 | 1.98e-09 | 5.91e-08 |
| 100_grid1000_insitu_sync_r1 | 1.95e-09 | 4.39e-09 | 2.56e-09 | 2.56e-10 | 1.95e-09 | 5.91e-08 |
| 200_ref_insitu_r1 | 4.71e-10 | 2.8e-10 | 5.92e-08 | 1.36e-10 | 4.71e-10 | 2.48e-08 |
| 200_ref_insitu_sync_r1 | 4.71e-10 | 2.8e-10 | 7.28e-08 | 9.47e-11 | 4.71e-10 | 2.48e-08 |

Temporal granularity: in-situ every k steps vs the full ad-hoc result.

| size | k | samples | min | max | mean | var | peak_abs | t_peak max diff (s) | receivers with another t_peak | in-situ analysis |
|---|---|---|---|---|---|---|---|---|---|---|
| S | 1 | 1500 | 1.56e-09 | 3.37e-10 | 1.07e-08 | 1.78e-11 | 1.56e-09 | 2.72e-08 | 0 | 79.7 µs |
| S | 2 | 750 | 2.91e-05 | 3.34e-05 | 0.00782 | 1.56e-06 | 2.91e-05 | 0.001 | 7 | 45.5 µs |
| S | 5 | 300 | 0.00354 | 0.000305 | 0.0301 | 5.72e-06 | 0.00354 | 0.002 | 14 | 23 µs |
| S | 10 | 150 | 0.00354 | 0.00728 | 0.0636 | 1.13e-05 | 0.00354 | 0.005 | 16 | 11.8 µs |
| S | 20 | 75 | 0.0448 | 0.0237 | 0.116 | 1.69e-05 | 0.0448 | 0.008 | 16 | 6.01 µs |
| S | 50 | 30 | 0.0448 | 0.126 | 0.29 | 0.0284 | 0.0448 | 0.018 | 16 | 3.21 µs |
| S | 100 | 15 | 0.0911 | 0.126 | 35.5 | 0.895 | 0.0786 | 0.433 | 16 | 1.97 µs |
| M | 1 | 1500 | 2.82e-10 | 2.53e-10 | 1.82e-09 | 4.1e-11 | 2.82e-10 | 2.48e-08 | 0 | 119 µs |
| M | 2 | 750 | 0.00019 | 2.32e-05 | 0.00825 | 3.07e-07 | 0.00019 | 0.001 | 6 | 63.3 µs |
| M | 5 | 300 | 0.00407 | 6.87e-05 | 0.0315 | 1.15e-06 | 0.00407 | 0.002 | 18 | 24.7 µs |
| M | 10 | 150 | 0.00502 | 0.000239 | 0.0648 | 2.1e-06 | 0.00502 | 0.005 | 19 | 13.3 µs |
| M | 20 | 75 | 0.00502 | 0.000684 | 0.111 | 2.56e-06 | 0.00502 | 0.008 | 19 | 7.61 µs |
| M | 50 | 30 | 0.00936 | 0.207 | 0.299 | 0.0486 | 0.00936 | 0.018 | 19 | 3.6 µs |
| M | 100 | 15 | 0.0373 | 0.207 | 93 | 1.02 | 0.0331 | 0.268 | 19 | 2.52 µs |
| L | 1 | 1500 | 1.16e-09 | 1.08e-10 | 9.53e-08 | 6.44e-11 | 1.16e-09 | 2.48e-08 | 0 | 121 µs |
| L | 2 | 750 | 1.82e-06 | 2.08e-06 | 0.0116 | 4.93e-09 | 1.82e-06 | 0.001 | 5 | 66.6 µs |
| L | 5 | 300 | 1.96e-05 | 0.00194 | 0.0283 | 2.24e-06 | 1.96e-05 | 0.002 | 17 | 28.4 µs |
| L | 10 | 150 | 0.000127 | 0.00194 | 0.0678 | 2.2e-06 | 0.000127 | 0.005 | 18 | 16.7 µs |
| L | 20 | 75 | 0.000217 | 0.00194 | 0.141 | 1.53e-06 | 0.000217 | 0.008 | 18 | 8.4 µs |
| L | 50 | 30 | 0.0016 | 0.246 | 0.346 | 0.0508 | 0.0016 | 0.018 | 18 | 5.76 µs |
| L | 100 | 15 | 0.00636 | 0.246 | 633 | 1.03 | 0.00565 | 0.268 | 18 | 3.85 µs |

Ad-hoc CSV format: 'header' (the campaign's) vs 'inline'. header = receiver coordinates written once in headers.csv; inline = x, y, z repeated on every line. Ratios = this format / 'header', same size, receivers and sync.

| case | format | disk | disk / header | write (+fsync) | write / header | read: cold / warm | cold read / header |
|---|---|---|---|---|---|---|---|
| S grid1000 (1000 rcv) | header | 19 MB | 1 | 335 ms [332 ms, 336 ms] | 1 | 210 ms [206 ms, 229 ms] / 84.2 ms | 1 |
| S grid1000 (1000 rcv) | inline | 39.2 MB | 2.07 | 884 ms [881 ms, 886 ms] | 2.63 | 507 ms [486 ms, 531 ms] / 232 ms | 2.42 |
| S grid1000 (1000 rcv) sync | header | 19 MB | 1 | 339 ms [335 ms, 362 ms] | 1 | 210 ms [209 ms, 423 ms] / 84.1 ms | 1 |
| S grid1000 (1000 rcv) sync | inline | 39.2 MB | 2.07 | 886 ms [883 ms, 911 ms] | 2.62 | 508 ms [498 ms, 544 ms] / 229 ms | 2.41 |
| S ref (19 rcv) | header | 429 kB | 1 | 14.6 ms [13.5 ms, 16.4 ms] | 1 | 9.52 ms [9.44 ms, 11 ms] / 5.55 ms | 1 |
| S ref (19 rcv) | inline | 843 kB | 1.97 | 23.6 ms [23.3 ms, 24 ms] | 1.61 | 14.8 ms [14.5 ms, 15.9 ms] / 8.46 ms | 1.56 |
| S ref (19 rcv) sync | header | 429 kB | 1 | 16 ms [15.2 ms, 17.9 ms] | 1 | 9.68 ms [9.47 ms, 9.8 ms] / 5.63 ms | 1 |
| S ref (19 rcv) sync | inline | 843 kB | 1.97 | 24.4 ms [23.8 ms, 28.4 ms] | 1.53 | 14.8 ms [14.6 ms, 20.5 ms] / 8.47 ms | 1.53 |
| M grid1000 (1000 rcv) | header | 17 MB | 1 | 311 ms [309 ms, 314 ms] | 1 | 193 ms [189 ms, 237 ms] / 79.4 ms | 1 |
| M grid1000 (1000 rcv) | inline | 37.2 MB | 2.19 | 861 ms [858 ms, 863 ms] | 2.77 | 479 ms [478 ms, 684 ms] / 226 ms | 2.49 |
| M grid1000 (1000 rcv) sync | header | 17 MB | 1 | 313 ms [311 ms, 316 ms] | 1 | 191 ms [190 ms, 201 ms] / 79.1 ms | 1 |
| M grid1000 (1000 rcv) sync | inline | 37.2 MB | 2.19 | 861 ms [859 ms, 868 ms] | 2.75 | 514 ms [469 ms, 539 ms] / 228 ms | 2.69 |
| M ref (19 rcv) | header | 411 kB | 1 | 13.6 ms [13.4 ms, 16.2 ms] | 1 | 9.56 ms [9.3 ms, 15.7 ms] / 5.57 ms | 1 |
| M ref (19 rcv) | inline | 825 kB | 2.01 | 23.6 ms [23.2 ms, 24.3 ms] | 1.74 | 14.5 ms [14.4 ms, 15.5 ms] / 8.21 ms | 1.52 |
| M ref (19 rcv) sync | header | 411 kB | 1 | 15.6 ms [14.5 ms, 16.2 ms] | 1 | 10.3 ms [9.33 ms, 26.2 ms] / 5.52 ms | 1 |
| M ref (19 rcv) sync | inline | 825 kB | 2.01 | 24.8 ms [24.3 ms, 24.9 ms] | 1.58 | 14.5 ms [14.4 ms, 14.6 ms] / 8.29 ms | 1.4 |
| L ref (19 rcv) | header | 393 kB | 1 | 17.8 ms [14.2 ms, 18.4 ms] | 1 | 8.98 ms [8.72 ms, 12 ms] / 5.69 ms | 1 |
| L ref (19 rcv) | inline | 807 kB | 2.05 | 24.3 ms [24.1 ms, 26.5 ms] | 1.36 | 14.7 ms [14.4 ms, 18.1 ms] / 8.35 ms | 1.63 |
| L ref (19 rcv) sync | header | 393 kB | 1 | 15 ms [14.2 ms, 37.1 ms] | 1 | 8.98 ms [8.8 ms, 11.7 ms] / 5.58 ms | 1 |
| L ref (19 rcv) sync | inline | 807 kB | 2.06 | 25.5 ms [24.9 ms, 37.1 ms] | 1.7 | 14.5 ms [14.3 ms, 15.4 ms] / 8.3 ms | 1.62 |


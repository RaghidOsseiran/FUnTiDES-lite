# Ad-hoc workflow benchmark

Medians over 3 repetition(s). Snapshot format: bin-header. Post-processing timed on files just written (warm OS cache, passes >= 2). WORKFLOW = write + read (removed by in-situ); ANALYSIS = compute once data is in memory.

| quantity | M, K=10 | M, K=20 | M, K=50 | M, K=100 | M, K=250 | M, K=500 |
|---|---|---|---|---|---|---|
| nodes / outputs | 8.12e+06 / 150 | 8.12e+06 / 75 | 8.12e+06 / 30 | 8.12e+06 / 15 | 8.12e+06 / 6 | 8.12e+06 / 3 |
| **SIMULATION** total run: none / snap | 3.47 s / 55.6 s | 3.47 s / 28.2 s | 3.47 s / 13.9 s | 3.47 s / 10.3 s | 3.47 s / 6.54 s | 3.47 s / 5.57 s |
| time loop: none / snap | 3.03 s / 55.2 s | 3.03 s / 27.8 s | 3.03 s / 13.4 s | 3.03 s / 9.77 s | 3.03 s / 6.02 s | 3.03 s / 5.09 s |
| time loop spread: none / snap | 0.65 % / 2.6 % | 0.65 % / 27 % | 0.65 % / 0.46 % | 0.65 % / 5.3 % | 0.65 % / 0.77 % | 0.65 % / 0.56 % |
| computation (kernels): none / snap | 2.95 s / 4.1 s | 2.95 s / 3.4 s | 2.95 s / 3.09 s | 2.95 s / 3.03 s | 2.95 s / 2.98 s | 2.95 s / 2.95 s |
| output overhead on the loop | 52.2 s | 24.8 s | 10.3 s | 6.74 s | 2.99 s | 2.06 s |
| step: no output / right after an output | 1.97 ms / 9.3 ms | 1.97 ms / 6.91 ms | 1.97 ms / 5.91 ms | 1.97 ms / 14.3 ms | 1.97 ms / 6.08 ms | 1.97 ms / 5.84 ms |
| check: overhead predicted (write + page migration) / gap | 52 s / 170 ms | 24.6 s / 111 ms | 10.3 s / 25.7 ms | 6.81 s / -67.3 ms | 2.98 s / 8.95 ms | 2.05 s / 8.95 ms |
| **VOLUME** snapshot per output | 32.5 MB | 32.5 MB | 32.5 MB | 32.5 MB | 32.5 MB | 32.5 MB |
| snapshots total | 4.87 GB | 2.44 GB | 974 MB | 487 MB | 195 MB | 97.4 MB |
| coordinates header (once) | 97.4 MB | 97.4 MB | 97.4 MB | 97.4 MB | 97.4 MB | 97.4 MB |
| seismograms | 740 kB | 740 kB | 740 kB | 740 kB | 740 kB | 740 kB |
| total written (snapshots + header + seismograms) | 4.97 GB | 2.53 GB | 1.07 GB | 585 MB | 293 MB | 196 MB |
| **WORKFLOW** write total / per snapshot | 50.9 s / 339 ms | 24.3 s / 324 ms | 10.2 s / 339 ms | 6.63 s / 442 ms | 2.95 s / 492 ms | 2.04 s / 680 ms |
| write spread / write rate | 2.7 % / 97.6 MB/s | 28 % / 104 MB/s | 0.38 % / 105 MB/s | 7 % / 88.2 MB/s | 0.52 % / 99 MB/s | 1.7 % / 95.5 MB/s |
| read total warm / per snapshot | 464 ms / 3.09 ms | 227 ms / 3.02 ms | 86 ms / 2.87 ms | 44.3 ms / 2.96 ms | 18.5 ms / 3.08 ms | 9.57 ms / 3.19 ms |
| read total pass 1 (cold?) / rate | 46.6 s / 105 MB/s | 23.4 s / 104 MB/s | 9.18 s / 106 MB/s | 4.61 s / 106 MB/s | 1.73 s / 112 MB/s | 882 ms / 110 MB/s |
| **ANALYSIS** stats total / per snapshot | 3.51 s / 23.4 ms | 1.75 s / 23.4 ms | 696 ms / 23.2 ms | 354 ms / 23.6 ms | 138 ms / 23 ms | 69.3 ms / 23.1 ms |
| quartiles total / per snapshot | 5.27 s / 35.1 ms | 2.55 s / 34 ms | 1.04 s / 34.8 ms | 508 ms / 33.9 ms | 192 ms / 32 ms | 87.4 ms / 29.1 ms |
| post-processing total (warm) / spread | 9.31 s / 3.5 % | 4.54 s / 2.9 % | 1.83 s / 0.99 % | 903 ms / 4.1 % | 349 ms / 4.2 % | 168 ms / 9.6 % |
| **AD-HOC WORKFLOW** sim + post | 64.9 s | 32.8 s | 15.7 s | 11.2 s | 6.89 s | 5.73 s |
| extra vs no-output run | 61.5 s | 29.3 s | 12.3 s | 7.72 s | 3.42 s | 2.26 s |
| I/O share (write + read) of workflow | 79 % | 75 % | 65 % | 60 % | 43 % | 36 % |
| unit cost of one snapshot (write+read+analysis) | 401 ms | 384 ms | 400 ms | 502 ms | 550 ms | 735 ms |
| **IN-SITU stats** loop overhead / spread | 14.6 ms / 0.65 % | 15.7 ms / 1.2 % | 7.18 ms / 1.2 % | 5.36 ms / 0.23 % | 1.07 ms / 0.14 % | -6 ms / 2.1 % |
| stats: own timer / per analysis | 31.8 ms / 0.212 ms | 18.4 ms / 0.245 ms | 11.4 ms / 0.381 ms | 8.2 ms / 0.547 ms | 2.27 ms / 0.378 ms | 1.74 ms / 0.58 ms |
| **IN-SITU quartiles** loop overhead / spread | 329 ms / 0.76 % | 193 ms / 1 % | 14.9 ms / 1.1 % | 39.6 ms / 0.55 % | 18.7 ms / 0.24 % | 13.3 ms / 0.64 % |
| quartiles: own timer / per analysis | 402 ms / 2.68 ms | 201 ms / 2.68 ms | 86 ms / 2.87 ms | 41.8 ms / 2.78 ms | 17.5 ms / 2.92 ms | 9.35 ms / 3.12 ms |
| in-situ total run: stats / quartiles | 3.52 s / 3.8 s | 3.49 s / 3.65 s | 3.47 s / 3.5 s | 3.48 s / 3.51 s | 3.47 s / 3.48 s | 3.46 s / 3.48 s |
| bytes written in-situ (seismograms only) | 740 kB | 740 kB | 740 kB | 740 kB | 740 kB | 740 kB |
| **AD-HOC vs IN-SITU** extra time ratio (own timers) | 142 | 133 | 126 | 155 | 173 | 204 |
| extra time ratio (loop overheads, noisy if tiny) | 179 | 141 | 555 | 172 | 173 | 309 |
| in-situ vs ad-hoc results: stats / quartiles (max diff / amplitude) | 7.99e-06 / 9.72e-07 | 5.06e-06 / 9.93e-07 | 5.02e-06 / 7.86e-07 | 4.27e-06 / 5.62e-07 | 1.45e-06 / 2.47e-07 | 7.16e-07 / 1.37e-07 |
| **SEISMOGRAMS** receivers | 19 | 19 | 19 | 19 | 19 | 19 |
| write / read / analysis | 22.6 ms / 4.81 ms / 0.366 ms | 22.6 ms / 4.81 ms / 0.366 ms | 22.6 ms / 4.81 ms / 0.366 ms | 22.6 ms / 4.81 ms / 0.366 ms | 22.6 ms / 4.81 ms / 0.366 ms | 22.6 ms / 4.81 ms / 0.366 ms |
| unit cost of the seismograms | 27.8 ms | 27.8 ms | 27.8 ms | 27.8 ms | 27.8 ms | 27.8 ms |

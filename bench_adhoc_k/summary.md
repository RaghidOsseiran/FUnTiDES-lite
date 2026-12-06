# Ad-hoc workflow benchmark

Medians over 3 repetition(s). Snapshot format: bin-header. Post-processing timed on files just written (warm OS cache, passes >= 2). WORKFLOW = write + read (removed by in-situ); ANALYSIS = compute once data is in memory.

| quantity | M, K=10 | M, K=20 | M, K=50 | M, K=100 | M, K=250 | M, K=500 |
|---|---|---|---|---|---|---|
| nodes / outputs | 8.12e+06 / 150 | 8.12e+06 / 75 | 8.12e+06 / 30 | 8.12e+06 / 15 | 8.12e+06 / 6 | 8.12e+06 / 3 |
| **SIMULATION** total run: none / snap | 3.46 s / 54.4 s | 3.46 s / 34.5 s | 3.46 s / 13.9 s | 3.46 s / 10.3 s | 3.46 s / 6.55 s | 3.46 s / 5.55 s |
| time loop: none / snap | 3.02 s / 54 s | 3.02 s / 34.1 s | 3.02 s / 13.4 s | 3.02 s / 9.77 s | 3.02 s / 6.02 s | 3.02 s / 5.08 s |
| time loop spread: none / snap | 0.92 % / 1.5 % | 0.92 % / 20 % | 0.92 % / 0.49 % | 0.92 % / 0.68 % | 0.92 % / 1.1 % | 0.92 % / 0.38 % |
| computation (kernels): none / snap | 2.94 s / 4.03 s | 2.94 s / 3.99 s | 2.94 s / 3.08 s | 2.94 s / 3.04 s | 2.94 s / 2.99 s | 2.94 s / 2.96 s |
| output overhead on the loop | 50.9 s | 31 s | 10.3 s | 6.75 s | 3 s | 2.06 s |
| step: no output / right after an output | 1.96 ms / 8.68 ms | 1.96 ms / 15.8 ms | 1.96 ms / 5.96 ms | 1.96 ms / 14.4 ms | 1.96 ms / 5.96 ms | 1.96 ms / 5.9 ms |
| check: overhead predicted (write + page migration) / gap | 50.8 s / 125 ms | 31 s / 56.1 ms | 10.3 s / 43.9 ms | 6.8 s / -48 ms | 2.97 s / 33 ms | 2.05 s / 12.5 ms |
| **VOLUME** snapshot per output | 32.5 MB | 32.5 MB | 32.5 MB | 32.5 MB | 32.5 MB | 32.5 MB |
| snapshots total | 4.87 GB | 2.44 GB | 974 MB | 487 MB | 195 MB | 97.4 MB |
| coordinates header (once) | 97.4 MB | 97.4 MB | 97.4 MB | 97.4 MB | 97.4 MB | 97.4 MB |
| seismograms | 740 kB | 740 kB | 740 kB | 740 kB | 740 kB | 740 kB |
| total written (snapshots + header + seismograms) | 4.97 GB | 2.53 GB | 1.07 GB | 585 MB | 293 MB | 196 MB |
| **WORKFLOW** write total / per snapshot | 49.8 s / 332 ms | 29.9 s / 399 ms | 10.2 s / 339 ms | 6.61 s / 441 ms | 2.94 s / 490 ms | 2.03 s / 678 ms |
| write spread / write rate | 1.3 % / 99.8 MB/s | 21 % / 84.6 MB/s | 0.85 % / 105 MB/s | 1.2 % / 88.5 MB/s | 1.4 % / 99.3 MB/s | 0.21 % / 95.8 MB/s |
| read total warm / per snapshot | 405 ms / 2.7 ms | 199 ms / 2.65 ms | 84 ms / 2.8 ms | 42.9 ms / 2.86 ms | 17.9 ms / 2.98 ms | 10.3 ms / 3.42 ms |
| read total pass 1 (cold?) / rate | 43.5 s / 112 MB/s | 21.4 s / 114 MB/s | 8.53 s / 114 MB/s | 4.39 s / 111 MB/s | 1.74 s / 112 MB/s | 861 ms / 113 MB/s |
| **ANALYSIS** stats total / per snapshot | 3.53 s / 23.5 ms | 1.74 s / 23.3 ms | 702 ms / 23.4 ms | 354 ms / 23.6 ms | 141 ms / 23.5 ms | 69.3 ms / 23.1 ms |
| quartiles total / per snapshot | 5.26 s / 35.1 ms | 2.62 s / 34.9 ms | 1.04 s / 34.6 ms | 503 ms / 33.6 ms | 191 ms / 31.8 ms | 86.7 ms / 28.9 ms |
| post-processing total (warm) / spread | 9.26 s / 1.8 % | 4.55 s / 2.7 % | 1.83 s / 2.3 % | 902 ms / 0.59 % | 357 ms / 4.5 % | 169 ms / 8.3 % |
| **AD-HOC WORKFLOW** sim + post | 63.6 s | 39 s | 15.7 s | 11.2 s | 6.91 s | 5.72 s |
| extra vs no-output run | 60.2 s | 35.6 s | 12.2 s | 7.73 s | 3.44 s | 2.26 s |
| I/O share (write + read) of workflow | 79 % | 77 % | 65 % | 59 % | 43 % | 36 % |
| unit cost of one snapshot (write+read+analysis) | 393 ms | 460 ms | 400 ms | 501 ms | 549 ms | 733 ms |
| **SEISMOGRAMS** receivers | 19 | 19 | 19 | 19 | 19 | 19 |
| write / read / analysis | 22.8 ms / 4.99 ms / 0.358 ms | 22.8 ms / 4.99 ms / 0.358 ms | 22.8 ms / 4.99 ms / 0.358 ms | 22.8 ms / 4.99 ms / 0.358 ms | 22.8 ms / 4.99 ms / 0.358 ms | 22.8 ms / 4.99 ms / 0.358 ms |
| unit cost of the seismograms | 28.1 ms | 28.1 ms | 28.1 ms | 28.1 ms | 28.1 ms | 28.1 ms |

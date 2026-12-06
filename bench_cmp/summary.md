# Ad-hoc workflow benchmark

Medians over 3 repetition(s). Snapshot format: bin-header. Post-processing timed on files just written (warm OS cache, passes >= 2). WORKFLOW = write + read (removed by in-situ); ANALYSIS = compute once data is in memory.

| quantity | S, K=100 | M, K=100 | L, K=100 |
|---|---|---|---|
| nodes / outputs | 1.03e+06 / 15 | 8.12e+06 / 15 | 6.45e+07 / 15 |
| **SIMULATION** total run: none / snap | 556 ms / 1.56 s | 3.42 s / 10.2 s | 39.7 s / 84.1 s |
| time loop: none / snap | 356 ms / 1.35 s | 2.99 s / 9.75 s | 37.3 s / 81.7 s |
| time loop spread: none / snap | 1.9 % / 3.3 % | 4.9 % / 7.2 % | 39 % / 1.1 % |
| computation (kernels): none / snap | 330 ms / 400 ms | 2.91 s / 3.03 s | 37.2 s / 36.5 s |
| output overhead on the loop | 997 ms | 6.77 s | 44.4 s |
| step: no output / right after an output | 0.22 ms / 3.19 ms | 1.94 ms / 13.7 ms | 24.8 ms / 72.7 ms |
| check: overhead predicted (write + page migration) / gap | 950 ms / 47.2 ms | 6.81 s / -39 ms | 45.8 s / -1.36 s |
| **VOLUME** snapshot per output | 4.12 MB | 32.5 MB | 258 MB |
| snapshots total | 61.8 MB | 487 MB | 3.87 GB |
| coordinates header (once) | 12.4 MB | 97.4 MB | 774 MB |
| seismograms | 754 kB | 740 kB | 726 kB |
| total written (snapshots + header + seismograms) | 74.9 MB | 585 MB | 4.64 GB |
| **WORKFLOW** write total / per snapshot | 905 ms / 60.4 ms | 6.63 s / 442 ms | 45.1 s / 3.01 s |
| write spread / write rate | 3.2 % / 81.9 MB/s | 11 % / 88.2 MB/s | 0.96 % / 103 MB/s |
| read total warm / per snapshot | 8.32 ms / 0.555 ms | 42.6 ms / 2.84 ms | 580 ms / 38.6 ms |
| read total pass 1 (cold?) / rate | 671 ms / 92.1 MB/s | 4.55 s / 107 MB/s | 35 s / 111 MB/s |
| **ANALYSIS** stats total / per snapshot | 29.5 ms / 1.97 ms | 369 ms / 24.6 ms | 4.32 s / 288 ms |
| quartiles total / per snapshot | 86.6 ms / 5.77 ms | 507 ms / 33.8 ms | 3.87 s / 258 ms |
| post-processing total (warm) / spread | 125 ms / 2.8 % | 922 ms / 6.1 % | 8.77 s / 4.2 % |
| **AD-HOC WORKFLOW** sim + post | 1.68 s | 11.1 s | 92.9 s |
| extra vs no-output run | 1.12 s | 7.69 s | 53.2 s |
| I/O share (write + read) of workflow | 54 % | 60 % | 49 % |
| unit cost of one snapshot (write+read+analysis) | 68.7 ms | 503 ms | 3.59 s |
| **IN-SITU stats** loop overhead / spread | 13.6 ms / 3.8 % | 23.6 ms / 2.2 % | 72.8 ms / 0.57 % |
| stats: own timer / per analysis | 6.53 ms / 0.435 ms | 8.23 ms / 0.549 ms | 28.3 ms / 1.89 ms |
| **IN-SITU quartiles** loop overhead / spread | 5.21 ms / 3.8 % | 61.2 ms / 1.4 % | 909 ms / 5.2 % |
| quartiles: own timer / per analysis | 10.4 ms / 0.693 ms | 42.4 ms / 2.83 ms | 325 ms / 21.7 ms |
| in-situ total run: stats / quartiles | 595 ms / 560 ms | 3.53 s / 3.49 s | 39.9 s / 40.7 s |
| bytes written in-situ (seismograms only) | 754 kB | 740 kB | 726 kB |
| **AD-HOC vs IN-SITU** extra time ratio (own timers) | 66.4 | 152 | 150 |
| extra time ratio (loop overheads, noisy if tiny) | 59.7 | 90.7 | 54.2 |
| in-situ vs ad-hoc results: stats / quartiles (max diff / amplitude) | 3.19e-06 / 8.39e-07 | 4.49e-06 / 5.46e-07 | 3.66e-06 / 7.53e-07 |
| **SEISMOGRAMS** receivers | 19 | 19 | 19 |
| write / read / analysis | 22.8 ms / 5.3 ms / 0.341 ms | 23.2 ms / 4.67 ms / 0.371 ms | 23.9 ms / 4.22 ms / 0.379 ms |
| unit cost of the seismograms | 28.4 ms | 28.3 ms | 28.5 ms |

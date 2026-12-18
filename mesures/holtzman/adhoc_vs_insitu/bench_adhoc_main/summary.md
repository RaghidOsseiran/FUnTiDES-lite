# Ad-hoc workflow benchmark

Medians over 3 repetition(s). Snapshot format: bin-header. Post-processing timed on files just written (warm OS cache, passes >= 2). WORKFLOW = write + read (removed by in-situ); ANALYSIS = compute once data is in memory.

| quantity | S, K=100 | M, K=100 | L, K=100 |
|---|---|---|---|
| nodes / outputs | 1.03e+06 / 15 | 8.12e+06 / 15 | 6.45e+07 / 15 |
| **SIMULATION** total run: none / snap | 559 ms / 1.53 s | 3.44 s / 10.3 s | 25 s / 70 s |
| time loop: none / snap | 365 ms / 1.33 s | 3.01 s / 9.82 s | 22.7 s / 67.7 s |
| time loop spread: none / snap | 3 % / 5.7 % | 0.17 % / 0.35 % | 0.25 % / 0.032 % |
| computation (kernels): none / snap | 340 ms / 402 ms | 2.94 s / 3.04 s | 22.6 s / 23.1 s |
| output overhead on the loop | 968 ms | 6.81 s | 45 s |
| step: no output / right after an output | 0.227 ms / 3.19 ms | 1.96 ms / 14.4 ms | 15.1 ms / 40.3 ms |
| check: overhead predicted (write + page migration) / gap | 936 ms / 31.8 ms | 6.85 s / -43.3 ms | 44.9 s / 121 ms |
| **VOLUME** snapshot per output | 4.12 MB | 32.5 MB | 258 MB |
| snapshots total | 61.8 MB | 487 MB | 3.87 GB |
| seismograms | 754 kB | 740 kB | 726 kB |
| **WORKFLOW** write total / per snapshot | 891 ms / 59.4 ms | 6.66 s / 444 ms | 44.5 s / 2.97 s |
| write spread / write rate | 6.5 % / 69.4 MB/s | 0.66 % / 73.1 MB/s | 0.088 % / 86.9 MB/s |
| read total warm / per snapshot | 12.4 ms / 0.825 ms | 43.5 ms / 2.9 ms | 452 ms / 30.1 ms |
| read total pass 1 (cold?) / rate | 544 ms / 114 MB/s | 4.13 s / 118 MB/s | 32.9 s / 117 MB/s |
| **ANALYSIS** stats total / per snapshot | 30.1 ms / 2 ms | 353 ms / 23.5 ms | 2.82 s / 188 ms |
| quartiles total / per snapshot | 89.5 ms / 5.97 ms | 495 ms / 33 ms | 3.26 s / 217 ms |
| post-processing total (warm) / spread | 130 ms / 11 % | 894 ms / 6.6 % | 6.52 s / 4.9 % |
| **AD-HOC WORKFLOW** sim + post | 1.66 s | 11.2 s | 76.5 s |
| extra vs no-output run | 1.1 s | 7.72 s | 51.5 s |
| I/O share (write + read) of workflow | 54 % | 60 % | 59 % |
| unit cost of one snapshot (write+read+analysis) | 68.2 ms | 504 ms | 3.4 s |
| **SEISMOGRAMS** receivers | 19 | 19 | 19 |
| write / read / analysis | 22.7 ms / 4.43 ms / 0.429 ms | 22 ms / 4.45 ms / 0.377 ms | 23.9 ms / 4.79 ms / 0.382 ms |
| unit cost of the seismograms | 27.6 ms | 26.9 ms | 29.1 ms |

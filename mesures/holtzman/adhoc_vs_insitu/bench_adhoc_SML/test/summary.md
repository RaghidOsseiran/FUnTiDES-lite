# Ad-hoc workflow benchmark

Medians over 1 repetition(s). Snapshot format: bin-header. Post-processing timed on files just written (warm OS cache, passes >= 2). WORKFLOW = write + read (removed by in-situ); ANALYSIS = compute once data is in memory.

| quantity | S, K=100 |
|---|---|
| nodes / outputs | 1.03e+06 / 15 |
| **SIMULATION** total run: none / snap | 574 ms / 1.52 s |
| time loop: none / snap | 371 ms / 1.33 s |
| time loop spread: none / snap | n/a / n/a |
| computation (kernels): none / snap | 341 ms / 406 ms |
| output overhead on the loop | 959 ms |
| step: no output / right after an output | 0.228 ms / 3.17 ms |
| check: overhead predicted (write + page migration) / gap | 921 ms / 37.8 ms |
| **VOLUME** snapshot per output | 4.12 MB |
| snapshots total | 61.8 MB |
| seismograms | 754 kB |
| **WORKFLOW** write total / per snapshot | 877 ms / 58.5 ms |
| write spread / write rate | n/a / 70.5 MB/s |
| read total warm / per snapshot | 9.64 ms / 0.643 ms |
| read total pass 1 (cold?) / rate | 547 ms / 113 MB/s |
| **ANALYSIS** stats total / per snapshot | 28.3 ms / 1.89 ms |
| quartiles total / per snapshot | 85.7 ms / 5.72 ms |
| post-processing total (warm) / spread | 124 ms / n/a |
| **AD-HOC WORKFLOW** sim + post | 1.64 s |
| extra vs no-output run | 1.07 s |
| I/O share (write + read) of workflow | 54 % |
| unit cost of one snapshot (write+read+analysis) | 66.7 ms |
| **SEISMOGRAMS** receivers | 19 |
| write / read / analysis | 22.4 ms / 8.1 ms / 0.915 ms |
| unit cost of the seismograms | 31.4 ms |

# Ad-hoc workflow benchmark

Medians over 1 repetition(s). Snapshot format: bin-header. Post-processing timed on files just written (warm OS cache, passes >= 2). WORKFLOW = write + read (removed by in-situ); ANALYSIS = compute once data is in memory.

| quantity | S, K=100 |
|---|---|
| nodes / outputs | 1.03e+06 / 15 |
| **SIMULATION** total run: none / snap | 561 ms / 1.52 s |
| time loop: none / snap | 363 ms / 1.33 s |
| time loop spread: none / snap | n/a / n/a |
| computation (kernels): none / snap | 338 ms / 396 ms |
| output overhead on the loop | 963 ms |
| step: no output / right after an output | 0.225 ms / 3.17 ms |
| check: overhead predicted (write + page migration) / gap | 941 ms / 21.5 ms |
| **VOLUME** snapshot per output | 4.12 MB |
| snapshots total | 61.8 MB |
| coordinates header (once) | 12.4 MB |
| seismograms | 754 kB |
| total written (snapshots + header + seismograms) | 74.9 MB |
| **WORKFLOW** write total / per snapshot | 897 ms / 59.8 ms |
| write spread / write rate | n/a / 82.7 MB/s |
| read total warm / per snapshot | 7.74 ms / 0.516 ms |
| read total pass 1 (cold?) / rate | 549 ms / 113 MB/s |
| **ANALYSIS** stats total / per snapshot | 28.3 ms / 1.89 ms |
| quartiles total / per snapshot | 87.3 ms / 5.82 ms |
| post-processing total (warm) / spread | 124 ms / n/a |
| **AD-HOC WORKFLOW** sim + post | 1.64 s |
| extra vs no-output run | 1.08 s |
| I/O share (write + read) of workflow | 55 % |
| unit cost of one snapshot (write+read+analysis) | 68 ms |
| **IN-SITU stats** loop overhead / spread | 7.7 ms / n/a |
| stats: own timer / per analysis | 12.3 ms / 0.82 ms |
| **IN-SITU quartiles** loop overhead / spread | 5.3 ms / n/a |
| quartiles: own timer / per analysis | 10.6 ms / 0.71 ms |
| in-situ total run: stats / quartiles | 570 ms / 568 ms |
| bytes written in-situ (seismograms only) | 754 kB |
| **AD-HOC vs IN-SITU** extra time ratio (own timers) | 47.2 |
| extra time ratio (loop overheads, noisy if tiny) | 83.3 |
| in-situ vs ad-hoc results: stats / quartiles (max diff / amplitude) | 3.43e-06 / 6.37e-07 |
| **SEISMOGRAMS** receivers | 19 |
| write / read / analysis | 22.5 ms / 4.48 ms / 0.464 ms |
| unit cost of the seismograms | 27.4 ms |

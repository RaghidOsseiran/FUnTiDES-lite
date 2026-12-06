# Ad-hoc workflow benchmark

Medians over 5 repetition(s). Snapshot format: bin-header. Post-processing timed on files just written (warm OS cache, passes >= 2). WORKFLOW = write + read (removed by in-situ); ANALYSIS = compute once data is in memory.

| quantity | L, K=100 |
|---|---|
| nodes / outputs | 6.45e+07 / 15 |
| **SIMULATION** total run: none / snap | 25 s / 70 s |
| time loop: none / snap | 22.7 s / 67.7 s |
| time loop spread: none / snap | 0.43 % / 0.16 % |
| computation (kernels): none / snap | 22.6 s / 23.1 s |
| output overhead on the loop | 45 s |
| step: no output / right after an output | 15.1 ms / 39.9 ms |
| check: overhead predicted (write + page migration) / gap | 44.9 s / 109 ms |
| **VOLUME** snapshot per output | 258 MB |
| snapshots total | 3.87 GB |
| coordinates header (once) | 774 MB |
| seismograms | 726 kB |
| total written (snapshots + header + seismograms) | 4.64 GB |
| **WORKFLOW** write total / per snapshot | 44.5 s / 2.97 s |
| write spread / write rate | 0.27 % / 104 MB/s |
| read total warm / per snapshot | 464 ms / 30.9 ms |
| read total pass 1 (cold?) / rate | 34 s / 114 MB/s |
| **ANALYSIS** stats total / per snapshot | 2.88 s / 192 ms |
| quartiles total / per snapshot | 3.36 s / 224 ms |
| post-processing total (warm) / spread | 6.7 s / 0.88 % |
| **AD-HOC WORKFLOW** sim + post | 76.7 s |
| extra vs no-output run | 51.7 s |
| I/O share (write + read) of workflow | 59 % |
| unit cost of one snapshot (write+read+analysis) | 3.41 s |
| **IN-SITU stats** loop overhead / spread | 78.1 ms / 0.51 % |
| stats: own timer / per analysis | 14.7 ms / 0.983 ms |
| **IN-SITU quartiles** loop overhead / spread | 318 ms / 0.37 % |
| quartiles: own timer / per analysis | 251 ms / 16.7 ms |
| in-situ total run: stats / quartiles | 25.1 s / 25.3 s |
| bytes written in-situ (seismograms only) | 726 kB |
| **AD-HOC vs IN-SITU** extra time ratio (own timers) | 195 |
| extra time ratio (loop overheads, noisy if tiny) | 131 |
| in-situ vs ad-hoc results: stats / quartiles (max diff / amplitude) | 3.54e-06 / 7.37e-07 |
| **SEISMOGRAMS** receivers | 19 |
| write / read / analysis | 24.8 ms / 4.6 ms / 0.368 ms |
| unit cost of the seismograms | 29.8 ms |

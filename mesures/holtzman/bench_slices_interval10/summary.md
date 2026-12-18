# Outputs: none vs full snapshots vs z-slices

Medians over 3 repetition(s). Snapshot format: bin. Post-processing timed on files just written (warm OS cache, passes >= 2).

| quantity | size 100 | size 200 |
|---|---|---|
| nodes / outputs per run | 8.12e+06 / 150 | 6.45e+07 / 150 |
| DISK bytes per output: snapshot / slice | n/a / 162 kB | n/a / 643 kB |
| DISK ratio snapshot / slice | n/a | n/a |
| I/O write per output: snapshot / slice (extract + write) | n/a / 0.503 ms + 6.12 ms | n/a / 0.188 ms + 10.1 ms |
| I/O write-time ratio snapshot / slice | n/a | n/a |
| I/O write time spread (max-min)/median: snapshot / slice | n/a / 24 % | n/a / 7 % |
| COMPUTE step, no output run | 1.9 ms | 15.1 ms |
| COMPUTE step after an output: snap / slice | n/a / 2.01 ms | n/a / 15.3 ms |
| COMPUTE other steps: snap / slice | n/a / 1.89 ms | n/a / 15.1 ms |
| time loop: none / snap / slice | 2.96 s / n/a / 3.96 s | 22.7 s / n/a / 24.3 s |
| time loop spread (max-min)/median: none / snap / slice | 0.78 % / n/a / 5.7 % | 2.8 % / n/a / 1.6 % |
| output overhead on the loop: snap / slice | n/a / 999 ms | n/a / 1.51 s |
| SIMULATION gain of slices | n/a (n/a) | n/a (n/a) |
| POST per file read / cut / stats: volume | n/a / n/a / n/a | n/a / n/a / n/a |
| POST per file read / stats: slice | n/a / n/a | n/a / n/a |
| POST all files: volume / slice | n/a / n/a | n/a / n/a |
| WORKFLOW loop + post: snap / slice | n/a / n/a | n/a / n/a |
| WORKFLOW gain of slices | n/a | n/a |

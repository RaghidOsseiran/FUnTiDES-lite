# Outputs: none vs full snapshots vs z-slices

Medians over 3 repetition(s). Snapshot format: csv-header. Post-processing timed on files just written (warm OS cache, passes >= 2).

| quantity | S (50) | M (100) | L (200) |
|---|---|---|---|
| nodes / outputs per run | 1.03e+06 / 15 | 8.12e+06 / 15 | 6.45e+07 / 15 |
| DISK bytes per output: snapshot / slice | 9.97 MB / n/a | 70.6 MB / n/a | 524 MB / n/a |
| DISK ratio snapshot / slice | n/a | n/a | n/a |
| I/O write per output: snapshot / slice (extract + write) | 227 ms / n/a + n/a | 1.54 s / n/a + n/a | 11.6 s / n/a + n/a |
| I/O write-time ratio snapshot / slice | n/a | n/a | n/a |
| I/O write time spread (max-min)/median: snapshot / slice | 0.2 % / n/a | 0.65 % / n/a | 0.88 % / n/a |
| COMPUTE step, no output run | 0.211 ms | 1.9 ms | 14.9 ms |
| COMPUTE step after an output: snap / slice | 3.17 ms / n/a | 5.6 ms / n/a | 40.3 ms / n/a |
| COMPUTE other steps: snap / slice | 0.278 ms / n/a | 1.91 ms / n/a | 15 ms / n/a |
| time loop: none / snap / slice | 330 ms / 3.9 s / n/a | 2.95 s / 26.1 s / n/a | 22.4 s / 197 s / n/a |
| time loop spread (max-min)/median: none / snap / slice | 9.3 % / 0.15 % / n/a | 0.54 % / 0.52 % / n/a | 1.7 % / 0.73 % / n/a |
| output overhead on the loop: snap / slice | 3.57 s / n/a | 23.1 s / n/a | 174 s / n/a |
| SIMULATION gain of slices | n/a (n/a) | n/a (n/a) | n/a (n/a) |
| POST per file read / cut / stats: volume | n/a / n/a / n/a | n/a / n/a / n/a | n/a / n/a / n/a |
| POST per file read / stats: slice | n/a / n/a | n/a / n/a | n/a / n/a |
| POST all files: volume / slice | n/a / n/a | n/a / n/a | n/a / n/a |
| WORKFLOW loop + post: snap / slice | n/a / n/a | n/a / n/a | n/a / n/a |
| WORKFLOW gain of slices | n/a | n/a | n/a |

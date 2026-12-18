# Outputs: none vs full snapshots vs z-slices

Medians over 3 repetition(s). Snapshot format: csv. Post-processing timed on files just written (warm OS cache, passes >= 2).

| quantity | S (50) | M (100) | L (200) |
|---|---|---|---|
| nodes / outputs per run | 1.03e+06 / 15 | 8.12e+06 / 15 | 6.45e+07 / 15 |
| DISK bytes per output: snapshot / slice | 24.7 MB / n/a | 187 MB / n/a | 1.45 GB / n/a |
| DISK ratio snapshot / slice | n/a | n/a | n/a |
| I/O write per output: snapshot / slice (extract + write) | 629 ms / n/a + n/a | 4.7 s / n/a + n/a | 36.5 s / n/a + n/a |
| I/O write-time ratio snapshot / slice | n/a | n/a | n/a |
| I/O write time spread (max-min)/median: snapshot / slice | 0.12 % / n/a | 0.18 % / n/a | 0.46 % / n/a |
| COMPUTE step, no output run | 0.214 ms | 1.92 ms | 15.3 ms |
| COMPUTE step after an output: snap / slice | 2.77 ms / n/a | 5.84 ms / n/a | 56.2 ms / n/a |
| COMPUTE other steps: snap / slice | 0.282 ms / n/a | 1.98 ms / n/a | 15.2 ms / n/a |
| time loop: none / snap / slice | 334 ms / 9.93 s / n/a | 2.98 s / 73.7 s / n/a | 23 s / 571 s / n/a |
| time loop spread (max-min)/median: none / snap / slice | 2.8 % / 0.092 % / n/a | 1.2 % / 0.12 % / n/a | 2.3 % / 0.44 % / n/a |
| output overhead on the loop: snap / slice | 9.6 s / n/a | 70.7 s / n/a | 548 s / n/a |
| SIMULATION gain of slices | n/a (n/a) | n/a (n/a) | n/a (n/a) |
| POST per file read / cut / stats: volume | n/a / n/a / n/a | n/a / n/a / n/a | n/a / n/a / n/a |
| POST per file read / stats: slice | n/a / n/a | n/a / n/a | n/a / n/a |
| POST all files: volume / slice | n/a / n/a | n/a / n/a | n/a / n/a |
| WORKFLOW loop + post: snap / slice | n/a / n/a | n/a / n/a | n/a / n/a |
| WORKFLOW gain of slices | n/a | n/a | n/a |

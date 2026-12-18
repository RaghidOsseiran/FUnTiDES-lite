# Outputs: none vs full snapshots vs z-slices

Medians over 3 repetition(s). Snapshot format: bin-header. Post-processing timed on files just written (warm OS cache, passes >= 2).

| quantity | S (50) | M (100) | L (200) |
|---|---|---|---|
| nodes / outputs per run | 1.03e+06 / 15 | 8.12e+06 / 15 | 6.45e+07 / 15 |
| DISK bytes per output: snapshot / slice | 4.12 MB / n/a | 32.5 MB / n/a | 258 MB / n/a |
| DISK ratio snapshot / slice | n/a | n/a | n/a |
| I/O write per output: snapshot / slice (extract + write) | 58.8 ms / n/a + n/a | 434 ms / n/a + n/a | 2.9 s / n/a + n/a |
| I/O write-time ratio snapshot / slice | n/a | n/a | n/a |
| I/O write time spread (max-min)/median: snapshot / slice | 23 % / n/a | 2.1 % / n/a | 0.15 % / n/a |
| COMPUTE step, no output run | 0.236 ms | 1.91 ms | 15.2 ms |
| COMPUTE step after an output: snap / slice | 3.06 ms / n/a | 14.4 ms / n/a | 39.7 ms / n/a |
| COMPUTE other steps: snap / slice | 0.242 ms / n/a | 1.92 ms / n/a | 15.1 ms / n/a |
| time loop: none / snap / slice | 369 ms / 1.3 s / n/a | 2.96 s / 9.69 s / n/a | 22.9 s / 66.6 s / n/a |
| time loop spread (max-min)/median: none / snap / slice | 11 % / 16 % / n/a | 3 % / 1.3 % / n/a | 0.66 % / 0.059 % / n/a |
| output overhead on the loop: snap / slice | 935 ms / n/a | 6.73 s / n/a | 43.7 s / n/a |
| SIMULATION gain of slices | n/a (n/a) | n/a (n/a) | n/a (n/a) |
| POST per file read / cut / stats: volume | n/a / n/a / n/a | n/a / n/a / n/a | n/a / n/a / n/a |
| POST per file read / stats: slice | n/a / n/a | n/a / n/a | n/a / n/a |
| POST all files: volume / slice | n/a / n/a | n/a / n/a | n/a / n/a |
| WORKFLOW loop + post: snap / slice | n/a / n/a | n/a / n/a | n/a / n/a |
| WORKFLOW gain of slices | n/a | n/a | n/a |

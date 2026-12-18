# Outputs: none vs full snapshots vs z-slices

Medians over 3 repetition(s). Snapshot format: bin. Post-processing timed on files just written (warm OS cache, passes >= 2).

| quantity | S (50) | M (100) | L (200) |
|---|---|---|---|
| nodes / outputs per run | 1.03e+06 / 15 | 8.12e+06 / 15 | 6.45e+07 / 15 |
| DISK bytes per output: snapshot / slice | 16.5 MB / n/a | 130 MB / n/a | 1.03 GB / n/a |
| DISK ratio snapshot / slice | n/a | n/a | n/a |
| I/O write per output: snapshot / slice (extract + write) | 179 ms / n/a + n/a | 1.32 s / n/a + n/a | 10.2 s / n/a + n/a |
| I/O write-time ratio snapshot / slice | n/a | n/a | n/a |
| I/O write time spread (max-min)/median: snapshot / slice | 0.27 % / n/a | 0.71 % / n/a | 1.1 % / n/a |
| COMPUTE step, no output run | 0.216 ms | 1.9 ms | 15.3 ms |
| COMPUTE step after an output: snap / slice | 3.47 ms / n/a | 5.99 ms / n/a | 40.3 ms / n/a |
| COMPUTE other steps: snap / slice | 0.288 ms / n/a | 1.91 ms / n/a | 15.3 ms / n/a |
| time loop: none / snap / slice | 338 ms / 3.2 s / n/a | 2.96 s / 22.9 s / n/a | 23 s / 176 s / n/a |
| time loop spread (max-min)/median: none / snap / slice | 11 % / 0.25 % / n/a | 0.37 % / 0.61 % / n/a | 1.5 % / 1.1 % / n/a |
| output overhead on the loop: snap / slice | 2.87 s / n/a | 19.9 s / n/a | 153 s / n/a |
| SIMULATION gain of slices | n/a (n/a) | n/a (n/a) | n/a (n/a) |
| POST per file read / cut / stats: volume | n/a / n/a / n/a | n/a / n/a / n/a | n/a / n/a / n/a |
| POST per file read / stats: slice | n/a / n/a | n/a / n/a | n/a / n/a |
| POST all files: volume / slice | n/a / n/a | n/a / n/a | n/a / n/a |
| WORKFLOW loop + post: snap / slice | n/a / n/a | n/a / n/a | n/a / n/a |
| WORKFLOW gain of slices | n/a | n/a | n/a |

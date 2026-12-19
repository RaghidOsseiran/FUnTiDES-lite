# Benchmark du pilotage

Médianes sur 5 répétition(s). Pendant chaque exécution « charge externe », le binaire pilote est relancé en boucle en alternant les fréquences 10 et 20. Temps de pilotage = clé metrics 'piloting_time'. Gap ~ 0 means piloting_s explains the whole loop overhead; a clearly positive gap is a hidden cost, a negative one overlap or noise.

| quantity | S, pilote | M, pilote | L, pilote |
|---|---|---|---|
| nodes / steps | 1.03e+06 / 1499 | 8.12e+06 / 1499 | 6.45e+07 / 1499 |
| **PILOTING** time (median) | 0.0182 ms | 0.0216 ms | 0.0224 ms |
| min / max | 0.0177 ms / 0.0185 ms | 0.0213 ms / 0.0255 ms | 0.0218 ms / 0.0227 ms |
| spread | 4.2 % | 20 % | 4 % |
| average per step (assumes all steps; metrics give one total) | 1.21e-05 ms | 1.44e-05 ms | 1.49e-05 ms |
| piloting file size at end | n/a | n/a | n/a |
| **SIMULATION** total run: none / pilot | 537 ms / 524 ms | 3.21 s / 3.22 s | 23.4 s / 23.4 s |
| time loop: none / pilot | 330 ms / 329 ms | 2.96 s / 2.97 s | 22.6 s / 22.7 s |
| time loop spread: none / pilot | 8.2 % / 2.3 % | 2 % / 1.3 % | 0.49 % / 0.58 % |
| computation (kernels): none / pilot | 318 ms / 317 ms | 2.86 s / 2.87 s | 22.6 s / 22.6 s |
| loop with concurrent pilote (alternating 10/20) | 329 ms | 2.96 s | 22.7 s |
| total with concurrent pilote (alternating 10/20) | 522 ms | 3.22 s | 23.4 s |
| computation with concurrent pilote (alternating 10/20) | 314 ms | 2.86 s | 22.6 s |
| **OVERHEAD** on the loop | -1.2 ms | 8.05 ms | 27.9 ms |
| loop overhead relative to no-piloting loop | -0.36 % | 0.27 % | 0.12 % |
| on the total run | -13.3 ms | 13.1 ms | 26.7 ms |
| piloting share of loop / of total run | 0.0055 % / 0.0035 % | 0.00073 % / 0.00067 % | 9.9e-05 % / 9.6e-05 % |
| check: loop overhead - piloting time (gap) / relative | -1.22 ms / -6.7e+03 % | 8.03 ms / 3.7e+04 % | 27.9 ms / 1.2e+05 % |

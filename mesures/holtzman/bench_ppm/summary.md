# In-situ visualisation (PPM): cost per image and overhead on the time loop

Median [min, max] over 5 repetitions. Order 2, dt 0.001 s, timemax 1.5 s, one output every 100 steps. Overhead = time loop of the case - median time loop of the baseline (no output). 'sync' = every file fsync'ed (persistence time, in the fsync column); otherwise the write time is the one seen by the application (page cache).

## S (50), 1.03e+06 nodes

| case | time loop | overhead | overhead % | per image | extract | minmax | render | transfer | encode | write | fsync | bytes / output | step after output |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| baseline | 326 ms [324 ms, 330 ms] |  |  |  |  |  |  |  |  |  |  |  | 208 µs |
| slice | 370 ms [368 ms, 375 ms] | 44.8 ms [42.8 ms, 49.2 ms] | 13.7 % | 2.57 ms | 105 µs |  |  |  |  | 2.47 ms |  | 40.8 kB | 274 µs |
| slice sync | 380 ms [376 ms, 382 ms] | 54.1 ms [49.9 ms, 55.9 ms] | 16.6 % | 2.85 ms | 99.1 µs |  |  |  |  | 2.75 ms |  | 40.8 kB | 288 µs |
| gpu_p6 | 378 ms [374 ms, 386 ms] | 52.3 ms [48.3 ms, 60.5 ms] | 16.1 % | 2.51 ms | 0.0139 µs | 63.1 µs | 88.1 µs | 11.9 µs | 2.89 µs | 2.37 ms | 0.0223 µs | 30.7 kB | 269 µs |
| gpu_p6 sync | 380 ms [368 ms, 387 ms] | 54 ms [42.6 ms, 60.8 ms] | 16.6 % | 2.53 ms | 0.0135 µs | 33.4 µs | 88.5 µs | 11.8 µs | 3 µs | 797 µs | 1.59 ms | 30.7 kB | 246 µs |
| gpu_p3 | 395 ms [384 ms, 417 ms] | 68.9 ms [58.7 ms, 91.2 ms] | 21.1 % | 3.47 ms | 0.0141 µs | 30.3 µs | 90 µs | 12.4 µs | 30 µs | 3.31 ms | 0.0234 µs | 122 kB | 248 µs |
| gpu_p3 sync | 395 ms [384 ms, 403 ms] | 69.1 ms [58.6 ms, 77.6 ms] | 21.2 % | 3.59 ms | 0.0139 µs | 30.5 µs | 87.6 µs | 12 µs | 30.4 µs | 885 µs | 2.53 ms | 122 kB | 249 µs |
| host_p6 | 372 ms [370 ms, 380 ms] | 46.4 ms [44.2 ms, 53.9 ms] | 14.2 % | 2.46 ms | 104 µs | 12.9 µs | 60.9 µs | 0.0121 µs | 2.86 µs | 2.28 ms | 0.0222 µs | 30.7 kB | 282 µs |
| host_p6 sync | 374 ms [368 ms, 389 ms] | 48.8 ms [42.8 ms, 63 ms] | 15 % | 2.47 ms | 105 µs | 12.9 µs | 60.6 µs | 0.0124 µs | 2.87 µs | 833 µs | 1.45 ms | 30.7 kB | 271 µs |
| host_p3 | 389 ms [387 ms, 406 ms] | 63.6 ms [61.3 ms, 79.9 ms] | 19.5 % | 3.6 ms | 107 µs | 12.9 µs | 60.9 µs | 0.0125 µs | 30.6 µs | 3.39 ms | 0.0229 µs | 122 kB | 284 µs |
| host_p3 sync | 385 ms [385 ms, 401 ms] | 59.6 ms [59.4 ms, 74.8 ms] | 18.3 % | 3.49 ms | 105 µs | 12.9 µs | 60.8 µs | 0.0124 µs | 30.8 µs | 855 µs | 2.42 ms | 122 kB | 285 µs |
| gpu_p6_yz | 378 ms [368 ms, 394 ms] | 52.3 ms [41.9 ms, 68.7 ms] | 16.1 % | 2.49 ms | 0.0145 µs | 29.8 µs | 87.5 µs | 11.9 µs | 2.96 µs | 2.35 ms | 0.0252 µs | 30.7 kB | 234 µs |
| gpu_p6_yz sync | 376 ms [373 ms, 390 ms] | 50.3 ms [47.5 ms, 64.5 ms] | 15.4 % | 2.52 ms | 0.0145 µs | 60.5 µs | 87.9 µs | 11.9 µs | 2.91 µs | 854 µs | 1.45 ms | 30.7 kB | 255 µs |
| host_p6_yz | 583 ms [570 ms, 585 ms] | 257 ms [244 ms, 260 ms] | 79.1 % | 13.4 ms | 10.6 ms | 13 µs | 61.2 µs | 0.0122 µs | 3.36 µs | 2.6 ms | 0.0301 µs | 30.7 kB | 2.67 ms |
| host_p6_yz sync | 577 ms [571 ms, 581 ms] | 251 ms [246 ms, 255 ms] | 77.1 % | 13 ms | 10.6 ms | 13 µs | 60.8 µs | 0.0127 µs | 3.41 µs | 798 µs | 1.52 ms | 30.7 kB | 2.67 ms |
| gpu_p6_fixed | 384 ms [376 ms, 391 ms] | 58.2 ms [50.2 ms, 65.6 ms] | 17.9 % | 2.57 ms | 0.0139 µs | 0.0318 µs | 115 µs | 11.7 µs | 1.97 µs | 2.45 ms | 0.0239 µs | 30.7 kB | 249 µs |
| gpu_p6_fixed sync | 372 ms [367 ms, 376 ms] | 46.7 ms [41.3 ms, 50 ms] | 14.3 % | 2.37 ms | 0.0141 µs | 0.0281 µs | 138 µs | 12 µs | 1.97 µs | 822 µs | 1.43 ms | 30.7 kB | 253 µs |
| gpu_p6_nearest | 376 ms [371 ms, 386 ms] | 50.7 ms [45.7 ms, 59.9 ms] | 15.6 % | 2.65 ms | 0.0145 µs | 62.4 µs | 87.5 µs | 11.9 µs | 2.94 µs | 2.52 ms | 0.0223 µs | 30.7 kB | 266 µs |
| gpu_p6_nearest sync | 375 ms [373 ms, 383 ms] | 49.1 ms [47 ms, 57.2 ms] | 15.1 % | 2.6 ms | 0.013 µs | 61.8 µs | 85.7 µs | 11.8 µs | 2.97 µs | 868 µs | 1.44 ms | 30.7 kB | 251 µs |
| gpu_p6_gll | 377 ms [373 ms, 382 ms] | 51.5 ms [47.3 ms, 56.1 ms] | 15.8 % | 2.47 ms | 0.0152 µs | 63.1 µs | 88.7 µs | 12.1 µs | 3.02 µs | 2.32 ms | 0.0269 µs | 30.7 kB | 256 µs |
| gpu_p6_gll sync | 374 ms [368 ms, 389 ms] | 48.6 ms [42.3 ms, 63.6 ms] | 14.9 % | 2.4 ms | 0.0132 µs | 60.6 µs | 88.6 µs | 11.9 µs | 2.95 µs | 855 µs | 1.41 ms | 30.7 kB | 255 µs |

Images in-situ (gpu_p6) vs raw slice + ad-hoc rendering in Python (same plane, same interval, same image), per output:

|  | disk: image / slice | loop overhead: image / slice | ad-hoc rendering: cold / warm read | ad-hoc cold: read / render / write |
|---|---|---|---|---|
| no sync | 30.7 kB / 40.8 kB | 3.49 ms / 2.98 ms | 3.52 ms / 3.34 ms | 1.12 ms / 291 µs / 2.11 ms |
| sync | 30.7 kB / 40.8 kB | 3.6 ms / 3.61 ms | 3.42 ms / 3.55 ms | 1.13 ms / 279 µs / 2.01 ms |

## M (100), 8.12e+06 nodes

| case | time loop | overhead | overhead % | per image | extract | minmax | render | transfer | encode | write | fsync | bytes / output | step after output |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| baseline | 2.95 s [2.94 s, 2.95 s] |  |  |  |  |  |  |  |  |  |  |  | 1.89 ms |
| slice | 3.03 s [3.02 s, 3.05 s] | 80 ms [69.3 ms, 96.8 ms] | 2.71 % | 5.33 ms | 437 µs |  |  |  |  | 4.89 ms |  | 162 kB | 2.02 ms |
| slice sync | 3.04 s [3.03 s, 3.07 s] | 95.1 ms [84.3 ms, 122 ms] | 3.22 % | 6.56 ms | 440 µs |  |  |  |  | 6.12 ms |  | 162 kB | 2.02 ms |
| gpu_p6 | 3 s [2.99 s, 3.02 s] | 53.3 ms [45 ms, 67.8 ms] | 1.81 % | 3.89 ms | 0.0168 µs | 26.3 µs | 109 µs | 22.5 µs | 3.21 µs | 3.73 ms | 0.0304 µs | 121 kB | 1.92 ms |
| gpu_p6 sync | 3 s [3 s, 3.01 s] | 55.9 ms [49.8 ms, 63.2 ms] | 1.9 % | 3.96 ms | 0.0159 µs | 26.7 µs | 114 µs | 22.4 µs | 3.27 µs | 1.06 ms | 2.73 ms | 121 kB | 1.91 ms |
| gpu_p3 | 3.07 s [3.06 s, 3.08 s] | 117 ms [115 ms, 133 ms] | 3.98 % | 8.2 ms | 0.0166 µs | 26.6 µs | 113 µs | 23.8 µs | 109 µs | 7.96 ms | 0.0432 µs | 485 kB | 1.92 ms |
| gpu_p3 sync | 3.07 s [3.06 s, 3.1 s] | 118 ms [116 ms, 153 ms] | 3.99 % | 8.16 ms | 0.0175 µs | 26.7 µs | 84.3 µs | 22.9 µs | 110 µs | 1.13 ms | 6.79 ms | 485 kB | 1.93 ms |
| host_p6 | 3.02 s [3.01 s, 3.03 s] | 66.4 ms [63.5 ms, 77.6 ms] | 2.25 % | 4.39 ms | 446 µs | 49.2 µs | 241 µs | 0.0125 µs | 3.43 µs | 3.66 ms | 0.0442 µs | 121 kB | 2.02 ms |
| host_p6 sync | 3.01 s [3.01 s, 3.02 s] | 64.1 ms [62.4 ms, 74.9 ms] | 2.17 % | 4.4 ms | 447 µs | 49.5 µs | 242 µs | 0.0128 µs | 3.61 µs | 979 µs | 2.67 ms | 121 kB | 2.02 ms |
| host_p3 | 3.09 s [3.08 s, 3.1 s] | 137 ms [128 ms, 153 ms] | 4.64 % | 9.13 ms | 447 µs | 49.1 µs | 242 µs | 0.0127 µs | 111 µs | 8.29 ms | 0.0465 µs | 485 kB | 2.03 ms |
| host_p3 sync | 3.08 s [3.08 s, 3.09 s] | 135 ms [133 ms, 139 ms] | 4.58 % | 8.99 ms | 443 µs | 49.3 µs | 242 µs | 0.0128 µs | 111 µs | 1.18 ms | 6.97 ms | 485 kB | 2.03 ms |
| gpu_p6_yz | 3.01 s [3 s, 3.02 s] | 64.9 ms [53.8 ms, 68.1 ms] | 2.2 % | 4.5 ms | 0.0168 µs | 488 µs | 108 µs | 22.7 µs | 3.67 µs | 3.87 ms | 0.0335 µs | 121 kB | 1.93 ms |
| gpu_p6_yz sync | 3.01 s [3 s, 3.02 s] | 59.7 ms [51.3 ms, 74.5 ms] | 2.02 % | 4.37 ms | 0.0151 µs | 487 µs | 107 µs | 22.5 µs | 3.62 µs | 1.22 ms | 2.49 ms | 121 kB | 1.91 ms |
| host_p6_yz | 4.38 s [4.37 s, 4.41 s] | 1.43 s [1.42 s, 1.46 s] | 48.6 % | 84.6 ms | 80.6 ms | 50 µs | 242 µs | 0.0125 µs | 5.43 µs | 3.81 ms | 0.0607 µs | 121 kB | 13.1 ms |
| host_p6_yz sync | 4.39 s [4.38 s, 4.4 s] | 1.44 s [1.43 s, 1.46 s] | 49 % | 85.3 ms | 81.2 ms | 49.8 µs | 243 µs | 0.0129 µs | 5.03 µs | 1.1 ms | 2.49 ms | 121 kB | 13.2 ms |
| gpu_p6_fixed | 3 s [3 s, 3.01 s] | 54 ms [49.9 ms, 63.4 ms] | 1.83 % | 3.93 ms | 0.0169 µs | 0.0413 µs | 129 µs | 22.4 µs | 2.68 µs | 3.78 ms | 0.0407 µs | 121 kB | 1.91 ms |
| gpu_p6_fixed sync | 3.01 s [3.01 s, 3.02 s] | 59.7 ms [56.7 ms, 67.1 ms] | 2.03 % | 4.09 ms | 0.016 µs | 0.0493 µs | 128 µs | 23.1 µs | 2.61 µs | 1.26 ms | 2.67 ms | 121 kB | 1.92 ms |
| gpu_p6_nearest | 3.02 s [3 s, 3.07 s] | 67.9 ms [49.6 ms, 125 ms] | 2.3 % | 4.13 ms | 0.0172 µs | 26.5 µs | 83.6 µs | 22.8 µs | 3.43 µs | 4 ms | 0.0465 µs | 121 kB | 1.93 ms |
| gpu_p6_nearest sync | 3 s [2.99 s, 3.02 s] | 50.5 ms [45.8 ms, 73.5 ms] | 1.71 % | 3.8 ms | 0.0173 µs | 26.1 µs | 80.4 µs | 23.7 µs | 3.59 µs | 951 µs | 2.72 ms | 121 kB | 1.93 ms |
| gpu_p6_gll | 3.01 s [3 s, 3.01 s] | 57.1 ms [52 ms, 60.6 ms] | 1.94 % | 4.08 ms | 0.0136 µs | 26.6 µs | 114 µs | 22.2 µs | 3.67 µs | 3.91 ms | 0.0429 µs | 121 kB | 1.92 ms |
| gpu_p6_gll sync | 3 s [3 s, 3.01 s] | 51.1 ms [48.7 ms, 58.7 ms] | 1.73 % | 3.73 ms | 0.0147 µs | 26.4 µs | 114 µs | 22.3 µs | 3.24 µs | 981 µs | 2.59 ms | 121 kB | 1.91 ms |

Images in-situ (gpu_p6) vs raw slice + ad-hoc rendering in Python (same plane, same interval, same image), per output:

|  | disk: image / slice | loop overhead: image / slice | ad-hoc rendering: cold / warm read | ad-hoc cold: read / render / write |
|---|---|---|---|---|
| no sync | 121 kB / 162 kB | 3.56 ms / 5.33 ms | 6.21 ms / 5.52 ms | 2.41 ms / 709 µs / 3.06 ms |
| sync | 121 kB / 162 kB | 3.73 ms / 6.34 ms | 6.9 ms / 5.37 ms | 2.41 ms / 712 µs / 3.23 ms |

## L (200), 6.45e+07 nodes

| case | time loop | overhead | overhead % | per image | extract | minmax | render | transfer | encode | write | fsync | bytes / output | step after output |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| baseline | 22.5 s [22.5 s, 22.5 s] |  |  |  |  |  |  |  |  |  |  |  | 14.9 ms |
| slice | 22.6 s [22.6 s, 22.6 s] | 156 ms [147 ms, 168 ms] | 0.693 % | 9.76 ms | 181 µs |  |  |  |  | 9.58 ms |  | 643 kB | 15.2 ms |
| slice sync | 22.6 s [22.6 s, 22.7 s] | 161 ms [151 ms, 188 ms] | 0.714 % | 10.7 ms | 185 µs |  |  |  |  | 10.5 ms |  | 643 kB | 15.2 ms |
| gpu_p6 | 22.6 s [22.6 s, 22.6 s] | 128 ms [121 ms, 139 ms] | 0.57 % | 8.33 ms | 0.0204 µs | 137 µs | 105 µs | 62.3 µs | 5.77 µs | 8.02 ms | 0.0631 µs | 482 kB | 15 ms |
| gpu_p6 sync | 22.6 s [22.6 s, 22.6 s] | 133 ms [113 ms, 143 ms] | 0.59 % | 8.63 ms | 0.0262 µs | 137 µs | 103 µs | 65.9 µs | 6.02 µs | 1.19 ms | 7.01 ms | 482 kB | 14.9 ms |
| gpu_p3 | 22.8 s [22.8 s, 22.8 s] | 328 ms [325 ms, 345 ms] | 1.46 % | 21.9 ms | 0.0268 µs | 138 µs | 103 µs | 64.2 µs | 427 µs | 21.2 ms | 0.0769 µs | 1.93 MB | 15 ms |
| gpu_p3 sync | 22.8 s [22.8 s, 22.8 s] | 326 ms [319 ms, 330 ms] | 1.45 % | 22 ms | 0.0183 µs | 136 µs | 105 µs | 64.1 µs | 428 µs | 1.3 ms | 19.9 ms | 1.93 MB | 15 ms |
| host_p6 | 22.6 s [22.6 s, 22.6 s] | 160 ms [151 ms, 164 ms] | 0.711 % | 9.94 ms | 183 µs | 195 µs | 916 µs | 0.013 µs | 6.07 µs | 8.64 ms | 0.0818 µs | 482 kB | 15.2 ms |
| host_p6 sync | 22.6 s [22.6 s, 22.7 s] | 152 ms [147 ms, 202 ms] | 0.677 % | 9.57 ms | 186 µs | 195 µs | 915 µs | 0.0135 µs | 6.1 µs | 1.18 ms | 7.05 ms | 482 kB | 15.2 ms |
| host_p3 | 22.8 s [22.8 s, 22.8 s] | 346 ms [343 ms, 363 ms] | 1.54 % | 22.7 ms | 191 µs | 194 µs | 920 µs | 0.0131 µs | 444 µs | 21 ms | 0.0768 µs | 1.93 MB | 15.3 ms |
| host_p3 sync | 22.8 s [22.8 s, 22.8 s] | 358 ms [354 ms, 360 ms] | 1.59 % | 23.4 ms | 187 µs | 195 µs | 917 µs | 0.0131 µs | 443 µs | 1.66 ms | 19.7 ms | 1.93 MB | 15.2 ms |
| gpu_p6_yz | 22.6 s [22.6 s, 22.6 s] | 126 ms [120 ms, 130 ms] | 0.56 % | 8.46 ms | 0.0299 µs | 115 µs | 116 µs | 63.8 µs | 5.22 µs | 8.16 ms | 0.0621 µs | 482 kB | 14.9 ms |
| gpu_p6_yz sync | 22.6 s [22.6 s, 22.6 s] | 127 ms [122 ms, 140 ms] | 0.566 % | 8.58 ms | 0.0281 µs | 117 µs | 115 µs | 62.5 µs | 5.61 µs | 1.2 ms | 7.04 ms | 482 kB | 14.9 ms |
| host_p6_yz | 23.3 s [23.3 s, 23.4 s] | 857 ms [848 ms, 893 ms] | 3.81 % | 34.5 ms | 25.4 ms | 206 µs | 929 µs | 0.0127 µs | 8.1 µs | 7.94 ms | 0.0899 µs | 482 kB | 37.6 ms |
| host_p6_yz sync | 23.3 s [23.3 s, 23.4 s] | 861 ms [845 ms, 891 ms] | 3.83 % | 34.7 ms | 25.5 ms | 205 µs | 926 µs | 0.0131 µs | 7.62 µs | 1.15 ms | 6.79 ms | 482 kB | 37.3 ms |
| gpu_p6_fixed | 22.6 s [22.6 s, 22.6 s] | 127 ms [115 ms, 141 ms] | 0.566 % | 8.54 ms | 0.0184 µs | 0.114 µs | 186 µs | 64.3 µs | 4.34 µs | 8.29 ms | 0.0619 µs | 482 kB | 14.9 ms |
| gpu_p6_fixed sync | 22.6 s [22.6 s, 22.6 s] | 131 ms [118 ms, 140 ms] | 0.584 % | 8.48 ms | 0.0196 µs | 0.162 µs | 192 µs | 62.9 µs | 4.43 µs | 1.2 ms | 6.96 ms | 482 kB | 14.9 ms |
| gpu_p6_nearest | 22.6 s [22.6 s, 22.7 s] | 133 ms [120 ms, 180 ms] | 0.591 % | 8.05 ms | 0.0198 µs | 138 µs | 104 µs | 62.1 µs | 5.53 µs | 7.74 ms | 0.0569 µs | 482 kB | 14.9 ms |
| gpu_p6_nearest sync | 22.6 s [22.6 s, 22.7 s] | 141 ms [119 ms, 187 ms] | 0.626 % | 8.79 ms | 0.021 µs | 137 µs | 102 µs | 63.4 µs | 5.71 µs | 1.23 ms | 7.25 ms | 482 kB | 15 ms |
| gpu_p6_gll | 22.6 s [22.6 s, 22.6 s] | 143 ms [125 ms, 146 ms] | 0.638 % | 8.49 ms | 0.0209 µs | 139 µs | 107 µs | 62.1 µs | 5.83 µs | 8.18 ms | 0.0753 µs | 482 kB | 15 ms |
| gpu_p6_gll sync | 22.6 s [22.6 s, 22.6 s] | 137 ms [122 ms, 153 ms] | 0.608 % | 8.69 ms | 0.0197 µs | 140 µs | 107 µs | 61.9 µs | 5.86 µs | 1.14 ms | 7.19 ms | 482 kB | 14.9 ms |

Images in-situ (gpu_p6) vs raw slice + ad-hoc rendering in Python (same plane, same interval, same image), per output:

|  | disk: image / slice | loop overhead: image / slice | ad-hoc rendering: cold / warm read | ad-hoc cold: read / render / write |
|---|---|---|---|---|
| no sync | 482 kB / 643 kB | 8.54 ms / 10.4 ms | 18.8 ms / 12.5 ms | 7.2 ms / 3.1 ms / 7.75 ms |
| sync | 482 kB / 643 kB | 8.84 ms / 10.7 ms | 17.5 ms / 13.7 ms | 6.84 ms / 2.9 ms / 7.78 ms |


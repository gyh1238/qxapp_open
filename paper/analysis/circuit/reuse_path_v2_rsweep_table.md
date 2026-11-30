# Template copy-count sweep (AQ, Fez without failed links)

| Copies | Shots | Time per shot (ms, best mapping) | QPU time (ms, best mapping, incl. initialization and repetition) | QPU time, median (ms) |
|---:|---:|---:|---:|---:|
| 1 | 132 | 0.329 | 76.44 | 78.70 |
| 2 | 66 | 0.345 | 39.26 | 39.94 |
| 3 | 44 | 0.356 | 26.65 | 28.27 |
| 4 | 33 | 0.364 | 20.26 | 28.63 |
| 5 | 27 | 0.482 | 19.75 | 23.41 |
| 6 | 22 | 0.458 | 15.57 | 21.28 |
| 7 | 19 | 0.597 | 16.10 | 21.21 |

Best mapping = minimum `with_delay_ms` over 16 transpiler seeds (0–15); the same seed gives the minimum time per shot.
Shots = ceil(132 / copies). QPU time = shots × (time per shot + 0.25 ms).
Template: `reuse_path_v2_rsweep.py` (parameters left unbound, compiled once per copies and seed).

## Template vs synthesized compilation

| Copies | Shots | Template, time per shot min (ms) | Template, QPU time min (ms) | Template, QPU time median (ms) | Synthesized, time per shot min (ms) | Synthesized, QPU time min (ms) | Synthesized, QPU time median (ms) | Synthesized as stored: shots, QPU time min (ms) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 132 | 0.329 | 76.44 | 78.70 | 0.335 | 77.17 | 78.15 | 114, 66.64 |
| 2 | 66 | 0.345 | 39.26 | 39.94 | 0.340 | 38.94 | 39.23 | 57, 33.63 |
| 3 | 44 | 0.356 | 26.65 | 28.27 | 0.369 | 27.24 | 30.65 | 38, 23.52 |
| 4 | 33 | 0.364 | 20.26 | 28.63 | 0.426 | 22.29 | 26.21 | 29, 19.59 |
| 5 | 27 | 0.482 | 19.75 | 23.41 | 0.549 | 21.57 | 23.06 | 23, 18.37 |
| 6 | 22 | 0.458 | 15.57 | 21.28 | 0.495 | 16.39 | 20.80 | 19, 14.16 |
| 7 | 19 | 0.597 | 16.10 | 21.21 | 0.739 | 18.80 | 21.55 | 17, 16.82 |

Template: 16 seeds per copy count. Synthesized: `circuit_scalable_v2_fez_k1_rsweep.jsonl`, 8 seeds per copy count; its QPU times are recomputed at the same shots (ceil(132 / copies)) as shots × (time per shot + 0.25 ms). The last column is the value stored in that file, at its own shot count.

## Totals with initialization and repetition delay

Per-shot initialization and repetition delay is reset 1,584 ns plus rep_delay 250 µs, 0.251584 ms. Total = shots × (time per shot + 0.251584 ms).

| Copies | Seed | Shots | Time per shot (ms) | Total (ms) |
|---:|---:|---:|---:|---:|
| 1 | 9 | 132 | 0.329080 | 76.65 |
| 2 | 15 | 66 | 0.344844 | 39.36 |
| 3 | 4 | 44 | 0.355752 | 26.72 |
| 4 | 14 | 33 | 0.364004 | 20.31 |
| 5 | 2 | 27 | 0.481608 | 19.80 |
| 6 | 9 | 22 | 0.457568 | 15.60 |
| 7 | 9 | 19 | 0.597448 | 16.13 |

6 copies: 22 × 0.457568 = 10.07 ms (circuit) and 22 × 0.251584 = 5.53 ms (initialization and repetition). The constraint-only circuit under the same conditions is in [`constraint_only_r6.json`](constraint_only_r6.json) (0.384696 ms, seed 7).

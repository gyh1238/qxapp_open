# Circuit time: constraint only vs. constraint + objective

The two circuits of the objective-amplification figure (4 UEs, 3 O-RUs, at
most 2 UEs per O-RU, two amplitude-amplification rounds) are rebuilt from the
actual code, transpiled and scheduled with the same backend settings, and
compared in circuit time per shot and in circuit time until the optimum is
observed. All times are **estimates** computed on a frozen `ibm_fez` snapshot.
No hardware was run and no IBM job was submitted.

## Circuits

| Name | Construction | Qubits | Measured qubits |
|---|---|---:|---:|
| `objective` | Reference circuit [`qxapp_reference_circuit.qpy`](../../reproducibility/fez/inputs/qxapp_reference_circuit.qpy); statevector fidelity 1.0 with `v5_build_iteration_circuit(RATE, 2, 3.0, 2)` of the solver snapshot | 17 | 15 |
| `constraint` | Constraint only. The utility rotations and the cost qubit `aux6` are removed; `S_G` is controlled only by `bad[0:3]` and `S_0` only by `assign[0:8] + bad[0:3]` | 16 | 14 |
| `lambda0` | For reference: the same builder with λ = 0, which removes only the rotations and keeps `aux6`, the 7-control `S_G`, and the 15-control `S_0` | 17 | 15 |

All three circuits apply `A` and then repeat `S_G → A† → S_0 → A` twice, so
`A` is applied three times, `A†` twice, and `S_G` and `S_0` twice each. The
feasibility logic (no `11` per UE, exact count per O-RU, `bad` raised on
overflow) is identical in all three.

`cnt` (aux0–2) is removed from the reflection controls in `constraint` for
the following reason. `A` returns `cnt` to `|0>` for every basis input. In the
objective circuit these qubits are reused as the cost register and can be
nonzero, but without rotations they are always zero. The accepted joint
distributions of `constraint` (16 qubits) and `lambda0` (17 qubits) agree to
within 1.0e-15.

The three circuits share the acceptance condition, the utility input, and the
bitstring order.

- Acceptance: all measured aux bits are 0
- Utility: Round7 `RATE = [[17.01, 0, 1.19], [4.55, 0, 2.58], [0, 5.78, 1.80], [1.40, 0, 13.77]]`, λ = 3
- Bitstring: `q7 … q0` = `UE4, UE3, UE2, UE1`
- Optimal assignment: `10010000` (index 144), utility 41.11

## 1. Assignment distributions

The accepted conditional distributions from the statevector were compared with
the 256 states of the [assignment-probability CSV](../assignment_probabilities.csv).

| Item | constraint | objective |
|---|---:|---:|
| Max. absolute difference from the CSV | 1.6e-15 | 5.0e-15 |
| Optimum probability among accepted outcomes | 1.851852 % (= 1/54) | 24.329349 % |
| Capacity-violating mass among accepted outcomes | 0 (< 1e-31) | 0 (< 1e-31) |

The 54 feasible assignments and the utility and feasibility columns of the CSV
also match values recomputed from `RATE`. The inputs were not changed.

## 2. Backend and transpilation

| Item | Value |
|---|---|
| Backend | `ibm_fez` snapshot (`reproducibility/fez/snapshot`, backend version 1.2.8, 156 qubits, dt = 4 ns) |
| Transpile | `optimization_level=2`, `seed_transpiler=2`, `scheduling_method="asap"`, one copy |
| Basis | The level-2 setting of the single-copy analysis. The objective circuit with seed 2 has 33,090 CZ, depth 70,909, and 702,408 dt = 2.809632 ms |
| Included | The initial `A`, both rounds of `S_G`, `A†`, `S_0`, `A`, and one final measurement (1.56 µs, all measured qubits in parallel) |
| Excluded | Reset, repetition delay between shots, classical input processing, compilation, upload, queueing, and result transfer |
| Environment | Python 3.11.1, Qiskit 1.2.4, qiskit-ibm-runtime 0.30.0 |

In the Fez snapshot every qubit and pair used has CZ 84 ns, SX and X 24 ns,
RZ 0 ns (virtual), and measurement 1,560 ns. The scheduled duration places
these on the ASAP schedule; it is not the gate count times a typical time.

## 3. Circuit comparison (seed 2)

| Item | constraint | lambda0 | objective | objective − constraint |
|---|---:|---:|---:|---:|
| **Before transpilation (logical circuit, `A` expanded)** | | | | |
| Gates | 1,062 | 1,094 | 1,354 | +292 |
| Depth | 546 | 548 | 593 | +47 |
| **Before transpilation (Fez basis without routing, opt 0)** | | | | |
| Gates | 119,008 | 122,002 | 126,902 | +7,894 |
| Depth | 79,011 | 81,441 | 82,306 | +3,295 |
| CZ | 12,244 | 12,552 | 13,032 | +788 |
| 2-qubit depth | 10,227 | 10,543 | 10,655 | +428 |
| **After Fez transpilation** | | | | |
| Gates (without delays) | 125,051 | 130,413 | 135,050 | +9,999 |
| Depth (with / without delays) | 69,202 / 68,516 | 71,093 / 70,383 | 70,909 / 70,173 | +1,707 / +1,657 |
| 2-qubit gates (CZ) | 30,597 | 31,976 | 33,090 | +2,493 (+8.1 %) |
| 2-qubit depth | 24,470 | 25,403 | 25,279 | +809 |
| Physical qubits used | 16 | 21 | 17 | |
| Plain sum of all gate times | 4,138.9 µs | 4,324.8 µs | 4,471.9 µs | |
| **Scheduled duration (1 shot, with measurement)** | **2,729.904 µs** | 2,825.376 µs | **2,809.632 µs** | **+79.728 µs (+2.92 %)** |
| Before measurement (unitary part) | 2,728.344 µs | 2,823.816 µs | 2,808.072 µs | +79.728 µs |
| CZ / 1-qubit gates on the critical path | 24,468 / 28,043 | 25,400 / 28,759 | 25,276 / 28,537 | +808 / +494 |

The scheduled duration is fully explained by one critical path. For the
objective circuit: 25,276 critical-path CZ × 84 ns + 28,537 SX/X × 24 ns +
1.56 µs measurement = 2,809.632 µs. About 76 % of all CZ lie on the critical
path, so the circuit is mostly sequential, but it is still 37 % shorter than
the plain sum of all gate times (4.47 ms).

### Transpiler seed sensitivity (seeds 0–9)

| Circuit | Min | Median | Max | Median CZ |
|---|---:|---:|---:|---:|
| constraint | 2,715.036 µs (seed 9) | 2,735.130 µs | 2,797.476 µs | 30,507 |
| lambda0 | 2,746.920 µs (seed 3) | 2,814.954 µs | 2,858.844 µs | 31,443.5 |
| objective | 2,809.632 µs (seed 2) | 2,887.626 µs | 2,941.532 µs | 32,940.5 |

| Same-seed difference | Min | Median | Max | Seeds with increase |
|---|---:|---:|---:|---:|
| objective − constraint | +79.728 µs | +143.400 µs (+5.23 %) | +204.404 µs | 10/10 |
| lambda0 − constraint (wider reflections) | −11.544 µs | +56.748 µs | +133.428 µs | 9/10 |
| objective − lambda0 (rotations) | −15.744 µs | +80.832 µs | +194.612 µs | 9/10 |

Seed 2 was chosen as the shortest duration of the objective circuit over the
ten seeds, so its difference (+79.7 µs) is the smallest of the ten. Comparing
the medians of each circuit gives +152.5 µs (+5.58 %); comparing the minima
gives +94.6 µs (+3.48 %).

Values for every seed are in [fez_seed_sweep.csv](results/fez_seed_sweep.csv).

## 4. Where the extra time comes from

Both circuits run two amplification rounds, but the repeated blocks differ.

| Added element | Per block (no routing) | Times applied | Total CZ | Block-sum 2-qubit depth |
|---|---|---:|---:|---:|
| Utility rotations: eight 2-control RY and 20 X wraps per `A`/`A†` | CZ 96, 2-qubit depth 24 | 5 (3 `A` + 2 `A†`) | +480 | +120 |
| Wider `S_G`: controls 3 → 7 (four cost qubits) | CZ 14 → 104, 2-qubit depth 14 → 95 | 2 | +180 | +162 |
| Wider `S_0`: controls 11 → 15 (`cnt`, `aux6`) | CZ 168 → 232, 2-qubit depth 162 → 226 | 2 | +128 | +128 |
| Total | | | **+788** | +410 |

Measured on the whole circuit decomposed without routing, the 2-qubit depth
increases as follows; it differs slightly from the block sum because adjacent
blocks overlap differently.

- Rotations (`lambda0` → `objective`): +112
- Wider reflections (`constraint` → `lambda0`): +316
- Total: +428

- **Rotations add many CZ but little critical path.** The rotations of the
  four UEs act on different `assign` pairs and different cost qubits and run
  in parallel, so the 96 CZ of one block take only 24 two-qubit layers. Over
  five applications they add +480 CZ (61 % of the increase) but only +112
  two-qubit depth (26 %).
- **Wider reflections add more critical path than CZ.** With cost qubits,
  `S_G` must also check cost = 0000 for a good state, and `S_0` must reflect
  over the cost qubits too. These multi-controlled X gates decompose into
  serial chains toward one target and do not parallelize: +308 CZ (39 %) but
  +316 two-qubit depth (74 %).
- **Routing amplifies the difference.** The CZ difference of +788 without
  routing becomes +2,493 on heavy-hex for seed 2 and +2,433.5 at the seed
  median. For seed 2 the critical path grows by 808 CZ and 494 one-qubit
  gates, i.e. +67.9 µs and +11.9 µs, +79.7 µs in total.
- **Unexpected result: with seed 2, `lambda0` is 15.7 µs slower than
  `objective`.** `lambda0` only removes gates from `objective`, but with seed 2
  routing used 21 physical qubits, lengthened the SWAP paths, and gave a
  2-qubit depth of 25,403 against 25,279 for objective. Changing only the seed
  moves a circuit's duration by 3.0–4.7 % above its minimum, the same size as
  the 2.9 % added by the rotations (paired median). The rotation effect is
  therefore judged from paired comparisons over ten seeds, not from one seed;
  `objective − constraint` is positive for all ten.

In short, adding the objective lengthens the estimated circuit time per shot
by 2.9–7.5 % depending on the seed (2.9 % for seed 2, 5.2 % paired median).
The longer critical path comes more from the two reflections widened to
include the cost qubits than from the rotations themselves.

## 5. Circuit time until the optimum is observed

The circuit time per shot differs from the total circuit time needed to
obtain the optimum. The values below assume the ideal probability
distribution and independent shots. The totals are the seed-2 scheduled
duration × number of shots, not a success time measured on hardware. Reset
and the wait between shots are not included.

| Item | constraint | objective |
|---|---:|---:|
| Acceptance probability per shot | 99.5885 % | 82.2623 % |
| Conditional optimum probability among accepted outcomes | 1.8519 % | 24.3293 % |
| Optimum probability per shot | **1.8442 %** | **20.0139 %** |
| Expected shots until the optimum is first observed | 54.2 | 5.0 |
| Minimum shots to observe the optimum at least once with ≥ 95 % | **161** (95.006 %) | **14** (95.613 %) |
| Circuit time per shot (seed 2) | 2.729904 ms | 2.809632 ms |
| Total circuit time for 161 / 14 shots | **439.515 ms** | **39.335 ms** |
| Same total with the seed-median duration | 440.356 ms | 40.427 ms |

1.85 % and 24.33 % are conditional on acceptance; per shot they become 1.84 %
and 20.01 % after multiplying by the acceptance probability. Constraint only
has a higher acceptance because its initial success probability 54/81 = 0.667
becomes sin²(5·asin√0.667) = 99.59 % after two rounds. With the utility
weights, the objective circuit starts at 0.0507 and reaches 82.26 % after two
rounds.

With the objective, one shot is 2.9 % longer but the required shots drop from
161 to 14, so the total circuit time to observe the optimum with 95 %
probability is about 11.2 times shorter.

## Files

| File | Content |
|---|---|
| [`circuit_timing.py`](circuit_timing.py) | Circuit construction, distribution check, structure analysis, Fez transpilation and scheduling, critical path, shot counts |
| [`results/circuit_timing.json`](results/circuit_timing.json) | Settings, input SHA-256, reproduction checks, structure, schedule, and gate durations of the three circuits, seed summary, optimum-observation figures |
| [`results/fez_seed_sweep.csv`](results/fez_seed_sweep.csv) | CZ, depth, duration, and critical path for 3 circuits × seeds 0–9 |
| [`results/ideal_distributions.csv`](results/ideal_distributions.csv) | Accepted joint and conditional probabilities of the 256 states (three circuits) |
| [`results/run_log.txt`](results/run_log.txt) | Run log |
| `SHA256SUMS` | File integrity |

## Rerun

Create the [Fez environment](../../reproducibility/fez/requirements.txt)
(Python 3.11, Qiskit 1.2.4, qiskit-ibm-runtime 0.30.0) in
`paper/supplementary/objective_amplification/simulations` and run the script.
It takes about five minutes with six workers; the number of workers only
affects the compile-time column.

```sh
python -m venv reproducibility/.venv
reproducibility/.venv/bin/python -m pip install -r reproducibility/fez/requirements.txt
reproducibility/.venv/bin/python objective/circuit_timing/circuit_timing.py --workers 6
```

On Windows, use `reproducibility/.venv/Scripts/python.exe` instead of
`reproducibility/.venv/bin/python`. The script stops before timing if

- the SHA-256 of the solver snapshot, the assignment-probability CSV, or the
  Fez inputs differs, or
- the distributions do not match the CSV within 1e-10.

It returns exit code 1 if the objective seed-2 result differs from the
recorded one. Results go to `objective/circuit_timing/results/` by default;
use `--out` to change this.

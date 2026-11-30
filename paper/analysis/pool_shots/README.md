# Measurement outcomes needed for a candidate pool

`pool_size_shots.py` estimates how many measurement outcomes of the 4 UE × 3
O-RU traffic-steering circuit (at most two UEs per O-RU, 54 feasible
assignments, one round of objective amplification) are needed before P
distinct feasible assignments have been observed, for P = 4, 8, 16, 32.

| Condition | Source | Method |
|---|---|---|
| `fez_noise` | 960 outcomes of the IBM Fez noise simulation, 208 of them feasible (`../circuit/fez_noise_rows_v2/AQ_rows.jsonl`) | random orderings of the recorded outcomes |
| `noise_free` | exact output distribution (`../circuit/fez_noise_rows_v2/AQ_ideal.json`) | independent draws from the distribution |
| `aq2_aux_free` | exact distribution of the objective-amplification circuit (`paper/supplementary/objective_amplification/simulations/objective/circuit_timing/results/ideal_distributions.csv`) | independent draws from the distribution |
| `uniform` | every 8-bit outcome equally likely | exact calculation |

Each of the 100,000 replays of `fez_noise` reads the 960 recorded outcomes in
a random order. The recorded outcomes are independent shots, so the first n
outcomes of a random order are also n independent shots, and the share of
replays that reach P distinct assignments within n outcomes is an unbiased
estimate of the probability for n new shots. Drawing with replacement from the
960 records instead repeats individual records and underestimates this
probability.

With six parallel circuit copies, the shot count for a pool size is the
smallest S whose 6S outcomes reach P distinct assignments with at least
98.5 % probability: 7, 12, 22, and 50 shots for P = 4, 8, 16, and 32. For
P = 16, the 132 outcomes of 22 shots suffice in 98.6 % of the replays; runs
with 2,000 replays give 98.45–98.60 %, and the manuscript states 98.5 %.

```sh
python pool_size_shots.py pool_size_shots.json pool_size_shots.csv
```

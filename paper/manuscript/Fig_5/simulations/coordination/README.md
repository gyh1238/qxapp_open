# Fig. 5 — UE-order, local search, and candidate-pool coordination

Data and code to reproduce Fig. 5 and its numbers. UE-order processes UEs in
UE ID order without sorting by utility. Local search is a separate blue curve;
both methods use the same neighborhood and P = 16.

![Fig. 5](output/Fig5_UE_order_local_search.png)

[PNG, 600 dpi](output/Fig5_UE_order_local_search.png) · [PDF](output/Fig5_UE_order_local_search.pdf) · [SVG](output/Fig5_UE_order_local_search.svg) · [All coordinates (CSV)](output/Fig5_UE_order_local_search_data.csv) · [Methods](METHODS.md) · [Full-rerun check](validation/full_reproduction.json)

## Reproduce

This folder runs on its own. `reproduce.py` unpacks the data and sets the
paths. All results go to a separate `--out` folder; stored results are never
overwritten.

Tested with Python 3.12.14, NumPy 2.3.5, SciPy 1.17.0, and Matplotlib 3.10.8.
The full rerun also needs `g++` with C++17, because it checks the assignments
against the C++ implementation. Redrawing the figure does not.

```bash
cd "paper/manuscript/Fig_5/simulations/coordination"
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

# Average the stored raw data and redraw the figure.
python reproduce.py --mode plot --out reproduced/plot

# Recompute all eight curves on the 100 networks.
python reproduce.py --mode all --workers 4 --out reproduced/all
```

On Windows, activate the environment with `.venv\Scripts\activate`. The full
rerun was tested on Linux/WSL with `g++`.

The figure is written to `<out>/output/Fig5_UE_order_local_search.{png,pdf,svg}`
and the checks to `<out>/verification.json`. The input files are first checked
by SHA-256, and the run succeeds only if the results match the stored
coordinates and raw data within 1e-9. The PNG was compared pixel by pixel with
the original in the same environment. PDF/SVG timestamps and identifiers can
differ.

## Plotted values

Percent of the central optimal utility. The starting point is the safe core of
the pools' best candidates without the conflicting UEs; it is a different
measure from the local assignment performance in Fig. 4.

| Curve | Start (%) | After coordination or final (%) | Color |
|---|---:|---:|---|
| Q-xApp, P = 8 | 71.0850224666 | 94.0332448731 | light red |
| Q-xApp, P = 16 | 71.0850224666 | 96.3651305986 | red |
| Q-xApp, P = 32 | 71.0850224666 | 98.2020890344 | dark red |
| Classical exact top-16 | 71.0850224666 | 96.3604307407 | yellow |
| UE-order + neighborhood | 64.3792362766 | 81.8539986658 | light blue |
| Local search + neighborhood | 65.0245395085 | 89.0487557211 | blue |
| Fixed-priority ConMit | 69.9329761528 | 85.8821731067 | gray |
| Negotiation-based ConMit | 69.9329761528 | 96.7867707738 | green |

The final value of negotiation is at L = 9. The other methods keep their
coordination result from L = 1.5 on.

## Settings and aggregation

- One frozen workload: 100 networks (seeds 0–99), 10 xApps/domains, 30 O-RUs,
  and 86 UEs (60 interior, 26 boundary). PRB capacities per domain are 7/7/6.
- UE-order and local search: 20 shared global UE ID re-labelings per network,
  2,000 network/order pairs in total. After re-labeling, UE-order still
  processes UEs in ID order. The workload generator numbers the 60 interior
  UEs before the 26 boundary UEs, so with the original IDs UE-order always
  handles the boundary UEs last; the re-labelings remove this property of the
  generator. With the original IDs, UE-order reaches 81.57 % at L = 1 and
  89.30 % after coordination, instead of 64.38 % and 81.85 %. Local search
  gives 65.02 % and 89.05 % in both cases. The original-ID results are kept
  in `experiment/saved_results.zip` (`output/summary.csv`, condition
  `original_ids`) and are not averaged into the figure.
- Q-xApp, exact, and both ConMit curves: the 100 networks with the original
  IDs, without re-labeling.
- Each curve is the arithmetic mean of the per-network percentages. For
  UE-order and local search, the 20 orders are averaged within a network
  first. The stored CI is a t interval over the 100 network means
  (t = 1.984217).
- Q-xApp follows the ideal amplified-probability model. All feasible local
  configurations S of a domain are enumerated and sampled 1,024 times from
  p(S) ∝ exp[2R (U(S)/U_max − 1)] with amplification parameter R = 22
  (`amplified_probabilities` in `experiment/source_code/workload.py`); the
  pool keeps the 16 distinct samples of highest utility. This reproduction is
  neither a QPU run nor a gate-level noise simulation. The 22 shots of the
  latency estimate come from a separate analysis of the 4 UE × 3 O-RU circuit
  under the IBM Fez noise model (`paper/analysis/pool_shots/`), not from these
  runs.
- Fig. 5 compares the pools of UE-order, local search, and exact top-16. A
  deterministic beam-search pool of the same size under the same coordination
  rules reaches 97.13 %, 0.76 pp above Q-xApp (paired 95 % CI +0.32 to
  +1.25 pp; `paper/analysis/pool_sweep/results/pool_summary.json`).

## Contents

| Path | Role |
|---|---|
| `plot_fig5.py`, `figure_style.py` | Coordinate aggregation and plotting |
| `output/` | Three figure formats, coordinates of the eight methods, plot checks |
| `experiment/source_code/` | UE-order, local search, neighborhood, coordinator, workload, and evaluation code |
| `experiment/run_comparison.py` | Regenerates the raw data: 100 networks × (original IDs + 20 re-labelings) × 3 implementations |
| `experiment/saved_results.zip` | Raw data, local results, pool records, aggregates, and reference data; unpacked by the driver |
| `experiment/references/`, `verify_port.py` | Comparison of the C++ local search and its Python port on 300 inputs |
| `baselines/runner.py` | Pool sampling, gap coordination, and ConMit of the Fig. 5 workload |
| `baselines/recompute.py` | Recomputes the Q-xApp, exact, and ConMit curves and cross-checks the central optimum (DP/MILP) |
| `data/figure_data.csv` | Coordinates of the Q-xApp, exact, and ConMit curves |
| `validation/` | Full-rerun, plotting, and image checks |
| `PROVENANCE.json`, `source_provenance.json`, `SHA256SUMS.txt` | Provenance and file integrity |

The third implementation in `run_comparison.py` (Hungarian minimal repair) is
a regression check and is not plotted. It differs from the bounded Hungarian
of ConMit. Fig. 4 data and code are outside this package.

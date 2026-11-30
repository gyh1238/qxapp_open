#!/usr/bin/env python3
import csv
import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
NOISY_ROWS = BASE / "circuit" / "fez_noise_rows_v2" / "AQ_rows.jsonl"
IDEAL_AQ = BASE / "circuit" / "fez_noise_rows_v2" / "AQ_ideal.json"
IDEAL_AQ2 = (BASE.parent / "supplementary" / "objective_amplification" / "simulations" / "objective"
             / "circuit_timing" / "results" / "ideal_distributions.csv")

POOLS = (4, 8, 16, 32)
LEVELS = (0.95, 0.985)
COPIES = 6
BUDGET = 132
TRIALS = 100_000
SEED = 20261121


def decode(index):
    cells = [(index >> (2 * u)) & 3 for u in range(4)]
    if 3 in cells or any(cells.count(c) > 2 for c in range(3)):
        return None
    return tuple(cells)


FEASIBLE = np.array([decode(a) is not None for a in range(256)])


def quantile(values, level):
    ordered = np.sort(np.asarray(values, dtype=float))
    return float(ordered[math.ceil(level * ordered.size) - 1])


def first_hits(order):
    seen, hits = set(), {}
    for position, label in enumerate(order, 1):
        if label >= 0 and label not in seen:
            seen.add(label)
            if len(seen) in POOLS:
                hits[len(seen)] = position
                if len(seen) == POOLS[-1]:
                    break
    return [hits.get(p, math.inf) for p in POOLS]


def summarize(samples):
    out = {}
    for column, pool in enumerate(POOLS):
        values = samples[:, column]
        entry = {"reached_share": float(np.isfinite(values).mean())}
        for level in LEVELS:
            need = quantile(values, level)
            key = f"{100 * level:g}"
            entry[f"outcomes_at_{key}"] = need
            shots = math.ceil(need / COPIES) if math.isfinite(need) else None
            entry[f"shots_at_{key}"] = shots
            entry[f"probability_at_shots_{key}"] = round(float((values <= shots * COPIES).mean()), 4) if shots else 0.0
        entry[f"filled_within_{BUDGET}_outcomes"] = float((values <= BUDGET).mean())
        out[str(pool)] = entry
    return out


def replay_without_replacement(labels, rng):
    return np.array([first_hits(labels[rng.permutation(labels.size)].tolist()) for _ in range(TRIALS)])


def draw_with_replacement(probabilities, rng, block=4096):
    feasible = np.flatnonzero((probabilities > 0) & FEASIBLE)
    q = probabilities[feasible]
    table = np.append(q, max(1.0 - q.sum(), 0.0))
    table = table / table.sum()
    codes = np.append(feasible, -1)
    rows = []
    for _ in range(TRIALS):
        order = codes[rng.choice(table.size, size=block, p=table)].tolist()
        rows.append(first_hits(order))
    return np.array(rows)


def uniform_exact():
    total = int(FEASIBLE.sum())
    out = {}
    for pool in POOLS:
        state = np.zeros(total + 1)
        state[0] = 1.0
        entry, pending, n = {}, list(LEVELS), 0
        at_budget = None
        while pending or n < BUDGET:
            n += 1
            new = np.zeros(total + 1)
            for k in range(total + 1):
                p_new = (total - k) / 256.0
                new[k] += state[k] * (1 - p_new)
                if k < total:
                    new[k + 1] += state[k] * p_new
            state = new
            done = state[pool:].sum()
            if n == BUDGET:
                at_budget = float(done)
            while pending and done >= pending[0]:
                key = f"{100 * pending.pop(0):g}"
                entry[f"outcomes_at_{key}"] = n
                entry[f"shots_at_{key}"] = math.ceil(n / COPIES)
        entry[f"filled_within_{BUDGET}_outcomes"] = at_budget
        out[str(pool)] = entry
    return out


def main(out_json, out_csv):
    rng = np.random.default_rng(SEED)

    merged = Counter()
    with NOISY_ROWS.open(encoding="utf-8") as stream:
        for line in stream:
            merged.update(json.loads(line)["counts"])
    noisy = np.array([int(k.replace(" ", ""), 2) & 0xFF for k, v in merged.items() for _ in range(v)])
    noisy_labels = np.where(FEASIBLE[noisy], noisy, -1)

    ideal = json.loads(IDEAL_AQ.read_text(encoding="utf-8"))
    total = sum(ideal.values())
    label = np.zeros(256)
    for key, value in ideal.items():
        label[int(key.replace(" ", ""), 2) & 0xFF] += value / total

    aq2 = np.zeros(256)
    with IDEAL_AQ2.open(encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            aq2[int(row["basis_index"])] = float(row["objective_joint_accepted"])

    result = {
        "instance": {"ues": 4, "orus": 3, "capacity": 2, "feasible_assignments": int(FEASIBLE.sum())},
        "settings": {"pools": POOLS, "levels": LEVELS, "copies": COPIES, "trials": TRIALS, "seed": SEED,
                     "budget_outcomes": BUDGET},
        "conditions": {
            "fez_noise": {
                "source": str(NOISY_ROWS.relative_to(BASE)), "shots": int(noisy.size),
                "label_yield": float((noisy_labels >= 0).mean()),
                "distinct_feasible_in_source": int(np.unique(noisy_labels[noisy_labels >= 0]).size),
                "pools": summarize(replay_without_replacement(noisy_labels, rng)),
            },
            "noise_free": {
                "source": str(IDEAL_AQ.relative_to(BASE)), "shots": int(total),
                "label_yield": float(label[FEASIBLE].sum()),
                "pools": summarize(draw_with_replacement(label, rng)),
            },
            "aq2_aux_free": {
                "source": str(IDEAL_AQ2.relative_to(BASE.parent)),
                "aux_yield": float(aq2[FEASIBLE].sum()),
                "pools": summarize(draw_with_replacement(aq2, rng, block=16384)),
            },
            "uniform": {"label_yield": float(FEASIBLE.sum() / 256), "pools": uniform_exact()},
        },
    }
    Path(out_json).write_text(json.dumps(result, indent=1), encoding="utf-8")

    with open(out_csv, "w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["condition", "pool", "outcomes_at_95", "shots_at_95", "outcomes_at_98.5", "shots_at_98.5",
                         "probability_at_shots_98.5", f"filled_within_{BUDGET}_outcomes"])
        for name, block in result["conditions"].items():
            for pool, entry in block["pools"].items():
                writer.writerow([name, pool, entry["outcomes_at_95"], entry["shots_at_95"],
                                 entry["outcomes_at_98.5"], entry["shots_at_98.5"],
                                 entry.get("probability_at_shots_98.5", ""), round(entry[f"filled_within_{BUDGET}_outcomes"], 4)])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

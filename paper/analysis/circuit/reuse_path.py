#!/usr/bin/env python3
import json
import math
import statistics
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "pool_sweep" / "scripts"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SCRIPTS))

SEEDS = range(8)
COPIES, SHOTS = 6, 19
DT_MS = 4e-6
REPETITION_DELAY_MS = 19 * 0.25
REPS, CHECKS = 200, 8


def percentile_95(values):
    ordered = sorted(values)
    return ordered[math.ceil(0.95 * len(ordered)) - 1]


def post_process(samples, decode, rate):
    seen = {}
    for value in samples:
        cells = decode(value & 0xFF)
        if cells is not None and cells not in seen:
            seen[cells] = sum(rate[u][c] for u, c in enumerate(cells))
    return sorted(seen.items(), key=lambda item: -item[1])[:16]


def worker(seed):
    import numpy as np
    from qiskit import transpile
    from qiskit.circuit import ParameterExpression, ParameterVector

    import sweep_common as rc
    import six_copy_binding as t14
    import param_circuit as t8
    from noise_yield import decode
    from r_tradeoff_sweep import connected_target

    dq = rc.load_module("dqna_ts_archived", t8.ARCHIVED_SOLVER)
    vector = ParameterVector("theta", dq.N_UE * dq.N_CELL)
    rows = [[vector[u * dq.N_CELL + c] for c in range(dq.N_CELL)] for u in range(dq.N_UE)]
    logical = t14.six_copy(t8.build_iteration_param(dq, t8.build_A_param(dq, rows), t8.K_ITER))
    target, _ = connected_target(t8.fez_common.load_fez())
    started = time.monotonic()
    compiled = transpile(logical, target=target, optimization_level=2, seed_transpiler=seed, scheduling_method="asap")
    compile_seconds = time.monotonic() - started

    names, angle_index, slope, offset, positions = Counter(), [], [], [], []
    for position, item in enumerate(compiled.data):
        for parameter in item.operation.params:
            if isinstance(parameter, ParameterExpression) and parameter.parameters:
                if len(parameter.parameters) != 1:
                    raise ValueError("gate depends on more than one angle")
                symbol = next(iter(parameter.parameters))
                base = float(parameter.bind({symbol: 0.0}))
                gain = float(parameter.bind({symbol: 1.0})) - base
                if abs(float(parameter.bind({symbol: 0.7})) - base - 0.7 * gain) > 1e-12:
                    raise ValueError("phase is not linear in the angle")
                names[item.operation.name] += 1
                angle_index.append(symbol.index)
                slope.append(gain)
                offset.append(base)
                positions.append(position)
    angle_index, slope, offset = np.array(angle_index), np.array(slope), np.array(offset)

    rates = [matrix for _, matrix in t14.rate_matrices(REPS + 5)]

    def phases(rate):
        return offset + slope * t8.angles(dq, rate).ravel()[angle_index]

    update_ns = []
    for rate in rates[5:]:
        begin = time.perf_counter_ns()
        phases(rate)
        update_ns.append(time.perf_counter_ns() - begin)

    worst = 0.0
    for rate in rates[:CHECKS]:
        angles = [float(x) for x in t8.angles(dq, rate).ravel()]
        bound = compiled.assign_parameters({vector: angles})
        expected = phases(rate)
        actual = np.array([float(bound.data[p].operation.params[0]) for p in positions])
        worst = max(worst, float(np.abs(expected - actual).max()))

    generator = np.random.default_rng(seed)
    post_ns = []
    for rate in rates[5:]:
        samples = generator.integers(0, 256, 114).tolist()
        begin = time.perf_counter_ns()
        post_process(samples, decode, rate)
        post_ns.append(time.perf_counter_ns() - begin)

    duration_dt = int(compiled.duration)
    return {"seed": seed, "compile_seconds": compile_seconds, "duration_dt": duration_dt, "shot_ms": duration_dt * DT_MS,
            "active_ms": SHOTS * duration_dt * DT_MS, "cz": int(compiled.count_ops().get("cz", 0)),
            "input_dependent_gates": dict(names), "angles": len(vector), "binding_check_max_abs_diff": worst,
            "phase_update_us_median": statistics.median(update_ns) / 1e3, "phase_update_us_p95": percentile_95(update_ns) / 1e3,
            "post_process_us_median": statistics.median(post_ns) / 1e3, "post_process_us_p95": percentile_95(post_ns) / 1e3}


def main(output, workers=8):
    with ProcessPoolExecutor(max_workers=int(workers)) as pool:
        rows = list(pool.map(worker, SEEDS))
    active = [row["active_ms"] for row in rows]
    summary = {"active_ms_median": statistics.median(active), "active_ms_min": min(active), "active_ms_max": max(active),
               "repetition_delay_ms": REPETITION_DELAY_MS,
               "phase_update_us_median": statistics.median(row["phase_update_us_median"] for row in rows),
               "post_process_us_median": statistics.median(row["post_process_us_median"] for row in rows),
               "compile_seconds_median": statistics.median(row["compile_seconds"] for row in rows)}
    Path(output).write_text(json.dumps({"summary": summary, "rows": rows}, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=1))
    for row in rows:
        print(row["seed"], round(row["active_ms"], 2), row["cz"], row["input_dependent_gates"], row["binding_check_max_abs_diff"])


if __name__ == "__main__":
    main(*sys.argv[1:3])

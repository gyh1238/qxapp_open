import csv
import hashlib
import importlib.util
import json
import math
import pathlib
import statistics
import sys
import time

import numpy as np

def find_repository_root():
    for candidate in pathlib.Path(__file__).resolve().parents:
        if (candidate / 'workload').is_dir():
            return candidate
    raise FileNotFoundError('Run inside a Q-xApp repository containing the frozen Fig. 5 release.')


ROOT = find_repository_root()
FINAL = ROOT / 'workload/runner/run_fig5.py'
spec = importlib.util.spec_from_file_location('fig5_probe_final', FINAL)
f = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = f
spec.loader.exec_module(f)
m = f.load_module('fig5_probe_source', f.DEFAULT_SOURCE)
SCENARIOS = ['original', 'qos_priority_1_2_4', 'predetermined_sleep', 'lowload_all_on', 'lowload_sleep']
OUTPUT = pathlib.Path(__file__).resolve().parent


def build(seed, scenario, scale=1.0):
    n = m.generate_network(seed)
    uids = sorted(n.memberships)
    cls = dict(zip(uids, m.stable_rng(seed, 900).choice([1, 2, 4], size=len(uids), p=[0.5, 0.3, 0.2])))
    original_demand = dict(n.weights)
    if scenario.startswith('lowload'):
        n.weights = {uid: int(math.ceil(d / 3.0)) for uid, d in n.weights.items()}
    for p in n.xapps.values():
        if scenario in ('predetermined_sleep', 'lowload_sleep'):
            p.ru_capacities = (7, 7, 0)
        for uid in p.item_ids:
            p.weights[uid] = n.weights[uid]
            p.values[uid] *= scale
            if scenario == 'qos_priority_1_2_4':
                p.values[uid] *= int(cls[uid])
            if scenario.startswith('lowload'):
                p.values[uid] *= n.weights[uid] / original_demand[uid]
    return n, cls


def evaluate(seed, scenario, scale=1.0, crosscheck=False):
    n, cls = build(seed, scenario, scale)
    enumerated = {x: m.enumerate_feasible(n.xapps[x]) for x in n.priority}
    options, bits = m.central_local_options(n, enumerated)
    opt, optplan, _ = m.centralized_optimum(n, options, bits)
    m.validate_plan(n, optplan)
    milp_difference = None
    if crosscheck:
        other, otherplan = m.centralized_optimum_configuration_milp(n, options, bits)
        m.validate_plan(n, otherplan)
        milp_difference = abs(opt - other)
        assert milp_difference <= m.EXACT_TOLERANCE
    ports = {x: f.utility_ranked_portfolio(m, n.xapps[x], seed, enumerated[x], 16)[0] for x in n.priority}
    hybrid, meta = f.gap_coordination(m, n, ports, feasibility_completion=True)
    _, strict = f.gap_coordination(m, n, ports, feasibility_completion=False)
    hp = {}
    for x in n.priority:
        action, _ = f.bounded_hungarian_action(m, n.xapps[x])
        f.validate_action(n.xapps[x], action)
        hp[x] = [m.candidate_from_action(n.xapps[x], action)]
    safe, priority, _ = m.safe_core_and_priority(n, hp)
    trace, reruns = f.negotiation_trace(m, n, hp, safe)
    negotiated, used = f.plan_at_stage(trace, 9)
    plans = {'hybrid': hybrid, 'priority': priority, 'negotiation_L9': negotiated, 'central': optplan}
    row = {'seed': seed, 'scenario': scenario, 'central_utility': opt,
           'offered_load_unique_uid': sum(n.weights.values()) / sum(sum(p.ru_capacities) for p in n.xapps.values()),
           'strict_resolved': int(strict['resolved']), 'completion_switches': meta['completion_switches'],
           'completion_resolved': int(meta['resolved']), 'triggered_reruns': reruns, 'used_reruns_L9': used,
           'milp_dp_abs_difference': milp_difference}
    fingerprints = {}
    for name, plan in plans.items():
        m.validate_plan(n, plan)
        assert not m.conflicts(n, plan)
        chosen = set().union(*(a.items for a in plan.values()))
        assert len(chosen) == sum(len(a.items) for a in plan.values())
        utility = m.plan_utility(n, plan)
        assert utility <= opt + m.EXACT_TOLERANCE
        row[name + '_normalized_utility'] = 100.0 * utility / opt
        row[name + '_selected_uid_pct'] = 100.0 * len(chosen) / len(n.memberships)
        fingerprints[name] = {x: tuple(sorted(a.items)) for x, a in plan.items()}
        if scenario == 'qos_priority_1_2_4':
            for c in (1, 2, 4):
                population = {uid for uid in n.memberships if cls[uid] == c}
                row[name + '_class%d_selected_pct' % c] = 100.0 * len(chosen & population) / len(population)
    return row, enumerated, fingerprints


start = time.perf_counter()
rows = []
scale_check = None
for seed in range(5):
    for scenario in SCENARIOS:
        row, enumeration, plans = evaluate(seed, scenario, crosscheck=(seed == 0))
        rows.append(row)
        print(json.dumps({'seed': seed, 'scenario': scenario, 'elapsed_s': round(time.perf_counter() - start, 2),
                          'hybrid_pct': row['hybrid_normalized_utility'], 'strict': row['strict_resolved'],
                          'completion_switches': row['completion_switches']}), flush=True)
        if seed == 0 and scenario == 'original':
            scaled, scale_enumeration, scale_plans = evaluate(seed, scenario, scale=7.0)
            max_difference = max(float(np.max(np.abs(m.amplified_probabilities(enumeration[x][1]) -
                                                     m.amplified_probabilities(scale_enumeration[x][1])))) for x in enumeration)
            scale_check = {'seed': seed, 'scale': 7.0, 'max_probability_abs_difference': max_difference,
                           'same_selected_uid_sets_all_methods': plans == scale_plans,
                           'max_normalized_utility_abs_difference': max(abs(row[k] - scaled[k]) for k in row if k.endswith('_normalized_utility'))}
    if seed >= 2 and time.perf_counter() - start > 110:
        print('PILOT truncated at n=%d due to runtime.' % (seed + 1), flush=True)
        break

summary = {}
for scenario in SCENARIOS:
    subset = [row for row in rows if row['scenario'] == scenario]
    numeric_keys = [key for key, val in subset[0].items() if isinstance(val, (int, float)) and key != 'seed']
    summary[scenario] = {'n': len(subset), 'means': {key: statistics.mean(row[key] for row in subset if row[key] is not None) for key in numeric_keys},
                         'strict_resolved_seeds': sum(row['strict_resolved'] for row in subset),
                         'completion_switch_total': sum(row['completion_switches'] for row in subset)}
result = {'status': 'exploratory_pilot_only', 'elapsed_seconds': time.perf_counter() - start,
          'python_version': sys.version, 'numpy_version': np.__version__, 'scipy_version': f.scipy.__version__,
          'scenario_definition': {'qos': 'UID-level deterministic class, stable_rng(seed,900), probabilities 0.5/0.3/0.2, priorities 1/2/4',
                                  'sleep': 'predetermined (7,7,0) capacity in every domain',
                                  'lowload': 'demand ceil(d/3), values multiplied by new_demand/original_demand'},
          'summary': summary, 'global_scaling_check': scale_check, 'rows': rows}
frozen_path = FINAL.parent / 'results/fig5_raw.csv'
with frozen_path.open(newline='', encoding='utf-8') as handle:
    frozen_lookup = {(int(row['seed']), row['method'], float(row['L_position'])): row for row in csv.DictReader(handle)}
method_stage = {'hybrid': (f.HYBRID, 1.5), 'priority': (f.PRIORITY, 1.5), 'negotiation_L9': (f.NEGOTIATION, 9.0)}
frozen_errors = []
for row in rows:
    if row['scenario'] != 'original':
        continue
    for name, (method, stage) in method_stage.items():
        reference = frozen_lookup[row['seed'], method, stage]
        frozen_errors.extend([
            abs(row[name + '_normalized_utility'] - float(reference['normalized_utility'])),
            abs(row[name + '_selected_uid_pct'] - 100.0 * int(reference['selected_ues']) / 86),
            abs(row['central_utility'] - float(reference['centralized_utility'])),
        ])
assert max(frozen_errors) < 1e-10
result['frozen_reference_check'] = {
    'seeds': sorted({row['seed'] for row in rows}), 'methods': 3,
    'checked_metrics': ['normalized_utility', 'selected_uid_pct', 'central_utility'],
    'max_absolute_difference': max(frozen_errors), 'source': str(frozen_path),
    'notes': 'Environment differs from frozen release; compare the subset to floating-point precision.',
}
result['validation_scope'] = {
    'scenario_seed_cases': len(rows),
    'dp_recomputed_every_case': True,
    'capacity_and_conflict_checks': 'All completed hybrid, priority, negotiation L9, and central DP plans in every case; strict unresolved plans are diagnostics only.',
    'milp_crosscheck': 'Seed 0 in each of the five scenarios only; each absolute difference is 0.',
    'uniform_scale_check': 'Seed 0 original scenario only; utility scale factor 7.',
}
result['source_hashes_sha256'] = {
    str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in (FINAL, f.DEFAULT_SOURCE)
}
(OUTPUT / 'pilot_results.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
fields = list(dict.fromkeys(key for row in rows for key in row))
with (OUTPUT / 'pilot_results.csv').open('w', newline='', encoding='utf-8') as handle:
    writer = csv.DictWriter(handle, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
print(json.dumps({'summary': summary, 'global_scaling_check': scale_check, 'elapsed_seconds': result['elapsed_seconds']}), flush=True)

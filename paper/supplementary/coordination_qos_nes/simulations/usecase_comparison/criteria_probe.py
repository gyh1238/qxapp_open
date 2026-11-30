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
OUTPUT = pathlib.Path(__file__).resolve().parent
FINAL = ROOT / 'workload/runner/run_fig5.py'
spec = importlib.util.spec_from_file_location('fig5_criteria_final', FINAL)
f = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = f
spec.loader.exec_module(f)
m = f.load_module('fig5_criteria_source', f.DEFAULT_SOURCE)

SEEDS = tuple(range(5))
STAGES = tuple(range(1, 11))
TOL = 1e-10
PROFILES = (
    ('original', None),
    ('qos_priority_1_2_4', (1.0, 2.0, 4.0)),
    ('predetermined_sleep', None),
    ('lowload_all_on', None),
    ('lowload_sleep', None),
    ('qos_priority_1_1p25_1p5', (1.0, 1.25, 1.5)),
    ('qos_priority_1_1p5_2', (1.0, 1.5, 2.0)),
    ('qos_priority_1_2_3', (1.0, 2.0, 3.0)),
)


def build(seed, scenario, priority_tuple=None, scale=1.0):
    n = m.generate_network(seed)
    uids = sorted(n.memberships)
    labels = dict(zip(uids, m.stable_rng(seed, 900).choice([1, 2, 4], size=len(uids), p=[0.5, 0.3, 0.2])))
    if priority_tuple is None and scenario == 'qos_priority_1_2_4':
        priority_tuple = (1.0, 2.0, 4.0)
    if scenario.startswith('qos_') and priority_tuple is None:
        raise ValueError('A QoS profile requires an explicit priority tuple.')
    if priority_tuple is not None:
        if len(priority_tuple) != 3 or any(v <= 0 for v in priority_tuple):
            raise ValueError('Expected three positive priority weights.')
        weight_of_label = dict(zip((1, 2, 4), priority_tuple))
        priorities = {uid: float(weight_of_label[label]) for uid, label in labels.items()}
    else:
        priorities = {uid: float(label) for uid, label in labels.items()}
    original_demand = dict(n.weights)
    if scenario.startswith('lowload'):
        n.weights = {uid: int(math.ceil(d / 3.0)) for uid, d in n.weights.items()}
    for p in n.xapps.values():
        if scenario in ('predetermined_sleep', 'lowload_sleep'):
            p.ru_capacities = (7, 7, 0)
        for uid in p.item_ids:
            p.weights[uid] = n.weights[uid]
            p.values[uid] *= scale
            if scenario.startswith('qos_'):
                p.values[uid] *= priorities[uid]
            if scenario.startswith('lowload'):
                p.values[uid] *= n.weights[uid] / original_demand[uid]
    return n, priorities


def evaluate(seed, scenario, priority_tuple=None, crosscheck=False, scale=1.0):
    n, priorities = build(seed, scenario, priority_tuple, scale)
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
    plans = {'hybrid': hybrid, 'priority': priority, 'central': optplan}
    used_by_stage = {}
    for stage in STAGES:
        plans['negotiation_L%d' % stage], used_by_stage[stage] = f.plan_at_stage(trace, stage)
    row = {
        'seed': seed, 'scenario': scenario,
        'priority_tuple': list(priority_tuple) if priority_tuple is not None else None,
        'central_utility': opt,
        'offered_load_unique_uid': sum(n.weights.values()) / sum(sum(p.ru_capacities) for p in n.xapps.values()),
        'strict_resolved': int(strict['resolved']),
        'completion_switches': meta['completion_switches'],
        'completion_resolved': int(meta['resolved']),
        'triggered_reruns': reruns,
        'milp_dp_abs_difference': milp_difference,
    }
    for name, plan in plans.items():
        m.validate_plan(n, plan)
        assert not m.conflicts(n, plan)
        chosen = set().union(*(a.items for a in plan.values()))
        assert len(chosen) == sum(len(a.items) for a in plan.values())
        utility = m.plan_utility(n, plan)
        assert utility <= opt + m.EXACT_TOLERANCE
        row[name + '_normalized_utility'] = 100.0 * utility / opt
        row[name + '_selected_uid_pct'] = 100.0 * len(chosen) / len(n.memberships)
        if scenario.startswith('qos_'):
            for class_index, class_priority in enumerate(sorted(set(priorities.values())), start=1):
                population = {uid for uid in n.memberships if priorities[uid] == class_priority}
                row[name + '_class%d_selected_pct' % class_index] = 100.0 * len(chosen & population) / len(population)
    for stage, used in used_by_stage.items():
        row['used_reruns_L%d' % stage] = used
        row['hybrid_minus_negotiation_L%d_pp' % stage] = row['hybrid_normalized_utility'] - row['negotiation_L%d_normalized_utility' % stage]
    row['hybrid_minus_priority_pp'] = row['hybrid_normalized_utility'] - row['priority_normalized_utility']
    row['first_overtake_L'] = next((stage for stage in STAGES if row['hybrid_minus_negotiation_L%d_pp' % stage] < -TOL), None)
    row['first_overtake_additional_reruns'] = row['first_overtake_L'] - 1 if row['first_overtake_L'] is not None else None
    row.update(criteria(row))
    return row


def criteria(metrics):
    checks = {
        'hybrid_ge_95': metrics['hybrid_normalized_utility'] >= 95.0 - TOL,
        'hybrid_priority_gap_gt_5pp': metrics['hybrid_minus_priority_pp'] > 5.0 + TOL,
        'negotiation_not_above_hybrid_at_L3': metrics['hybrid_minus_negotiation_L3_pp'] >= -TOL,
        'negotiation_not_above_hybrid_at_L4': metrics['hybrid_minus_negotiation_L4_pp'] >= -TOL,
    }
    checks['passes_all_criteria'] = all(checks.values())
    return checks


def summarize(rows):
    summary = {}
    for name in dict.fromkeys(row['scenario'] for row in rows):
        subset = [row for row in rows if row['scenario'] == name]
        keys = [key for key, val in subset[0].items() if isinstance(val, (int, float)) and not isinstance(val, bool) and key not in ('seed', 'first_overtake_L', 'first_overtake_additional_reruns', 'milp_dp_abs_difference')]
        means = {key: statistics.mean(row[key] for row in subset) for key in keys}
        summary[name] = {
            'n': len(subset), 'priority_tuple': subset[0]['priority_tuple'], 'means': means,
            'criteria_on_means': criteria(means),
            'first_mean_overtake_L': next((stage for stage in STAGES if means['hybrid_minus_negotiation_L%d_pp' % stage] < -TOL), None),
            'per_seed_pass_count': sum(row['passes_all_criteria'] for row in subset),
            'strict_resolved_seeds': sum(row['strict_resolved'] for row in subset),
            'completion_switch_total': sum(row['completion_switches'] for row in subset),
        }
        first_overtake = summary[name]['first_mean_overtake_L']
        summary[name]['first_mean_overtake_additional_reruns'] = first_overtake - 1 if first_overtake is not None else None
    return summary


def compare_prior(rows):
    prior_path = OUTPUT / 'pilot_results.json'
    prior = json.loads(prior_path.read_text(encoding='utf-8'))
    lookup = {(row['seed'], row['scenario']): row for row in rows}
    keys = ['central_utility', 'offered_load_unique_uid', 'strict_resolved', 'completion_switches', 'completion_resolved', 'triggered_reruns', 'used_reruns_L9']
    keys += [name + suffix for name in ('hybrid', 'priority', 'negotiation_L9', 'central') for suffix in ('_normalized_utility', '_selected_uid_pct')]
    errors = [abs(old[key] - lookup[old['seed'], old['scenario']][key]) for old in prior['rows'] for key in keys]
    assert max(errors) < TOL
    return {'cases': len(prior['rows']), 'metrics_per_case': len(keys), 'max_absolute_difference': max(errors), 'source': str(prior_path)}


def compare_frozen(rows):
    frozen_path = FINAL.parent / 'results/fig5_raw.csv'
    with frozen_path.open(newline='', encoding='utf-8') as handle:
        lookup = {(int(row['seed']), row['method'], float(row['L_position'])): row for row in csv.DictReader(handle)}
    mapping = {'hybrid': (f.HYBRID, 1.5), 'priority': (f.PRIORITY, 1.5)}
    mapping.update({'negotiation_L%d' % stage: (f.NEGOTIATION, float(stage)) for stage in range(2, 10)})
    errors = []
    for row in rows:
        if row['scenario'] != 'original':
            continue
        for name, (method, stage) in mapping.items():
            reference = lookup[row['seed'], method, stage]
            errors += [abs(row[name + '_normalized_utility'] - float(reference['normalized_utility'])), abs(row['central_utility'] - float(reference['centralized_utility']))]
    assert max(errors) < TOL
    return {'metrics_compared': len(errors), 'max_absolute_difference': max(errors), 'source': str(frozen_path)}


def main():
    started = time.perf_counter()
    rows = [evaluate(seed, scenario, priority_tuple, crosscheck=(seed == 0)) for scenario, priority_tuple in PROFILES for seed in SEEDS]
    result = {
        'status': 'exploratory_parameter_screen_only',
        'not_independent_confirmation': True,
        'seeds': list(SEEDS), 'profiles_predeclared_in_script': [list(profile) for profile in PROFILES],
        'criteria': {'hybrid_min_pct': 95.0, 'strict_hybrid_priority_gap_pp': 5.0, 'overtake_definition': 'negotiation mean strictly exceeds hybrid mean, tolerance 1e-10 pp; None means no overtake observed within L1..10', 'negotiation_stages_checked_for_no_overtake': [3, 4], 'stage_semantics': 'L=1 initial safe core; L=3/4 permit 2/3 additional local reruns'},
        'configuration': {'K': 16, 'shots': m.SHOTS, 'amplification_rounds': m.AMPLIFICATION_ROUNDS, 'uid_class_rng_component': 900, 'uid_class_probabilities': [0.5, 0.3, 0.2], 'sleep_capacities_per_domain': [7, 7, 0], 'lowload_demand': 'ceil(original_demand/3)', 'lowload_values': 'original_value * new_demand/original_demand', 'network_seeds': list(SEEDS), 'negotiation_stages': list(STAGES)},
        'python_version': sys.version, 'numpy_version': np.__version__, 'scipy_version': f.scipy.__version__,
        'summary': summarize(rows), 'rows': rows,
        'prior_pilot_check': compare_prior(rows), 'frozen_reference_check': compare_frozen(rows),
        'validation_scope': {'dp_recomputed_every_case': True, 'all_plans_validated': ['central', 'hybrid', 'priority'] + ['negotiation_L%d' % stage for stage in STAGES], 'milp_crosscheck': 'seed 0 of every profile', 'max_milp_dp_difference': max(row['milp_dp_abs_difference'] or 0 for row in rows)},
        'source_hashes_sha256': {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in (FINAL, f.DEFAULT_SOURCE, pathlib.Path(__file__).resolve(), OUTPUT / 'pilot_results.json')},
        'elapsed_seconds': time.perf_counter() - started,
    }
    (OUTPUT / 'criteria_screen.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with (OUTPUT / 'criteria_screen.csv').open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({'output': str(OUTPUT / 'criteria_screen.json'), 'cases': len(rows), 'elapsed_seconds': result['elapsed_seconds'], 'summary': {name: {'hybrid': item['means']['hybrid_normalized_utility'], 'fixed': item['means']['priority_normalized_utility'], 'N_L3': item['means']['negotiation_L3_normalized_utility'], 'N_L4': item['means']['negotiation_L4_normalized_utility'], 'first_mean_overtake_L': item['first_mean_overtake_L'], 'pass': item['criteria_on_means']['passes_all_criteria']} for name, item in result['summary'].items()}}))


if __name__ == '__main__':
    main()

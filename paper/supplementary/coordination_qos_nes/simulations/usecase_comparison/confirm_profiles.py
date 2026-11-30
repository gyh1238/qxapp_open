import csv
import hashlib
import json
import pathlib
import sys
import time

import criteria_probe as probe

SEEDS = tuple(range(100, 200))
PROFILES = (
    ('qos_priority_1_1p25_1p5', (1.0, 1.25, 1.5)),
    ('predetermined_sleep', None),
)
OUTPUT = pathlib.Path(__file__).resolve().parent


def main():
    start = time.perf_counter()
    rows = []
    for scenario, priority in PROFILES:
        for index, seed in enumerate(SEEDS, 1):
            rows.append(probe.evaluate(seed, scenario, priority, crosscheck=(index == 1)))
            if index % 25 == 0:
                print(json.dumps({'scenario': scenario, 'completed': index,
                                  'elapsed_seconds': round(time.perf_counter() - start, 1)}), flush=True)
    result = {
        'status': 'confirmation_of_two_screened_profiles_on_disjoint_seeds',
        'selection': 'Two profiles chosen after screening seeds 0..4; all confirmation outcomes retained.',
        'seeds': list(SEEDS),
        'profiles': [[name, priorities] for name, priorities in PROFILES],
        'criteria': {
            'aggregation': 'mean normalized utility over 100 matched seeds within each profile',
            'hybrid_at_least_percent': 95,
            'hybrid_minus_fixed_strictly_above_pp': 5,
            'negotiation_must_not_strictly_exceed_hybrid_within_additional_reruns': 3,
            'additional_reruns': 'r = L - 1; earliest permitted strict overtake is r=4, L=5',
            'tolerance_pp': probe.TOL,
        },
        'configuration': {
            'K': 16, 'shots': probe.m.SHOTS,
            'amplification_rounds': probe.m.AMPLIFICATION_ROUNDS,
            'qos_class_probabilities': [0.5, 0.3, 0.2],
            'qos_class_rng_component': 900,
            'demand': 'Original frozen per-UE demands, 2..6, in both profiles',
            'qos_capacities': [7, 7, 6], 'sleep_capacities': [7, 7, 0],
            'negotiation_stages': list(probe.STAGES),
        },
        'environment': {'python': sys.version, 'numpy': probe.np.__version__,
                        'scipy': probe.f.scipy.__version__},
        'summary': probe.summarize(rows),
        'rows': rows,
        'validation': {
            'central_dp_recomputed_all_cases': True,
            'all_completed_plans_checked_for_capacity_and_conflicts': True,
            'milp_crosscheck_seeds_per_profile': [100],
            'milp_max_abs_difference': max(r['milp_dp_abs_difference'] or 0 for r in rows),
        },
        'source_hashes_sha256': {
            str(p): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (pathlib.Path(__file__), pathlib.Path(probe.__file__), probe.FINAL,
                      probe.f.DEFAULT_SOURCE, OUTPUT / 'criteria_screen.json')
        },
        'elapsed_seconds': time.perf_counter() - start,
    }
    (OUTPUT / 'criteria_confirmation.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with (OUTPUT / 'criteria_confirmation.csv').open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    for name, summary in result['summary'].items():
        means = summary['means']
        print(json.dumps({'profile': name,
                          'hybrid': means['hybrid_normalized_utility'],
                          'fixed': means['priority_normalized_utility'],
                          'gap_fixed_pp': means['hybrid_minus_priority_pp'],
                          'negotiation_L4': means['negotiation_L4_normalized_utility'],
                          'first_overtake_additional_reruns': summary['first_mean_overtake_additional_reruns'],
                          'criteria': summary['criteria_on_means']}), flush=True)


if __name__ == '__main__':
    main()

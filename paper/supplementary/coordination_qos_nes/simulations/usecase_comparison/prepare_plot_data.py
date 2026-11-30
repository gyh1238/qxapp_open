import csv
import hashlib
import json
import math
from pathlib import Path
import sys
import time

import criteria_probe as probe


HERE = Path(__file__).resolve().parent
OUTPUT = HERE / "plot_data"
INPUTS = HERE / "inputs"
CONFIRMATION = HERE / "criteria_confirmation.json"
TOLERANCE = 1.0e-10
PANELS = (
    ("qos", "qos_priority_1_1p25_1p5", (1.0, 1.25, 1.5)),
    ("nes", "predetermined_sleep", None),
)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def frozen_raw_rows():
    rows = []
    integer_fields = {
        "seed", "selected_ues", "used_local_reexecutions",
        "total_triggered_local_reexecutions",
    }
    for source in read_csv(INPUTS / "ts_fig5_raw.csv"):
        row = {"panel": "ts"}
        for key, value in source.items():
            if key == "method":
                row[key] = value
            elif key in integer_fields:
                row[key] = int(value)
            else:
                row[key] = float(value)
        rows.append(row)
    assert {row["seed"] for row in rows} == set(range(100))
    assert len(rows) == 1300
    return rows


def stored_row(panel, source, method, stage, metric, uid_count, used=0, total=0):
    normalized = float(source[metric + "_normalized_utility"])
    selected_float = float(source[metric + "_selected_uid_pct"]) * uid_count / 100.0
    selected = round(selected_float)
    assert abs(selected_float - selected) <= TOLERANCE
    optimum = float(source["central_utility"])
    return {
        "panel": panel,
        "seed": int(source["seed"]),
        "method": method,
        "L_position": float(stage),
        "centralized_utility": optimum,
        "utility": normalized * optimum / 100.0,
        "normalized_utility": normalized,
        "selected_ues": selected,
        "used_local_reexecutions": int(used),
        "total_triggered_local_reexecutions": int(total),
    }


def assemble_profile_rows(confirmation):
    rows = []
    checks = []
    for panel, scenario, priorities in PANELS:
        sources = sorted(
            (row for row in confirmation["rows"] if row["scenario"] == scenario),
            key=lambda row: row["seed"],
        )
        assert [row["seed"] for row in sources] == list(range(100, 200))
        for index, source in enumerate(sources, 1):
            seed = int(source["seed"])
            network, _ = probe.build(seed, scenario, priorities)
            uid_count = len(network.memberships)
            assert uid_count == 86
            portfolios = {
                xid: probe.f.utility_ranked_portfolio(
                    probe.m, network.xapps[xid], seed,
                    probe.m.enumerate_feasible(network.xapps[xid]), 16,
                )[0]
                for xid in network.priority
            }
            safe, _, _ = probe.m.safe_core_and_priority(network, portfolios)
            coordinated, metadata = probe.f.gap_coordination(
                probe.m, network, portfolios, feasibility_completion=True,
            )
            for plan in (safe, coordinated):
                probe.m.validate_plan(network, plan)
                assert not probe.m.conflicts(network, plan)
                assert probe.m.plan_utility(network, plan) <= source["central_utility"] + probe.m.EXACT_TOLERANCE
            rebuilt = probe.f.result_row(
                probe.m, network, source["central_utility"], seed,
                probe.f.HYBRID, 1.5, coordinated,
            )
            difference = abs(rebuilt["normalized_utility"] - source["hybrid_normalized_utility"])
            assert difference <= TOLERANCE
            selected_difference = abs(
                rebuilt["selected_ues"] * 100.0 / uid_count - source["hybrid_selected_uid_pct"]
            )
            assert selected_difference <= TOLERANCE
            assert metadata["completion_switches"] == source["completion_switches"]
            assert int(metadata["resolved"]) == source["completion_resolved"]
            checks.append({
                "panel": panel, "seed": seed,
                "coordinated_hybrid_normalized_abs_difference": difference,
                "coordinated_hybrid_selected_pct_abs_difference": selected_difference,
            })
            rows.append({
                "panel": panel,
                **probe.f.result_row(
                    probe.m, network, source["central_utility"], seed,
                    probe.f.HYBRID, 1.0, safe,
                ),
            })
            rows.append(stored_row(panel, source, probe.f.HYBRID, 1.5, "hybrid", uid_count))
            total = source["triggered_reruns"]
            rows.append(stored_row(
                panel, source, probe.f.PRIORITY, 1.0, "negotiation_L1", uid_count,
                total=total,
            ))
            rows.append(stored_row(
                panel, source, probe.f.PRIORITY, 1.5, "priority", uid_count,
                total=total,
            ))
            for stage in range(1, 10):
                rows.append(stored_row(
                    panel, source, probe.f.NEGOTIATION, stage,
                    "negotiation_L%d" % stage, uid_count,
                    used=source["used_reruns_L%d" % stage], total=total,
                ))
            if index % 25 == 0:
                print(json.dumps({"panel": panel, "reconstructed_seeds": index}), flush=True)
    return rows, checks


def check_frozen_aggregates(aggregates):
    reference = read_csv(INPUTS / "ts_fig5_final_aggregated.csv")
    actual = {
        (row["method"], float(row["L_position"])): row
        for row in aggregates if row["panel"] == "ts"
    }
    assert len(reference) == len(actual) == 13
    differences = []
    for row in reference:
        current = actual[row["method"], float(row["L_position"])]
        for key, value in row.items():
            if key != "method":
                difference = abs(float(current[key]) - float(value))
                assert difference <= TOLERANCE, (key, difference)
                differences.append(difference)
    return {"numeric_fields_compared": len(differences), "max_absolute_difference": max(differences)}


def validate_table(rows, aggregates):
    assert len(rows) == 3900
    assert len(aggregates) == 39
    expected_points = {
        (probe.f.HYBRID, 1.0), (probe.f.HYBRID, 1.5),
        (probe.f.PRIORITY, 1.0), (probe.f.PRIORITY, 1.5),
        *((probe.f.NEGOTIATION, float(stage)) for stage in range(1, 10)),
    }
    for panel in ("ts", "qos", "nes"):
        subset = [row for row in rows if row["panel"] == panel]
        seeds = set(range(100)) if panel == "ts" else set(range(100, 200))
        assert len(subset) == 1300
        assert {row["seed"] for row in subset} == seeds
        for seed in seeds:
            seed_rows = [row for row in subset if row["seed"] == seed]
            assert {(row["method"], row["L_position"]) for row in seed_rows} == expected_points
            assert len(seed_rows) == 13
        for row in subset:
            assert math.isfinite(row["normalized_utility"])
            assert 0.0 <= row["normalized_utility"] <= 100.0 + TOLERANCE
            assert row["selected_ues"] in range(87)
    assert all(row["seeds"] == 100 for row in aggregates)


def main():
    started = time.perf_counter()
    confirmation = json.loads(CONFIRMATION.read_text(encoding="utf-8"))
    rows = frozen_raw_rows()
    added_rows, checks = assemble_profile_rows(confirmation)
    rows.extend(added_rows)
    aggregates = []
    for panel in ("ts", "qos", "nes"):
        aggregates.extend(
            {"panel": panel, **row}
            for row in probe.f.aggregate([row for row in rows if row["panel"] == panel])
        )
    validate_table(rows, aggregates)
    frozen_check = check_frozen_aggregates(aggregates)
    OUTPUT.mkdir(exist_ok=True)
    raw_path = OUTPUT / "fig5_three_panel_raw.csv"
    aggregate_path = OUTPUT / "fig5_three_panel_aggregated.csv"
    probe.f.write_csv(raw_path, rows)
    probe.f.write_csv(aggregate_path, aggregates)
    input_files = [
        CONFIRMATION, HERE / "criteria_confirmation.csv",
        HERE / "criteria_probe.py", HERE / "confirm_profiles.py",
        INPUTS / "ts_fig5_raw.csv",
        INPUTS / "ts_fig5_final_aggregated.csv",
        INPUTS / "ts_fig5_final_summary.json",
        probe.FINAL, probe.f.DEFAULT_SOURCE, Path(__file__),
    ]
    provenance = {
        "purpose": "Three-panel Fig. 5 comparison preserving existing TS and confirmed profile results",
        "raw_rows": len(rows), "aggregate_rows": len(aggregates),
        "panels": {
            "ts": {
                "label": "Traffic steering (existing Fig. 5)",
                "seed_start_inclusive": 0, "seed_stop_exclusive": 100,
                "n": 100, "capacities_per_domain": [7, 7, 6],
                "source": "Frozen raw CSV; unchanged original experiment",
            },
            "qos": {
                "label": "QoS-weighted allocation",
                "seed_start_inclusive": 100, "seed_stop_exclusive": 200,
                "n": 100, "capacities_per_domain": [7, 7, 6],
                "utility_weights": [1.0, 1.25, 1.5],
                "class_probabilities": [0.5, 0.3, 0.2],
                "class_rng_component": 900,
                "source": "Confirmed profile, with reconstructed hybrid L=1",
                "model_scope": "Priority-weighted UE admission/steering; not a DRB assignment model",
            },
            "nes": {
                "label": "Fixed-sleep allocation",
                "seed_start_inclusive": 100, "seed_stop_exclusive": 200,
                "n": 100, "capacities_per_domain": [7, 7, 0],
                "source": "Confirmed profile, with reconstructed hybrid L=1",
                "model_scope": "Allocation after a predetermined O-RU sleep state; sleep decisions are not optimized",
            },
        },
        "cohort_relationship": "Methods are matched within each panel. QoS and sleep share seeds 100..199. Existing TS uses 0..99, so the three panels are not a matched cross-profile comparison.",
        "selection_history": confirmation["selection"],
        "configuration": {
            "domains": 10, "domain_grid": [2, 5], "orus_per_domain": 3,
            "unique_ues": 86, "internal_ues": 60, "boundary_ues": 26,
            "unchanged_per_ue_demand_range": [2, 6],
            "K": 16, "shots": probe.m.SHOTS,
            "amplification_rounds": probe.m.AMPLIFICATION_ROUNDS,
            "normalization": "Per-seed, per-profile exact centralized optimum; aggregate is mean of normalized seed values",
            "hybrid": "Utility-ranked measured top-16 portfolios with measured-gap coordination and frozen feasibility-only masked top-1 completion",
            "baselines": "Frozen bounded slot-expanded Hungarian solver with greedy whole-UE repair",
            "sampling": "Ideal finite-shot analytical amplified-probability emulation",
        },
        "stages": {
            "hybrid_and_fixed": [1.0, 1.5],
            "negotiation_plotted": list(range(1, 10)),
            "coordination_position": "1.5 is rendered as 1+delta_c, not an extra local execution",
            "L1": "Initial non-overlapping safe core after duplicate boundary claims are removed",
            "integer_stage_budget": "L permits at most L-1 additional local executions; actual used counts remain in raw data",
            "L10_available_but_not_shown": "QoS and sleep confirmation includes L10; the comparison stops at L9 to match existing Fig. 5",
        },
        "aggregation": {
            "implementation": "Frozen run_fig5.aggregate, invoked separately per panel",
            "n_per_point": 100, "ci": "Two-sided Student t 95% interval with df=99",
            "t_critical": probe.f.T_CRITICAL_95_DF99,
        },
        "reconstruction_validation": {
            "reconstructed_hybrid_L1_cases": len(checks),
            "coordinated_hybrid_recomputed_cases": len(checks),
            "safe_and_coordinated_hybrid_capacity_and_conflict_validation": True,
            "coordinated_hybrid_completion_metadata_matches_confirmation": True,
            "max_coordinated_hybrid_normalized_abs_difference": max(item["coordinated_hybrid_normalized_abs_difference"] for item in checks),
            "max_coordinated_hybrid_selected_pct_abs_difference": max(item["coordinated_hybrid_selected_pct_abs_difference"] for item in checks),
            "central_optima": "Reused from validated prior confirmation; no new DP/MILP solve in this preparation",
            "other_plans": "Stored results reused; original confirmation validation retained in criteria_confirmation.json",
            "fixed_L1_derivation": "Same Hungarian safe core as negotiation L1",
            "selected_ues_derivation": "Stored selected UID percentage multiplied by 86/100 and checked integral",
            "absolute_tolerance": TOLERANCE,
            "frozen_TS_aggregate_check": frozen_check,
        },
        "environment": {
            "python": sys.version, "numpy": probe.np.__version__,
            "scipy": probe.f.scipy.__version__,
        },
        "input_and_source_sha256": {str(path): sha256(path) for path in input_files},
        "output_sha256": {str(path): sha256(path) for path in (raw_path, aggregate_path)},
        "elapsed_seconds": time.perf_counter() - started,
    }
    (OUTPUT / "provenance.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")
    print(json.dumps({
        "output": str(OUTPUT), "raw_rows": len(rows), "aggregate_rows": len(aggregates),
        "frozen_TS_check": frozen_check,
        "max_reconstructed_final_difference": provenance["reconstruction_validation"]["max_coordinated_hybrid_normalized_abs_difference"],
        "elapsed_seconds": provenance["elapsed_seconds"],
    }), flush=True)


if __name__ == "__main__":
    main()

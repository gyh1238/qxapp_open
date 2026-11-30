# Workload profiles for QoS and energy-saving coordination

How the workload of the energy-saving panel of the QoS/NES coordination
figure was chosen, with every screened result.

## Screening (seeds 0–4)

`criteria_probe.py` evaluates eight workload profiles, fixed in the script
before the run, on seeds 0–4 (`criteria_screen.json`, `criteria_screen.csv`).

| Profile | Change from the Fig. 5 workload |
|---|---|
| `original` | none (traffic steering) |
| `qos_priority_a_b_c` | three service classes (50 / 30 / 20 % of UEs) weighted a, b, c |
| `predetermined_sleep` | O-RU capacities 7/7/0 in every domain |
| `lowload_all_on` | UE demand reduced to ⌈d/3⌉, all O-RUs on |
| `lowload_sleep` | UE demand reduced to ⌈d/3⌉, capacities 7/7/0 |

A profile passes when, averaged over the five seeds, Q-xApp reaches at least
95 % of the optimum, exceeds fixed-priority ConMit by more than 5 percentage
points, and is not exceeded by negotiation-based ConMit at L = 3 or L = 4.

| Profile | Q-xApp | Fixed priority | Negotiation L = 3 | L = 4 | L = 9 | Passes |
|---|---:|---:|---:|---:|---:|:---:|
| `original` | 99.01 | 87.50 | 91.27 | 93.02 | 97.43 | yes |
| `qos_priority_1_2_4` | 93.63 | 87.53 | 89.47 | 90.29 | 96.45 | no |
| `predetermined_sleep` | 99.02 | 88.55 | 92.74 | 95.29 | 98.28 | yes |
| `lowload_all_on` | 98.15 | 97.99 | 98.05 | 98.05 | 98.17 | no |
| `lowload_sleep` | 89.90 | 87.52 | 89.12 | 89.63 | 95.03 | no |
| `qos_priority_1_1p25_1p5` | 97.68 | 87.02 | 89.52 | 90.55 | 97.58 | yes |
| `qos_priority_1_1p5_2` | 96.28 | 88.29 | 91.49 | 92.63 | 97.28 | yes |
| `qos_priority_1_2_3` | 95.28 | 88.42 | 90.81 | 91.52 | 96.88 | yes |

Values are % of the centralized optimum. At low load the candidate pools add
little: with all O-RUs on, fixed priority is within 0.2 pp of Q-xApp, and with
sleep Q-xApp stays below 95 % while negotiation ends higher at L = 9.

## Confirmation (seeds 100–199)

`confirm_profiles.py` reruns the two chosen profiles on 100 new seeds and
keeps every outcome (`criteria_confirmation.json`, `criteria_confirmation.csv`).

| Profile | Q-xApp | Fixed priority | Negotiation L = 9 |
|---|---:|---:|---:|
| `qos_priority_1_1p25_1p5` | 96.44 | 85.65 | 96.78 |
| `predetermined_sleep` | 99.04 | 88.40 | 98.09 |

`predetermined_sleep` is the energy-saving panel. The QoS panel uses the
separate three-DRB experiment in [`../qos_drb3/`](../qos_drb3/README.md), which
was not part of this screen.

`pilot.py` is the earlier five-profile pilot (`pilot_results.json`); the
screen reproduces its 25 cases exactly (`prior_pilot_check` in
`criteria_screen.json`).

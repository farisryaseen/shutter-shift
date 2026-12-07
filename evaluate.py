"""Reproduce the held-out evaluation with paired scenarios by policy."""

import argparse
from collections import Counter
from dataclasses import asdict
import json
from math import sqrt
from pathlib import Path
from statistics import fmean, stdev

from shutter_shift import (METHODS, build_plans, candidate_routes, dispatch, draw_scenarios,
                           upper_tail_mean)


TEST_COUNT = 10_000
REGIMES = {"nominal": (70193, False), "stress": (91827, True)}


def metrics(outcomes):
    statuses = Counter(outcome.status for outcome in outcomes)
    costs = [outcome.cost for outcome in outcomes]
    count = len(outcomes)
    delivered = [outcome.minutes for outcome in outcomes if outcome.minutes is not None]
    return {
        "failure_pct": 100 * statuses["failed"] / count,
        "backup_pct": 100 * statuses["backup"] / count,
        "mean_cost": fmean(costs),
        "tail_cost": upper_tail_mean({cost: freq / count for cost, freq in Counter(costs).items()}),
        "delivered_minutes": fmean(delivered) if delivered else None,
    }


def paired_difference(differences):
    estimate = fmean(differences)
    margin = 1.96 * stdev(differences) / sqrt(len(differences))
    return [estimate, estimate - margin, estimate + margin]


def evaluate():
    plans = build_plans()
    results = {
        "trials_per_regime": TEST_COUNT,
        "candidate_count": len(candidate_routes()),
        "plans": {name: asdict(plan) for name, plan in plans.items()},
        "regimes": {},
    }
    for regime, (seed, stress) in REGIMES.items():
        scenarios = draw_scenarios(seed, TEST_COUNT, stress=stress)
        outcomes = {name: [dispatch(plan, mask) for mask in scenarios] for name, plan in plans.items()}
        changes = {}
        for baseline in ("shortest_pair", "mean", "independent"):
            pairs = list(zip(outcomes["joint"], outcomes[baseline]))
            changes[baseline] = {
                "failure_pp": paired_difference(
                    [100 * (int(a.status == "failed") - int(b.status == "failed")) for a, b in pairs]),
                "mean_cost": paired_difference([a.cost - b.cost for a, b in pairs]),
            }
        results["regimes"][regime] = {
            "seed": seed,
            "metrics": {name: metrics(sample) for name, sample in outcomes.items()},
            "joint_minus_baseline_ci95": changes,
            "shutter_closure_counts": dict(sorted(Counter(scenarios).items())),
        }
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, help="Write the full results to this file.")
    args = parser.parse_args()
    results = evaluate()
    for regime, data in results["regimes"].items():
        print(f"\n{regime.title()} · {TEST_COUNT:,} scenarios")
        print(f"{'Method':29s} {'Failure':>8s} {'Backup':>8s} {'Mean loss':>10s} {'Worst 20%':>10s}")
        for name, row in data["metrics"].items():
            print(f"{METHODS[name]:29s} {row['failure_pct']:7.2f}% {row['backup_pct']:7.2f}%"
                  f" {row['mean_cost']:10.2f} {row['tail_cost']:10.2f}")
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

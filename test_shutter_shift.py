"""Check search and planning with independent reference calculations."""

from collections import defaultdict
from itertools import permutations
import unittest

from shutter_shift import (BACKUP_COST, CORRIDORS, FAILURE_COST, SHUTTERS, TAIL_WEIGHT,
                           TRAINING_COUNT, TRAINING_SEED, Plan, build_plans, candidate_routes,
                           dispatch, draw_scenarios, fit_distribution, plan_score, upper_tail_mean)


class PlanningTests(unittest.TestCase):
    def test_search_matches_exhaustive_depth_first_search(self):
        neighbors = defaultdict(list)
        for edge in CORRIDORS:
            neighbors[edge.start].append((edge.end, edge.minutes))
            neighbors[edge.end].append((edge.start, edge.minutes))

        def completed(path, time):
            if path[-1] == "vault":
                yield (time, path)
                return
            for room, minutes in neighbors[path[-1]]:
                if room not in path:
                    yield from completed((*path, room), time + minutes)

        candidates = candidate_routes()
        self.assertEqual(sorted((r.minutes, r.rooms) for r in candidates),
                         sorted(completed(("receiving",), 0)))
        self.assertEqual([r.minutes for r in candidates], sorted(r.minutes for r in candidates))
        self.assertEqual(candidate_routes(2), candidates[:2])

    def test_joint_plan_uses_optimal_ordered_pair_in_candidate_pool(self):
        samples = draw_scenarios(TRAINING_SEED, TRAINING_COUNT)
        distribution = fit_distribution(samples)
        proposed = build_plans()["joint"]
        best = min(plan_score(Plan(a, b), distribution, TAIL_WEIGHT)
                   for a, b in permutations(candidate_routes(), 2))
        self.assertAlmostEqual(plan_score(proposed, distribution, TAIL_WEIGHT), best)

    def test_independent_ablation_keeps_marginals_and_breaks_dependence(self):
        samples = [0, 0, 0, 3]
        joint = fit_distribution(samples)
        independent = fit_distribution(samples, independent=True)
        self.assertAlmostEqual(sum(independent.values()), 1.0)
        for bit in SHUTTERS.values():
            self.assertAlmostEqual(sum(p for m, p in independent.items() if m & bit),
                                   sum(p for m, p in joint.items() if m & bit))
        self.assertAlmostEqual(joint[3], 0.25)
        self.assertAlmostEqual(independent[3], 0.0625)

    def test_dispatch_prefers_primary_and_charges_backup_and_failure(self):
        proposed = build_plans()["joint"]
        normal = dispatch(proposed, 0)
        relay = dispatch(proposed, SHUTTERS["textiles"] | SHUTTERS["prints"])
        outage = dispatch(proposed, sum(SHUTTERS.values()))
        self.assertEqual((normal.status, normal.cost), ("primary", proposed.primary.minutes))
        self.assertEqual((relay.status, relay.cost), ("backup", proposed.backup.minutes + BACKUP_COST))
        self.assertEqual((outage.status, outage.cost, outage.minutes), ("failed", FAILURE_COST, None))

    def test_tail_mean_includes_only_fraction_at_cutoff(self):
        self.assertAlmostEqual(upper_tail_mean({65: 0.06, 20: 0.19, 12: 0.75}), 33.5)
        self.assertAlmostEqual(upper_tail_mean({65: 0.25, 12: 0.75}), 65.0)


if __name__ == "__main__":
    unittest.main()

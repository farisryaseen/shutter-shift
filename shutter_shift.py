"""Plan museum-rover routes before correlated shutter failures are revealed."""

from collections import Counter
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import combinations
from math import dist, prod
from random import Random


ROOMS = {
    "receiving": (0.8, 3.1), "west": (2.0, 3.1), "east": (8.0, 3.1),
    "vault": (9.2, 3.1), "prints_w": (3.2, 1.1), "prints_e": (6.8, 1.1),
    "textiles_w": (3.2, 2.45), "textiles_e": (6.8, 2.45),
    "ceramics_w": (3.2, 3.85), "ceramics_e": (6.8, 3.85),
    "archive_w": (3.2, 5.2), "archive_e": (6.8, 5.2),
}


@dataclass(frozen=True)
class Corridor:
    start: str
    end: str
    minutes: int
    shutter: str | None = None


CORRIDORS = (
    Corridor("receiving", "west", 1), Corridor("east", "vault", 1),
    Corridor("west", "prints_w", 3), Corridor("prints_w", "prints_e", 5, "prints"),
    Corridor("prints_e", "east", 3), Corridor("west", "textiles_w", 2),
    Corridor("textiles_w", "textiles_e", 6, "textiles"), Corridor("textiles_e", "east", 2),
    Corridor("west", "ceramics_w", 2), Corridor("ceramics_w", "ceramics_e", 9, "ceramics"),
    Corridor("ceramics_e", "east", 2), Corridor("west", "archive_w", 4),
    Corridor("archive_w", "archive_e", 15, "archive"), Corridor("archive_e", "east", 4),
    Corridor("prints_w", "textiles_w", 3), Corridor("prints_e", "textiles_e", 3),
    Corridor("ceramics_w", "archive_w", 3), Corridor("ceramics_e", "archive_e", 3),
)
SHUTTERS = {name: 1 << i for i, name in enumerate(("textiles", "prints", "ceramics", "archive"))}
LANES = {"textiles": "Textile Gallery", "prints": "Print Gallery",
         "ceramics": "Ceramics Gallery", "archive": "Archive Passage"}
FAILURE_COST = 65
BACKUP_COST = 2
TAIL_MASS = 0.20
TAIL_WEIGHT = 0.65
CANDIDATE_LIMIT = 24
TRAINING_COUNT = 4_000
TRAINING_SEED = 3106

# Faults are independent. A fault may close several shutters at the same time.
FAULTS = (
    ("building", 15, 0.016, 0.038),
    ("gallery relay", 3, 0.20, 0.32),
    ("textiles jam", 1, 0.015, 0.022),
    ("prints jam", 2, 0.022, 0.032),
    ("ceramics jam", 4, 0.22, 0.31),
    ("archive jam", 8, 0.042, 0.105),
)


@dataclass(frozen=True)
class Route:
    rooms: tuple[str, ...]
    minutes: int
    shutters: int

    @property
    def label(self) -> str:
        return " / ".join(label for key, label in LANES.items() if self.shutters & SHUTTERS[key])


@dataclass(frozen=True)
class Plan:
    primary: Route
    backup: Route | None = None


@dataclass(frozen=True)
class Outcome:
    status: str
    cost: int
    minutes: int | None


def candidate_routes(limit: int = CANDIDATE_LIMIT) -> list[Route]:
    """Return up to `limit` simple routes in nondecreasing travel time."""
    neighbors = {room: [] for room in ROOMS}
    for edge in CORRIDORS:
        shutter = SHUTTERS.get(edge.shutter, 0)
        neighbors[edge.start].append((edge.end, edge.minutes, shutter))
        neighbors[edge.end].append((edge.start, edge.minutes, shutter))
    goal = "vault"
    # Scaling straight-line distance by the lowest edge rate gives a lower bound on travel time.
    min_minutes_per_unit = min(e.minutes / dist(ROOMS[e.start], ROOMS[e.end]) for e in CORRIDORS)
    estimates = {room: min_minutes_per_unit * dist(point, ROOMS[goal]) for room, point in ROOMS.items()}
    queue = [(estimates["receiving"], 0, ("receiving",), 0)]
    routes = []
    while queue and len(routes) < limit:
        _, minutes, path, shutter_mask = heappop(queue)
        if path[-1] == goal:
            routes.append(Route(path, minutes, shutter_mask))
            continue
        for next_room, edge_minutes, edge_mask in neighbors[path[-1]]:
            if next_room in path:
                continue
            new_minutes = minutes + edge_minutes
            heappush(queue, (new_minutes + estimates[next_room], new_minutes,
                             (*path, next_room), shutter_mask | edge_mask))
    return routes


def draw_scenarios(seed: int, count: int, *, stress: bool = False) -> list[int]:
    rng = Random(seed)
    choices = [(mask, stressed if stress else nominal) for _, mask, nominal, stressed in FAULTS]
    scenarios = []
    for _ in range(count):
        mask = 0
        for fault, probability in choices:
            if rng.random() < probability:
                mask |= fault
        scenarios.append(mask)
    return scenarios


def fit_distribution(samples: list[int], *, independent: bool = False) -> dict[int, float]:
    """Fit an empirical joint distribution or a product with identical marginals."""
    if not independent:
        return {mask: count / len(samples) for mask, count in Counter(samples).items()}
    closed = {bit: sum(bool(mask & bit) for mask in samples) / len(samples) for bit in SHUTTERS.values()}
    return {mask: prod(p if mask & bit else (1 - p) for bit, p in closed.items())
            for mask in range(1 << len(SHUTTERS))}


def dispatch(plan: Plan, closed: int) -> Outcome:
    if not plan.primary.shutters & closed:
        return Outcome("primary", plan.primary.minutes, plan.primary.minutes)
    if plan.backup is not None and not plan.backup.shutters & closed:
        return Outcome("backup", plan.backup.minutes + BACKUP_COST, plan.backup.minutes)
    return Outcome("failed", FAILURE_COST, None)


def upper_tail_mean(losses: dict[int, float], mass: float = TAIL_MASS) -> float:
    """Average the worst given probability mass, taking fractional boundary mass."""
    remaining = mass
    total = 0.0
    for cost in sorted(losses, reverse=True):
        probability = min(remaining, losses[cost])
        total += cost * probability
        remaining -= probability
        if remaining <= 1e-12:
            break
    return total / mass


def plan_score(plan: Plan, distribution: dict[int, float], tail_weight: float) -> float:
    probability_by_loss: dict[int, float] = {}
    for mask, probability in distribution.items():
        cost = dispatch(plan, mask).cost
        probability_by_loss[cost] = probability_by_loss.get(cost, 0.0) + probability
    mean = sum(cost * probability for cost, probability in probability_by_loss.items())
    return mean + tail_weight * upper_tail_mean(probability_by_loss)


def build_plans(*, tail_weight: float = TAIL_WEIGHT) -> dict[str, Plan]:
    routes = candidate_routes()
    # Equal shutter masks imply the same availability. A longer route is dominated.
    fastest_by_mask = {}
    for route in routes:
        fastest_by_mask.setdefault(route.shutters, route)
    distinct = list(fastest_by_mask.values())
    pairs = [Plan(a, b) for a, b in combinations(distinct, 2)]
    samples = draw_scenarios(TRAINING_SEED, TRAINING_COUNT)
    joint = fit_distribution(samples)
    independent = fit_distribution(samples, independent=True)
    return {
        "shortest": Plan(routes[0]),
        "shortest_pair": pairs[0],
        "mean": min(pairs, key=lambda plan: plan_score(plan, joint, 0)),
        "independent": min(pairs, key=lambda plan: plan_score(plan, independent, tail_weight)),
        "joint": min(pairs, key=lambda plan: plan_score(plan, joint, tail_weight)),
    }


METHODS = {
    "shortest": "Shortest route",
    "shortest_pair": "Two fastest routes",
    "mean": "Joint mean-cost planner",
    "independent": "Independent tail planner",
    "joint": "Joint tail planner",
}

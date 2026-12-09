
from __future__ import annotations

import random
import secrets
from collections import Counter, defaultdict
from copy import deepcopy
from math import floor
from statistics import mean

from .models import AnimalRecord, AssignmentRecord, RandomizationConfig
from .validation import run_qc_gate, validate_animals, validate_assignments, validate_constraints


DEFAULT_SEARCH_BUDGET = 250_000


class InfeasibleAllocationError(ValueError):
    """The hard constraints admit no assignment for the selected partitions."""


class SearchBudgetExceededError(ValueError):
    """The search stopped while feasibility was still unknown."""


def build_partitions(
    animals: list[AnimalRecord], cfg: RandomizationConfig, seed: int,
) -> list[list[AnimalRecord]]:
    """Construct the fixed strata or seeded block schedule for this run."""
    if cfg.method == "stratified":
        strata = defaultdict(list)
        for animal in animals:
            key = tuple(
                floor(animal.weight / 5) if field == "weight" else getattr(animal, field)
                for field in cfg.stratify_by
            )
            strata[key].append(animal)
        return list(strata.values())

    if cfg.method == "block":
        rng = random.Random(seed)
        ordered = list(animals)
        rng.shuffle(ordered)
        blocks = []
        start = 0
        while start < len(ordered):
            size = rng.choice(cfg.random_block_sizes) if cfg.random_block_sizes else cfg.block_size
            # The last slice may be shorter, including fewer animals than groups.
            blocks.append(ordered[start:start + size])
            start += size
        return blocks

    return [animals]


def _solve(
    partitions: list[list[AnimalRecord]],
    cfg: RandomizationConfig,
    rng: random.Random,
    search_budget: int,
) -> list[AssignmentRecord]:
    groups = range(len(cfg.group_names))
    total = sum(map(len, partitions))
    maximum = cfg.constraints.max_animals_per_cage_per_group
    cages = Counter(animal.cage for rows in partitions for animal in rows)
    if maximum is not None and any(count > maximum * len(groups) for count in cages.values()):
        raise InfeasibleAllocationError(
            "No feasible group remains under the cage limit: a cage exceeds combined group capacity."
        )

    rows = []
    for partition, members in enumerate(partitions):
        shuffled = list(members)
        rng.shuffle(shuffled)
        if maximum is not None:
            shuffled.sort(key=lambda animal: -cages[animal.cage])
        rows.extend((partition, animal) for animal in shuffled)

    overall_floor, extra = divmod(total, len(groups))
    overall_ceiling = overall_floor + bool(extra)
    floors, ceilings = zip(*[
        (len(members) // len(groups), -(-len(members) // len(groups)))
        for members in partitions
    ])
    counts = [0 for _ in groups]
    local_counts = [[0 for _ in groups] for _ in partitions]
    local_remaining = list(map(len, partitions))
    cage_counts = Counter()
    choices: list[int] = []
    candidates: list[list[int]] = []

    # Scale preferences so finite weights near the floating-point limit remain safe.
    weights = {}
    if cfg.constraints.weight_balance:
        scale = max(animal.weight for _, animal in rows)
        weights = {animal.animal_id: animal.weight / scale for _, animal in rows}
    target_weight = mean(weights.values()) if weights else 0
    weight_sums = [0.0 for _ in groups]
    previous_weight_sums = []

    attempts = 0
    while len(choices) < total:
        depth = len(choices)
        partition, animal = rows[depth]
        local = local_counts[partition]
        weight = weights.get(animal.animal_id, 0.0)
        if depth == len(candidates):
            available = list(groups)
            rng.shuffle(available)
            if cfg.method != "simple" or weights or cfg.constraints.minimize_cage_clustering:
                available.sort(
                    key=lambda group: (
                        counts[group],
                        cage_counts[group, animal.cage] if cfg.constraints.minimize_cage_clustering else 0,
                        abs((weight_sums[group] + weight) / (counts[group] + 1) - target_weight),
                    ),
                    reverse=True,
                )
            candidates.append(available)

        if not candidates[depth]:
            candidates.pop()
            if not choices:
                raise InfeasibleAllocationError(
                    "No feasible assignment exists for the configured limits and selected partitions."
                )
            group = choices.pop()
            previous_partition, previous = rows[depth - 1]
            counts[group] -= 1
            local_counts[previous_partition][group] -= 1
            local_remaining[previous_partition] += 1
            cage_counts[group, previous.cage] -= 1
            weight_sums[group] = previous_weight_sums.pop()
            continue

        if attempts == search_budget:
            raise SearchBudgetExceededError(
                f"Search budget exhausted after {attempts} group trials. Allocation feasibility is unknown."
            )
        group = candidates[depth].pop()
        attempts += 1

        # If all remaining animals are needed to meet minimum quotas, each
        # remaining assignment must go to a group below its floor.
        overall_deficit = sum(max(0, overall_floor - count) for count in counts)
        local_deficit = sum(max(0, floors[partition] - count) for count in local)
        if (
            counts[group] >= overall_ceiling
            or local[group] >= ceilings[partition]
            or (counts[group] >= overall_floor and overall_deficit == total - depth)
            or (local[group] >= floors[partition] and local_deficit == local_remaining[partition])
            or (maximum is not None and cage_counts[group, animal.cage] >= maximum)
        ):
            continue

        choices.append(group)
        counts[group] += 1
        local[group] += 1
        local_remaining[partition] -= 1
        cage_counts[group, animal.cage] += 1
        previous_weight_sums.append(weight_sums[group])
        weight_sums[group] += weight

    return [
        AssignmentRecord(animal.animal_id, cfg.group_names[group])
        for (_, animal), group in zip(rows, choices)
    ]


def randomize(
    animals: list[AnimalRecord],
    cfg: RandomizationConfig,
    *,
    search_budget: int = DEFAULT_SEARCH_BUDGET,
) -> tuple[list[AssignmentRecord], int]:
    """Allocate ordered inputs and validate the full result before returning."""
    if type(search_budget) is not int or search_budget < 0:
        raise ValueError("Search budget must be a non-negative integer.")
    animals, cfg = deepcopy((animals, cfg))
    validate_animals(animals)
    run_qc_gate(animals, cfg)
    if len(animals) < len(cfg.group_names):
        raise InfeasibleAllocationError("At least one animal is needed for each configured group.")
    seed = cfg.seed if cfg.seed is not None else secrets.randbits(64)
    partitions = build_partitions(animals, cfg, seed)
    assignments = _solve(partitions, cfg, random.Random(seed), search_budget)
    validate_assignments(animals, assignments, cfg)
    validate_constraints(animals, assignments, cfg, partitions=partitions)
    return assignments, seed

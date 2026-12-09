
"""Independent small-case oracle and controlled synthetic simulations."""

import argparse
from collections import Counter
import csv
from itertools import product
import json
from pathlib import Path
import random
from statistics import mean, median, stdev
from time import perf_counter
import tracemalloc

from animal_randomizer.models import AnimalRecord, ConstraintConfig, RandomizationConfig
from animal_randomizer.randomization import InfeasibleAllocationError, randomize


def partitions(method, animals, groups, seed):
    if method == "stratified":
        return [[i for i, a in enumerate(animals) if a.age == value]
                for value in sorted({a.age for a in animals})]
    if method == "block":
        order = list(range(len(animals)))
        random.Random(seed).shuffle(order)
        return [order[i:i + 2 * groups] for i in range(0, len(order), 2 * groups)]
    return []


def feasible(vector, animals, groups, blocks, cage_limit):
    population = set(range(groups))
    if set(vector) != population:
        return False
    for part in [range(len(vector)), *blocks]:
        counts = Counter(vector[i] for i in part)
        sizes = [counts[g] for g in population]
        if max(sizes) - min(sizes) > 1:
            return False
    if cage_limit is not None:
        cages = Counter((a.cage, g) for a, g in zip(animals, vector))
        return max(cages.values()) <= cage_limit
    return True


def software(method, animals, groups, seed, *, cage_limit=None, weight=False):
    cfg = RandomizationConfig(
        method, [str(i) for i in range(groups)], seed,
        stratify_by=["age"] if method == "stratified" else [],
        block_size=2 * groups if method == "block" else None,
        constraints=ConstraintConfig(cage_limit, cage_limit is not None, weight),
    )
    rows, _ = randomize(animals, cfg)
    assignment = {a.animal_id: int(a.group) for a in rows}
    assert len(rows) == len(assignment) == len(animals)
    return tuple(assignment[a.animal_id] for a in animals)


def oracle():
    counts = Counter()
    for case in range(32):
        rng = random.Random(96213 + case)
        groups = 2 + case % 2
        n = 2 + case % 7
        animals = [
            AnimalRecord(str(i), age=rng.randrange(4), cage=f"C{rng.randrange(1 + case % 6)}")
            for i in range(n)
        ]
        limit = None if case % 5 == 0 else 1 + case % 3
        for method in ("simple", "balanced", "stratified", "block"):
            blocks = partitions(method, animals, groups, case)
            expected = any(feasible(v, animals, groups, blocks, limit)
                           for v in product(range(groups), repeat=n))
            try:
                vector = software(method, animals, groups, case, cage_limit=limit)
            except InfeasibleAllocationError:
                assert not expected, (method, case)
                counts["infeasible"] += 1
            else:
                assert expected and feasible(vector, animals, groups, blocks, limit), (method, case)
                assert vector == software(method, animals, groups, case, cage_limit=limit)
                counts["feasible"] += 1
    return dict(counts)


def balanced_shuffle(n, groups, rng):
    labels = [i % groups for i in range(n)]
    extras = list(range(groups))
    rng.shuffle(extras)
    labels = [extras[i] for i in labels]
    rng.shuffle(labels)
    return tuple(labels)


def metric(vector, weights, groups, scale):
    means = [mean(w for w, label in zip(weights, vector) if label == g) for g in range(groups)]
    return (max(means) - min(means)) / scale


def minimization(weights, groups, rng, scale):
    sizes = Counter()
    sums = Counter()
    targets = Counter(balanced_shuffle(len(weights), groups, rng))
    order = list(range(len(weights)))
    rng.shuffle(order)
    result = [None] * len(weights)
    target = mean(weights)
    for i in order:
        candidates = [g for g in range(groups) if sizes[g] < targets[g]]
        rng.shuffle(candidates)
        selected = candidates[0]
        if rng.random() < 0.8:
            selected = min(candidates, key=lambda g: (
                (sizes[g] + 1) / targets[g],
                abs((sums[g] + weights[i]) / (sizes[g] + 1) - target) / scale,
            ))
        sizes[selected] += 1
        sums[selected] += weights[i]
        result[i] = selected
    return tuple(result)


def simulate(draws):
    table = []
    for scenario, n, groups in [("heterogeneous", 23, 3), ("age-associated", 24, 2), ("outlier", 32, 2)]:
        rng = random.Random(20261209 + n)
        ages = [i % 3 for i in range(n)]
        weights = [max(1, rng.gauss(200 + (a * 30 if scenario == "age-associated" else 0), 24)) for a in ages]
        if scenario == "outlier":
            weights[-1] = 550
        scale = stdev(weights)
        animals = [AnimalRecord(str(i), weight=w, age=a, cage=f"C{i // 2}")
                   for i, (w, a) in enumerate(zip(weights, ages))]
        methods = {
            "Independent assignment": lambda seed: tuple(random.Random(seed).choices(range(groups), k=n)),
            "Fixed-size shuffle": lambda seed: balanced_shuffle(n, groups, random.Random(seed)),
            "2.0.0 simple": lambda seed: software("simple", animals, groups, seed),
            "2.0.0 balanced + weight": lambda seed: software("balanced", animals, groups, seed, weight=True),
            "2.0.0 age strata": lambda seed: software("stratified", animals, groups, seed, weight=True),
            "2.0.0 permuted blocks": lambda seed: software("block", animals, groups, seed, weight=True),
            "Biased-coin minimization": lambda seed: minimization(weights, groups, random.Random(seed), scale),
            "Best of 32 fixed-size draws": lambda seed: min(
                (balanced_shuffle(n, groups, r) for r in [random.Random(seed * 131 + i) for i in range(32)]),
                key=lambda v: metric(v, weights, groups, scale),
            ),
        }
        for name, run in methods.items():
            unique, values, runtime, bad, first_group = set(), [], [], 0, 0
            for seed in range(draws):
                before = perf_counter()
                vector = run(seed)
                runtime.append(1000 * (perf_counter() - before))
                unique.add(vector)
                first_group += vector[0] == 0
                counts = [vector.count(g) for g in range(groups)]
                bad += max(counts) - min(counts) > 1
                if all(counts):
                    values.append(metric(vector, weights, groups, scale))
            half = 1.96 * stdev(values) / len(values)**0.5
            table.append(dict(scenario=scenario, method=name, draws=draws, range_mean=mean(values),
                              monte_carlo_halfwidth95=half, unequal_sizes=bad, unique_vectors=len(unique),
                              first_animal_group0=first_group/draws, median_ms=median(runtime)))
    return table


def tiny_distribution():
    animals = [AnimalRecord(str(i)) for i in range(6)]
    draws = 4000
    exact = [v for v in product(range(2), repeat=6) if sum(v) == 3]
    counts = Counter(software("simple", animals, 2, seed) for seed in range(draws))
    total_variation = sum(abs(counts[v]/draws - 1/len(exact)) for v in exact) / 2
    return dict(draws=draws, exact_uniform_support=len(exact), observed_support=len(counts),
                total_variation_from_uniform_comparator=total_variation,
                min_observed_probability=min(counts[v]/draws for v in exact),
                max_observed_probability=max(counts[v]/draws for v in exact))


def resource_case():
    animals = [AnimalRecord(str(i), age=i % 8, cage=f"C{i // 2}") for i in range(1000)]
    tracemalloc.start()
    start = perf_counter()
    vector = software("stratified", animals, 5, 561, cage_limit=1)
    elapsed = perf_counter() - start
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert feasible(vector, animals, 5, partitions("stratified", animals, 5, 561), 1)
    return dict(animals=1000, groups=5, elapsed_seconds=elapsed, python_tracemalloc_peak_bytes=peak)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--draws", type=int, default=512)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    evidence = dict(oracle=oracle(), small_distribution=tiny_distribution(), resource=resource_case())
    (args.output / "independent-results.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    rows = simulate(args.draws)
    with (args.output / "simulation.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(evidence))


if __name__ == "__main__":
    main()

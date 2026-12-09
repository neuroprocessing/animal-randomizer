from __future__ import annotations

from collections import defaultdict
from itertools import combinations
from math import isfinite, sqrt
from statistics import mean, stdev
from typing import Any, Dict, List

from .models import AnimalRecord, AssignmentRecord


def _cohens_d(values_a: List[float], values_b: List[float]) -> float | None:
    if min(len(values_a), len(values_b)) < 2:
        return None
    sd_a, sd_b = stdev(values_a), stdev(values_b)
    scale = max(sd_a, sd_b)
    if not scale:
        return None
    scaled_pooled = sqrt(
        ((len(values_a) - 1) * (sd_a / scale)**2 + (len(values_b) - 1) * (sd_b / scale)**2)
        / (len(values_a) + len(values_b) - 2)
    )
    effect = ((mean(values_a) - mean(values_b)) / scale) / scaled_pooled
    return effect if isfinite(effect) else None



def compute_statistics(
    animals: List[AnimalRecord],
    assignments: List[AssignmentRecord],
    weight_d_warning: float = 0.8,
) -> tuple[Dict[str, Any], List[str]]:
    animal_map = {a.animal_id: a for a in animals}
    by_group: Dict[str, List[AnimalRecord]] = defaultdict(list)
    for row in assignments:
        by_group[row.group].append(animal_map[row.animal_id])

    stats: Dict[str, Any] = {"groups": {}, "effect_sizes": {}}
    warnings: List[str] = []

    for group, rows in by_group.items():
        weights = [float(a.weight) for a in rows if a.weight is not None]
        sex_counts: Dict[str, int] = defaultdict(int)
        cage_counts: Dict[str, int] = defaultdict(int)
        for animal in rows:
            sex_counts[str(animal.sex or "NA")] += 1
            cage_counts[str(animal.cage or "NA")] += 1
        stats["groups"][group] = {
            "n": len(rows),
            "weight_mean": round(mean(weights), 4) if weights else None,
            "weight_sd": round(stdev(weights), 4) if len(weights) > 1 else None,
            "sex_distribution": dict(sex_counts),
            "cage_distribution": dict(cage_counts),
        }

    for ga, gb in combinations(sorted(by_group.keys()), 2):
        wa = [float(a.weight) for a in by_group[ga] if a.weight is not None]
        wb = [float(a.weight) for a in by_group[gb] if a.weight is not None]
        d = _cohens_d(wa, wb)
        comparison = f"{ga} vs {gb}"
        label = comparison
        index = 2
        while label in stats["effect_sizes"]:
            label = f"{comparison} ({index})"
            index += 1
        stats["effect_sizes"][label] = {
            "group_a": ga,
            "group_b": gb,
            "cohens_d_weight": round(d, 4) if d is not None else None,
            "definition": "pooled sample SD; uncorrected Cohen's d",
        }
        if d is None:
            warnings.append(f"Weight effect size is undefined ({label}).")
        elif abs(d) >= weight_d_warning:
            warnings.append(f"Weight imbalance warning ({label}): Cohen's d={d:.4g}")

    group_sizes = [v["n"] for v in stats["groups"].values()]
    if group_sizes and max(group_sizes) - min(group_sizes) > 1:
        warnings.append("Group size imbalance exceeds 1 animal.")

    return stats, warnings

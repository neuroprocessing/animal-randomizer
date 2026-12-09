
from __future__ import annotations

from collections import Counter
from math import isfinite
from typing import Iterable

from .models import AnimalRecord, AssignmentRecord, RandomizationConfig
from .version import ALGORITHM_VERSION


SUPPORTED_METHODS = {"simple", "balanced", "stratified", "block"}
SUPPORTED_STRATA = {"sex", "cage", "weight", "age"}


def normalize_sex_value(value: str | None) -> str | None:
    cleaned = "" if value is None else str(value).strip().lower()
    if cleaned in {"m", "male"}:
        return "M"
    if cleaned in {"f", "female"}:
        return "F"
    if cleaned in {"", "na", "n/a", "none", "unknown", "u", "-"}:
        return None
    raise ValueError(f"invalid sex value: {value}")


def validate_animals(animals: Iterable[AnimalRecord]) -> None:
    seen: set[str] = set()
    for idx, animal in enumerate(animals, start=1):
        if animal.animal_id is None or (
            not isinstance(animal.animal_id, str)
            and not isinstance(animal.animal_id, int)
        ):
            raise ValueError(f"Animal at row {idx} has missing or invalid Animal ID")
        animal.animal_id = str(animal.animal_id).strip()
        if not animal.animal_id:
            raise ValueError(f"Animal at row {idx} has empty Animal ID")
        if animal.animal_id in seen:
            raise ValueError(f"Duplicate Animal ID detected: {animal.animal_id}")
        seen.add(animal.animal_id)
        for field in ("weight", "age"):
            value = getattr(animal, field)
            if value is None:
                continue
            try:
                numeric = float(value)
            except (TypeError, ValueError, OverflowError):
                raise ValueError(f"Animal {animal.animal_id} has a non-numeric {field}") from None
            if isinstance(value, bool) or not isfinite(numeric) or numeric < 0 or (field == "weight" and numeric == 0):
                raise ValueError(f"Animal {animal.animal_id} has invalid {field} (expected finite {'positive' if field == 'weight' else 'non-negative'} value)")
            setattr(animal, field, numeric)
        try:
            animal.sex = normalize_sex_value(animal.sex)
        except ValueError:
            raise ValueError(f"Animal {animal.animal_id} has invalid sex value: {animal.sex}") from None
        if animal.cage is not None:
            animal.cage = str(animal.cage).strip() or None


def validate_config(config: RandomizationConfig) -> None:
    """Validate and normalize configuration for a new allocation."""
    if config.algorithm_version != ALGORITHM_VERSION:
        raise ValueError(
            f"Historical algorithm {config.algorithm_version} cannot run in {ALGORITHM_VERSION}. "
            "Open the saved results or create a new allocation with a current configuration."
        )
    method = str(config.method).strip().lower()
    if method not in SUPPORTED_METHODS:
        raise ValueError(f"Unknown randomization method: {config.method}")
    if not isinstance(config.group_names, (list, tuple)) or any(
        not isinstance(group, str) or not group.strip() for group in config.group_names
    ):
        raise ValueError("Group names must be non-empty text.")
    groups = [group.strip() for group in config.group_names]
    if len(groups) < 2:
        raise ValueError("At least two non-empty groups are required.")
    if len({group.casefold() for group in groups}) != len(groups):
        raise ValueError("Group names must be unique, ignoring case.")
    if config.seed is not None and type(config.seed) is not int:
        raise ValueError("Seed must be an integer.")
    if not isinstance(config.stratify_by, (list, tuple)):
        raise ValueError("Stratification fields must be a list.")
    strata = [str(value).strip().lower() for value in config.stratify_by]
    unknown = sorted(set(strata) - SUPPORTED_STRATA)
    if unknown:
        raise ValueError(f"Unknown stratification field(s): {', '.join(unknown)}")
    if len(set(strata)) != len(strata):
        raise ValueError("Stratification fields must be unique.")
    if method == "stratified" and not strata:
        raise ValueError("Stratified randomization requires at least one stratification field.")
    if method != "stratified" and strata:
        raise ValueError("Stratification fields apply only to the stratified method.")

    maximum = config.constraints.max_animals_per_cage_per_group
    if maximum is not None and (type(maximum) is not int or maximum < 1):
        raise ValueError("Maximum animals per cage per group must be a positive integer.")
    if type(config.constraints.weight_balance) is not bool or type(config.constraints.minimize_cage_clustering) is not bool:
        raise ValueError("Weight balancing and cage clustering preferences must be boolean.")
    if not isinstance(config.random_block_sizes, (list, tuple)):
        raise ValueError("Random block sizes must be a list of integers.")
    sizes = list(config.random_block_sizes)
    fixed = config.block_size
    if method != "block" and (fixed is not None or sizes):
        raise ValueError("Block sizes apply only to the block method.")
    if method == "block":
        if fixed is not None and sizes:
            raise ValueError("Specify a fixed block size or random block sizes.")
        if fixed is None and not sizes:
            raise ValueError("Block randomization requires a block size configuration.")
        configured = [fixed] if fixed is not None else sizes
        if any(type(size) is not int or size < len(groups) or size % len(groups) for size in configured):
            raise ValueError("Every block size must be a positive multiple of the number of groups.")

    config.method = method
    config.group_names = groups
    config.stratify_by = strata
    config.random_block_sizes = sizes


def validate_assignments(
    animals: Iterable[AnimalRecord],
    assignments: Iterable[AssignmentRecord],
    config: RandomizationConfig,
) -> None:
    animal_ids = [animal.animal_id for animal in animals]
    rows = list(assignments)
    assigned_ids = [row.animal_id for row in rows]
    if len(rows) != len(animal_ids) or len(set(assigned_ids)) != len(rows):
        raise ValueError("Allocation must contain exactly one row per animal.")
    if set(assigned_ids) != set(animal_ids):
        raise ValueError("Allocation IDs do not match the input animal IDs.")
    if {row.group for row in rows} != set(config.group_names):
        raise ValueError("Allocation must represent exactly the configured groups.")


def validate_constraints(
    animals: Iterable[AnimalRecord],
    assignments: Iterable[AssignmentRecord],
    config: RandomizationConfig,
    *,
    partitions: list[list[AnimalRecord]] | None = None,
) -> None:
    """Verify hard size and cage constraints independently of search state."""
    rows = list(animals)
    assigned = {row.animal_id: row.group for row in assignments}
    if partitions is None:
        from .randomization import build_partitions

        partitions = build_partitions(rows, config, config.seed)
    for members in [rows, *partitions]:
        counts = Counter(assigned[animal.animal_id] for animal in members)
        sizes = [counts[group] for group in config.group_names]
        if max(sizes) - min(sizes) > 1:
            raise ValueError("Hard overall or within-partition group balance violated after allocation.")

    maximum = config.constraints.max_animals_per_cage_per_group
    if maximum is not None:
        counts = Counter((assigned[animal.animal_id], animal.cage) for animal in rows)
        if any(count > maximum for count in counts.values()):
            raise ValueError("Hard cage constraint violated after allocation.")


def run_qc_gate(animals: Iterable[AnimalRecord], config: RandomizationConfig) -> None:
    """Validate configuration and require fields used by the strategy."""
    rows = list(animals)
    validate_config(config)
    required = set(config.stratify_by)
    if config.constraints.weight_balance:
        required.add("weight")
    if config.constraints.minimize_cage_clustering or config.constraints.max_animals_per_cage_per_group is not None:
        required.add("cage")
    errors = []
    for field in sorted(required):
        missing = [animal.animal_id for animal in rows if getattr(animal, field) in (None, "")]
        if missing:
            errors.append(
                f"{field.title()} is required by current settings and missing for {len(missing)} animals "
                f"(examples: {', '.join(missing[:5])})."
            )
    if errors:
        raise ValueError("QC gate failed:\n- " + "\n- ".join(errors))

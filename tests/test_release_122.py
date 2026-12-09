
from collections import Counter
from dataclasses import asdict, replace
from itertools import product
import json
import os
from pathlib import Path
import random
import subprocess
import sys

import pandas as pd
import pytest

from animal_randomizer.io_handlers import export_blinding_files, import_animals
from animal_randomizer.models import AnimalRecord, AssignmentRecord, ConstraintConfig, ProjectModel, RandomizationConfig, StudyMetadata
from animal_randomizer.project_io import load_project, save_project
from animal_randomizer.randomization import InfeasibleAllocationError, SearchBudgetExceededError, randomize
from animal_randomizer.report import generate_html_report
from animal_randomizer.service import RandomizerService
from animal_randomizer.stats import compute_statistics
from animal_randomizer.validation import validate_constraints
from animal_randomizer.version import ALGORITHM_VERSION, SOFTWARE_VERSION


METHODS = ["simple", "balanced", "stratified", "block"]


def independent_partitions(animals, config):
    if config.method == "stratified":
        return [[i for i, animal in enumerate(animals) if animal.age == age]
                for age in sorted({animal.age for animal in animals})]
    if config.method == "block":
        indices = list(range(len(animals)))
        rng = random.Random(config.seed)
        rng.shuffle(indices)
        blocks = []
        while indices:
            size = config.block_size if config.block_size else rng.choice(config.random_block_sizes)
            blocks.append(indices[:size])
            del indices[:size]
        return blocks
    return []


def independent_valid(animals, config, partitions, vector):
    groups = config.group_names
    if set(vector) != set(groups):
        return False
    for indices in [range(len(animals)), *partitions]:
        sizes = [sum(vector[i] == group for i in indices) for group in groups]
        if max(sizes) - min(sizes) > 1:
            return False
    if config.constraints.max_animals_per_cage_per_group is not None:
        cage_counts = Counter((vector[i], animal.cage) for i, animal in enumerate(animals))
        if max(cage_counts.values(), default=0) > config.constraints.max_animals_per_cage_per_group:
            return False
    return True


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("case", range(24))
def test_exhaustive_oracle(method, case):
    generator = random.Random(case + 7612)
    n_groups = 2 + case % 2
    n_animals = 2 + case % 7
    animals = [
        AnimalRecord(f"SYN-{i}", age=generator.randrange(3), cage=f"C{generator.randrange(1 + case % 4)}")
        for i in range(n_animals)
    ]
    config = RandomizationConfig(
        method, [f"G{i}" for i in range(n_groups)], case,
        stratify_by=["age"] if method == "stratified" else [],
        block_size=n_groups if method == "block" and case % 2 == 0 else None,
        random_block_sizes=[n_groups, 2 * n_groups] if method == "block" and case % 2 else [],
        constraints=ConstraintConfig(1 + (case // 4) % 2 if case % 6 else None),
    )
    partitions = independent_partitions(animals, config)
    feasible = any(
        independent_valid(animals, config, partitions, vector)
        for vector in product(config.group_names, repeat=n_animals)
    )
    if not feasible:
        with pytest.raises(InfeasibleAllocationError):
            randomize(animals, config)
        return
    assignments, seed = randomize(animals, config)
    assert seed == config.seed
    assert (assignments, seed) == randomize(animals, config)
    assert len(assignments) == n_animals
    by_id = {row.animal_id: row.group for row in assignments}
    assert set(by_id) == {animal.animal_id for animal in animals}
    assert independent_valid(animals, config, partitions, [by_id[animal.animal_id] for animal in animals])


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("n,groups", [(15, 2), (25, 3), (30, 4), (77, 5)])
def test_larger_synthetic_allocations(method, n, groups):
    animals = [AnimalRecord(f"A{i}", weight=20 + i, age=i % 4, cage=f"C{i // 2}") for i in range(n)]
    config = RandomizationConfig(
        method, [f"G{i}" for i in range(groups)], n,
        stratify_by=["age"] if method == "stratified" else [],
        block_size=2 * groups if method == "block" else None,
        constraints=ConstraintConfig(1, True, True),
    )
    assignments, _ = randomize(animals, config)
    by_id = {row.animal_id: row.group for row in assignments}
    assert len(assignments) == len(by_id) == n
    assert independent_valid(
        animals, config, independent_partitions(animals, config), [by_id[animal.animal_id] for animal in animals]
    )


def test_budget_distinct_from_proven_impossibility():
    animals = [AnimalRecord("A", cage="C"), AnimalRecord("B", cage="C")]
    config = RandomizationConfig("balanced", ["A", "B"], 1, constraints=ConstraintConfig(1))
    with pytest.raises(SearchBudgetExceededError, match="unknown"):
        randomize(animals, config, search_budget=1)
    with pytest.raises(InfeasibleAllocationError, match="capacity"):
        randomize([*animals, AnimalRecord("C", cage="C")], config, search_budget=0)
    assert len(randomize(animals, config)[0]) == 2


@pytest.mark.parametrize("rows,fields,message", [
    ([AnimalRecord(None), AnimalRecord("B")], [], "missing or invalid Animal ID"),
    ([AnimalRecord(" A"), AnimalRecord("A")], [], "Duplicate Animal ID"),
    ([AnimalRecord("A", age=0), AnimalRecord("B")], ["age"], "Age is required"),
    ([AnimalRecord("A", age=float("nan")), AnimalRecord("B")], [], "invalid age"),
    ([AnimalRecord("A", age=-1), AnimalRecord("B")], [], "invalid age"),
    ([AnimalRecord("A", weight=float("inf")), AnimalRecord("B")], [], "invalid weight"),
    ([AnimalRecord("A", weight=True), AnimalRecord("B")], [], "invalid weight"),
    ([AnimalRecord("A", weight="invalid"), AnimalRecord("B")], [], "non-numeric weight"),
])
def test_bad_animal_metadata(rows, fields, message):
    config = RandomizationConfig("stratified" if fields else "balanced", ["G1", "G2"], stratify_by=fields)
    with pytest.raises(ValueError, match=message):
        randomize(rows, config)


@pytest.mark.parametrize("extras,message", [
    ({"group_names": ["G", " g "]}, "unique"),
    ({"group_names": ["G", None]}, "non-empty"),
    ({"group_names": ["G", ""]}, "non-empty"),
    ({"group_names": ["G"]}, "At least two"),
    ({"method": "stratified"}, "requires at least"),
    ({"stratify_by": ["age"]}, "only to the stratified"),
    ({"block_size": 4}, "only to the block"),
    ({"seed": True}, "integer"),
    ({"method": "block", "block_size": 2.0}, "multiple"),
    ({"constraints": ConstraintConfig(1.0)}, "positive integer"),
])
def test_bad_configuration(extras, message):
    config = replace(RandomizationConfig("balanced", ["A", "B"]), **extras)
    with pytest.raises(ValueError, match=message):
        randomize([AnimalRecord("A"), AnimalRecord("B")], config)


def test_normalization_and_validator_rejects_artificial_invalid_allocation():
    animals = [AnimalRecord(f"A{i}", age=i // 2, cage=f"C{i % 2}") for i in range(4)]
    config = RandomizationConfig(" STRATIFIED ", [" A ", "B"], 13, stratify_by=[" AGE "])
    expected = replace(config, method="stratified", group_names=["A", "B"], stratify_by=["age"])
    assert randomize(animals, config) == randomize(animals, expected)
    assert config.method == " STRATIFIED "
    bad = [AssignmentRecord(animal.animal_id, "A" if i < 2 else "B") for i, animal in enumerate(animals)]
    with pytest.raises(ValueError, match="within-partition"):
        validate_constraints(animals, bad, expected)
    cage_bad = [AssignmentRecord(animal.animal_id, "A" if i % 2 else "B") for i, animal in enumerate(animals)]
    with pytest.raises(ValueError, match="cage constraint"):
        validate_constraints(animals, cage_bad, replace(expected, constraints=ConstraintConfig(1)))


def test_undefined_weight_sd_and_effect_size():
    animals = [AnimalRecord("A", weight=10), AnimalRecord("B", weight=10)]
    assignments = [AssignmentRecord("A", "G1"), AssignmentRecord("B", "G2")]
    stats, warnings = compute_statistics(animals, assignments)
    assert stats["groups"]["G1"]["weight_sd"] is None
    assert stats["effect_sizes"]["G1 vs G2"]["cohens_d_weight"] is None
    assert any("undefined" in warning for warning in warnings)
    stats, _ = compute_statistics(
        [*animals, AnimalRecord("C", weight=10), AnimalRecord("D", weight=20)],
        [*assignments, AssignmentRecord("C", "G1"), AssignmentRecord("D", "G1")],
    )
    assert stats["effect_sizes"]["G1 vs G2"]["cohens_d_weight"] is None
    stats, _ = compute_statistics(
        [*animals, AnimalRecord("C", weight=10), AnimalRecord("D", weight=20)],
        [*assignments, AssignmentRecord("C", "G1"), AssignmentRecord("D", "G2")],
    )
    assert stats["effect_sizes"]["G1 vs G2"]["cohens_d_weight"] == -1.0
    stats, _ = compute_statistics(
        [*animals, AnimalRecord("C", weight=10), AnimalRecord("D", weight=10)],
        [*assignments, AssignmentRecord("C", "G1"), AssignmentRecord("D", "G2")],
    )
    assert stats["groups"]["G1"]["weight_sd"] == 0.0
    assert stats["effect_sizes"]["G1 vs G2"]["cohens_d_weight"] is None


def make_project():
    return ProjectModel(
        StudyMetadata("SYN", "Example", "Example", "Example"),
        [AnimalRecord(f"SYN-{i}") for i in range(12)],
        RandomizationConfig("simple", ["Control", "Comparison"], 13),
        ["Control", "Comparison"],
    )


def test_project_round_trip_blinding_and_audit_isolation(tmp_path):
    service = RandomizerService()
    first, second = make_project(), make_project()
    service.run(first)
    service.run(second)
    assert first.hashes == second.hashes
    assert first.blinding_secret != second.blinding_secret
    assert len(bytes.fromhex(first.blinding_secret)) == 32
    assert first.software_version == SOFTWARE_VERSION
    assert first.config.algorithm_version == ALGORITHM_VERSION
    assert [row.action for row in second.audit_log] == ["validation", "qc_gate", "randomization"]
    first.audit_log[0].details["marker"] = True
    assert "marker" not in second.audit_log[0].details
    snapshot = tmp_path / "study.nprj"
    save_project(first, snapshot)
    restored = load_project(snapshot)
    assert first == restored
    old_secret = restored.blinding_secret
    service.run(restored)
    assert restored.blinding_secret == old_secret
    assert len(restored.audit_log) == 6
    assert len(second.audit_log) == 3

    a = export_blinding_files(first.assignments, tmp_path / "a", secret=first.blinding_secret)
    b = export_blinding_files(restored.assignments[::-1], tmp_path / "b", secret=restored.blinding_secret, blinded_only=True)
    c = export_blinding_files(second.assignments, tmp_path / "c", secret=second.blinding_secret, blinded_only=True)
    assert a["blinded"].read_bytes() == b["blinded"].read_bytes()
    assert a["blinded"].read_bytes() != c["blinded"].read_bytes()
    assert set(b) == {"blinded"}
    assert list(pd.read_csv(a["blinded"]).columns) == ["Blind_ID", "Blind_Group_Code"]
    assert b"SYN-" not in a["blinded"].read_bytes() and b"Control" not in a["blinded"].read_bytes()
    assert "RESTRICTED" in a["blinding_key"].name
    html = generate_html_report(restored, tmp_path / "report.html").read_text()
    assert old_secret not in html and "Restricted" in html
    assert old_secret not in json.dumps(asdict(restored)["audit_log"])


def test_historical_allocation_is_readable_but_protected(tmp_path):
    project = make_project()
    service = RandomizerService()
    service.run(project)
    historical = asdict(project)
    del historical["blinding_secret"]
    del historical["software_version"]
    del historical["config"]["algorithm_version"]
    snapshot = tmp_path / "historical.nprj"
    snapshot.write_text(json.dumps(historical))
    restored = load_project(snapshot)
    assert restored.config.algorithm_version == "1.0.0"
    assert restored.software_version == "1.2.1rc1"
    assert restored.blinding_secret is None
    assert restored.assignments == project.assignments
    assert restored.hashes == project.hashes
    before = asdict(restored)
    with pytest.raises(ValueError, match="historical allocation"):
        service.run(restored)
    with pytest.raises(ValueError, match="Historical algorithm"):
        randomize(restored.animals, restored.config)
    assert asdict(restored) == before
    html = generate_html_report(restored, tmp_path / "historical.html").read_text()
    assert "Historical allocation" in html
    assert "validates overall" not in html
    assert "different assignments from the same seed" in html


def test_cli_exports_and_qc_errors(tmp_path):
    private = tmp_path / "private"
    private.mkdir()
    original = private / "synthetic.csv"
    original.write_text("Animal ID,Cage,Weight,Age\n001,A,200,9\n002,A,202,9\n003,B,204,8\n004,B,206,8\n005,C,208,10\n")
    assert import_animals(original)[0].animal_id == "001"
    command = [
        sys.executable, "-m", "animal_randomizer.cli", "--input", str(original),
        "--study-id", "SYN", "--method", " BLOCK ", "--groups", "Control,Comparison",
        "--block-size", "2", "--max-cage-per-group", "1",
        "--out-alloc", str(private / "allocation.csv"), "--out-report", str(private / "report.html"),
        "--out-project", str(private / "study.nprj"), "--export-bundle",
        "--blinded-dir", str(tmp_path / "blinded"),
    ]
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
    run = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    assert {"allocation.xlsx", "allocation.tsv", "allocation_grouped_for_prism.csv",
            "allocation_weights_for_prism.csv", "allocation_RESTRICTED_blinding_key.csv",
            "allocation.csv", "report.html", "study.nprj"} <= {path.name for path in private.iterdir()}
    assert [path.name for path in (tmp_path / "blinded").iterdir()] == ["allocation_blinded.csv"]
    project = load_project(private / "study.nprj")
    assert len(project.assignments) == 5
    bad = subprocess.run(command + ["--stratify-by", "age"], env=env, capture_output=True, text=True, timeout=60)
    assert bad.returncode == 2 and "only to the stratified method" in bad.stderr


def test_csv_missing_ids_and_aliases(tmp_path):
    source = tmp_path / "input.csv"
    source.write_text("Animal ID,Animal_ID\n,001\n,\n")
    animals = import_animals(source)
    assert [animal.animal_id for animal in animals] == ["001", ""]
    with pytest.raises(ValueError, match="empty Animal ID"):
        randomize(animals, RandomizationConfig("simple", ["A", "B"]))

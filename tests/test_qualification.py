
import csv
import json
from pathlib import Path
import sys

import pytest

from animal_randomizer.cli import main
from animal_randomizer.io_handlers import export_blinding_files, export_interop_bundle
from animal_randomizer.models import AnimalRecord, AssignmentRecord, ProjectModel, RandomizationConfig, StudyMetadata
from animal_randomizer.project_io import load_project, save_project
from animal_randomizer.service import RandomizerService
from animal_randomizer.stats import compute_statistics


def project():
    return ProjectModel(
        StudyMetadata("SYN", "Example", "Example", "Example"),
        [AnimalRecord(f"A{i}") for i in range(6)],
        RandomizationConfig("simple", ["A", "B"], 95),
        ["A", "B"],
    )


@pytest.mark.parametrize("field", ["assignments", "animals", "config", "hashes"])
def test_snapshot_integrity_detects_modified_allocation(tmp_path, field):
    model = project()
    RandomizerService().run(model)
    path = tmp_path / "study.nprj"
    save_project(model, path)
    body = json.loads(path.read_text())
    if field in {"animals", "assignments"}:
        body[field][0]["animal_id"] = "MODIFIED"
    else:
        body[field].clear() if field == "hashes" else body[field].update(seed=999)
    path.write_text(json.dumps(body))
    with pytest.raises(ValueError, match="integrity"):
        load_project(path)


def test_rc1_snapshot_replays_same_algorithm(tmp_path):
    model = project()
    service = RandomizerService()
    original = service.run(model)
    model.software_version = "1.2.2rc1"
    path = tmp_path / "study.nprj"
    save_project(model, path)
    loaded = load_project(path)
    assert service.run(loaded).hashes == original.hashes
    assert loaded.blinding_secret == model.blinding_secret


@pytest.mark.parametrize("suffix", ["csv", "tsv", "prism_grouped", "blinding_key"])
def test_spreadsheet_text_is_neutralized(tmp_path, suffix):
    assignment = AssignmentRecord("=literal", "@control")
    paths = export_interop_bundle([assignment], [AnimalRecord(assignment.animal_id)], tmp_path)
    paths.update(export_blinding_files([assignment], tmp_path, secret="ab" * 32))
    with paths[suffix].open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.reader(file, delimiter="\t" if suffix == "tsv" else ","))
    assert any("'=literal" in row for row in rows)
    assert any("'@control" in row for row in rows)


@pytest.mark.parametrize("case", ["primary", "companion", "snapshot"])
def test_cli_refuses_conflicting_destinations(tmp_path, monkeypatch, capsys, case):
    path = tmp_path / "original.csv"
    original = b"Animal ID\n001\n002\n"
    path.write_bytes(original)
    allocation = path if case == "primary" else tmp_path / "out.csv"
    report = {"primary": tmp_path / "report.html", "companion": tmp_path / "out.xlsx",
              "snapshot": tmp_path / "study.nprj"}[case]
    args = ["randomizer", "--input", str(path), "--study-id", "SYN", "--groups", "A,B",
            "--out-alloc", str(allocation), "--out-report", str(report), "--out-project",
            str(tmp_path / "study.json"), "--export-bundle"]
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
    assert "must be distinct" in capsys.readouterr().err
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


def test_qc_distinguishes_colliding_display_labels():
    groups = ["A", "A vs B", "B vs C", "C"]
    animals = [AnimalRecord(str(i), weight=10 + i) for i in range(8)]
    assignments = [AssignmentRecord(animal.animal_id, groups[i // 2]) for i, animal in enumerate(animals)]
    stats, _ = compute_statistics(animals, assignments)
    pairs = stats["effect_sizes"].values()
    assert len(pairs) == 6
    assert ("A", "B vs C") in {(pair["group_a"], pair["group_b"]) for pair in pairs}
    assert ("A vs B", "C") in {(pair["group_a"], pair["group_b"]) for pair in pairs}


def test_weight_companion_exists_without_animal_metadata(tmp_path):
    paths = export_interop_bundle([AssignmentRecord("A", "Control")], [], tmp_path)
    assert paths["prism_weights_grouped"].read_text(encoding="utf-8-sig").strip() == "Control"


def test_spreadsheet_neutralization_preserves_distinct_ids_and_group_headers(tmp_path):
    rows = [AssignmentRecord("=literal", "@control"), AssignmentRecord("'=literal", "'@control")]
    paths = export_interop_bundle(rows, [], tmp_path)
    with paths["prism_grouped"].open(encoding="utf-8-sig", newline="") as file:
        header, data = list(csv.reader(file))
    assert set(header) == {"'@control", "''@control"}
    assert set(data) == {"'=literal", "''=literal"}


"""Finite smoke test of the desktop and export workflow for release builds."""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import traceback
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
from PyQt6.QtCore import QT_VERSION_STR, PYQT_VERSION_STR
from PyQt6.QtWidgets import QApplication

from .io_handlers import export_blinding_files, export_interop_bundle, import_animals
from .models import ConstraintConfig, ProjectModel, RandomizationConfig, StudyMetadata
from .project_io import load_project, save_project
from .report import generate_html_report
from .service import RandomizerService
from .ui.main_window import MainWindow
from .version import ALGORITHM_VERSION, RELEASE_VERSION


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true", required=True)
    parser.add_argument("--self-test-report", type=Path, default=Path("randomizer-self-test.json"))
    args = parser.parse_args(argv)
    frozen = bool(getattr(sys, "frozen", False))
    resource_root = Path(getattr(sys, "_MEIPASS", "."))
    commit_path = resource_root / "source-commit.txt"
    report = {
        "software_version": RELEASE_VERSION,
        "algorithm_version": ALGORITHM_VERSION,
        "frozen": frozen,
        "source_commit": commit_path.read_text(encoding="utf-8").strip() if commit_path.exists() else None,
        "python": platform.python_version(),
        "machine": platform.machine(),
        "qt": QT_VERSION_STR,
        "pyqt": PYQT_VERSION_STR,
        "checks": {},
        "success": False,
    }
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication([])
    try:
        window = MainWindow()
        checks = report["checks"]
        for method in ("simple", "balanced", "stratified", "block"):
            window.method.setCurrentText(method)
            _check(window.stratify_by.isEnabled() == (method == "stratified"), "Incorrect strata control state.")
            _check(window.block_size.isEnabled() == (method == "block"), "Incorrect block control state.")
        checks["gui_method_controls"] = True

        with TemporaryDirectory(prefix="randomizer-selftest-") as directory:
            root = Path(directory)
            input_path = root / "synthetic.csv"
            input_path.write_text(
                "Animal ID,Sex,Weight,Age,Cage\n" + "".join(
                    f"SYN-{i:02d},{'F' if i % 2 else 'M'},{200 + i},{8 + i % 3},SYN-C{i // 2}\n"
                    for i in range(13)
                ), encoding="utf-8",
            )
            for method in ("simple", "balanced", "stratified", "block"):
                target = root / method
                target.mkdir()
                config = RandomizationConfig(
                    method, ["Synthetic control", "Synthetic comparison"], seed=62,
                    stratify_by=["age"] if method == "stratified" else [],
                    block_size=4 if method == "block" else None,
                    constraints=ConstraintConfig(1, True, True),
                )
                project = ProjectModel(
                    StudyMetadata("SYN", "Synthetic release example", "Example", "Example"),
                    import_animals(input_path), config, config.group_names,
                )
                service = RandomizerService()
                result = service.run(project)
                _check(sorted(group["n"] for group in result.stats["groups"].values()) == [6, 7],
                       "Incorrect allocation totals.")
                _check(result.hashes == service.run(project).hashes, "Seeded repeat changed integrity hashes.")
                paths = export_interop_bundle(project.assignments, project.animals, target)
                snapshot = target / "study.nprj"
                save_project(project, snapshot)
                loaded = load_project(snapshot)
                _check(loaded == project, "Project snapshot changed on reload.")
                markup = generate_html_report(loaded, target / "report.html").read_text(encoding="utf-8")
                _check(loaded.blinding_secret not in markup and "Restricted" in markup, "Report privacy failure.")
                blinded = export_blinding_files(
                    loaded.assignments, target / "blinded", secret=loaded.blinding_secret, key_dir=target,
                )
                repeated = export_blinding_files(
                    loaded.assignments, target / "repeat", secret=loaded.blinding_secret, blinded_only=True,
                )
                _check(blinded["blinded"].read_bytes() == repeated["blinded"].read_bytes(), "Blinding changed on repeat.")
                _check(list(pd.read_csv(blinded["blinded"]).columns) == ["Blind_ID", "Blind_Group_Code"],
                       "Unexpected columns in the blinded export.")
                for key, reader in (
                    ("csv", pd.read_csv),
                    ("tsv", lambda path: pd.read_csv(path, sep="\t")),
                    ("xlsx", lambda path: pd.read_excel(path, engine="openpyxl")),
                ):
                    _check(len(reader(paths[key])) == 13, f"Incorrect {key} row count.")
                for key in ("prism_grouped", "prism_weights_grouped"):
                    _check(pd.read_csv(paths[key]).shape == (7, 2), f"Incorrect {key} table shape.")
                _check(len(pd.read_csv(blinded["blinding_key"])) == 13, "Incorrect key row count.")
                checks[method] = {"animals": 13, "group_sizes": [6, 7], "exports": sorted([
                    *paths, *blinded, "html", "project",
                ])}
            window._show_results(loaded)
            _check(window.assignments_table.rowCount() == 13, "Incorrect GUI allocation row count.")
            window.close()
        checks["gui_results"] = True
        report["success"] = True
    except Exception:
        report["error"] = traceback.format_exc()
    finally:
        app.quit()
        args.self_test_report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if report["success"] else 1


from __future__ import annotations

import argparse
import os
from pathlib import Path

from .io_handlers import export_assignments, export_blinding_files, export_interop_bundle, import_animals
from .models import ConstraintConfig, ProjectModel, RandomizationConfig, StudyMetadata
from .project_io import save_project
from .report import generate_html_report
from .service import RandomizerService
from .version import ALGORITHM_VERSION, RELEASE_VERSION


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Neuroprocessing Randomizer CLI",
        epilog="Keep the input, seed, full allocation, project, report, and key restricted during blinding.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {RELEASE_VERSION} (algorithm {ALGORITHM_VERSION})")
    parser.add_argument("--input", required=True, help="Input CSV/XLSX animal file")
    parser.add_argument("--study-id", required=True)
    parser.add_argument("--title", default="Animal Study")
    parser.add_argument("--researcher", default="Unknown")
    parser.add_argument("--institution", default="Unknown")
    parser.add_argument("--method", type=lambda value: value.strip().lower(),
                        choices=["simple", "balanced", "stratified", "block"], default="balanced")
    parser.add_argument("--groups", required=True, help="Comma-separated group names")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--stratify-by", default="", help="Comma-separated fields: sex,cage,weight,age")
    blocks = parser.add_mutually_exclusive_group()
    blocks.add_argument("--block-size", type=int)
    blocks.add_argument("--random-block-sizes", default="", help="Comma-separated group-count multiples")
    parser.add_argument("--max-cage-per-group", type=int)
    parser.add_argument("--no-minimize-cage", action="store_true")
    parser.add_argument("--no-weight-balance", action="store_true")
    parser.add_argument("--out-alloc", default="allocation.csv")
    parser.add_argument("--out-report", default="allocation_report.html")
    parser.add_argument("--out-project", default="study.nprj")
    parser.add_argument("--export-bundle", action="store_true", help="Export restricted Excel/TSV/Prism tables.")
    parser.add_argument("--blinded-dir", type=Path, help="Export a coded CSV to a separate directory.")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        allocation = Path(args.out_alloc)
        report = Path(args.out_report)
        snapshot = Path(args.out_project)
        if snapshot.suffix.lower() != ".nprj":
            snapshot = snapshot.with_suffix(".nprj")
        source = Path(args.input)
        destinations = [allocation, report, snapshot]
        if args.export_bundle:
            companions = [allocation.with_name(f"{allocation.stem}{suffix}") for suffix in (
                ".csv", ".xlsx", ".tsv", "_grouped_for_prism.csv", "_weights_for_prism.csv",
            )]
            destinations.extend(path for path in companions if path != allocation)
        if args.blinded_dir is not None:
            destinations.append(snapshot.with_name(f"{allocation.stem}_RESTRICTED_blinding_key.csv"))
            destinations.append(args.blinded_dir / f"{allocation.stem}_blinded.csv")
        all_paths = [source, *destinations]
        resolved = {os.path.normcase(str(path.resolve())) for path in all_paths}
        existing = [(path.stat().st_dev, path.stat().st_ino) for path in all_paths if path.exists()]
        if len(resolved) != len(all_paths) or len(existing) != len(set(existing)):
            raise ValueError("Input and output destinations must be distinct.")
        restricted_dirs = {path.parent.resolve() for path in (allocation, report, snapshot, source)}
        if args.blinded_dir is not None and args.blinded_dir.resolve() in restricted_dirs:
            raise ValueError("Choose a separate directory for the blinded CSV.")
        config = RandomizationConfig(
            method=args.method,
            group_names=args.groups.split(","),
            seed=args.seed,
            stratify_by=args.stratify_by.split(",") if args.stratify_by else [],
            block_size=args.block_size,
            random_block_sizes=[int(value) for value in args.random_block_sizes.split(",")] if args.random_block_sizes else [],
            constraints=ConstraintConfig(
                max_animals_per_cage_per_group=args.max_cage_per_group,
                minimize_cage_clustering=not args.no_minimize_cage,
                weight_balance=not args.no_weight_balance,
            ),
        )
        metadata = StudyMetadata(args.study_id, args.title, args.researcher, args.institution)
        project = ProjectModel(metadata, import_animals(source), config, config.group_names)
        artifacts = RandomizerService().run(project)
        export_assignments(artifacts.assignments, allocation, animals=project.animals)
        generate_html_report(project, report)
        save_project(project, snapshot)
        if args.export_bundle:
            export_interop_bundle(artifacts.assignments, project.animals, allocation.parent, stem=allocation.stem)
        if args.blinded_dir is not None:
            export_blinding_files(
                artifacts.assignments,
                args.blinded_dir,
                secret=project.blinding_secret,
                key_dir=snapshot.parent,
                stem=allocation.stem,
            )
    except (ValueError, OSError, ImportError) as error:
        parser.error(str(error))

    print(f"Allocated {len(artifacts.assignments)} animals across {len(project.groups)} groups.")
    print("Keep the full allocation, report, project, and any unblinding key restricted.")
    print(f"Allocation saved to {allocation.resolve()}")
    print(f"Report saved to {report.resolve()}")
    print(f"Project saved to {snapshot.resolve()}")


if __name__ == "__main__":
    main()

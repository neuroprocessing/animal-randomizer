from __future__ import annotations

import json
from tempfile import NamedTemporaryFile
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict

from .hashing import allocation_hashes
from .version import ALGORITHM_VERSION
from .models import (
    AnimalRecord,
    AssignmentRecord,
    AuditEvent,
    ConstraintConfig,
    ProjectModel,
    RandomizationConfig,
    StudyMetadata,
)


def save_project(project: ProjectModel, path: str | Path) -> None:
    payload = asdict(project)
    path = Path(path)
    if path.suffix.lower() != ".nprj":
        path = path.with_suffix(".nprj")
    serialized = json.dumps(payload, indent=2, ensure_ascii=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(serialized)
            handle.close()
            temporary.replace(path)
        finally:
            handle.close()
            temporary.unlink(missing_ok=True)


def load_project(path: str | Path) -> ProjectModel:
    payload: Dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))

    metadata = StudyMetadata(**payload["metadata"])
    animals = [AnimalRecord(**x) for x in payload.get("animals", [])]
    c = payload.get("config", {})
    algorithm_version = c.get("algorithm_version", "1.0.0")
    constraint_values = c.get("constraints", {})
    if algorithm_version == "1.0.0":
        constraint_values = {"weight_balance": True, "minimize_cage_clustering": True, **constraint_values}
    constraints = ConstraintConfig(**constraint_values)
    config = RandomizationConfig(
        method=c["method"],
        group_names=list(c["group_names"]),
        seed=c.get("seed"),
        stratify_by=list(c.get("stratify_by", [])),
        block_size=c.get("block_size"),
        random_block_sizes=list(c.get("random_block_sizes", [])),
        constraints=constraints,
        algorithm_version=algorithm_version,
    )

    model = ProjectModel(
        metadata=metadata,
        animals=animals,
        config=config,
        groups=list(payload.get("groups", [])),
        audit_log=[AuditEvent(**x) for x in payload.get("audit_log", [])],
        assignments=[AssignmentRecord(**x) for x in payload.get("assignments", [])],
        stats=payload.get("stats", {}),
        warnings=list(payload.get("warnings", [])),
        hashes=payload.get("hashes", {}),
        software_version=payload.get("software_version", "1.2.1rc1"),
        build_date=payload.get("build_date", ""),
        blinding_secret=payload.get("blinding_secret"),
    )
    if model.config.algorithm_version == ALGORITHM_VERSION and model.assignments:
        if model.hashes != allocation_hashes(animals, config, model.assignments):
            raise ValueError("Project integrity check failed for inputs, configuration or assignments.")
    if model.blinding_secret is not None:
        try:
            if len(bytes.fromhex(model.blinding_secret)) != 32:
                raise ValueError
        except (ValueError, TypeError):
            raise ValueError("Project contains invalid blinding material.") from None
    return model

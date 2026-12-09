
from __future__ import annotations

import secrets
from copy import deepcopy
from dataclasses import asdict
from datetime import datetime, timezone

from .audit import AuditLogger
from .hashing import allocation_hashes
from .models import ProjectModel, RandomizationArtifacts
from .randomization import randomize
from .stats import compute_statistics
from .validation import run_qc_gate, validate_animals
from .version import ALGORITHM_VERSION, SOFTWARE_VERSION


class RandomizerService:
    def run(self, project: ProjectModel) -> RandomizationArtifacts:
        if project.assignments and project.config.algorithm_version != ALGORITHM_VERSION:
            raise ValueError("This project contains a historical allocation. Create a new project to run a new allocation.")

        # Stage all results so validation failure leaves the existing project intact.
        animals, config = deepcopy((project.animals, project.config))
        audit = AuditLogger()
        validate_animals(animals)
        audit.record("validation", {"animals": len(animals)})
        run_qc_gate(animals, config)
        audit.record("qc_gate", {"method": config.method, "stratify_by": list(config.stratify_by)})
        assignments, seed = randomize(animals, config)
        config.seed = seed
        stats, warnings = compute_statistics(animals, assignments)
        hashes = allocation_hashes(animals, config, assignments)
        audit.record(
            "randomization",
            {
                "software_version": SOFTWARE_VERSION,
                "algorithm_version": config.algorithm_version,
                "config": asdict(config),
                "hashes": hashes.copy(),
            },
        )
        secret = project.blinding_secret if project.hashes == hashes else None
        project.blinding_secret = secret or secrets.token_hex(32)
        project.animals = animals
        project.config = config
        project.groups = list(config.group_names)
        project.software_version = SOFTWARE_VERSION
        project.assignments = assignments
        project.stats = stats
        project.warnings = warnings
        project.hashes = hashes
        project.audit_log.extend(audit.events())

        return RandomizationArtifacts(
            assignments=assignments,
            stats=stats,
            warnings=warnings,
            seed=seed,
            hashes=hashes.copy(),
            generated_at=datetime.now(timezone.utc).isoformat(),
        )

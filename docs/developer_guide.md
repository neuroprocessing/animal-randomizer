
# Developer guide

Install the development extra with `python -m pip install -e ".[dev]"`. Run `python -m pytest -q`. When running outside an isolated environment, set `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` to avoid loading unrelated pytest plugins.

## Allocation contract

Call `randomization.randomize` with ordered animal records and a current configuration. It validates copied inputs and returns assignments and the effective seed. `RandomizerService` stages normalized inputs, QC, audit events, hashes, and the private blinding secret before updating a project. No Qt imports are needed for these operations. Library calls opt in to weight balancing and cage-clustering preferences through the configuration. The CLI and desktop preserve their enabled defaults.

The solver performs a seeded, iterative depth-first search. Each animal is assigned to one group in its fixed partition. It checks floor and ceiling quotas overall and per partition. A branch is pruned when an upper limit would be exceeded or the remaining animals must fill outstanding minima. A global counter enforces the cage limit across partitions. A cage population larger than the combined capacity gives an immediate infeasibility proof. Otherwise, exhausting the decision tree proves infeasibility for those partitions. The default budget is 250,000 group trials. Reaching it before a solution or a proof raises `SearchBudgetExceededError` with feasibility unknown. `InfeasibleAllocationError` identifies a proof of infeasibility for the selected schedule.

The engine independently checks one assignment per input ID, exact group coverage, size balance, and cage counts on the returned records. The regression suite also compares feasibility and output invariants against exhaustive assignment enumeration, using an independently implemented partition builder. Heuristics affect candidate order. A successful search has no optimality or uniform-sampling guarantee.

## Versions and state

The input, configuration, and output hashes are SHA-256 digests of canonical JSON for the normalized ordered inputs, effective configuration, and ordered assignments. The allocation seed and algorithm version are part of the configuration. Timestamps and private blind codes are outside the allocation’s deterministic contract. Keep historical versions attached to stored results and require a new project for a new allocation from historical inputs.

The project stores a cryptographically generated 256-bit secret independently of the allocation seed. Domain-separated HMAC-SHA-256 derives blind IDs and orders treatment codes. Save the private project to preserve codes. Project and key files are restricted plaintext.

## Release verification

Run the source desktop smoke test with `python -m animal_randomizer.ui.app --self-test --self-test-report source-self-test.json`. Use the separate frozen checks in the [Windows build guide](windows_release.md) to verify the packaged executable.

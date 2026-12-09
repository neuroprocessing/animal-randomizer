
# v1.2.2-rc1 validation

The release was developed from baseline commit `2b2da6543df605a04dfbc2ce055bde941d93d419`. The initial baseline pytest invocation encountered an unrelated napari plugin import failure before collection. With plugin autoload disabled, the baseline passed **12 tests** on CPython 3.11.5. The release regression suite passed **149 tests**, including **96 independently enumerated synthetic allocation cases**.

Coverage includes overall, stratum, and block balance, incomplete blocks, global cage limits, feasibility outcomes, input validation, QC statistics, seeded reproducibility, historical snapshots, audit isolation, blinding, CLI, and exports. The frozen self-test also covers basic method controls and results display in the offscreen desktop GUI.

The release output includes the actual test reports, source manifest, executable self-test results, hashes, and redistribution readiness report. Those artifacts record the exact commit and verified results for each build. See the [Windows guide](windows_release.md) for reproduction instructions and [third-party notices](../THIRD_PARTY_NOTICES.md) for outstanding obligations.

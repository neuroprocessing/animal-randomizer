# Reproducibility

Preserve the restricted input ordering, configuration, seed, algorithm version, software version and integrity digests with the study record. Replaying a historical algorithm requires its corresponding version. The RC1 and RC2 software releases implement the same allocation algorithm 2.0.0. Blinding codes come from a separate random secret and are stable when the same saved allocation is exported again. Treat the snapshot, seed, settings and key as restricted.

Use the tested Windows build environment and see [Windows builds](windows_release.md). Same-host bitwise reconciliation does not establish cross-host or cross-Python reproducibility. Record the Python and dependency versions in validation records. The project integrity hashes detect changes to the records, configuration and assignments. They are unkeyed and do not authenticate the author or protect against deliberate hash replacement.

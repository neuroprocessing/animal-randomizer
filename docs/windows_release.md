
# Windows x64 build guide

Use Windows x64 with CPython 3.11.5. The build script creates an isolated `.venv` and installs the pinned build and runtime dependencies in `requirements-windows-build.txt`. Use a fresh checkout if that virtual environment already contains development packages.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_windows.ps1
```

Build from a clean Git checkout. When building from a release source ZIP, set `RANDOMIZER_BUILD_COMMIT` and `SOURCE_DATE_EPOCH` from the source manifest before invoking the script. The spec bundles the commit identifier, package assets, citation and notices. The build pins the Python hash seed and PE timestamp input. Compare hashes from independent clean builds before claiming byte-for-byte replication.

| Output | Location |
| --- | --- |
| Portable evaluation executable | `dist\NeuroprocessingRandomizer-Portable.exe` |
| Directory distribution | `dist\NeuroprocessingRandomizer` |

Keep the onedir executable beside its `_internal` directory. The frozen self-test exercises the offscreen GUI, all four allocation methods, snapshot round trips, blinding, and export formats using synthetic data. Run both variants and check each exit code and JSON report.

```powershell
$reports = @(
    @{ Exe = '.\dist\NeuroprocessingRandomizer-Portable.exe'; Json = 'portable-self-test.json' },
    @{ Exe = '.\dist\NeuroprocessingRandomizer\NeuroprocessingRandomizer.exe'; Json = 'onedir-self-test.json' }
)
foreach ($report in $reports) {
    $process = Start-Process -FilePath $report.Exe -ArgumentList '--self-test', '--self-test-report', $report.Json -WindowStyle Hidden -PassThru
    if (-not $process.WaitForExit(120000)) { throw "Self-test timed out for $($report.Exe)" }
    if ($process.ExitCode -ne 0) { throw "Self-test failed for $($report.Exe)" }
    Get-Content -LiteralPath $report.Json
}
```

The optional Inno Setup configuration consumes the complete onedir build. If Inno Setup is available and the distribution review allows packaging, run `ISCC.exe .\scripts\installer.iss` from the repository. The release binaries are unsigned. Before public distribution, complete the source, notice, and Qt replacement review in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

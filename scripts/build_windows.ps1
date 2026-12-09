
[CmdletBinding()]
param([string]$DistPath = 'dist', [string]$WorkRoot = 'build')

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    function Invoke-Checked {
        param([string]$Program, [string[]]$Arguments)
        & $Program @Arguments
        if ($LASTEXITCODE -ne 0) { throw "$Program exited with code $LASTEXITCODE" }
    }

    $buildPython = Join-Path $root '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $buildPython)) {
        Invoke-Checked py @('-3.11', '-m', 'venv', '.venv')
    }
    Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
    $env:PYTHONNOUSERSITE = '1'
    Invoke-Checked $buildPython @('-c', "import sys, platform, sysconfig; assert sys.platform == 'win32' and sys.version_info[:3] == (3, 11, 5) and sysconfig.get_platform() == 'win-amd64' and platform.machine().lower() in ('amd64','x86_64') and sys.prefix != sys.base_prefix")
    Invoke-Checked $buildPython @('-m', 'pip', '--isolated', 'install', '--disable-pip-version-check', '--only-binary=:all:', '-r', 'requirements-windows-build.txt')
    Invoke-Checked $buildPython @('-m', 'pip', 'check')
    Invoke-Checked $buildPython @('-c', "import importlib.metadata as m, pathlib, re; norm=lambda value: re.sub(r'[-_.]+', '-', value).lower(); lock=dict(line.split('==') for line in pathlib.Path('requirements-windows-build.txt').read_text().splitlines() if '==' in line); actual={norm(d.metadata['Name']): d.version for d in m.distributions() if norm(d.metadata['Name']) != 'pip'}; assert actual == {norm(k): v for k,v in lock.items()}, 'Use an isolated build environment containing only the pinned dependencies'")

    $gitRoot = git rev-parse --show-toplevel 2>$null
    if ($LASTEXITCODE -eq 0 -and [IO.Path]::GetFullPath($gitRoot.Trim()) -eq [IO.Path]::GetFullPath($root)) {
        $commit = git rev-parse HEAD
        $dirty = git status --porcelain --untracked-files=normal
        if ($LASTEXITCODE -ne 0 -or $dirty) { throw 'Build from a clean Git checkout.' }
        $env:RANDOMIZER_BUILD_COMMIT = $commit.Trim()
        $env:SOURCE_DATE_EPOCH = (git show -s --format=%ct HEAD).Trim()
    } else {
        if (-not $env:RANDOMIZER_BUILD_COMMIT -or -not $env:SOURCE_DATE_EPOCH) {
            throw 'From a source ZIP, set RANDOMIZER_BUILD_COMMIT and SOURCE_DATE_EPOCH from the source manifest.'
        }
    }

    $env:PYTHONHASHSEED = '0'
    foreach ($mode in @('onedir', 'portable')) {
        $env:RANDOMIZER_BUILD_MODE = $mode
        Invoke-Checked $buildPython @('-m', 'PyInstaller', '--noconfirm', '--workpath', (Join-Path $WorkRoot "windows-$mode"), '--distpath', $DistPath, 'scripts\animal-randomizer.spec')
    }
    Get-FileHash -Algorithm SHA256 -LiteralPath @(
        (Join-Path $DistPath 'NeuroprocessingRandomizer-Portable.exe'),
        (Join-Path $DistPath 'NeuroprocessingRandomizer\NeuroprocessingRandomizer.exe')
    )
} finally {
    Pop-Location
}

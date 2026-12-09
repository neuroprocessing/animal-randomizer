
# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path

root = Path(SPECPATH).parent
mode = os.environ.get("RANDOMIZER_BUILD_MODE", "onedir")
if mode not in {"onedir", "portable"}:
    raise ValueError(f"Unknown build mode: {mode}")

name = "NeuroprocessingRandomizer"
if mode == "portable":
    name += "-Portable"

commit_file = Path(workpath) / "source-commit.txt"
commit_file.parent.mkdir(parents=True, exist_ok=True)
commit_file.write_text(os.environ.get("RANDOMIZER_BUILD_COMMIT", "unverified") + "\n", encoding="utf-8")
assets = root / "src" / "animal_randomizer" / "assets"
analysis = Analysis(
    [str(root / "src" / "animal_randomizer" / "ui" / "app.py")],
    pathex=[str(root / "src")],
    datas=[
        (str(assets), "animal_randomizer/assets"),
        (str(root / "CITATION.cff"), "."),
        (str(root / "LICENSE"), "."),
        (str(root / "THIRD_PARTY_NOTICES.md"), "."),
        (str(commit_file), "."),
    ],
    hiddenimports=["openpyxl"],
    excludes=["tensorflow", "torch", "keras", "matplotlib", "scipy", "IPython"],
)
pyz = PYZ(analysis.pure)
options = dict(name=name, console=False, upx=False, icon=str(assets / "logo.ico"))
if mode == "portable":
    exe = EXE(pyz, analysis.scripts, analysis.binaries, analysis.datas, [], **options)
else:
    exe = EXE(pyz, analysis.scripts, [], exclude_binaries=True, **options)
    distribution = COLLECT(exe, analysis.binaries, analysis.datas, upx=False, name=name)

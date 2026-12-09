
# Neuroprocessing Randomizer

Neuroprocessing Randomizer supports reproducible group allocation for laboratory animal studies. Release candidate **v1.2.2-rc2** uses allocation algorithm **2.0.0**. It provides a PyQt6 desktop wizard and a command-line interface. The allocation engine is independent of Qt.

## Install from source

Use Python 3.10 or later.

```bash
python -m pip install -e .
animal-randomizer-gui
```

The installation also provides the `animal-randomizer` command. See the [developer guide](docs/developer_guide.md) for testing.

## Try a synthetic study

The example contains entirely fabricated animal identifiers and measurements. Create separate directories for restricted and blinded outputs.

```bash
mkdir restricted blinded
animal-randomizer \
  --input examples/synthetic_animals.csv \
  --study-id SYN-DEMO --title "Synthetic allocation example" \
  --method stratified --groups Control,Comparison \
  --stratify-by age --max-cage-per-group 1 --seed 20261209 \
  --export-bundle --out-alloc restricted/allocation.csv \
  --out-report restricted/allocation_report.html \
  --out-project restricted/study.nprj --blinded-dir blinded
```

## Allocation and reproducibility

- Choose simple, balanced, stratified, or block randomization. Successful allocations assign every animal to exactly one configured group, with group sizes differing by at most one overall and within each applicable stratum or block.
- The configured cage limit applies across the whole allocation. The search reports proven infeasibility or an exhausted budget with unknown feasibility. Block feasibility is evaluated for the block schedule selected by the seed, including any incomplete final block.
- Weight balancing and cage-clustering preferences influence search order. The algorithm provides no guarantee of optimal balance on these objectives or uniform sampling of feasible assignments.
- Replay requires the same ordered inputs, normalized configuration, seed, and algorithm version. Reports and projects record the versions and SHA-256 integrity hashes. Historical projects can be opened as saved results. Algorithm 2.0.0 can generate different assignments from a historical seed.

## Exports and blinding

CSV, XLSX, TSV, Prism-compatible tables, the HTML report, and the full project snapshot are available. The separately exported blinded CSV contains blind IDs and coded groups. Re-exporting the saved allocation retains its codes because the restricted project stores independently generated blinding material.

Keep the input, configuration, seed, full allocation, project snapshot, unblinding key, and private report restricted during blinding. The project is plaintext. Store it where only authorized custodians can access it.

See the [user guide](docs/user_guide.md), [Windows build guide](docs/windows_release.md), and [release validation](docs/release_validation.md).

## Citation and licensing

Cite Ali Mirzakhani, *Neuroprocessing Randomizer*, version 1.2.2-rc2, using [CITATION.cff](CITATION.cff). The DOI for this release will be assigned during archival. DOI [10.5281/zenodo.24335706](https://doi.org/10.5281/zenodo.24335706) refers to the previous publication.

First-party software is licensed under [GPL-3.0-only](LICENSE). See the [third-party notices](THIRD_PARTY_NOTICES.md) for the Windows redistribution review.

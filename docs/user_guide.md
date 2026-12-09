
# User guide

## Prepare the study

Import a CSV or XLSX file with an `Animal ID` column, or create and edit rows in the desktop wizard. Every animal needs a unique identifier. Preserve leading zeros by formatting spreadsheet identifiers as text. Optional columns include `Sex`, `Cage`, `Weight`, and `Age`. Use consistent weight units and a consistent age scale throughout a study. Weight must be positive and age non-negative when present.

Use at least two distinct group names. The number of animals must be at least the number of groups. A cage limit requires a cage identifier for each animal. Prefer consistent cage spelling and case. A configured weight preference requires observed weights. A cage-clustering preference requires cages.

## Choose a method

| Method | Allocation |
| --- | --- |
| Simple | Seeded search order with near-equal group sizes. Totals are restricted by the balance rule. |
| Balanced | Prioritizes groups with fewer animals during search. |
| Stratified | Enforces balance within each combination of selected values. Age uses observed values and weight strata use bins of width five in the supplied units. |
| Block | Shuffles the ordered input using the seed, then uses a fixed block size or draws sizes from the configured list. Each configured size must be a positive multiple of the group count. A shorter final block is retained and balanced. |

Overall group sizes and the configured global cage limit apply to every method. Stratified and block allocations also balance within their partitions. Weight and cage-clustering preferences guide the search. They do not establish an optimum or uniform sampling. Leave unused strategy fields empty in the CLI. The GUI disables controls outside the selected strategy.

## Run and review

Use the allocation and QC summaries to review group sizes, weights, effect sizes, and warnings. An undefined weight SD or Cohen’s d is shown as undefined. A failed search can report either proven infeasibility for the selected partitions or budget exhaustion with unknown feasibility. Both outcomes leave the run without an allocation.

Use **File → Open Saved Results** to review and export a saved snapshot, including historical projects. The saved software and allocation versions identify the applicable behavior. A historical seed entered into a new allocation can produce different assignments.

## Save and share

Use a fresh destination for each release of study files. CSV and TSV outputs prefix spreadsheet-sensitive text with an apostrophe. The XLSX export and restricted project retain the original value.

Use **Export Restricted Files** to save CSV, XLSX, TSV, Prism-friendly tables, the HTML report, and the `.nprj` project, along with a key for a current blinded allocation. This folder contains unblinded study data. Use **Export Blinded CSV** to write the experimenter-facing table to a separate destination. It contains blind IDs and coded groups in blind-ID order.

During active blinding, restrict access to the original input, seed, configuration, full allocation, report, project, and key. The project contains plaintext data and the random secret that keeps blind codes stable when the project is reopened. Preserve this private snapshot for repeat export. Historical projects without saved blinding material can still be exported as restricted results.

See the [synthetic CLI example](../README.md#try-a-synthetic-study).

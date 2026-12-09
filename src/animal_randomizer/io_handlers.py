from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
import hmac
import secrets
from typing import Any, Dict, List

import pandas as pd

from .models import AnimalRecord, AssignmentRecord
from .validation import normalize_sex_value


def animals_from_dataframe(df: pd.DataFrame) -> List[AnimalRecord]:
    # Keep this order stable across Python processes.  If a workbook contains
    # multiple aliases, reject it unless their populated values agree.
    required = ("Animal ID", "Animal_ID", "animal_id")
    available = set(df.columns)
    candidates = [c for c in required if c in available]
    if not candidates:
        raise ValueError("Input file must include an Animal ID column")
    if len(candidates) > 1:
        canonical = df[candidates].fillna("").astype(str).apply(lambda s: s.str.strip())
        if not canonical.apply(lambda row: len({value for value in row if value}) <= 1, axis=1).all():
            raise ValueError("Multiple Animal ID columns disagree; keep one canonical ID column.")

    rows: List[AnimalRecord] = []
    for _, row in df.iterrows():
        ids = [str(row[column]).strip() for column in candidates if not pd.isna(row[column])]
        animal_id = next((value for value in ids if value), "")
        rows.append(
            AnimalRecord(
                animal_id=animal_id,
                sex=(
                    None
                    if pd.isna(row.get("Sex"))
                    else normalize_sex_value(str(row.get("Sex")))
                ),
                weight=(None if pd.isna(row.get("Weight")) or row.get("Weight") == "" else float(row.get("Weight"))),
                age=(None if pd.isna(row.get("Age")) or row.get("Age") == "" else float(row.get("Age"))),
                cage=(None if pd.isna(row.get("Cage")) else str(row.get("Cage"))),
                strain=(None if pd.isna(row.get("Strain")) else str(row.get("Strain"))),
                species=(None if pd.isna(row.get("Species")) else str(row.get("Species"))),
                notes=(None if pd.isna(row.get("Condition/Notes")) else str(row.get("Condition/Notes"))),
                source=(None if pd.isna(row.get("Source")) else str(row.get("Source"))),
                date_of_arrival=(None if pd.isna(row.get("Date of arrival")) else str(row.get("Date of arrival"))),
            )
        )
    return rows


def import_animals(path: str | Path) -> List[AnimalRecord]:
    path = Path(path)
    if path.suffix.lower() == ".csv":
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
    elif path.suffix.lower() in {".xlsx", ".xls"}:
        df = pd.read_excel(path, dtype=str, keep_default_na=False)
    else:
        raise ValueError("Only CSV and Excel imports are supported")
    return animals_from_dataframe(df)


def build_allocation_dataframe(
    assignments: List[AssignmentRecord], animals: List[AnimalRecord] | None = None
) -> pd.DataFrame:
    base = pd.DataFrame([asdict(x) for x in assignments]).rename(
        columns={"animal_id": "Animal_ID", "group": "Group"}
    )
    if not animals:
        return base

    meta = pd.DataFrame(
        [
            {
                "Animal_ID": a.animal_id,
                "Sex": a.sex,
                "Weight": a.weight,
                "Age": a.age,
                "Cage": a.cage,
                "Strain": a.strain,
                "Species": a.species,
                "Notes": a.notes,
                "Source": a.source,
                "Date_of_arrival": a.date_of_arrival,
            }
            for a in animals
        ]
    )
    merged = base.merge(meta, on="Animal_ID", how="left")
    return merged


def _write_delimited(frame: pd.DataFrame, path: Path, separator: str = ",") -> None:
    def spreadsheet_text(value):
        if isinstance(value, str) and (
            value.startswith(("\t", "\r", "\n", "'"))
            or value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠"))
        ):
            return "'" + value
        return value

    safe = frame.map(spreadsheet_text) if hasattr(frame, "map") else frame.applymap(spreadsheet_text)
    safe.columns = [spreadsheet_text(value) for value in safe.columns]
    safe.to_csv(path, index=False, sep=separator, encoding="utf-8" if separator == "\t" else "utf-8-sig")


def _write_xlsx(frame: pd.DataFrame, path: Path) -> None:
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False)
        for sheet in writer.sheets.values():
            for row in sheet.iter_rows():
                for cell in row:
                    if cell.data_type in {"f", "e"}:
                        cell.data_type = "s"


def export_assignments(
    assignments: List[AssignmentRecord],
    path: str | Path,
    animals: List[AnimalRecord] | None = None,
) -> None:
    frame = build_allocation_dataframe(assignments, animals)
    path = Path(path)
    if path.suffix.lower() == ".csv":
        _write_delimited(frame, path)
    elif path.suffix.lower() == ".xlsx":
        _write_xlsx(frame, path)
    elif path.suffix.lower() in {".tsv", ".txt"}:
        _write_delimited(frame, path, "\t")
    else:
        raise ValueError("Export format must be .csv, .xlsx, .tsv, or .txt")


def assignments_to_dict(assignments: List[AssignmentRecord]) -> List[Dict[str, Any]]:
    return [asdict(a) for a in assignments]


def export_blinding_files(
    assignments: List[AssignmentRecord],
    output_dir: str | Path,
    seed: int | None = None,
    stem: str = "allocation",
    *,
    secret: str | None = None,
    key_dir: str | Path | None = None,
    blinded_only: bool = False,
) -> Dict[str, Path]:
    """Export a coded table and, optionally, its restricted key.

    Supply the saved project's secret for repeatable exports. Legacy callers
    passing only a seed receive a fresh, independent mapping per call.
    """
    if not assignments:
        raise ValueError("Blinding requires a completed allocation.")
    if secret is None and seed is None:
        raise ValueError("A saved project blinding secret is required.")
    key = bytes.fromhex(secret) if secret is not None else secrets.token_bytes(32)
    if len(key) != 32:
        raise ValueError("Invalid project blinding secret.")

    def code(domain: str, value: str) -> str:
        return hmac.digest(key, f"{domain}:{value}".encode("utf-8"), "sha256").hex()

    groups = sorted({row.group for row in assignments}, key=lambda group: code("group", group))
    group_codes = {group: f"T{i}" for i, group in enumerate(groups, 1)}
    key_rows = [
        {
            "Animal_ID": row.animal_id,
            "Group": row.group,
            "Blind_ID": f"BLD_{code('animal', row.animal_id)[:32]}",
            "Blind_Group_Code": group_codes[row.group],
        }
        for row in assignments
    ]
    table = pd.DataFrame(key_rows).sort_values("Blind_ID")
    if not table["Blind_ID"].is_unique:
        raise ValueError("The allocation contains duplicate blind IDs.")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    blinded_path = output_dir / f"{stem}_blinded.csv"
    paths = {"blinded": blinded_path}
    if not blinded_only:
        restricted = Path(key_dir) if key_dir is not None else output_dir
        restricted.mkdir(parents=True, exist_ok=True)
        key_path = restricted / f"{stem}_RESTRICTED_blinding_key.csv"
        _write_delimited(table, key_path)
        paths["blinding_key"] = key_path
    _write_delimited(table[["Blind_ID", "Blind_Group_Code"]], blinded_path)
    return paths


def export_interop_bundle(
    assignments: List[AssignmentRecord],
    animals: List[AnimalRecord],
    output_dir: str | Path,
    stem: str = "allocation",
    seed: int | None = None,
) -> Dict[str, Path]:
    """
    Export an interoperability bundle suitable for Excel, Prism, and Origin.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    long_df = build_allocation_dataframe(assignments, animals)
    long_df = long_df.sort_values(["Group", "Animal_ID"]).reset_index(drop=True)

    csv_path = output_dir / f"{stem}.csv"
    xlsx_path = output_dir / f"{stem}.xlsx"
    tsv_path = output_dir / f"{stem}.tsv"
    prism_grouped_path = output_dir / f"{stem}_grouped_for_prism.csv"
    weights_grouped_path = output_dir / f"{stem}_weights_for_prism.csv"

    _write_delimited(long_df, csv_path)
    _write_xlsx(long_df, xlsx_path)
    _write_delimited(long_df, tsv_path, "\t")

    grouped_ids = (
        long_df[["Animal_ID", "Group"]]
        .assign(idx=lambda d: d.groupby("Group").cumcount())
        .pivot(index="idx", columns="Group", values="Animal_ID")
        .reset_index(drop=True)
    )
    _write_delimited(grouped_ids, prism_grouped_path)

    if "Weight" in long_df.columns:
        valid_weights = long_df.dropna(subset=["Weight"])
        if not valid_weights.empty:
            grouped_weights = (
                valid_weights[["Weight", "Group"]]
                .assign(idx=lambda d: d.groupby("Group").cumcount())
                .pivot(index="idx", columns="Group", values="Weight")
                .reset_index(drop=True)
            )
            _write_delimited(grouped_weights, weights_grouped_path)
        else:
            _write_delimited(pd.DataFrame(columns=grouped_ids.columns), weights_grouped_path)
    else:
        _write_delimited(pd.DataFrame(columns=grouped_ids.columns), weights_grouped_path)

    paths = {
        "csv": csv_path,
        "xlsx": xlsx_path,
        "tsv": tsv_path,
        "prism_grouped": prism_grouped_path,
        "prism_weights_grouped": weights_grouped_path,
    }
    if seed is not None:
        paths.update(export_blinding_files(assignments, output_dir=output_dir, seed=seed, stem=stem))
    return paths

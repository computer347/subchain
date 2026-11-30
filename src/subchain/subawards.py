"""Normalise raw USAspending sub-award CSVs into one Parquet table with point-in-time availability."""
from pathlib import Path

import duckdb
import pandas as pd

from subchain import config
from subchain.usaspending import SUBAWARD_DIR

SUBAWARDS_PARQUET = config.TABLES_DIR / "subawards.parquet"

_COLUMNS = {
    "prime_award_unique_key": "prime_award_key",
    "prime_award_piid": "prime_piid",
    "prime_award_parent_piid": "prime_parent_piid",
    "prime_awardee_uei": "prime_uei",
    "prime_awardee_name": "prime_name",
    "prime_awardee_parent_uei": "prime_parent_uei",
    "prime_awardee_parent_name": "prime_parent_name",
    "prime_award_naics_code": "prime_naics",
    "subaward_number": "subaward_number",
    "subaward_amount": "subaward_amount_usd",
    "subaward_action_date": "subaward_action_date",
    "subaward_sam_report_id": "report_id",
    "subaward_sam_report_year": "report_year",
    "subaward_sam_report_month": "report_month",
    "subaward_sam_report_last_modified_date": "report_last_modified",
    "subawardee_uei": "sub_uei",
    "subawardee_name": "sub_name",
    "subawardee_parent_uei": "sub_parent_uei",
    "subawardee_parent_name": "sub_parent_name",
}


def usable_from(report_year: int, report_month: int) -> pd.Timestamp:
    """SPEC point-in-time rule: usable from the 1st day of the month after the FSRS report month."""
    return pd.Timestamp(year=int(report_year), month=int(report_month), day=1) + pd.DateOffset(months=1)


def build_subawards_table(fiscal_years: list[int], out: Path = SUBAWARDS_PARQUET, csv_files: list[str] | None = None) -> int:
    """CSV -> Parquet. `usable_from` = 1st day of the month after the report month (SPEC point-in-time rule; same as
    usable_from()). `csv_files` overrides the per-FY download folders (tests)."""
    files = list(csv_files or [])
    for fy in fiscal_years:
        found = sorted((SUBAWARD_DIR / f"FY{fy}").glob("*.csv"))
        if not found:
            raise FileNotFoundError(f"No sub-award CSVs for FY{fy} in {SUBAWARD_DIR}; run the fetch first")
        files += [str(f) for f in found]
    out.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    header = con.execute(f"SELECT * FROM read_csv_auto({files[:1]!r}, all_varchar=true) LIMIT 0").df().columns
    select = ", ".join(
        f'"{src}" AS {dst}' if src in header else f"NULL AS {dst}" for src, dst in _COLUMNS.items()
    )
    # FSRS re-submits the same sub-award action under new report ids (~27% of rows). Count each action once, usable
    # from its first report (D-006). Action = prime award, sub-award number, action date, amount, sub-awardee.
    con.execute(f"""
        COPY (
          SELECT * FROM (
            SELECT {select.replace('"subaward_amount" AS subaward_amount_usd', 'TRY_CAST("subaward_amount" AS DOUBLE) AS subaward_amount_usd')},
                   make_date(CAST(subaward_sam_report_year AS INT), CAST(subaward_sam_report_month AS INT), 1)
                     + INTERVAL 1 MONTH AS usable_from
            FROM read_csv_auto({files!r}, all_varchar=true, union_by_name=true)
          )
          QUALIFY row_number() OVER (
            PARTITION BY prime_award_key, subaward_number, subaward_action_date, subaward_amount_usd, sub_uei
            ORDER BY usable_from, report_last_modified NULLS LAST, report_id) = 1
        ) TO '{out}' (FORMAT PARQUET)
    """)
    return con.execute(f"SELECT count(*) FROM '{out}'").fetchone()[0]

"""Point-in-time shares outstanding and public float from SEC XBRL company facts (by filing date)."""
import json
import os
import time

import httpx
import pandas as pd
from dotenv import load_dotenv

from subchain import config

FACTS_DIR = config.RAW_DIR / "sec" / "companyfacts"


def company_facts(cik: int) -> dict:
    FACTS_DIR.mkdir(parents=True, exist_ok=True)
    path = FACTS_DIR / f"{cik}.json"
    if not path.exists():
        load_dotenv(config.ROOT_DIR / ".env")
        r = httpx.get(config.SEC_COMPANYFACTS_URL.format(cik=cik),
                      headers={"User-Agent": os.environ["SEC_USER_AGENT"]}, timeout=config.HTTP_TIMEOUT_S)
        if r.status_code == 404:
            path.write_text("{}")  # filer without XBRL facts (e.g. foreign private issuer)
        elif r.status_code != 200:
            raise RuntimeError(f"SEC companyfacts CIK {cik}: HTTP {r.status_code}")
        else:
            path.write_text(r.text)
        time.sleep(config.SEC_PAUSE_S)
    return json.loads(path.read_text())


def _series(facts: dict, taxonomy: str, tag: str, unit: str) -> pd.DataFrame:
    try:
        rows = facts["facts"][taxonomy][tag]["units"][unit]
    except KeyError:
        return pd.DataFrame(columns=["filed", "val"])
    df = pd.DataFrame(rows)[["filed", "val"]]
    df["filed"] = pd.to_datetime(df["filed"])
    return df.sort_values("filed")


FACTS_TABLE = config.TABLES_DIR / "sec_shares_float.parquet"


def build_facts_table(ciks: list[int]) -> pd.DataFrame:
    """Compact (cik, kind, filed, val) table for shares outstanding and public float."""
    parts = []
    for cik in ciks:
        facts = company_facts(int(cik))
        for kind, tag in (("shares", ("dei", "EntityCommonStockSharesOutstanding", "shares")),
                          ("float", ("dei", "EntityPublicFloat", "USD"))):
            s = _series(facts, *tag)
            if len(s):
                parts.append(s.assign(cik=int(cik), kind=kind))
    df = pd.concat(parts, ignore_index=True)
    df.to_parquet(FACTS_TABLE, index=False)
    return df


def asof_values(queries: pd.DataFrame, kind: str, facts: pd.DataFrame) -> pd.Series:
    """For rows with (cik, event_date): latest `kind` value filed strictly before event_date (else NaN)."""
    f = facts[facts["kind"] == kind].sort_values("filed")
    q = queries[["cik", "event_date"]].copy()
    q["cik"] = q["cik"].astype(int)
    q["event_date"] = pd.to_datetime(q["event_date"])
    q["_row"] = range(len(q))
    q = q.sort_values("event_date")
    m = pd.merge_asof(q, f.rename(columns={"filed": "event_date"}), on="event_date", by="cik",
                      direction="backward", allow_exact_matches=False)
    return m.sort_values("_row")["val"].reset_index(drop=True)

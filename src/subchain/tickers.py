"""Supplier name -> listed ticker. Phase 1: crude exact match on normalised names against SEC's
current company_tickers.json.  TODO(stub): not date-aware, misses delisted firms; replace in Phase 2."""
import json
import os
import re

import httpx
import pandas as pd
from dotenv import load_dotenv

from subchain import config

SEC_TICKERS_CACHE = config.RAW_DIR / "sec" / "company_tickers.json"
_SUFFIX = re.compile(
    r"\b(THE|INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|HOLDINGS?|LLC|L L C|LTD|LIMITED|PLC|NV|SA|AG|LP|GROUP)\b"
)


def normalise(name: str) -> str:
    n = re.sub(r"[^A-Z0-9 ]", " ", str(name).upper())
    n = _SUFFIX.sub(" ", n)
    return re.sub(r"\s+", " ", n).strip()


def sec_tickers() -> pd.DataFrame:
    if not SEC_TICKERS_CACHE.exists():
        load_dotenv(config.ROOT_DIR / ".env")
        ua = os.getenv("SEC_USER_AGENT")
        if not ua:
            raise RuntimeError("SEC_USER_AGENT missing: add it to .env (see .env.example)")
        r = httpx.get(config.SEC_TICKERS_URL, headers={"User-Agent": ua}, timeout=config.HTTP_TIMEOUT_S)
        if r.status_code != 200:
            raise RuntimeError(f"SEC tickers: HTTP {r.status_code}")
        SEC_TICKERS_CACHE.parent.mkdir(parents=True, exist_ok=True)
        SEC_TICKERS_CACHE.write_text(r.text)
    df = pd.DataFrame(json.loads(SEC_TICKERS_CACHE.read_text()).values())
    df["norm"] = df["title"].map(normalise)
    return df.rename(columns={"cik_str": "cik"})


def match_suppliers(names: pd.Series) -> pd.DataFrame:
    """Exact normalised-name match; first ticker per CIK (SEC lists the primary class first)."""
    t = sec_tickers().drop_duplicates("cik").drop_duplicates("norm")
    m = pd.DataFrame({"supplier_name": names.drop_duplicates()})
    m["norm"] = m["supplier_name"].map(normalise)
    return m.merge(t[["norm", "ticker", "cik", "title"]], on="norm", how="inner")

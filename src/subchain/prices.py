"""Daily adjusted prices from Tiingo EOD, cached one CSV per ticker."""
import functools
import os
import time
from pathlib import Path

import httpx
import pandas as pd
from dotenv import load_dotenv

from subchain import config

PRICE_DIR = config.RAW_DIR / "tiingo" / "prices"


def _client() -> httpx.Client:
    load_dotenv(config.ROOT_DIR / ".env")
    key = os.getenv("TIINGO_API_KEY")
    if not key:
        raise RuntimeError("TIINGO_API_KEY missing: add it to .env (see .env.example)")
    return httpx.Client(timeout=config.HTTP_TIMEOUT_S, headers={"Authorization": f"Token {key}"})


def fetch_prices(ticker: str, force: bool = False) -> Path:
    """Cache full daily history (PRICE_START_DATE..PRICE_END_DATE) for one ticker. Raises on API errors."""
    PRICE_DIR.mkdir(parents=True, exist_ok=True)
    path = PRICE_DIR / f"{ticker.upper()}.csv"
    if path.exists() and not force:
        return path
    with _client() as c:
        r = c.get(
            f"{config.TIINGO_BASE_URL}/{ticker}/prices",
            params={"startDate": config.PRICE_START_DATE, "endDate": config.PRICE_END_DATE, "format": "csv"},
        )
    if r.status_code != 200:
        raise RuntimeError(f"Tiingo prices {ticker}: HTTP {r.status_code} {r.text[:200]}")
    path.write_text(r.text)
    time.sleep(config.HTTP_PAUSE_S)
    return path


@functools.lru_cache(maxsize=None)
def load_prices(ticker: str) -> pd.DataFrame:
    """Daily adjClose/close/volume for one ticker, indexed by date (cached in memory; callers must not mutate)."""
    df = pd.read_csv(fetch_prices(ticker), parse_dates=["date"])
    return df.set_index("date")[["adjClose", "close", "volume"]].sort_index()

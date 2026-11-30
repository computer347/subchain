"""Daily prices from Tiingo EOD, cached one CSV per ticker.

Study runs read the cache only (OFFLINE = True). `fetch_needed` fetches what runs listed as needed, within the
Tiingo free-tier budget (TIINGO_MAX_REQUESTS_PER_HOUR / _PER_DAY), and is resumable. A ticker Tiingo can't serve for
the right company gets a `<TICKER>.unavailable` file with the reason, so it is dropped visibly instead of retried."""
import functools
import json
import os
import time
from pathlib import Path

import httpx
import pandas as pd
from dotenv import load_dotenv

from subchain import config

PRICE_DIR = config.RAW_DIR / "tiingo" / "prices"
USAGE_FILE = config.RAW_DIR / "tiingo" / "request_log.json"   # {utc_date: count}
OFFLINE = False


class PriceUnavailable(RuntimeError):
    pass


def _client() -> httpx.Client:
    load_dotenv(config.ROOT_DIR / ".env")
    key = os.getenv("TIINGO_API_KEY")
    if not key:
        raise RuntimeError("TIINGO_API_KEY missing: add it to .env (see .env.example)")
    return httpx.Client(timeout=config.HTTP_TIMEOUT_S, headers={"Authorization": f"Token {key}"})


def _csv(ticker: str) -> Path:
    return PRICE_DIR / f"{ticker.upper()}.csv"


def _unavailable(ticker: str) -> Path:
    return PRICE_DIR / f"{ticker.upper()}.unavailable"


def needed_file(label: str) -> Path:
    return config.TABLES_DIR / f"needed_tickers_{label}.csv"


def is_priceable(ticker: str) -> bool:
    return _csv(ticker).exists() and not _unavailable(ticker).exists()


def is_resolved(ticker: str) -> bool:
    """Fetched, or known to be unavailable."""
    return _csv(ticker).exists() or _unavailable(ticker).exists()


def coverage_ok(first: pd.Timestamp, last: pd.Timestamp, listing_start, listing_end) -> bool:
    """Does the series cover the company's listing period clipped to the study price window (with slack)?"""
    slack = pd.Timedelta(days=config.PRICE_COVERAGE_SLACK_DAYS)
    lo, hi = pd.Timestamp(config.PRICE_START_DATE), pd.Timestamp(config.PRICE_END_DATE)
    want_lo = max(lo, pd.Timestamp(listing_start)) if pd.notna(listing_start) and listing_start else lo
    want_hi = min(hi, pd.Timestamp(listing_end)) if pd.notna(listing_end) and listing_end else hi
    return first <= want_lo + slack and last >= want_hi - slack


def _count_request() -> int:
    day = time.strftime("%Y-%m-%d", time.gmtime())
    log = json.loads(USAGE_FILE.read_text()) if USAGE_FILE.exists() else {}
    log[day] = log.get(day, 0) + 1
    USAGE_FILE.write_text(json.dumps(log))
    return log[day]


def _requests_today() -> int:
    day = time.strftime("%Y-%m-%d", time.gmtime())
    return json.loads(USAGE_FILE.read_text()).get(day, 0) if USAGE_FILE.exists() else 0


def fetch_one(client: httpx.Client, ticker: str, listing_start=None, listing_end=None) -> str:
    """Fetch and validate one ticker. Returns 'ok', 'unavailable: <why>' or 'rate_limited'."""
    _count_request()
    r = client.get(f"{config.TIINGO_BASE_URL}/{ticker}/prices",
                   params={"startDate": config.PRICE_START_DATE, "endDate": config.PRICE_END_DATE, "format": "csv"})
    if r.status_code == 429:
        return "rate_limited"
    if r.status_code == 404:
        _unavailable(ticker).write_text("HTTP 404 from Tiingo")
        return "unavailable: 404"
    if r.status_code != 200:
        raise RuntimeError(f"Tiingo prices {ticker}: HTTP {r.status_code} {r.text[:200]}")
    tmp = PRICE_DIR / f"{ticker.upper()}.csv.tmp"
    tmp.write_text(r.text)
    try:
        dates = pd.read_csv(tmp, usecols=["date"], parse_dates=["date"]).date
    except (ValueError, pd.errors.EmptyDataError):
        dates = pd.Series([], dtype="datetime64[ns]")
    if dates.empty or not coverage_ok(dates.min(), dates.max(), listing_start, listing_end):
        span = f"{dates.min():%Y-%m-%d}..{dates.max():%Y-%m-%d}" if len(dates) else "no rows"
        _unavailable(ticker).write_text(f"coverage mismatch: series {span}, listing {listing_start}..{listing_end}")
        tmp.replace(PRICE_DIR / f"{ticker.upper()}.mismatch.csv")  # kept for inspection
        return f"unavailable: coverage {span}"
    tmp.replace(_csv(ticker))
    return "ok"


def _fetch_with_retry(client: httpx.Client, ticker: str, listing_start, listing_end) -> str:
    """fetch_one, retried with exponential backoff on network errors (laptop sleep, DNS blips). Raises when the
    network stays down for all retries, so the run stops visibly; rerun resumes from the cache."""
    for attempt in range(config.TIINGO_NETWORK_MAX_RETRIES + 1):
        try:
            return fetch_one(client, ticker, listing_start, listing_end)
        except httpx.TransportError as e:
            if attempt == config.TIINGO_NETWORK_MAX_RETRIES:
                raise RuntimeError(f"Tiingo {ticker}: network still failing after {attempt} retries ({e}); "
                                   f"rerun `uv run subchain prices` to resume") from e
            wait = config.TIINGO_NETWORK_BACKOFF_BASE_S * 2 ** attempt
            print(f"{time.strftime('%H:%M:%S')} {ticker}: network error ({e}); retry {attempt + 1}/"
                  f"{config.TIINGO_NETWORK_MAX_RETRIES} in {wait}s", flush=True)
            time.sleep(wait)
    raise AssertionError("unreachable")


def fetch_needed(max_requests: int | None = None) -> str:
    """Fetch every needed-but-unresolved ticker across all needed_tickers_*.csv, pacing to the hourly budget.
    Stops at the daily budget, on HTTP 429, or after max_requests. Returns a one-line summary."""
    PRICE_DIR.mkdir(parents=True, exist_ok=True)
    need = pd.concat([pd.read_csv(f, dtype=str) for f in sorted(config.TABLES_DIR.glob("needed_tickers_*.csv"))]
                     ).drop_duplicates("ticker")
    todo = [r for r in need.itertuples(index=False) if not is_resolved(r.ticker)]
    pause = 3600 / config.TIINGO_MAX_REQUESTS_PER_HOUR
    done = 0
    with _client() as c:
        for r in todo:
            if _requests_today() >= config.TIINGO_MAX_REQUESTS_PER_DAY:
                return f"daily budget reached; fetched {done}, {len(todo) - done} left"
            if max_requests is not None and done >= max_requests:
                break
            res = _fetch_with_retry(c, r.ticker, r.listing_start if isinstance(r.listing_start, str) else None,
                                    r.listing_end if isinstance(r.listing_end, str) else None)
            print(f"{time.strftime('%H:%M:%S')} {r.ticker}: {res}", flush=True)
            if res == "rate_limited":
                return f"Tiingo rate limit hit (HTTP 429); fetched {done}, {len(todo) - done} left - rerun later"
            done += 1
            time.sleep(pause)
    return f"fetched {done}; {len(todo) - done} left"


def fetch_prices(ticker: str, force: bool = False) -> Path:
    """Cached CSV path for one ticker; fetches only when not OFFLINE (single ad-hoc use)."""
    path = _csv(ticker)
    if _unavailable(ticker).exists():
        raise PriceUnavailable(f"{ticker}: {_unavailable(ticker).read_text()}")
    if path.exists() and not force:
        return path
    if OFFLINE:
        raise PriceUnavailable(f"{ticker}: not cached; run `uv run subchain prices`")
    PRICE_DIR.mkdir(parents=True, exist_ok=True)
    with _client() as c:
        res = fetch_one(c, ticker)
    if res != "ok":
        raise PriceUnavailable(f"{ticker}: {res}")
    return path


@functools.lru_cache(maxsize=None)
def load_prices(ticker: str) -> pd.DataFrame:
    """Daily adjClose/close/volume for one ticker, indexed by date (cached in memory; callers must not mutate)."""
    df = pd.read_csv(fetch_prices(ticker), parse_dates=["date"])
    return df.set_index("date")[["adjClose", "close", "volume"]].sort_index()

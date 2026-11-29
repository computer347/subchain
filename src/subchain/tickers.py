"""Company name + date -> CIK -> listed ticker, date-aware and covering delisted firms.

name --(normalised exact match, SEC current + former names with validity dates)--> CIK
CIK  --(SEC current tickers, else historical ticker from periodic-report file names)--> Tiingo listing period
A ticker counts only inside its Tiingo listing period for *that* company, which blocks reuse errors (CUB, CR, TLS).
A delisted company whose ticker was later reused cannot be priced from Tiingo -> status 'unpriceable_reused_ticker'."""
import json
import os
import re

import httpx
import pandas as pd
from dotenv import load_dotenv

from subchain import config

SEC_TICKERS_CACHE = config.RAW_DIR / "sec" / "company_tickers.json"
_STATE_TAG = re.compile(r"/[A-Z]{2,3}/")  # SEC names carry state tags: 'CUBIC CORP /DE/'
_SUFFIX = re.compile(
    r"\b(THE|INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|HOLDINGS?|LLC|L L C|LTD|LIMITED|PLC|NV|SA|AG|LP|GROUP)\b"
)


def normalise(name: str) -> str:
    n = _STATE_TAG.sub(" ", str(name).upper())
    n = re.sub(r"[^A-Z0-9 ]", " ", n)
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


TIINGO_LISTINGS_CSV = config.RAW_DIR / "tiingo" / "meta" / "supported_tickers.csv"


def tiingo_listings() -> pd.DataFrame:
    """Tiingo supported tickers: one row per (ticker, listing period) incl. delisted; exchange is Tiingo's label."""
    if not TIINGO_LISTINGS_CSV.exists():
        raise FileNotFoundError(f"{TIINGO_LISTINGS_CSV} missing: download {config.TIINGO_SUPPORTED_TICKERS_URL}")
    t = pd.read_csv(TIINGO_LISTINGS_CSV, parse_dates=["startDate", "endDate"])
    t = t[t.assetType.eq("Stock") & t.priceCurrency.eq("USD")].copy()
    t["ticker"] = t.ticker.str.upper()
    return t


def exchange_on(listings: pd.DataFrame, ticker: str, date: pd.Timestamp) -> str | None:
    """Exchange label of the listing period covering `date` for `ticker`, else None."""
    r = listings[(listings.ticker == ticker.upper()) & (listings.startDate <= date) & (listings.endDate >= date)]
    if not len(r):
        return None
    return r.sort_values("startDate").exchange.iloc[-1]  # overlapping periods: the newer listing supersedes


class Mapper:
    """Load once, then map(name, date). Statuses: ok, unpriceable_reused_ticker, no_ticker_at_date, ambiguous,
    name_not_valid_at_date, no_sec_match."""

    def __init__(self) -> None:
        from subchain.secbulk import ENTITIES_PARQUET, NAMES_PARQUET

        ent = pd.read_parquet(ENTITIES_PARQUET)
        ent = ent[ent.files_issuer_reports | (ent.tickers.str.len() > 0)].copy()
        for c in ("first_filing", "last_filing", "last_periodic"):
            ent[c] = pd.to_datetime(ent[c], errors="coerce")
        self.ent = ent.set_index("cik")
        names = pd.read_parquet(NAMES_PARQUET)
        names = names[names.cik.isin(self.ent.index)].copy()
        names["norm"] = names.name.map(normalise)
        self.by_norm: dict[str, list[tuple]] = {}
        self.names_of: dict[tuple, list[str]] = {}
        for norm, cik, vf, vt, nm in zip(names.norm, names.cik, names.valid_from, names.valid_to, names.name):
            self.by_norm.setdefault(norm, []).append((int(cik), vf, vt))
            self.names_of.setdefault((norm, int(cik)), []).append(nm)
        self.stale = pd.Timedelta(days=365 * config.FORMER_NAME_STALE_YEARS)
        lst = tiingo_listings().sort_values("startDate")
        self.asof = lst.endDate.max()
        self.listings = {t: list(g.itertuples(index=False)) for t, g in lst.groupby("ticker")}
        self._iv: dict[int, list[tuple]] = {}

    def intervals(self, cik: int) -> list[tuple]:
        """(ticker, exchange, start, end, priceable, method) listing periods for one company."""
        if cik in self._iv:
            return self._iv[cik]
        e, out = self.ent.loc[cik], []
        for t in e.tickers:
            rows = self.listings.get(t.upper().replace(".", "-"), [])
            r = max(rows, key=lambda x: x.endDate) if rows else None  # the row still trading = this company's
            if r is not None and r.endDate >= self.asof - pd.Timedelta(days=config.TICKER_ACTIVE_SLACK_DAYS):
                out.append((r.ticker, r.exchange, r.startDate, r.endDate, True, "sec_current_ticker"))
        if not out and pd.notna(e.last_periodic):  # delisting ends periodic reports (later filings: 15-12, debt)
            lo = e.last_periodic - pd.Timedelta(days=config.DELISTED_END_BEFORE_LAST_FILING_DAYS)
            hi = e.last_periodic + pd.Timedelta(days=config.DELISTED_END_AFTER_LAST_FILING_DAYS)
            for t in e.doc_prefixes:
                rows = self.listings.get(t, [])
                for r in rows:
                    if lo <= r.endDate <= hi:
                        # reused = another listing of this ticker starts after this one ended (overlaps = same co.)
                        reused = any(o.startDate > r.endDate for o in rows)
                        out.append((r.ticker, r.exchange, r.startDate, r.endDate, not reused, "sec_doc_prefix"))
        self._iv[cik] = out
        return out

    def _covering(self, cik: int, date: pd.Timestamp) -> tuple | None:
        return next((iv for iv in self.intervals(cik) if iv[2] <= date <= iv[3]), None)

    def map(self, name: str, date: pd.Timestamp) -> dict:
        res = {"cik": None, "sec_name": None, "ticker": None, "exchange": None, "method": None}
        cands = self.by_norm.get(normalise(name), [])
        if not cands:
            return {**res, "status": "no_sec_match"}
        # a former name counts from its first use to FORMER_NAME_STALE_YEARS after it was dropped; current names always
        ciks = sorted({c for c, vf, vt in cands
                       if pd.isna(vt) or ((pd.isna(vf) or vf <= date) and date <= vt + self.stale)})
        if not ciks:
            return {**res, "status": "name_not_valid_at_date"}
        if len(ciks) > 1:  # narrow: name in use on date, then company filing on date, then listed on date
            valid = sorted({c for c, vf, vt in cands
                            if c in ciks and (pd.isna(vf) or vf <= date) and (pd.isna(vt) or vt >= date)})
            ciks = valid or ciks
        if len(ciks) > 1:
            active = [c for c in ciks if pd.notna(self.ent.loc[c].first_filing) and self.ent.loc[c].first_filing <= date
                      and (pd.isna(self.ent.loc[c].last_filing)
                           or self.ent.loc[c].last_filing + pd.Timedelta(days=365) >= date)]
            ciks = active or ciks
        if len(ciks) > 1:
            listed = [c for c in ciks if self._covering(c, date)]
            ciks = listed or ciks
        if len(ciks) > 1:
            return {**res, "status": "ambiguous", "method": ",".join(map(str, ciks))}
        cik = ciks[0]
        res.update(cik=cik, sec_name=self.ent.loc[cik]["name"],
                   matched_sec_name=" | ".join(self.names_of.get((normalise(name), cik), [])))
        iv = self._covering(cik, date)
        if iv is None:
            return {**res, "status": "no_ticker_at_date"}
        res.update(ticker=iv[0], exchange=iv[1], method=iv[5])
        return {**res, "status": "ok" if iv[4] else "unpriceable_reused_ticker"}


def match_suppliers(names: pd.Series, dates: pd.Series, mapper: Mapper | None = None) -> pd.DataFrame:
    """Map (name, date) pairs; returns one row per unique pair with cik/ticker/exchange/status."""
    mapper = mapper or Mapper()
    q = pd.DataFrame({"supplier_name": names.values, "event_date": pd.to_datetime(dates.values)}).drop_duplicates()
    out = [mapper.map(n, d) for n, d in zip(q.supplier_name, q.event_date)]
    return pd.concat([q.reset_index(drop=True), pd.DataFrame(out)], axis=1)

"""Events (shock >= threshold), cumulative abnormal returns vs benchmark, placebo and bootstrap CI."""
import numpy as np
import pandas as pd

from subchain import config
from subchain.prices import load_prices


def close_at(ticker: str, date: pd.Timestamp) -> float | None:
    """Unadjusted close on the last trading day <= date; None if it didn't trade in the 7 days before (not listed)."""
    p = load_prices(ticker)["close"]
    p = p[p.index <= date]
    if not len(p) or (date - p.index[-1]).days > 7:
        return None
    return float(p.iloc[-1])


def market_cap_at(ticker: str, date: pd.Timestamp, shares: float) -> float | None:
    """Unadjusted close on the last trading day <= date, times shares outstanding filed before date."""
    close = close_at(ticker, date)
    if close is None or not shares or np.isnan(shares):
        return None
    return float(close * shares)


def car(ticker: str, event_date: pd.Timestamp, window: int, benchmark: str = config.BENCHMARK_PRIMARY_TIINGO) -> float | None:
    """Sum of daily (stock - benchmark) returns over `window` trading days after entry at close of D+ENTRY_LAG.
    SPEC worked example: S +2,-1,+0.5 / ITA +1,0,+0.5 -> CAR 0.0%."""
    s = load_prices(ticker)["adjClose"].pct_change()
    b = load_prices(benchmark)["adjClose"].pct_change()
    days = s.index[s.index > event_date]
    if len(days) < config.ENTRY_LAG_DAYS + window:
        return None
    entry = days[config.ENTRY_LAG_DAYS - 1]
    hold = days[config.ENTRY_LAG_DAYS : config.ENTRY_LAG_DAYS + window]
    ar = (s.reindex(hold) - b.reindex(hold)).dropna()
    if len(ar) < window * 0.9:
        return None
    return float(ar.sum())


def bootstrap_ci(values: pd.Series, clusters: pd.Series, rng: np.random.Generator) -> tuple[float, float]:
    """95% CI of the mean, resampling whole clusters (event dates)."""
    groups = [g.to_numpy() for _, g in values.groupby(clusters.values)]
    means = []
    for _ in range(config.BOOTSTRAP_RESAMPLES):
        pick = rng.integers(0, len(groups), len(groups))
        means.append(np.concatenate([groups[i] for i in pick]).mean())
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def placebo_dates(tickers: list[str], start: str, end: str, exclude: pd.DataFrame, rng) -> pd.DataFrame:
    """PLACEBO_DRAWS_PER_SUPPLIER random trading days per ticker in [start, end], not within 30 days of its events."""
    rows = []
    for t in tickers:
        idx = load_prices(t).index
        idx = idx[(idx >= start) & (idx <= end)]
        ev = pd.to_datetime(exclude.loc[exclude.ticker == t, "event_date"])
        ok = [d for d in idx if not any(abs((d - e).days) <= 30 for e in ev)]
        for d in rng.choice(ok, size=min(config.PLACEBO_DRAWS_PER_SUPPLIER, len(ok)), replace=False):
            rows.append({"ticker": t, "event_date": pd.Timestamp(d)})
    return pd.DataFrame(rows)

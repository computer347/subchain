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


def car_from_returns(stock, bench) -> float:
    """CAR = sum of daily (stock - benchmark) returns. SPEC: S +2,-1,+0.5 / ITA +1,0,+0.5 -> 0.0%."""
    return float((np.asarray(stock, dtype=float) - np.asarray(bench, dtype=float)).sum())


def net_long(car: float) -> float:
    """CAR net of the long round-trip cost. SPEC: 0.0% - 0.20% = -0.20%."""
    return car - config.LONG_ROUND_TRIP_COST_BP / 10_000


def holding_days(trading_days, event_date: pd.Timestamp, window: int):
    """(entry day, holding days). Announcement D is after the close, so entry = close of the ENTRY_LAG-th trading
    day after D and the window is the next `window` trading days. None if history is too short.
    SPEC: Tue 2023-03-07 -> entry Wed 2023-03-08; [+1,+20] = the 20 trading days after that close."""
    days = pd.DatetimeIndex(trading_days)
    days = days[days > event_date]
    if len(days) < config.ENTRY_LAG_DAYS + window:
        return None
    return days[config.ENTRY_LAG_DAYS - 1], days[config.ENTRY_LAG_DAYS : config.ENTRY_LAG_DAYS + window]


def car(ticker: str, event_date: pd.Timestamp, window: int, benchmark: str = config.BENCHMARK_PRIMARY_TIINGO) -> float | None:
    """CAR over the SPEC holding window from cached prices; None if prices are missing for > 10% of the window."""
    s = load_prices(ticker)["adjClose"].pct_change()
    b = load_prices(benchmark)["adjClose"].pct_change()
    hd = holding_days(s.index, event_date, window)
    if hd is None:
        return None
    ar = (s.reindex(hd[1]) - b.reindex(hd[1])).dropna()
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


def shuffle_links(events: pd.DataFrame, linked: dict, eligible: pd.DataFrame, rng, draws: int) -> pd.DataFrame:
    """Shuffled-link placebo: for each real event (event_id, event_date), `draws` random tickers (with replacement)
    from those eligible on that date and not linked to that event's prime. Events with no such ticker are skipped."""
    pool = eligible.groupby("event_date").ticker.apply(lambda t: sorted(set(t))).to_dict()
    rows = []
    for eid, d in zip(events.event_id, events.event_date):
        cands = [t for t in pool.get(d, []) if t not in linked.get(eid, set())]
        if not cands:
            continue
        rows += [{"event_id": eid, "event_date": d, "ticker": t} for t in rng.choice(cands, size=draws, replace=True)]
    return pd.DataFrame(rows, columns=["event_id", "event_date", "ticker"])

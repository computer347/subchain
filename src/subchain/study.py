"""Events (shock >= threshold), cumulative abnormal returns vs benchmark, placebo and bootstrap CI."""
import functools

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


@functools.lru_cache(maxsize=None)
def _returns(ticker: str) -> pd.Series:
    """Daily adjClose returns (cached; callers must not mutate)."""
    return load_prices(ticker)["adjClose"].pct_change()


def car(ticker: str, event_date: pd.Timestamp, window: int, benchmark: str = config.BENCHMARK_PRIMARY_TIINGO) -> float | None:
    """CAR over the SPEC holding window from cached prices; None if prices are missing for > 10% of the window."""
    s = _returns(ticker)
    b = _returns(benchmark)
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


def placebo_dates(tickers: list[str], start: str, end: str, exclude: pd.DataFrame, rng,
                  n: int = config.PLACEBO_DRAWS_PER_SUPPLIER, eligible=None) -> pd.DataFrame:
    """n random trading days per ticker in [start, end] (without replacement), not within 30 days of its events.
    eligible: optional f(DataFrame[ticker, event_date]) -> bool array; only dates where it is True are drawn
    (SPEC: same eligibility as events). Fewer than n rows when fewer eligible dates exist, never ineligible filler."""
    cands = []
    for t in tickers:
        idx = load_prices(t).index
        idx = idx[(idx >= start) & (idx <= end)]
        ev = pd.to_datetime(exclude.loc[exclude.ticker == t, "event_date"])
        ok = [d for d in idx if not any(abs((d - e).days) <= 30 for e in ev)]
        cands.append(pd.DataFrame({"ticker": t, "event_date": pd.to_datetime(rng.permutation(np.array(ok, dtype="datetime64[ns]")))}))
    if not cands:
        return pd.DataFrame(columns=["ticker", "event_date"])
    c = pd.concat(cands, ignore_index=True)
    if eligible is not None:
        c = c[np.asarray(eligible(c), dtype=bool)]
    return c[c.groupby("ticker").cumcount() < n].reset_index(drop=True)


def decisive_ci(values: pd.Series, dates: pd.Series, suppliers: pd.Series, rng) -> tuple[float, float, str]:
    """SPEC: 95% CI clustered by event date and clustered by supplier; the wider one decides. Returns (lo, hi, by)."""
    v = pd.Series(np.asarray(values, dtype=float))
    a = bootstrap_ci(v, pd.Series(np.asarray(dates)), rng)
    b = bootstrap_ci(v, pd.Series(np.asarray(suppliers)), rng)
    return (*a, "date") if a[1] - a[0] >= b[1] - b[0] else (*b, "supplier")


def paired_effect(rows: pd.DataFrame, controls: pd.DataFrame) -> pd.Series:
    """SPEC metric: adjusted CAR minus the mean adjusted CAR of the same-date unlinked controls (by event_id).
    NaN when an event has no control with an adjusted CAR (dropped, never paired against 0)."""
    ctl = controls.dropna(subset=["adj"]).groupby("event_id").adj.mean()
    return rows.adj.astype(float) - rows.event_id.map(ctl).astype(float)


def split_draws(draws: pd.DataFrame, n_test: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per ticker: the first n_test draws are placebo test dates, the rest set the baseline (disjoint by construction,
    since placebo_dates draws without replacement)."""
    k = draws.groupby("ticker").cumcount()
    return draws[k < n_test].reset_index(drop=True), draws[k >= n_test].reset_index(drop=True)


def own_baseline(base_cars: pd.DataFrame, min_usable: int = config.BASELINE_MIN_USABLE_CARS) -> pd.Series:
    """ticker -> mean CAR over its baseline dates; tickers with fewer than min_usable non-missing CARs are left out."""
    g = base_cars.dropna(subset=["car"]).groupby("ticker").car
    return g.mean()[g.size() >= min_usable]


def adjust_car(cars: pd.DataFrame, baseline: pd.Series) -> pd.Series:
    """SPEC metric: CAR minus the supplier's own baseline. NaN when the supplier has no baseline (dropped, never 0)."""
    return cars.car.astype(float) - cars.ticker.map(baseline).astype(float)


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

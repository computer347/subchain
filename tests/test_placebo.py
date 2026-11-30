"""Shuffled-link placebo (SPEC criterion 4): real event dates, random listed suppliers that are not linked to the prime."""
import numpy as np
import pandas as pd

from subchain.study import shuffle_links

EVENTS = pd.DataFrame({"event_id": ["e1", "e2"], "event_date": pd.to_datetime(["2016-03-15", "2016-03-16"]),
                       "ticker": ["AAA", "BBB"]})
LINKED = {"e1": {"AAA", "CCC"}, "e2": {"BBB"}}
ELIGIBLE = pd.DataFrame({"event_date": pd.to_datetime(["2016-03-15"] * 4 + ["2016-03-16"] * 3),
                         "ticker": ["AAA", "CCC", "DDD", "EEE", "BBB", "DDD", "FFF"]})


def test_never_assigns_a_linked_supplier_and_only_eligible_ones():
    out = shuffle_links(EVENTS, LINKED, ELIGIBLE, np.random.default_rng(1), draws=50)
    e1 = set(out[out.event_id == "e1"].ticker)
    e2 = set(out[out.event_id == "e2"].ticker)
    assert e1 <= {"DDD", "EEE"} and e2 <= {"DDD", "FFF"}
    assert (out.event_date == out.event_id.map(EVENTS.set_index("event_id").event_date)).all()  # real dates kept


def test_draws_per_event_and_seeded():
    a = shuffle_links(EVENTS, LINKED, ELIGIBLE, np.random.default_rng(7), draws=5)
    b = shuffle_links(EVENTS, LINKED, ELIGIBLE, np.random.default_rng(7), draws=5)
    assert a.equals(b) and (a.groupby("event_id").size() == 5).all()


def test_event_with_no_eligible_unlinked_supplier_is_skipped():
    linked = {"e1": {"AAA", "CCC", "DDD", "EEE"}, "e2": {"BBB"}}
    out = shuffle_links(EVENTS, linked, ELIGIBLE, np.random.default_rng(1), draws=3)
    assert set(out.event_id) == {"e2"}


def test_baseline_and_test_dates_are_disjoint_per_ticker():
    """SPEC criterion 3: placebo test dates are held out from the dates that set the supplier's own baseline."""
    from subchain.study import split_draws
    draws = pd.DataFrame({"ticker": ["A"] * 6 + ["B"] * 6,
                          "event_date": list(pd.bdate_range("2016-01-04", periods=6)) * 2})
    test, base = split_draws(draws, n_test=2)
    assert (test.groupby("ticker").size() == 2).all() and (base.groupby("ticker").size() == 4).all()
    for t in ("A", "B"):
        assert not set(test[test.ticker == t].event_date) & set(base[base.ticker == t].event_date)


def _fake_prices(monkeypatch):
    from subchain import study
    idx = pd.bdate_range("2016-01-04", "2016-06-30")
    monkeypatch.setattr(study, "load_prices", lambda t: pd.DataFrame({"adjClose": 1.0, "close": 1.0}, index=idx))
    return idx


def test_placebo_dates_only_on_eligible_dates(monkeypatch):
    """SPEC (2026-11-30): baseline/placebo dates only where the supplier met the event eligibility rules."""
    from subchain.study import placebo_dates
    _fake_prices(monkeypatch)
    no_march = lambda df: (df.event_date.dt.month != 3).to_numpy()
    out = placebo_dates(["A", "B"], "2016-01-01", "2016-06-30", pd.DataFrame(columns=["ticker", "event_date"]),
                        np.random.default_rng(3), n=30, eligible=no_march)
    assert (out.groupby("ticker").size() == 30).all()
    assert not (out.event_date.dt.month == 3).any()
    assert not out.duplicated().any()


def test_placebo_dates_fewer_when_few_eligible_dates(monkeypatch):
    from subchain.study import placebo_dates
    _fake_prices(monkeypatch)
    only_jan_week = lambda df: ((df.event_date >= "2016-01-04") & (df.event_date <= "2016-01-08")).to_numpy()
    out = placebo_dates(["A"], "2016-01-01", "2016-06-30", pd.DataFrame(columns=["ticker", "event_date"]),
                        np.random.default_rng(3), n=30, eligible=only_jan_week)
    assert len(out) == 5  # only 5 eligible days exist; no ineligible filler


def test_wider_ci_decides_supplier_effects():
    """SPEC: CI computed clustered by date and by supplier; the wider decides. Strong supplier effects, unique dates
    -> supplier clustering is wider."""
    from subchain.study import decisive_ci
    rng = np.random.default_rng(0)
    sup = np.repeat([f"S{i}" for i in range(10)], 20)
    eff = np.repeat(rng.normal(0, 0.05, 10), 20)
    df = pd.DataFrame({"v": eff + rng.normal(0, 0.005, 200), "date": pd.bdate_range("2016-01-04", periods=200),
                       "sup": sup})
    lo, hi, by = decisive_ci(df.v, df.date, df.sup, np.random.default_rng(1))
    assert by == "supplier" and lo < df.v.mean() < hi


def test_wider_ci_decides_date_effects():
    from subchain.study import decisive_ci
    rng = np.random.default_rng(0)
    dates = np.repeat(pd.bdate_range("2016-01-04", periods=10), 20)
    eff = np.repeat(rng.normal(0, 0.05, 10), 20)
    df = pd.DataFrame({"v": eff + rng.normal(0, 0.005, 200), "date": dates, "sup": [f"S{i}" for i in range(20)] * 10})
    assert decisive_ci(df.v, df.date, df.sup, np.random.default_rng(1))[2] == "date"

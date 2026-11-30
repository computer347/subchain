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

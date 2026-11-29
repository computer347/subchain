"""Price-series coverage check: a fetched series must cover the company's listing period inside the study window,
or the ticker probably points at another company now (e.g. a delisted ticker reused)."""
import pandas as pd

from subchain.prices import coverage_ok

T = pd.Timestamp


def test_full_coverage_ok():
    assert coverage_ok(T("2011-10-03"), T("2025-12-31"), T("1984-09-07"), T("2026-11-27"))


def test_reused_ticker_series_starting_after_listing_end_rejected():
    # Barnes Group 'B' listed 1984..2025-01-27; if Tiingo now serves a 2025 series for another company -> reject
    assert not coverage_ok(T("2025-05-12"), T("2025-12-31"), T("1984-09-07"), T("2025-01-27"))


def test_series_ending_long_before_listing_end_rejected():
    assert not coverage_ok(T("2011-10-03"), T("2019-01-02"), T("1990-01-01"), T("2024-04-19"))


def test_ipo_inside_window_ok_and_unknown_listing_ok():
    assert coverage_ok(T("2020-11-19"), T("2025-12-31"), T("2020-11-19"), T("2026-11-27"))
    assert coverage_ok(T("2011-10-03"), T("2025-12-31"), None, None)  # benchmarks: no listing period known

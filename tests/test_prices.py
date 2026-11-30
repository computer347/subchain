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


def test_fetch_needed_retries_dropped_connection(tmp_path, monkeypatch):
    """A network blip (DNS failure, dropped connection) must not end a multi-hour fetch: retry with backoff."""
    import httpx
    from subchain import config, prices
    monkeypatch.setattr(config, "TABLES_DIR", tmp_path)
    monkeypatch.setattr(prices, "PRICE_DIR", tmp_path / "prices")
    monkeypatch.setattr(prices, "USAGE_FILE", tmp_path / "log.json")
    monkeypatch.setattr(prices.time, "sleep", lambda s: None)
    (tmp_path / "needed_tickers_x.csv").write_text("ticker,listing_start,listing_end\nAAA,,\n")
    calls = []

    def flaky(client, ticker, ls=None, le=None):
        calls.append(ticker)
        if len(calls) < 3:
            raise httpx.ConnectError("nodename nor servname provided")
        return "ok"
    monkeypatch.setattr(prices, "fetch_one", flaky)
    monkeypatch.setattr(prices, "is_resolved", lambda t: False)
    assert prices.fetch_needed().startswith("fetched 1")
    assert calls == ["AAA"] * 3


def test_fetch_needed_gives_up_visibly_when_network_stays_down(tmp_path, monkeypatch):
    import httpx
    from subchain import config, prices
    monkeypatch.setattr(config, "TABLES_DIR", tmp_path)
    monkeypatch.setattr(prices, "PRICE_DIR", tmp_path / "prices")
    monkeypatch.setattr(prices, "USAGE_FILE", tmp_path / "log.json")
    monkeypatch.setattr(prices.time, "sleep", lambda s: None)
    (tmp_path / "needed_tickers_x.csv").write_text("ticker,listing_start,listing_end\nAAA,,\n")

    def down(*a):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(prices, "fetch_one", down)
    monkeypatch.setattr(prices, "is_resolved", lambda t: False)
    import pytest
    with pytest.raises(RuntimeError, match="network"):
        prices.fetch_needed()

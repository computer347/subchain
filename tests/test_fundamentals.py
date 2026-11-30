"""Point-in-time share counts. Dual-class issuers (e.g. Moog) file no dei share count -> us-gaap fallback."""
import pandas as pd

from subchain.fundamentals import shares_series


def _facts(dei_rows, gaap_rows):
    f = {"facts": {"us-gaap": {"WeightedAverageNumberOfSharesOutstandingBasic": {"units": {"shares": gaap_rows}}}}}
    if dei_rows:
        f["facts"]["dei"] = {"EntityCommonStockSharesOutstanding": {"units": {"shares": dei_rows}}}
    return f


def test_dei_shares_used_when_present():
    s = shares_series(_facts([{"filed": "2016-02-01", "end": "2016-01-20", "val": 100}],
                             [{"filed": "2016-02-01", "end": "2015-12-31", "val": 90}]))
    assert s.val.tolist() == [100]


def test_fallback_takes_latest_period_in_each_filing_not_restated_comparatives():
    # one 10-K filed 2025-11-20 reports FY2025 (32.0M) and restated FY2024/FY2023 comparatives
    gaap = [{"filed": "2025-11-20", "end": "2023-09-30", "val": 31_000_000},
            {"filed": "2025-11-20", "end": "2025-09-30", "val": 32_000_000},
            {"filed": "2025-11-20", "end": "2024-09-30", "val": 31_500_000},
            {"filed": "2025-08-01", "end": "2025-06-30", "val": 31_900_000}]
    s = shares_series(_facts([], gaap))
    assert list(zip(s.filed.dt.strftime("%Y-%m-%d"), s.val)) == [("2025-08-01", 31_900_000), ("2025-11-20", 32_000_000)]


def test_fallback_fills_years_before_dei_tagging_starts():
    # Spirit AeroSystems: dei share counts only in later filings; 2016 must still get a count
    s = shares_series(_facts([{"filed": "2020-02-01", "end": "2020-01-20", "val": 105}],
                             [{"filed": "2016-02-10", "end": "2015-12-31", "val": 130},
                              {"filed": "2020-02-01", "end": "2019-12-31", "val": 104}]))
    assert list(zip(s.filed.dt.strftime("%Y-%m-%d"), s.val)) == [("2016-02-10", 130), ("2020-02-01", 105)]


def test_asof_values_accepts_mixed_datetime_units():
    """Event dates in ns and filing dates in us (pandas 2 parquet) must still merge."""
    import pandas as pd
    from subchain.fundamentals import asof_values
    facts = pd.DataFrame({"cik": [1], "kind": ["shares"], "val": [100.0],
                          "filed": pd.to_datetime(["2016-01-05"]).astype("datetime64[us]")})
    q = pd.DataFrame({"cik": [1], "event_date": pd.to_datetime(["2016-02-01"]).astype("datetime64[ns]")})
    assert asof_values(q, "shares", facts).iloc[0] == 100.0

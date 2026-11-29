"""Date-aware company -> ticker mapping. Expected values are known corporate histories (SPEC: avoid ticker-reuse
errors like CUB, Crane/CR and Telos), not implementation output. Needs the cached SEC/Tiingo bulk files."""
import pandas as pd
import pytest

from subchain import secbulk, tickers

pytestmark = pytest.mark.skipif(
    not (secbulk.ENTITIES_PARQUET.exists() and tickers.TIINGO_LISTINGS_CSV.exists()),
    reason="needs data/tables/sec_entities.parquet and Tiingo supported_tickers.csv",
)


@pytest.fixture(scope="module")
def mapper():
    return tickers.Mapper()


def m(mapper, name, date):
    return mapper.map(name, pd.Timestamp(date))


def test_cubic_2016_found_but_unpriceable_because_cub_was_reused(mapper):
    r = m(mapper, "CUBIC CORPORATION", "2016-03-01")
    assert r["cik"] == 26076 and r["ticker"] == "CUB"
    assert r["status"] == "unpriceable_reused_ticker"  # Tiingo's CUB is now Lionheart (2024 SPAC)


def test_crane_2016_is_old_crane_now_cxt(mapper):
    r = m(mapper, "CRANE CO", "2016-03-01")
    assert r["cik"] == 25445 and r["ticker"] == "CXT" and r["status"] == "ok"


def test_crane_2024_is_the_new_crane_on_cr(mapper):
    r = m(mapper, "CRANE COMPANY", "2024-06-03")
    assert r["ticker"] == "CR" and r["cik"] != 25445 and r["status"] == "ok"


def test_telos_not_listed_before_nov_2020(mapper):
    assert m(mapper, "TELOS CORPORATION", "2016-03-01")["status"] == "no_ticker_at_date"
    r = m(mapper, "TELOS CORP", "2021-06-01")
    assert r["ticker"] == "TLS" and r["status"] == "ok"


@pytest.mark.parametrize(
    "name, date, ticker, cik",
    [
        ("HARRIS CORPORATION", "2016-03-01", "LHX", 202058),          # renamed L3Harris 2019, same CIK
        ("ORBITAL ATK, INC.", "2016-03-01", "OA", 866121),            # acquired by Northrop 2018
        ("ROCKWELL COLLINS, INC.", "2016-03-01", "COL", 1137411),     # acquired by UTC 2018
        ("ESTERLINE TECHNOLOGIES CORPORATION", "2016-03-01", "ESL", 33619),  # acquired by TransDigm 2019
        ("LOCKHEED MARTIN CORPORATION", "2016-03-01", "LMT", 936468),
    ],
)
def test_known_histories(mapper, name, date, ticker, cik):
    r = m(mapper, name, date)
    assert (r["ticker"], r["cik"], r["status"]) == (ticker, cik, "ok")


def test_exchange_comes_with_the_listing(mapper):
    assert m(mapper, "LOCKHEED MARTIN CORPORATION", "2016-03-01")["exchange"] == "NYSE"


def test_unknown_name(mapper):
    assert m(mapper, "ZZQX NONEXISTENT WIDGETS LLC", "2016-03-01")["status"] == "no_sec_match"


def test_overlapping_duplicate_listing_rows_are_the_same_company(mapper):
    # Tiingo has CVU AMEX 1993-now plus a stray NYSE row Oct-Dec 2022 for the same company: still listed, priceable.
    r = m(mapper, "CPI AEROSTRUCTURES INC", "2022-11-01")
    assert r["ticker"] == "CVU" and r["status"] == "ok"
    assert m(mapper, "TE CONNECTIVITY LTD.", "2024-02-01")["status"] == "ok"  # TEL is listed today


def test_former_name_only_matches_near_its_own_dates(mapper):
    # 'TWI Holdings Inc' was a Tempur-Pedic name in 2002-03; an unrelated 'TWI LLC' in 2014 must not map to it.
    assert m(mapper, "TWI LLC", "2014-11-01")["ticker"] is None
    # stale use shortly after a rename still maps (sub-award reports lag): Harris renamed L3Harris June 2019
    assert m(mapper, "HARRIS CORPORATION", "2020-06-01")["ticker"] == "LHX"

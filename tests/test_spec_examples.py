"""SPEC.md 'Worked examples' and acceptance criterion 2 (point-in-time), as unit tests.
Every expected value is copied from SPEC.md, not from implementation output."""
import numpy as np
import pandas as pd
import pytest

from subchain.checks import PointInTimeViolation, assert_point_in_time
from subchain.links import supplier_links
from subchain.rules import is_event, shock_fraction
from subchain.study import car_from_returns, holding_days, net_long
from subchain.subawards import build_subawards_table, usable_from

# ---------- helpers: a tiny sub-award table written the way subawards.py writes it ----------
SUB_CSV_HEADER = ("prime_award_unique_key,prime_award_piid,prime_awardee_uei,prime_awardee_name,"
                  "prime_awardee_parent_uei,prime_awardee_parent_name,subaward_number,subaward_amount,"
                  "subaward_action_date,subaward_sam_report_year,subaward_sam_report_month,"
                  "subawardee_uei,subawardee_name,subawardee_parent_uei,subawardee_parent_name\n")


def _subaward_table(tmp_path, rows):
    csv = tmp_path / "sub.csv"
    csv.write_text(SUB_CSV_HEADER + "".join(
        f"K,P1,PRIME,Prime Co,PRIMEPARENT,Prime Parent,{i},{amt},2020-01-01,{y},{m},{uei},{uei} Inc,,\n"
        for i, (uei, amt, y, m) in enumerate(rows)))
    out = tmp_path / "subawards.parquet"
    build_subawards_table([], out=out, csv_files=[str(csv)])
    return out


def _events(*dates):
    return pd.DataFrame({"event_id": [f"e{i}" for i in range(len(dates))],
                         "event_date": pd.to_datetime(list(dates)), "prime_uei": "PRIME"})


# ---------- Link weight: P published $1,000M of sub-awards in the trailing 36 months, $30M to S -> w = 0.03 ----------
def test_link_weight_worked_example(tmp_path):
    path = _subaward_table(tmp_path, [("S", 30e6, 2020, 1), ("OTHER", 970e6, 2020, 1)])
    links = supplier_links(_events("2021-01-15"), subawards_path=path)
    s = links.set_index("supplier_uei").loc["S"]
    assert s.link_weight == pytest.approx(0.03)
    assert s.prime_base_usd == pytest.approx(1_000e6)


# ---------- Shock: award $500M x 0.03 = $15M; mcap $300M -> 5.0% event; mcap $3,000M -> 0.5% not ----------
def test_shock_worked_example():
    assert shock_fraction(500e6, 0.03, 300e6) == pytest.approx(0.05)
    assert is_event(shock_fraction(500e6, 0.03, 300e6))
    assert shock_fraction(500e6, 0.03, 3_000e6) == pytest.approx(0.005)
    assert not is_event(shock_fraction(500e6, 0.03, 3_000e6))


def test_shock_threshold_is_inclusive_and_unknown_mcap_is_not_an_event():
    assert is_event(0.01)              # SPEC: shock >= 1%
    assert not is_event(0.0099)
    assert shock_fraction(500e6, 0.03, None) is None and not is_event(None)


# ---------- Point-in-time: reported May 2021 -> usable from 2021-06-01; event 2021-05-20 can't use it, 2021-06-01 can ----
def test_point_in_time_usable_from():
    assert usable_from(2021, 5) == pd.Timestamp("2021-06-01")
    assert usable_from(2021, 12) == pd.Timestamp("2022-01-01")


def test_point_in_time_links(tmp_path):
    path = _subaward_table(tmp_path, [("S", 30e6, 2021, 5)])
    links = supplier_links(_events("2021-05-20", "2021-06-01"), subawards_path=path)
    assert links.event_id.tolist() == ["e1"]  # only the 2021-06-01 event sees the May-2021 report


def test_lookback_is_36_months(tmp_path):
    path = _subaward_table(tmp_path, [("S", 30e6, 2018, 4)])  # usable from 2018-05-01
    links = supplier_links(_events("2021-04-30", "2021-05-01", "2021-05-02"), subawards_path=path)
    # window is (D - 36 months, D]: 2021-05-01 - 36m = 2018-05-01 is excluded
    assert links.event_id.tolist() == ["e0"]


# ---------- CAR: S +2.0%, -1.0%, +0.5%; ITA +1.0%, 0.0%, +0.5% -> CAR 0.0%; net long = -0.20% ----------
def test_car_worked_example():
    car = car_from_returns([0.02, -0.01, 0.005], [0.01, 0.0, 0.005])
    assert car == pytest.approx(0.0)
    assert net_long(car) == pytest.approx(-0.0020)


# ---------- Timing: announcement Tue 2023-03-07 (after close) -> entry close Wed 2023-03-08; [+1,+20] after that ----
def test_timing_worked_example():
    days = pd.bdate_range("2023-03-01", "2023-05-31")
    entry, hold = holding_days(days, pd.Timestamp("2023-03-07"), 20)
    assert entry == pd.Timestamp("2023-03-08")
    assert len(hold) == 20 and hold[0] == pd.Timestamp("2023-03-09") and hold[-1] == pd.Timestamp("2023-04-05")


# ---------- Criterion 2: automated point-in-time assertion ----------
def _ok_events():
    return pd.DataFrame({"event_id": ["a"], "event_date": pd.to_datetime(["2021-06-01"]),
                         "max_usable_from": pd.to_datetime(["2021-06-01"]),   # May-2021 report
                         "shares_filed": pd.to_datetime(["2021-05-10"])})


def test_point_in_time_assertion_passes_on_clean_events():
    assert_point_in_time(_ok_events())


def test_point_in_time_assertion_catches_subaward_reported_in_event_month():
    ev = _ok_events().assign(max_usable_from=pd.to_datetime(["2021-07-01"]))  # June report used on June 1
    with pytest.raises(PointInTimeViolation, match="sub-award"):
        assert_point_in_time(ev)


def test_point_in_time_assertion_catches_filing_on_or_after_event():
    ev = _ok_events().assign(shares_filed=pd.to_datetime(["2021-06-01"]))
    with pytest.raises(PointInTimeViolation, match="filing"):
        assert_point_in_time(ev)


# ---------- Sealed test set: events FY2024-FY2025 (after 2023-09-30) must not be evaluated before the final run ----------
def test_sealed_test_set_guard():
    from subchain.checks import SealedTestSetViolation, assert_not_test_set
    assert_not_test_set(pd.to_datetime(["2015-10-01", "2023-09-30"]))
    with pytest.raises(SealedTestSetViolation):
        assert_not_test_set(pd.to_datetime(["2023-10-02"]))
    assert_not_test_set(pd.to_datetime(["2024-05-01"]), final_run=True)  # only the final run may


# ---------- Re-reported sub-awards: FSRS re-submits the same action under a new report id; count it once, usable from
# its first report (D-006). A later, different action on the same sub-award number is a new row and still counts. ----
def test_rereported_subaward_counts_once_from_first_report(tmp_path):
    csv = tmp_path / "sub.csv"
    row = "K,P1,PRIME,Prime Co,PRIMEPARENT,Prime Parent,{n},{amt},{d},{y},{m},{uei},{uei} Inc,,\n"
    csv.write_text(SUB_CSV_HEADER
                   + row.format(n=7, amt=30e6, d="2020-01-10", y=2020, m=1, uei="S")      # first report
                   + row.format(n=7, amt=30e6, d="2020-01-10", y=2020, m=3, uei="S")      # same action re-reported
                   + row.format(n=7, amt=10e6, d="2020-02-10", y=2020, m=3, uei="S")      # new action, same number
                   + row.format(n=8, amt=960e6, d="2020-01-10", y=2020, m=1, uei="OTHER"))
    out = tmp_path / "subawards.parquet"
    assert build_subawards_table([], out=out, csv_files=[str(csv)]) == 3
    s = supplier_links(_events("2021-01-15"), subawards_path=out).set_index("supplier_uei").loc["S"]
    assert s.link_weight == pytest.approx(40e6 / 1_000e6) and s.n_subawards == 2
    # before the re-report became public (Apr 2020) the first report already counts
    s = supplier_links(_events("2020-02-15"), subawards_path=out).set_index("supplier_uei").loc["S"]
    assert s.link_weight == pytest.approx(30e6 / 990e6)


# ---------- Adjusted CAR (spec change 2026-11-30): event CAR 0.0%, S's own random-date baseline +0.5% -> -0.5%;
# net long -0.70%. Fewer than 10 usable baseline CARs -> supplier dropped, not adjusted by 0. ----------
def test_adjusted_car_worked_example():
    from subchain.study import adjust_car, own_baseline
    base = own_baseline(pd.DataFrame({"ticker": ["S"] * 10, "car": [0.005] * 10}))
    adj = adjust_car(pd.DataFrame({"ticker": ["S"], "car": [car_from_returns([0.02, -0.01, 0.005], [0.01, 0.0, 0.005])]}),
                     base)
    assert adj.iloc[0] == pytest.approx(-0.005)
    assert net_long(adj.iloc[0]) == pytest.approx(-0.0070)


def test_supplier_with_too_few_baseline_cars_is_dropped():
    from subchain.study import adjust_car, own_baseline
    base = own_baseline(pd.DataFrame({"ticker": ["S"] * 8 + ["T"] * 12,
                                      "car": [0.01] * 8 + [0.02] * 10 + [None] * 2}))
    assert "S" not in base.index                       # 8 usable < 10
    assert base["T"] == pytest.approx(0.02)            # 10 usable (2 missing) -> kept, mean of usable ones
    adj = adjust_car(pd.DataFrame({"ticker": ["S", "T"], "car": [0.03, 0.03]}), base)
    assert np.isnan(adj.iloc[0]) and adj.iloc[1] == pytest.approx(0.01)  # S: no baseline -> NaN, never 0


# ---------- Paired effect (spec change 2026-11-30): S adjusted -0.5%; same-date unlinked controls +0.3%, -0.1%, +0.4%
# -> control mean +0.2% -> paired -0.7%; net long -0.90%. Event with no control -> dropped, not paired against 0. ----
def test_paired_effect_worked_example():
    from subchain.study import paired_effect
    rows = pd.DataFrame({"event_id": ["E", "F"], "adj": [-0.005, 0.01]})
    ctl = pd.DataFrame({"event_id": ["E", "E", "E"], "adj": [0.003, -0.001, 0.004]})
    out = paired_effect(rows, ctl)
    assert out.iloc[0] == pytest.approx(-0.007)
    assert net_long(out.iloc[0]) == pytest.approx(-0.0090)
    assert np.isnan(out.iloc[1])  # F has no control


def test_paired_effect_ignores_controls_without_adjusted_car():
    from subchain.study import paired_effect
    rows = pd.DataFrame({"event_id": ["E"], "adj": [0.0]})
    ctl = pd.DataFrame({"event_id": ["E", "E"], "adj": [0.002, None]})
    assert paired_effect(rows, ctl).iloc[0] == pytest.approx(-0.002)

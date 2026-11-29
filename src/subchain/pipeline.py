"""Phase 1 skeleton (Jan-Mar 2016 sample), now with the SPEC event-definition and eligibility rules applied.
Placebo only: real event returns are not computed until the Phase 2 gate passes."""
import numpy as np
import pandas as pd

from subchain import config
from subchain.announcements import load_announcements
from subchain.fundamentals import asof_values, build_facts_table
from subchain.links import supplier_links
from subchain.prices import load_prices
from subchain.primes import lookup_primes
from subchain.checks import assert_point_in_time
from subchain.rules import award_size_usd, is_event, prime_base_ok, same_group, shock_fraction, supplier_eligible
from subchain.study import bootstrap_ci, car, close_at, placebo_dates, shuffle_links
from subchain.subawards import SUBAWARDS_PARQUET, build_subawards_table
from subchain.tickers import Mapper, match_suppliers


def skeleton() -> None:
    rng = np.random.default_rng(config.RANDOM_SEED)
    if not SUBAWARDS_PARQUET.exists():
        build_subawards_table([2013, 2014, 2015, 2016])
    a = load_announcements()
    s = a[(a.announcement_date >= config.SKELETON_EVENT_START) & (a.announcement_date <= config.SKELETON_EVENT_END)].copy()
    s["piid"] = s.piids.str[0]
    primes = lookup_primes([p for ps in s.piids for p in ps])
    ev = s.merge(primes[["piid", "prime_uei", "prime_name_usas", "award_key"]], on="piid", how="inner")
    ev["event_id"] = (ev.article_id.astype(str) + "_" + ev.paragraph_index.astype(str) + "_"
                      + ev.segment_index.astype(str))
    ev["event_date"] = ev.announcement_date
    ev["award_size_usd"] = [award_size_usd(t, h, k, m) for t, h, k, m in
                            zip(ev.text, ev.amount_usd, ev.award_key, ev.is_multiple_award)]
    n_idv = ev.award_key.str.startswith("CONT_IDV_").sum()
    ev = ev[ev.award_size_usd > 0]
    print(f"1. awards in sample: {len(s)} | prime via PIID: {len(s.merge(primes[['piid']], on='piid'))} "
          f"| IDV/multiple-award/zero-obligation dropped -> award events: {len(ev)} (IDVs: {n_idv})")

    links = supplier_links(ev).merge(ev[["event_id", "award_size_usd", "prime_name_usas"]], on="event_id")
    base_ok = [prime_base_ok(b, n) for b, n in zip(links.prime_base_usd, links.prime_base_n_subawards)]
    print(f"2. supplier links (point-in-time): {len(links)} | events with suppliers: {links.event_id.nunique()} "
          f"| prime base >= ${config.PRIME_MIN_SUBAWARD_BASE_USD / 1e6:.0f}M & >= {config.PRIME_MIN_SUBAWARD_COUNT} "
          f"sub-awards: {links[base_ok].event_id.nunique()} events")
    links = links[base_ok]
    links["implied_usd"] = links.award_size_usd * links.link_weight

    mapper = Mapper()
    sup = match_suppliers(links.supplier_name, links.event_date, mapper)
    print(f"   supplier (name, date) pairs mapped: {len(sup)} | status: "
          + ", ".join(f"{k} {v}" for k, v in sup.status.value_counts().items()))
    sup = sup[sup.status == "ok"][["supplier_name", "event_date", "ticker", "cik", "exchange"]]
    links["event_date"] = pd.to_datetime(links.event_date)
    listed = links.merge(sup, on=["supplier_name", "event_date"])
    prime = match_suppliers(links.prime_parent_name, links.event_date, mapper)[["supplier_name", "event_date", "cik"]]
    prime = prime.rename(columns={"supplier_name": "prime_parent_name", "cik": "prime_cik"})
    listed = listed.merge(prime, on=["prime_parent_name", "event_date"], how="left").reset_index(drop=True)
    intra = [same_group(pc, sc, pu, su) for pc, sc, pu, su in
             zip(listed.prime_cik, listed.cik, listed.prime_parent_uei, listed.supplier_uei)]
    print(f"3. links to listed suppliers: {len(listed)} | intra-group dropped: {sum(intra)}")
    listed = listed[[not x for x in intra]].reset_index(drop=True)
    facts = build_facts_table(listed.cik.unique().tolist())
    listed["float_usd"] = asof_values(listed, "float", facts).where(lambda x: x > 0).values
    cand = listed[listed.implied_usd / listed.float_usd >= config.SHOCK_PREFILTER_FRACTION_OF_FLOAT].reset_index(drop=True)

    cand["shares"] = asof_values(cand, "shares", facts).values
    cand["shares_filed"] = asof_values(cand, "shares", facts, column="filed").values
    cand["close_usd"] = [close_at(t, pd.Timestamp(d)) for t, d in zip(cand.ticker, cand.event_date)]
    cand["mcap_usd"] = cand.close_usd * cand.shares
    cand["eligible"] = [supplier_eligible(m, c, x) for m, c, x in zip(cand.mcap_usd, cand.close_usd, cand.exchange)]
    print(f"   pass float pre-filter: {len(cand)} | eligible (mcap/price/exchange): {cand.eligible.sum()}")
    cand["shock"] = [shock_fraction(a, w, m) for a, w, m in zip(cand.award_size_usd, cand.link_weight, cand.mcap_usd)]
    events = cand[cand.eligible & cand.shock.map(is_event)]
    assert_point_in_time(events)  # SPEC criterion 2: raises on any look-ahead
    print(f"4. EVENTS (shock >= {config.SHOCK_MIN_FRACTION_OF_MCAP:.0%} of mcap): {len(events)} | suppliers: "
          f"{events.ticker.nunique()} | point-in-time assertion passed")
    events.to_parquet(config.TABLES_DIR / "events_listed_skeleton.parquet", index=False)
    cand.to_parquet(config.TABLES_DIR / "candidates_skeleton.parquet", index=False)

    load_prices(config.BENCHMARK_PRIMARY_TIINGO)
    plc = placebo_dates(sorted(events.ticker.unique()), "2015-01-01", "2016-12-31", events, rng)
    plc["car"] = [car(t, d, config.H1_WINDOW_DAYS) for t, d in zip(plc.ticker, plc.event_date)]
    plc = plc.dropna()
    lo, hi = bootstrap_ci(plc.car, plc.event_date, rng)
    print(f"5. PLACEBO CAR[+1,+{config.H1_WINDOW_DAYS}] vs {config.BENCHMARK_PRIMARY_TIINGO}: "
          f"mean {plc.car.mean():+.4f}, 95% CI [{lo:+.4f}, {hi:+.4f}], n={len(plc)}, suppliers={plc.ticker.nunique()}")

    # 6. shuffled-link placebo (SPEC criterion 4): real event dates, random eligible suppliers not linked to the prime
    pool = cand[["ticker", "cik"]].drop_duplicates("ticker")
    grid = pool.merge(pd.DataFrame({"event_date": pd.to_datetime(events.event_date.unique())}), how="cross")
    grid["close_usd"] = [close_at(t, d) for t, d in zip(grid.ticker, grid.event_date)]
    grid["shares"] = asof_values(grid, "shares", facts).values
    grid["exchange"] = [_exchange_at(mapper, t, d) for t, d in zip(grid.ticker, grid.event_date)]
    grid = grid[[supplier_eligible(c * sh if c and sh == sh else None, c, x)
                 for c, sh, x in zip(grid.close_usd, grid.shares, grid.exchange)]]
    linked = listed.groupby("event_id").ticker.apply(set).to_dict()
    shf = shuffle_links(events, linked, grid, rng, config.SHUFFLED_DRAWS_PER_EVENT)
    shf["car"] = [car(t, d, config.H1_WINDOW_DAYS) for t, d in zip(shf.ticker, shf.event_date)]
    shf = shf.dropna()
    lo, hi = bootstrap_ci(shf.car, shf.event_date, rng)
    print(f"6. SHUFFLED-LINK CAR[+1,+{config.H1_WINDOW_DAYS}] vs {config.BENCHMARK_PRIMARY_TIINGO}: "
          f"mean {shf.car.mean():+.4f}, 95% CI [{lo:+.4f}, {hi:+.4f}], n={len(shf)}, events={shf.event_id.nunique()}, "
          f"pool={pool.ticker.nunique()} tickers")
    print("   (real event returns are NOT computed until the Phase 2 gate passes)")


def _exchange_at(mapper: Mapper, ticker: str, date: pd.Timestamp) -> str | None:
    rows = [r for r in mapper.listings.get(ticker, []) if r.startDate <= date <= r.endDate]
    return max(rows, key=lambda r: r.endDate).exchange if rows else None

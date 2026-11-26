"""Phase 1 skeleton: Jan-Mar 2016 sample end to end, with the placebo as the 'method'."""
import numpy as np
import pandas as pd

from subchain import config
from subchain.announcements import load_announcements
from subchain.fundamentals import asof_values, build_facts_table
from subchain.links import supplier_links
from subchain.prices import load_prices
from subchain.primes import lookup_primes
from subchain.study import bootstrap_ci, car, market_cap_at, placebo_dates
from subchain.subawards import SUBAWARDS_PARQUET, build_subawards_table
from subchain.tickers import match_suppliers


def skeleton() -> None:
    rng = np.random.default_rng(config.RANDOM_SEED)
    if not SUBAWARDS_PARQUET.exists():
        build_subawards_table([2013, 2014, 2015, 2016])
    a = load_announcements()
    s = a[(a.announcement_date >= config.SKELETON_EVENT_START) & (a.announcement_date <= config.SKELETON_EVENT_END)].copy()
    s["piid"] = s.piids.str[0]
    primes = lookup_primes([p for ps in s.piids for p in ps])
    ev = s.merge(primes[["piid", "prime_uei", "prime_name_usas"]], on="piid", how="inner")
    ev["event_id"] = ev.article_id.astype(str) + "_" + ev.paragraph_index.astype(str)
    ev["event_date"] = ev.announcement_date
    print(f"1. awards in sample: {len(s)} | matched to a prime via PIID: {len(ev)}")

    links = supplier_links(ev).merge(ev[["event_id", "amount_usd", "prime_name_usas"]], on="event_id")
    links["implied_usd"] = links.amount_usd * links.link_weight
    print(f"2. supplier links (point-in-time): {len(links)} | events with suppliers: {links.event_id.nunique()}")

    listed = links.merge(match_suppliers(links.supplier_name)[["supplier_name", "ticker", "cik"]], on="supplier_name")
    facts = build_facts_table(listed.cik.unique().tolist())
    listed = listed.reset_index(drop=True)
    listed["float_usd"] = asof_values(listed, "float", facts).where(lambda x: x > 0).values
    cand = listed[listed.implied_usd / listed.float_usd >= config.SHOCK_PREFILTER_FRACTION_OF_FLOAT].reset_index(drop=True)
    print(f"3. links to listed suppliers: {len(listed)} | pass float pre-filter: {len(cand)}")

    cand["shares"] = asof_values(cand, "shares", facts).values
    cand["mcap_usd"] = [market_cap_at(t, pd.Timestamp(d), sh) for t, d, sh in zip(cand.ticker, cand.event_date, cand.shares)]
    events = cand[cand.implied_usd / cand.mcap_usd >= config.SHOCK_MIN_FRACTION_OF_MCAP]
    print(f"4. EVENTS (shock >= {config.SHOCK_MIN_FRACTION_OF_MCAP:.0%} of mcap): {len(events)} | suppliers: {events.ticker.nunique()}")
    events.to_parquet(config.TABLES_DIR / "events_listed_skeleton.parquet", index=False)

    load_prices(config.BENCHMARK_PRIMARY_TIINGO)
    plc = placebo_dates(sorted(events.ticker.unique()), "2015-01-01", "2016-12-31", events, rng)
    plc["car"] = [car(t, d, config.H1_WINDOW_DAYS) for t, d in zip(plc.ticker, plc.event_date)]
    plc = plc.dropna()
    lo, hi = bootstrap_ci(plc.car, plc.event_date, rng)
    print(f"5. PLACEBO CAR[+1,+{config.H1_WINDOW_DAYS}] vs {config.BENCHMARK_PRIMARY_TIINGO}: "
          f"mean {plc.car.mean():+.4f}, 95% CI [{lo:+.4f}, {hi:+.4f}], n={len(plc)}, suppliers={plc.ticker.nunique()}")
    print("   (real event returns are NOT computed in Phase 1 by design)")

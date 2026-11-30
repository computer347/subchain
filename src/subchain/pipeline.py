"""Study pipeline: announcements + sub-awards + prices -> point-in-time links -> events -> placebo checks.
Placebo only: real event returns are not computed until the Phase 2 gate passes.
Prices are read from cache only; missing ones are listed for `subchain prices` (rate-limited Tiingo fetch)."""
import numpy as np
import pandas as pd

from subchain import config, prices
from subchain.announcements import load_announcements
from subchain.checks import assert_not_test_set, assert_point_in_time
from subchain.fundamentals import asof_values, build_facts_table
from subchain.links import supplier_links
from subchain.primes import lookup_primes
from subchain.rules import award_size_usd, is_event, prime_base_ok, same_group, shock_fraction, supplier_eligible
from subchain.study import (adjust_car, car, close_at, decisive_ci, own_baseline, paired_effect, placebo_dates,
                            shuffle_links, split_draws)
from subchain.subawards import SUBAWARDS_PARQUET, build_subawards_table
from subchain.tickers import Mapper, match_suppliers


class MissingPrices(RuntimeError):
    pass


def award_events(start: str, end: str) -> tuple[pd.DataFrame, int]:
    """Announcement awards in [start, end] resolved to a prime and sized by the SPEC rule (IDVs etc. dropped)."""
    assert_not_test_set([end])
    a = load_announcements()
    s = a[(a.announcement_date >= start) & (a.announcement_date <= end)].copy()
    s["piid"] = s.piids.str[0]
    primes = lookup_primes([p for ps in s.piids for p in ps])
    ev = s.merge(primes[["piid", "prime_uei", "prime_name_usas", "award_key"]].drop_duplicates("piid"),
                 on="piid", how="inner")
    ev["event_id"] = (ev.article_id.astype(str) + "_" + ev.paragraph_index.astype(str) + "_"
                      + ev.segment_index.astype(str))
    ev["event_date"] = ev.announcement_date
    ev["award_size_usd"] = [award_size_usd(t, h, k, m) for t, h, k, m in
                            zip(ev.text, ev.amount_usd, ev.award_key, ev.is_multiple_award)]
    n_idv = int(ev.award_key.str.startswith("CONT_IDV_").sum())
    print(f"1. awards {start}..{end}: {len(s)} | prime via PIID: {len(ev)} | IDVs: {n_idv} "
          f"| award events (definitive, obligation > 0): {(ev.award_size_usd > 0).sum()}")
    return ev[ev.award_size_usd > 0], len(s)


def run_study(start: str, end: str, label: str, placebo_start: str, placebo_end: str) -> None:
    rng = np.random.default_rng(config.RANDOM_SEED)
    prices.OFFLINE = True
    if not SUBAWARDS_PARQUET.exists():
        build_subawards_table(config.SUBAWARD_FISCAL_YEARS)
    ev, _ = award_events(start, end)

    links = supplier_links(ev).merge(ev[["event_id", "award_size_usd", "prime_name_usas"]], on="event_id")
    base_ok = [prime_base_ok(b, n) for b, n in zip(links.prime_base_usd, links.prime_base_n_subawards)]
    print(f"2. supplier links (point-in-time): {len(links)} | events with suppliers: {links.event_id.nunique()} "
          f"| prime base >= ${config.PRIME_MIN_SUBAWARD_BASE_USD / 1e6:.0f}M & >= {config.PRIME_MIN_SUBAWARD_COUNT} "
          f"sub-awards: {links[base_ok].event_id.nunique()} events")
    links = links[base_ok].copy()
    links["implied_usd"] = links.award_size_usd * links.link_weight
    links["event_date"] = pd.to_datetime(links.event_date)

    mapper = Mapper()
    sup = match_suppliers(links.supplier_name, links.event_date, mapper)
    print(f"   supplier (name, date) pairs mapped: {len(sup)} | status: "
          + ", ".join(f"{k} {v}" for k, v in sup.status.value_counts().items()))
    sup = sup[sup.status == "ok"][["supplier_name", "event_date", "ticker", "cik", "exchange"]]
    listed = links.merge(sup, on=["supplier_name", "event_date"])
    prime = match_suppliers(listed.prime_parent_name, listed.event_date, mapper)[["supplier_name", "event_date", "cik"]]
    prime = prime.rename(columns={"supplier_name": "prime_parent_name", "cik": "prime_cik"})
    listed = listed.merge(prime, on=["prime_parent_name", "event_date"], how="left").reset_index(drop=True)
    intra = np.array([same_group(pc, sc, pu, su) for pc, sc, pu, su in
                      zip(listed.prime_cik, listed.cik, listed.prime_parent_uei, listed.supplier_uei)], dtype=bool)
    print(f"3. links to listed suppliers: {len(listed)} | intra-group dropped: {int(intra.sum())}")
    listed = listed[~intra].reset_index(drop=True)
    facts = build_facts_table(listed.cik.unique().tolist())
    listed["float_usd"] = asof_values(listed, "float", facts).where(lambda x: x > 0).values
    cand = listed[listed.implied_usd / listed.float_usd >= config.SHOCK_PREFILTER_FRACTION_OF_FLOAT].reset_index(drop=True)

    _require_prices(cand, mapper, label)
    unpriced = ~cand.ticker.map(prices.is_priceable)
    print(f"   pass float pre-filter: {len(cand)} links, {cand.ticker.nunique()} tickers "
          f"| no usable Tiingo prices (dropped): {int(unpriced.sum())} links, {cand[unpriced].ticker.nunique()} tickers")
    cand = cand[~unpriced].reset_index(drop=True)
    cand["shares"] = asof_values(cand, "shares", facts).values
    cand["shares_filed"] = asof_values(cand, "shares", facts, column="filed").values
    cand["close_usd"] = [close_at(t, pd.Timestamp(d)) for t, d in zip(cand.ticker, cand.event_date)]
    cand["mcap_usd"] = cand.close_usd * cand.shares
    cand["eligible"] = [supplier_eligible(m, c, x) for m, c, x in zip(cand.mcap_usd, cand.close_usd, cand.exchange)]
    print(f"   eligible (mcap/price/exchange): {int(cand.eligible.sum())}")
    cand["shock"] = [shock_fraction(a, w, m) for a, w, m in zip(cand.award_size_usd, cand.link_weight, cand.mcap_usd)]
    events = cand[cand.eligible & cand.shock.map(is_event)].sort_values(["event_id", "ticker"]).reset_index(drop=True)
    assert_point_in_time(events)  # SPEC criterion 2: raises on any look-ahead
    assert_not_test_set(events.event_date)
    print(f"4. EVENTS (shock >= {config.SHOCK_MIN_FRACTION_OF_MCAP:.0%} of mcap): {len(events)} rows, "
          f"{events.event_id.nunique()} awards, {events.ticker.nunique()} suppliers | point-in-time assertion passed")
    events.to_parquet(config.TABLES_DIR / f"events_{label}.parquet", index=False)
    cand.to_parquet(config.TABLES_DIR / f"candidates_{label}.parquet", index=False)

    cik_of = cand.drop_duplicates("ticker").set_index("ticker").cik.astype(int)
    eligible = _eligibility(cik_of, facts, mapper)  # one rule set for pool, baseline and placebo dates (SPEC)

    # shuffled-link pool (SPEC criterion 4): eligible suppliers on each real event date
    pool = cand[["ticker"]].drop_duplicates().sort_values("ticker")  # order-independent draws
    grid = pool.merge(pd.DataFrame({"event_date": pd.to_datetime(events.event_date.unique())}), how="cross")
    grid = grid[eligible(grid)].reset_index(drop=True)
    linked = listed.groupby("event_id").ticker.apply(set).to_dict()
    tickers = sorted(set(cand.ticker))  # baseline for every candidate: any of them can be a control
    W, K = config.H1_WINDOW_DAYS, config.SHUFFLED_DRAWS_PER_EVENT

    verdict = []
    for k, seed in enumerate(config.GATE_SEEDS):
        rng = np.random.default_rng(seed)
        # own-placebo baseline per supplier, from eligible random dates held out from the placebo test dates
        draws = placebo_dates(tickers, placebo_start, placebo_end, events, rng,
                              n=config.PLACEBO_DRAWS_PER_SUPPLIER + config.BASELINE_DRAWS_PER_SUPPLIER, eligible=eligible)
        test, base = split_draws(draws, config.PLACEBO_DRAWS_PER_SUPPLIER)
        base["car"] = _cars(base, W)
        baseline = own_baseline(base)
        print(f"\n== gate seed {seed} ({k + 1}/{len(config.GATE_SEEDS)}) ==\n"
              f"5. OWN-PLACEBO BASELINE: {len(baseline)} of {len(tickers)} suppliers (need >= "
              f"{config.BASELINE_MIN_USABLE_CARS} usable of {config.BASELINE_DRAWS_PER_SUPPLIER} eligible random dates; "
              f"dropped: {sorted(set(tickers) - set(baseline.index))}) | baseline CAR[+1,+{W}] median "
              f"{baseline.median():+.4f}, mean {baseline.mean():+.4f}")

        # 6. paired placebo (SPEC criterion 3): event suppliers on random eligible dates vs K other eligible suppliers
        plc = test[test.ticker.isin(set(events.ticker))].reset_index(drop=True)
        plc["event_id"] = "plc" + plc.index.astype(str)
        plc["car"] = _cars(plc, W)
        plc["adj"] = adjust_car(plc, baseline)
        pgrid = pool.merge(pd.DataFrame({"event_date": pd.to_datetime(plc.event_date.unique())}), how="cross")
        pgrid = pgrid[eligible(pgrid)].reset_index(drop=True)
        pctl = shuffle_links(plc[["event_id", "event_date"]], dict(zip(plc.event_id, plc.ticker.map(lambda t: {t}))),
                             pgrid, rng, K)
        pctl["car"] = _cars(pctl, W)
        pctl["adj"] = adjust_car(pctl, baseline)
        plc["paired"] = paired_effect(plc, pctl)
        line, ok_p = _ci_line("PAIRED", plc, "paired", rng)
        print(f"6. PLACEBO (random eligible held-out dates, same suppliers, {K} same-date controls each) "
              f"CAR[+1,+{W}]\n{line}, suppliers={plc.dropna(subset=['paired']).ticker.nunique()}\n"
              f"{_ci_line('unpaired adjusted (robustness)', plc, 'adj', rng)[0]}\n"
              f"{_ci_line(f'raw vs {config.BENCHMARK_PRIMARY_TIINGO} (robustness)', plc, 'car', rng)[0]}")

        # 7. shuffled-link (SPEC criterion 4): real event dates, random unlinked eligible suppliers = the control group
        shf = shuffle_links(events, linked, grid, rng, K)
        shf["car"] = _cars(shf, W)
        shf["adj"] = adjust_car(shf, baseline)
        print(f"7. SHUFFLED-LINK CONTROL GROUP (real dates, random unlinked eligible suppliers; reported, not a gate) "
              f"CAR[+1,+{W}], awards={shf.event_id.nunique()}, pool={pool.ticker.nunique()} tickers\n"
              f"{_ci_line('adjusted = period effect', shf, 'adj', rng)[0]}\n"
              f"{_ci_line(f'raw vs {config.BENCHMARK_PRIMARY_TIINGO}', shf, 'car', rng)[0]}")
        verdict.append((seed, ok_p))
        if k == 0:
            for name, df in (("placebo", plc), ("placebo_controls", pctl), ("shuffled", shf), ("baseline", base)):
                df.to_parquet(config.TABLES_DIR / f"{name}_{label}.parquet", index=False)  # first seed's draws, audit
    print("\n8. GATE (criterion 3: paired placebo CI covers 0 on every seed; wider of date/supplier clustering): "
          + " | ".join(f"seed {s}: {'ok' if p else 'FAIL'}" for s, p in verdict)
          + f" -> {'PASS' if all(p for _, p in verdict) else 'FAIL'}")
    print("   (real event returns are NOT computed until the Phase 2 gate passes)")


def _cars(df: pd.DataFrame, window: int) -> list:
    return [car(t, d, window) for t, d in zip(df.ticker, df.event_date)]


def _ci_line(label: str, df: pd.DataFrame, col: str, rng) -> tuple[str, bool]:
    """'   label: mean, 95% CI (wider of date/supplier clustering), n, dropped' and whether the CI covers 0."""
    a = df.dropna(subset=[col])
    lo, hi, by = decisive_ci(a[col], a.event_date, a.ticker, rng)
    return (f"   {label}: mean {a[col].mean():+.4f}, 95% CI [{lo:+.4f}, {hi:+.4f}] (by {by}), n={len(a)}, "
            f"dropped (no CAR/baseline/control): {len(df) - len(a)}"), bool(lo <= 0 <= hi)


def _eligibility(cik_of: pd.Series, facts: pd.DataFrame, mapper: Mapper):
    """f(DataFrame[ticker, event_date]) -> bool array: SPEC supplier eligibility as known on each date
    (unadjusted close within 7 days, shares filed before the date, exchange of the listing on that date)."""
    def f(df: pd.DataFrame) -> np.ndarray:
        q = df[["ticker", "event_date"]].reset_index(drop=True).copy()
        q["event_date"] = pd.to_datetime(q.event_date)
        q["cik"] = q.ticker.map(cik_of)
        close = pd.Series(np.nan, index=q.index)
        for t, g in q.groupby("ticker"):
            px = prices.load_prices(t)["close"]
            close[g.index] = px.reindex(g.event_date, method="ffill", tolerance=pd.Timedelta(days=7)).to_numpy()
        shares = asof_values(q, "shares", facts).to_numpy()
        exch = [_exchange_at(mapper, t, d) for t, d in zip(q.ticker, q.event_date)]
        mcap = close.to_numpy() * shares
        return np.array([supplier_eligible(m if m == m else None, c if c == c else None, x)
                         for m, c, x in zip(mcap, close.to_numpy(), exch)], dtype=bool)
    return f


def _require_prices(cand: pd.DataFrame, mapper: Mapper, label: str) -> None:
    """Write the tickers this run needs (with listing periods) and stop if any are not fetched yet."""
    rows = {}
    for t, cik in cand[["ticker", "cik"]].drop_duplicates().itertuples(index=False):
        iv = next((i for i in mapper.intervals(int(cik)) if i[0] == t), None)
        rows[t] = (iv[2].date(), iv[3].date()) if iv else ("", "")
    for b in (config.BENCHMARK_PRIMARY_TIINGO, config.BENCHMARK_ROBUSTNESS_TIINGO):
        rows.setdefault(b, ("", ""))
    need = pd.DataFrame([(t, s, e) for t, (s, e) in rows.items()], columns=["ticker", "listing_start", "listing_end"])
    need.to_csv(prices.needed_file(label), index=False)
    missing = [t for t in need.ticker if not prices.is_resolved(t)]
    if missing:
        raise MissingPrices(f"{len(missing)} of {len(need)} tickers have no cached Tiingo prices yet "
                            f"(list: {prices.needed_file(label)}). Run `uv run subchain prices` (rate-limited, "
                            f"resumable), then rerun.")


def _exchange_at(mapper: Mapper, ticker: str, date: pd.Timestamp) -> str | None:
    rows = [r for r in mapper.listings.get(ticker, []) if r.startDate <= date <= r.endDate]
    return max(rows, key=lambda r: r.endDate).exchange if rows else None


def skeleton() -> None:
    run_study(config.SKELETON_EVENT_START, config.SKELETON_EVENT_END, "skeleton", "2015-01-01", "2016-12-31")


def all_dev() -> None:
    """Explore + validation (FY2015-FY2023). The sealed test set is refused by assert_not_test_set."""
    run_study(config.EVENT_START_DATE, config.SPLIT_VALIDATION_END, "dev", config.EVENT_START_DATE,
              config.SPLIT_VALIDATION_END)

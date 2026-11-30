# SPEC: subchain

**Tier:** Tool — research Mike relies on for months and will show employers; not used by others, no money at stake.
**Question:** When a US defence prime contractor wins a contract, do its *listed suppliers* (identified from public sub-award data) earn abnormal returns afterwards — and do listed incumbents that *lose* a recompete underperform?
**Deadline:** none

Anything marked "(assumed)" is a guess not yet confirmed by Mike.

## Hypotheses
- **H1 — supplier spillover (long leg).** After a DoD award announcement to prime P, listed suppliers S linked to P (via sub-awards published *before* the event) show positive abnormal return over trading days [+1, +20], growing with the implied pass-through shock. Contradicted if CAR ≤ 0 or indistinguishable from placebo.
- **H2 — recompete loser (short leg).** When work previously held by listed incumbent I is re-awarded to a different firm, I shows negative abnormal return over [+1, +60]. Contradicted if CAR ≥ 0 or indistinguishable from placebo. Exact recompete-matching rule to be proposed in Phase 2 after inspecting real records, confirmed by Mike, and frozen before any H2 returns are looked at.

## Data (public only — no WRDS)
- **Prime award events:** DoD daily contract announcements (war.gov/News/Contracts, formerly defense.gov; ≥ $7.5M, ~5pm ET), harvested once via the built-in browser because scripted access is blocked (403). 2,993 posts, Oct 2014 – Nov 2026. Posts contain PIIDs → exact join to USAspending.
- **Supplier links + incumbents:** USAspending API v2 (prime contracts + FSRS sub-awards), no key. Sub-awards downloaded for action FY2011–FY2023 so FY2015 events get a full 36-month lookback; FY2024+ sub-awards are not needed before the final run.
- **Company → ticker:** date-aware. SEC bulk `cik-lookup-data.txt` + `submissions.zip` (former names, tickers per CIK) + Tiingo `supported_tickers.zip` (ticker, exchange, start/end dates); parent mapping where the sub-awardee is a subsidiary. A ticker maps to a company only within its active date range (guards against reuse: CUB, CR, TLS).
- **Prices + market caps:** source TBD (Q2 below). Benchmarks: ITA (US aerospace & defence ETF), IWM (small caps).
- **Period:** award events Oct 2014 – Sep 2025 (FY2015–FY2025); prices to Dec 2025 so the last events get full 60-day windows.
- **Split (by event date):** explore FY2015–FY2021 / validation FY2022–FY2023 / **test FY2024–FY2025 — not looked at until the end.**
- **Point-in-time rules:**
  - A sub-award is usable from the 1st day of the month after its FSRS *report* month (`SubAwardReportYear/Month`), never by its action date.
  - Supplier link weight uses sub-awards reported in the trailing 36 months before the event.
  - Market cap = price × shares outstanding from the most recent 10-Q/10-K filed *before* the event.
  - Delisted firms stay in the sample; delisting return taken from last traded price (assumed, no CRSP).

## Baseline
- Same supplier, random non-event dates (placebo): expected CAR ≈ 0.
- The prime P's own CAR on the same event (the "direct" effect; prior evidence says ≈ 0 after sector adjustment).
- Benchmark for abnormal return: ITA; robustness vs IWM.

## Award size
- Award size = the amount stated as "obligated at the time of award" when the post gives it; otherwise the headline amount for definitive contracts.
- IDVs and multiple-award contracts (ceilings) are excluded as events. "IDV" = the PIID resolves to a USAspending IDV award type (IDV_*), or the text says indefinite-delivery/indefinite-quantity, IDIQ, or a ceiling. All IDVs are excluded, even single-award ones that state an obligated-at-award amount. Task/delivery orders under an IDV are contracts and stay.
- Worked example: "$128,943,658 modification … $45,000,000 will be obligated at the time of award" → award size $45,000,000. "$12.7bn IDIQ, multiple-award" → not an event.

## Supplier eligibility (at event date)
- Market cap ≥ $50M and unadjusted close ≥ $2 on the last trading day ≤ event date.
- Common stock listed on NYSE, Nasdaq or NYSE American (tradeable by a Finland-resident retail investor via mainstream brokers); no OTC. Exchange taken from Tiingo's listing for the ticker's active date range, cross-checked against SEC cover-page `dei:SecurityExchangeName` from 2019 on. A firm that later fell to OTC may be misclassified (assumed; checked in the 50-match audit).
- No intra-group links: supplier and prime belong to the same listed company → dropped.
- Prime's trailing sub-award base (lookback window, usable before event) ≥ $10M across ≥ 5 sub-awards.

## Metric and decision rule
- **Metric:** mean *paired effect* over [+1, +20] (H1) and [+1, +60] (H2), entry at close of D+1 (D = announcement date, posted after close). CAR = sum of daily returns minus ITA daily returns. Adjusted CAR = event CAR − the same supplier's baseline, where baseline = mean CAR over the same window on 40 random trading days in the same split, not within 30 days of that supplier's events, on which the supplier met the event eligibility rules (mcap, price, exchange, as known on that date) (fewer than 10 usable baseline CARs → supplier dropped, counted). Baseline dates are separate from the placebo test dates. The baseline uses the supplier's returns across the whole split, including after the event: it measures whether the event window is abnormal for that stock, not a tradable return. **Paired effect** = the firm's adjusted CAR − the mean adjusted CAR of 20 random suppliers (from the same candidate pool) that were eligible on the same date and are not linked to the event's prime (for H2: not the incumbent or the winner); no eligible control → event dropped, counted. This removes period effects that lift all small defence suppliers (seen: events bunch after small-cap crashes). Raw CAR vs ITA, unpaired adjusted CAR, and a market model (alpha/beta on ITA, pre-event estimation) are reported as robustness.
- **Costs:** 20 bp round trip long; short 50 bp round trip + 5%/yr borrow (assumed for small caps).
- **Support:** net-of-cost mean paired effect > 0 (H1) / < 0 (H2) on validation, 95% bootstrap CI excluding 0 — computed twice, clustered by event date and clustered by supplier; the wider of the two decides, AND exceeds the placebo distribution's 95th percentile.
- **No effect:** CI includes 0 or within placebo range. **Opposite:** CI entirely on the wrong side.
- **Reported with:** n events, n distinct firms, CI, placebo percentile, all runs logged.

## Core loop
announcements + sub-awards + prices → point-in-time supplier links → events (shock = award × link weight ÷ supplier mcap ≥ 1%) → CARs vs ITA minus each supplier's own random-date baseline, minus same-date unlinked suppliers (paired effect) → table vs placebo & baseline

## Acceptance criteria (pipeline, not results)
1. `uv run subchain all` from a fresh clone (with the cached raw snapshot) reproduces the reported tables exactly.
2. Automated assertion: no event uses a sub-award whose report month is ≥ the event month, or a market cap from a filing after the event.
3. Paired placebo run (random eligible dates, same firms, held out from the baseline dates; each paired with 20 random other eligible suppliers on the same date) gives a paired-effect CI covering 0 — on each of 5 random seeds.
4. Shuffled-link run (real event dates, random unlinked eligible suppliers) is computed and reported with its adjusted CAR and CI; it is the control group of the paired effect, so it is a reported finding (period effect), not a pass/fail check.
5. Worked examples below pass as unit tests.
6. Manual audit of 50 random name→ticker matches: ≥ 95% correct, results recorded in PROGRESS.md.
7. Raw API pulls cached with retrieval timestamp; reruns don't refetch unless forced.
8. Every results run Mike or Claude looks at is appended to `RESULTS_LOG.md`.

## Worked examples
- **Link weight:** P published $1,000M of sub-awards in the trailing 36 months, $30M to S → w = 0.03.
- **Shock:** award to P = $500M → implied pass-through = 500 × 0.03 = $15M; S mcap = $300M → shock = 5.0% ≥ 1% → event. Same award, S mcap $3,000M → 0.5% → not an event.
- **Point-in-time:** sub-award reported in May 2021 → usable from 2021-06-01. Event on 2021-05-20 cannot use it; event on 2021-06-01 can.
- **CAR:** S returns +2.0%, −1.0%, +0.5%; ITA +1.0%, 0.0%, +0.5% → AR = +1.0, −1.0, 0.0 → CAR = 0.0%. Net long = 0.0% − 0.20% = −0.20%.
- **Adjusted CAR:** same event, S's baseline (mean CAR on its random non-event dates) = +0.5% → adjusted CAR = 0.0% − 0.5% = −0.5%; net long = −0.5% − 0.20% = −0.70%. S with only 8 usable baseline CARs → dropped, not adjusted by 0.
- **Paired effect:** S adjusted CAR −0.5% on event E; three unlinked eligible suppliers on E's date have adjusted CARs +0.3%, −0.1%, +0.4% → control mean +0.2% → paired effect = −0.5% − 0.2% = −0.7%; net long = −0.7% − 0.20% = −0.90%. Event with no eligible unlinked control → dropped, not paired against 0.
- **Timing:** announcement Tue 2023-03-07 (after close) → entry at close Wed 2023-03-08; [+1, +20] = the 20 trading days after that close.

## Constraints
- Sub-awards for DoD FY2015–2025: estimated millions of rows (unknown until pulled); announcements ~250/year × ~10 years.
- Runs on Mike's MacBook (Apple Silicon); full pipeline target < 30 min after raw data is cached.
- Public APIs only; polite rate limits; SEC requires a contact User-Agent.

## Out of scope (v1)
- Non-DoD agencies; Nordic/EU (TED, Hilma); SBIR/OTA early signals; revenue nowcasting; raw-material (commodity input) chain; intraday timing; "fade the gap" short on the prime itself; live trading.

## Stack & data sources
- Python 3.12 via uv (lockfile pinned); DuckDB over Parquet for storage; pandas for analysis (see DECISIONS.md).
- Config file: `src/subchain/config.py`; secrets/contact info in `.env` (git-ignored).
- Data/APIs: USAspending API v2, SEC EDGAR, defense.gov contract announcements, price source TBD (checked public-apis list: yes — SEC EDGAR listed; price candidates EODHD, Polygon, Alpha Vantage, FMP; no free API for DoD daily announcements).

## Variants (Phase 3, expectation written before running)
_(none yet)_

## Spec changes
Any change to hypothesis, metric, split, or inclusion rules after results were seen is marked "post hoc".
- 2026-11-26: spec drafted (not post hoc).
- 2026-11-26: added supplier eligibility rules (min mcap/price, NYSE/Nasdaq only, no intra-group, min sub-award base) after inspecting the skeleton *event list*; no real event returns computed (not post hoc). Confirmed by Mike.
- 2026-11-26: event source updated to war.gov browser harvest (data source only, not post hoc).
- 2026-11-26: award size = obligated-at-award, IDV/multiple-award ceilings excluded (Mike chose option 1); decided from the event list only, no real event returns seen (not post hoc).
- 2026-11-29: Phase 2 clarifications confirmed by Mike, no event returns seen (not post hoc): all IDVs excluded incl. single-award with stated obligation; exchange rule uses Tiingo listing + SEC dei cross-check (assumed); ticker mapping via SEC bulk files + Tiingo supported_tickers; sub-awards pulled for action FY2011–FY2023.
- 2026-11-29: eligible exchanges widened to include NYSE American (Tiingo `AMEX`/`NYSE MKT`); Cboe BZX and NYSE Arca excluded. Mike chose this; no event returns seen (not post hoc).
- 2026-11-30: **metric changed** from raw CAR vs ITA to own-placebo-adjusted CAR (event CAR − the supplier's mean CAR on 40 random non-event dates); criteria 3–4 now use the adjusted CAR, placebo test dates held out from baseline dates. Reason: first FY2015–23 dev run showed the random-date placebo at +0.84% CI [+0.29%, +1.42%] and shuffled-link +0.80% — suppliers drift up vs ITA regardless of events. Mike chose this option. **Decided after seeing placebo results; no real event returns seen.** Raw CAR and market model kept as robustness.
- 2026-11-30: (a) baseline and placebo dates restricted to dates on which the supplier met the event eligibility rules; (b) bootstrap CI computed clustered by date and by supplier, the wider decides; (c) gate criteria 3–4 must hold on each of 5 seeds. Reason: seed diagnostics showed one bad penny-period price series (CAPS) dominating baselines, 6.7% of baseline dates outside the eligible population, and date-only clustering too narrow (seed swings ≈ CI width). Mike approved. **Decided after seeing placebo results; no real event returns seen.**
- 2026-11-30: **metric changed** to the paired effect (adjusted CAR minus the mean adjusted CAR of 20 random unlinked eligible suppliers on the same date); criterion 3 = paired date placebo on 5 seeds; criterion 4 (shuffled-link) becomes the control group and a reported finding, not pass/fail. Reason: shuffled-link adjusted CAR +0.54…+1.07% on all 5 seeds, concentrated in FY2020/FY2023 — events bunch after small-cap crashes. Mike approved. **Decided after seeing placebo results; no real event returns seen.**

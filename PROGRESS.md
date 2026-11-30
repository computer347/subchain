# PROGRESS: subchain

**Tier:** Tool
**Phase:** 2 Harden
**Next step:** criterion 3 passes (paired placebo, 5 seeds). Remaining before any real event returns: the rest of the Phase 2 gate — ticker audit (Mike), D-005 pool (Mike), drawdown-matched control check, market-model robustness, review pass, explain-back. Task 6: propose H2 recompete-matching rule (needs a USAspending prime-contract pull → ask Mike first).

## How to run it
- Run: `uv run subchain skeleton` (Jan–Mar 2016) / `uv run subchain all` (FY2015–FY2023 explore+validation; test set refused) — placebos only; prices from cache
- Prices: `uv run subchain prices` fetches what the last run listed as needed (rate-limited, resumable)
- Test: `uv run pytest -q` (87 tests: sealed test-set guard, price coverage, shuffled-link placebo, SPEC worked examples, point-in-time, rules, parsing, ticker mapping, share counts)
- State check: `python3 tools/check_state.py`
- Try the core loop yourself: 1. `cd ~/subchain && uv sync` 2. `uv run subchain skeleton` → you should see steps 1–5 ending with a PLACEBO CAR line whose CI contains 0

## Open questions (Phase 0)
- Q1: Scraping defense.gov approved by Mike (2026-11-26) — BUT defense.gov/war.gov returns 403 Access Denied to any scripted client (checked 2026-11-26, cloud and Mac VM). Not circumventing. Event-clock alternative pending Mike's decision.
- Q2: Stooq chosen (Mike, 2026-11-26) — BUT Stooq CSV now returns a proof-of-work bot challenge instead of data (checked 2026-11-26 on ITA, AJRD, KAMN, CUB, MAXR). Not circumventing. Mike passed the Stooq check in the browser, but CSV downloads still return 'Access denied' (2026-11-26). Decision: Tiingo End-of-Day API (free Starter) is the sole price source; Mike adds TIINGO_API_KEY to .env.
- Q3: SEC User-Agent email: Mike sets SEC_USER_AGENT in .env himself (privacy guard blocks Claude writing it). SEC returns 403 without it (checked).

## Assumptions
- Event clock = DoD daily posts harvested from war.gov via built-in browser (scripted access 403s; Mike chose browser, 2026-11-26). Posts contain contract PIIDs → exact join to USAspending — checked on sample
- Sub-award report month (`subaward_sam_report_year/month`) = month the report became public — assumed. Checked 2026-11-26: Jan-2016 sub-awards were reported across 2016 (≈40%) to 2021+, so action-date links WOULD leak; report-month rule is essential. Checked 2026-11-29: report_last_modified is never before the report month (0 of 491,883 rows).
- Sub-award data usable from FY2015 — assumed
- Recipient UEIs often null in sub-awards, so name matching is required — checked (API sample 2026-11-26: UEI null on both rows)
- Short costs 50 bp + 5%/yr borrow — assumed
- Delisting return = last traded price — assumed (no CRSP)
- Exchange = Tiingo's label for the listing period, which is the *current/last* exchange, not history (seen: HON shows NASDAQ in 2016; moved 2021) — assumed, Mike accepted 2026-11-29
- IDV = USAspending award key prefix CONT_IDV_ for the announcement's first PIID — checked: 330/682 skeleton awards
- Ticker reuse is real: CUB now = Lionheart Holdings (2024 SPAC), Cubic's history not under CUB — checked 2026-11-26. Company→ticker mapping must be date-aware (Tiingo supported_tickers has start/end dates). SEC company_tickers.json lists only current filers → not enough alone for delisted firms.
- Python 3.12 via uv — asked (Mike, 2026-11-26)
- Scope FY2015–2025, both H1 and H2, Tool tier — asked (Mike, 2026-11-26)

## Core gate

### All tiers
- [ ] Every acceptance criterion has a passing check —
- [ ] Core loop works from a fresh start (fresh clone/install or cleared data) —
- [ ] No known bugs in the core loop —
- [ ] No failure on the core loop is silent —
- [ ] Stubs and fake data: none left in the core loop —
- [ ] No secrets in code or git history —
- [ ] Significant choices recorded; no risky assumption left unconfirmed —
- [ ] Explain-back done and the user understood it —
- [ ] User has done the core loop themselves and confirmed it —

### Tool and Product
- [ ] Automated tests derived from the spec cover every criterion and business-rule example —
- [ ] Combined edge cases listed and tested —
- [ ] Break-it pass done; every failure shows a visible error —
- [ ] Usability pass done: a newcomer could complete the core loop without being told how —
- [ ] Review checklist passed (`references/review-checklist.md`), including security and data safety —
- [ ] README setup works when followed literally from a fresh clone —
- [ ] `DEPENDENCIES.md` matches the code; no unlisted hardcoded paths —
- [ ] Core logic with calculations or rules: property tests, and a mutation check with no important surviving mutants —

### Study-specific (from research rules)
- [x] Point-in-time assertion test passes (criterion 2) — tests/test_spec_examples.py (3 assertion tests + usable_from, 36-month window); pipeline calls assert_point_in_time on every event set; injected 1-month look-ahead → PointInTimeViolation (2026-11-29)
- [x] Placebo and shuffled-link runs show no effect — criterion 3 (paired placebo, SPEC metric) covers 0 on all 5 seeds: means −0.08%…+0.23%, widest CI [−0.74%, +0.96%], `uv run subchain all` step 8 PASS (2026-11-30). Criterion 4 now reported, not pass/fail (SPEC 2026-11-30): shuffled-link period effect +0.55…+1.11%
- [ ] Test set (FY2024–25) untouched until final run —

## Works (with evidence)
- Tiingo prices for all 167 needed tickers resolved (128 fetched ok this round, CIR = CIRCOR has no Tiingo rows → unavailable, dropped); `uv run subchain all` runs end to end: 610 event rows, 437 awards, 79 suppliers, point-in-time assertion passed, test set refused — 2026-11-30
- Sub-awards FY2011–FY2023 downloaded (13 bulk files, 1,896,467 raw rows); re-reported actions de-duplicated (D-006) → 1,218,189 rows, positive $ 1,260.5B = 1,799.8B − 539.3B repeat copies exactly; usable_from never null and always after the report month — 2026-11-30
- `uv run subchain all` (FY2015–23, test set refused) runs to the price step: 31,367 awards → 29,533 via PIID → 12,270 IDVs → 16,137 award events → 8,129 with prime base ≥ $10M/≥5 → 268,416 listed links (3,459 intra-group dropped) → 167 tickers needed, 129 not cached → MissingPrices as designed — 2026-11-30
- Sub-award row count reconciled: proper CSV parse = 491,883 records = Parquet rows (FY2013 106,187; FY2014 133,558; FY2015 119,223; FY2016 132,915); the 618k `wc -l` figure was multi-line text fields — 2026-11-29
- H2 groundwork: announcement text names the predecessor contract in only 5 of 31,367 FY2015–23 awards ('follow-on' 247, mostly SBIR follow-ons; 'recompete' 3; 'incumbent' 7) → H2 matching must come from USAspending contract records — 2026-11-29
- Task 4 shuffled-link placebo (study.shuffle_links, pipeline step 6): 3 tests red → green (69/69); skeleton: mean +0.87%, CI [−2.12%, +3.32%], n=200 (10 event rows × 20 draws, 5 award events, pool 20 tickers) — covers 0 but tiny sample; real check after task 5 — 2026-11-29
- Task 3: SPEC worked examples (link weight, shock, point-in-time, CAR + net-of-cost, timing) and criterion-2 assertion as tests in tests/test_spec_examples.py — all 11 shown failing individually (NotImplementedError stubs), then 66/66 pass; skeleton unchanged (10 events) with assertion passing; mutation check: 1-month look-ahead in links.py → pipeline aborts with PointInTimeViolation — 2026-11-29
- Task 2 date-aware ticker mapping (`tickers.Mapper`): known traps pass as tests — Cubic 2016 → CUB flagged unpriceable (reused by Lionheart), Crane 2016 → CXT / 2024 → CR, Telos not listed before Nov 2020, Harris → LHX, Orbital ATK → OA, Rockwell Collins → COL, Esterline → ESL; 55/55 tests — 2026-11-29
- Mapper on 24,705 real supplier names (FY2013–16 sub-awards): 625 ok, 449 no ticker at date, 88 name not valid at date, 12 ambiguous, 3 unpriceable, rest no SEC match (private); 50 random matches written to audits/ticker_audit_2026-11-29.csv — awaiting Mike's audit — 2026-11-29
- Skeleton with mapper: 2,892 listed links (was 2,045 with SEC-current stub), delisted suppliers now included (AJRD, ESL, EGL, KAMN), MOG-A/SPR market caps fixed → 18 eligible candidates, 10 events; placebo n=200 CI [−1.81%, +0.89%] — 2026-11-29
- Task 1 rules in `rules.py`, wired into `subchain skeleton`: `uv run pytest -q` → 39 passed (each new test seen failing first); skeleton Jan–Mar 2016 → 682 PIID-matched awards, 330 IDVs dropped, 335 award events, 137 with prime base ≥ $10M/≥5 sub-awards, 47 intra-group links dropped, 14 candidates → 6 eligible (AIRI mcap $46M, NSYS $11M, ORBT OTC correctly out) → 1 event; placebo n=20 CI [−6.0%, +5.1%] — 2026-11-29
- Obligation parser on all 41,000 awards: phrase found in ≈28,300 paragraphs, amount parsed for every one; 81 rows (0.2%) obligated > 1.5× headline, mostly real (definitizations, FMS partner funds), a few source typos ('$70,752,0768') — 2026-11-29
- Announcement parser fixes: merged multi-award paragraphs split (+771 awards, worst FY2017), 'is being issued' awards captured (+55), 67 CORRECTION notes no longer parsed as awards → 41,000 rows — 2026-11-29
- Phase 1 exit: Mike ran `uv run subchain skeleton` on his Mac → identical output to VM (placebo −0.0023, CI [−0.0122, +0.0078], n=360) — 2026-11-26
- Core loop end to end on Jan–Mar 2016: `uv run subchain skeleton` → 719 awards, 682 primes via PIID, 30,312 point-in-time links, 26 events (18 suppliers), placebo CAR −0.23% CI [−1.22%, +0.78%] n=360; rerun identical (seeded) — 2026-11-26 (VM)
- war.gov harvest complete: 2,993 daily posts FY2015–FY2027 in data/raw/war_contracts_FY*.jsonl (counts match browser per FY); 13 div-layout posts re-extracted; 2018-11-23 = 'no contract awards' — 2026-11-26
- Announcement parse: 40,254 award rows, 97.7% with PIID, 99.9% with amount, stable by FY → data/tables/announcements.parquet — 2026-11-26
- Sub-awards FY2013–FY2016 downloaded and normalised: 491,883 rows → data/tables/subawards.parquet in 0.9 s; usable_from never null — 2026-11-26
- Tiingo EOD has delisted tickers: AJRD (to 2023-07-27), KAMN (to 2024-04-19), MAXR (to 2023-05-08) return 2016 prices; ITA ok — 2026-11-26
- SEC company_tickers.json reachable with Mike's User-Agent (10,400 rows) — 2026-11-26
- USAspending bulk sub-award download works: DoD Jan-2016 = 11,299 rows, 118 cols incl. sub-awardee UEI + parent name, report year/month — 2026-11-26
- war.gov archive reachable in built-in browser back to before Oct 2014 (index page 270 = Dec 2015) — 2026-11-26
- USAspending sub-award search API reachable without key — POST /api/v2/search/spending_by_award/ (subawards=true) returned rows, 2026-11-26

## Unverified
- (none yet)

## Known bugs
- Tiingo has bad series: CAPS jumps $0.013 → $14.50 on 2019-09-19 (600 shares); ZWS adjClose +113% while close −49% on 2021-10-05 (spin-off adjustment). 47 daily |moves| > 100% across cached tickers; no price sanity screen yet.
- SEC companyfacts fetch has no retry on ReadTimeout: first `subchain all` died once; rerun resumed from cache. Add backoff like primes._search if it recurs.
- Exchange = Tiingo's current label: Owens & Minor (NYSE in 2019) now shows OTCMKTS → would be wrongly ineligible for 2019 events (found in audit pre-check). SEC dei:SecurityExchangeName cross-check for 2019+ not built yet.
- Sub-award parent names are often stale (e.g. 'L-3 Communications Holdings' on 2023 reports, 'Raytheon Company' after the 2020 merger) → those links resolve to a delisted company and drop out. Limitation, not fixed.
- Suffix stripping (GROUP/HOLDING/LIMITED) can merge distinct firms (pre-check suspects: Black Diamond Group Ltd → Clarus; HEICO Holding → HEICO Corp). Fix only after Mike's audit, then audit a fresh sample.
- One SEC share fact is absurd (1.4e17); no sanity check on shares yet.
- ~81 awards have obligated > 1.5× headline; a few are source typos that inflate award size (e.g. 10×). Not capped (no spec rule); review in event-list inspection.

## To check in Phase 2
- Drawdown selection: shock = $ ÷ mcap, so a supplier qualifies more easily right after its OWN price fell → bounce-back could look like an effect. Check before the final run: controls matched on trailing 60-day return (and size) as well as date; compare paired effect on placebo dates conditional on a recent drawdown.
- Market-model robustness (alpha/beta on ITA, pre-event estimation) promised in SPEC: not built yet.
- Event list inspection (no event returns looked at) shows: $12.7bn IDV ceiling driving 83% 'shock' (MTSI); $0.8M OTC nano-cap (OPXS); intra-group link (LMT supplier to LM unit); weight 1.0 from thin sub-award base (PLXS) → event-definition rules proposed to Mike
- Telos (TLS) matched in 2016 though private until 2020 → now dropped by 'must trade around event date' check; date-aware mapping still needed
- 'competed' flag unknown for 62% of rows (wording varies) — refine phrases or take from USAspending extent_competed
- Awardee text is free text ('The Boeing Co., Defense, St. Louis, Missouri') — identify primes via PIID→USAspending UEI, not by name
- 40% of sub-award rows lack a parent name → name matching needed
- Parent names look like *current* ownership (e.g. 'RTX CORPORATION' on 2013–16 rows, before RTX existed) → point-in-time leak risk for parent→ticker mapping

## Stubs / fakes

## Overrides
- (none)

## Log (ten most recent; git has the rest)
- 2026-11-30: metric → paired effect (Mike; SPEC); 2 tests red → green; paired placebo covers 0 on all 5 seeds → criterion 3 PASS; shuffled-link reported as period effect (+0.55…+1.11%)
- 2026-11-30: eligible-date baseline/placebo, wider of date/supplier CI, 5 gate seeds (Mike; SPEC); 5 tests red → green; seeds now stable; shuffled-link fails on all 5 (calendar effect) → calendar-matched metric proposed
- 2026-11-30: metric → own-placebo-adjusted CAR (Mike; SPEC change, after placebo results, no event returns); 3 tests red → green; date placebo passes, shuffled-link fails and seeds unstable → 2 more spec changes proposed
- 2026-11-30: prices complete; first full dev run (placebos only): placebo CIs exclude 0 (+0.8%/20d drift vs ITA) → criterion 3 fails; metric change proposed to Mike
- 2026-11-30: price fetch died on a DNS failure after 13 tickers (network blip); fetch now retries network errors with backoff up to ~1 h (2 tests red → green), restarted
- 2026-11-30: sub-awards FY2011–23 in; re-reported sub-award actions counted once (D-006, test red → green); `subchain all` lists 167 tickers; Tiingo fetch started
- 2026-11-29: task 5 started — run_study/`subchain all`, sealed test-set guard, cache-only prices + rate-limited `subchain prices` with coverage check; sub-award downloads running
- 2026-11-29: task 4 — shuffled-link placebo (pool = suppliers passing the float pre-filter somewhere in the sample); in-memory price cache
- 2026-11-29: task 3 — worked-example + point-in-time tests (red first), checks.assert_point_in_time wired into pipeline, pure CAR/timing/shock helpers
- 2026-11-29: task 2 — SEC bulk (cik-lookup, submissions.zip) + Tiingo supported_tickers; date-aware Mapper replaces stub; dual-class share fallback; 50-match audit sheet

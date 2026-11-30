# DECISIONS: subchain

One entry per significant choice. Newest first.

## D-006: Count each re-reported sub-award action once, from its first report (2026-11-30)
- **Choice:** in the sub-award table, rows with the same prime award key, sub-award number, action date, amount and sub-awardee UEI are one action; keep the row with the earliest report month (usable_from).
- **Default I almost used:** keep every row (one row per FSRS report id), as the FY2013–16 table did.
- **Options considered:** A — keep all rows / B — dedupe, earliest report (chosen) / C — dedupe, latest report (latest corrections, but later usable_from and loses the first public date).
- **Constraints that decided it:** link weight = share of sub-award dollars (SPEC); FSRS re-submits the same action under new report ids. Checked: FY2021 file has 53k of 199k rows repeating an earlier row, mostly with a later last-modified date. Across FY2011–23: 678k repeat rows, $539B of $1,800B positive dollars. Keeping them double-counts suppliers whose primes re-file.
- **Assumptions:** an identical (award, number, date, amount, UEI) row is a re-submission, not a second real payment of the same amount on the same day — assumed; genuine same-day duplicates would be undercounted.
- **Why:** B counts dollars once and stays point-in-time (the earliest report is when the action first became public).
- **Reversal trigger:** evidence that identical rows are distinct real actions (e.g. different subaward descriptions on many of them; 9.5k of the 53k FY2021 repeats have a different description).
- **Status:** active — not a spec change (data cleaning); changes skeleton links, rerun logged in RESULTS_LOG once prices are in.

## D-005: Shuffled-link placebo pool (2026-11-29)
- **Choice:** each real event row keeps its date; supplier replaced by SHUFFLED_DRAWS_PER_EVENT random draws (with replacement) from tickers that pass the float pre-filter at some event in the sample, are eligible (mcap/price/exchange) on that date, and are not linked to that event's prime.
- **Default I almost used:** all listed suppliers in the links.
- **Options considered:** A — all listed suppliers (hundreds of extra Tiingo price fetches at ~50/h) / B — pre-filter-passing suppliers (prices already fetched; defence-sector-matched) / C — whole market (not sector-matched; ITA benchmark mismatch).
- **Constraints that decided it:** Tiingo rate limit; placebo should match the treated population.
- **Assumptions:** B's pool is large enough on the full sample (20 tickers on the 3-month skeleton) — check after task 5.
- **Why:** same population as real events, no extra API cost.
- **Reversal trigger:** Mike prefers A, or pool < ~50 tickers on the full sample.
- **Status:** active — to confirm with Mike

## D-004: Date-aware company → ticker mapping (2026-11-29)
- **Choice:** normalised exact name match against SEC current + former names (former names valid from first use to 5 y after rename) → CIK → SEC current ticker whose Tiingo listing is still active, else historical ticker from periodic-report file-name prefixes ('cub-20200930x10k.htm') verified against a Tiingo listing ending near the last 10-K/10-Q. Ticker valid only inside that listing period; a delisted ticker later reused is flagged unpriceable.
- **Default I almost used:** SEC company_tickers.json + fuzzy matching.
- **Options considered:** A — SEC current list (misses delisted, reuse errors) / B — Tiingo search API (doesn't return delisted firms, rate-limited; checked) / C — SEC bulk + Tiingo supported_tickers (no per-name API calls) / D — fuzzy matching (more recall, unauditable false positives).
- **Constraints that decided it:** Tiingo ~50 req/h; reuse traps named in SPEC; criterion 6 audit.
- **Assumptions:** Tiingo files a company's full history under its current ticker (checked: CXT from 1984, LHX 1981, RTX 1970); file-name prefixes are tickers for most filers (checked on 6 delisted firms).
- **Why:** C resolves renames, delistings and reuse offline and every match is explainable for audit.
- **Reversal trigger:** audit < 95% after fixes, or many material suppliers unmatched.
- **Status:** active

## D-003: IDV detection and obligation parsing (2026-11-29)
- **Choice:** IDV = USAspending award key `CONT_IDV_*` of the announcement's first PIID; unresolved PIID = not an event. Obligated-at-award = dollar figures introduced by "amount of" in the sentence before "obligated at (the) time of award / on this award"; a stated total wins; "no funds" = 0.
- **Default I almost used:** text matching "indefinite-delivery" for IDVs.
- **Options considered:** A — text keywords (wrongly drops task orders "under a previously awarded IDIQ") / B — PIID 9th character D (from memory of DFARS, unverified) / C — USAspending award type (authoritative, already fetched).
- **Constraints that decided it:** task orders must stay (SPEC); no extra API calls.
- **Assumptions:** first PIID in the paragraph is the awarded instrument — checked on regression examples.
- **Why:** C is authoritative and free; the 'amount of' anchor keeps contract values and run-on headlines out (regression tests).
- **Reversal trigger:** event-list inspection shows orders misclassified as IDVs.
- **Status:** active

## D-002: Storage = Parquet files queried with DuckDB (2026-11-26)
- **Choice:** raw API pulls cached as JSON → normalised Parquet in `data/`; DuckDB for joins (point-in-time link building).
- **Default I almost used:** pandas + CSV.
- **Options considered:** A — CSV + pandas (simple; slow and memory-heavy at millions of sub-award rows, loses dtypes) / B — Parquet + DuckDB (fast columnar joins, single file, no server) / C — Postgres (overkill, needs a server).
- **Constraints that decided it:** millions of sub-award rows, single user on a laptop, rerun < 30 min.
- **Assumptions:** sub-award volume fits on local disk (< 10 GB) — safe.
- **Why:** B handles as-of joins on millions of rows on a laptop with no service to run.
- **Reversal trigger:** data > 50 GB or need for concurrent writers.
- **Status:** active

## D-001: Stack = Python 3.12, uv, pandas for stats (2026-11-26)
- **Choice:** Python 3.12, uv-managed with `uv.lock`; pandas/numpy/scipy for event study; httpx for API calls; pytest.
- **Default I almost used:** same — Mike's chosen environment.
- **Options considered:** A — uv (lockfile, reproducible) / B — venv+pip / C — conda.
- **Constraints that decided it:** reproducible from fresh clone (criterion 1); Mike asked for uv.
- **Assumptions:** uv available on Mike's Mac — known (uv present in session VM; confirm on Mac).
- **Why:** Mike's choice; lockfile satisfies reproducibility.
- **Reversal trigger:** none expected.
- **Status:** active

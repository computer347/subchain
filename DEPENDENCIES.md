# DEPENDENCIES: subchain

Updated: 2026-11-26. Update in the same change as any structural edit.

## Module map
| File / module | Purpose | Depends on | Used by |
|---|---|---|---|
| src/subchain/config.py | all tunable values (planned) | — | everything |

## Data flow (core loop)
defense.gov announcements + USAspending sub-awards + prices → point-in-time links → events → CARs → results table

## Paths
| Path | Used in | In config? | Why hardcoded (if so) |
|---|---|---|---|
| data/ | all fetchers (planned) | yes (DATA_DIR) | — |

## Environment variables
| Name | Used in | Required? | Example |
|---|---|---|---|
| SEC_USER_AGENT | EDGAR fetcher (planned) | yes | "subchain research <email>" |

## External services & APIs
| Service | Used in | Auth | Failure behaviour shown to user |
|---|---|---|---|
| USAspending API v2 | fetch (planned) | none | raise with endpoint + status |
| SEC EDGAR | fetch (planned) | User-Agent | raise with endpoint + status |
| defense.gov contracts | fetch (planned, pending Q1) | none | raise |
| price source | fetch (pending Q2) | TBD | raise |

## Data stores
| DB / file / bucket | Tables / keys | Read by | Written by |
|---|---|---|---|
| data/raw/ | cached API responses | normalisers | fetchers |
| data/*.parquet | normalised tables | DuckDB queries | normalisers |

## Module map (update 2026-11-26)
| File / module | Purpose | Depends on | Used by |
|---|---|---|---|
| src/subchain/config.py | all tunable values | — | everything |
| src/subchain/announcements.py | parse harvested war.gov posts → award rows | config, pandas | (pipeline, Phase 1) |
| src/subchain/usaspending.py | bulk-download DoD sub-awards per FY | config, httpx | (pipeline, Phase 1) |

Note: uv venv lives outside the repo in the Claude VM (`UV_PROJECT_ENVIRONMENT=$HOME/.venvs/subchain`); on the Mac, plain `uv sync` creates `.venv/`.
| src/subchain/prices.py | Tiingo EOD prices, cached per ticker | config, httpx, dotenv | (pipeline) |
| src/subchain/subawards.py | sub-award CSV → data/tables/subawards.parquet with usable_from; re-reported actions counted once (D-006) | config, duckdb, usaspending | (pipeline) |

Env var added: TIINGO_API_KEY (prices.py, required).
External: Tiingo EOD API (token auth; raises with HTTP status). war.gov harvested via built-in browser (no script access; 403).
| src/subchain/primes.py | PIID → prime UEI via USAspending award search (cached) | config, httpx | pipeline |
| src/subchain/links.py | point-in-time supplier link weights (DuckDB) | config, subawards | pipeline |
| src/subchain/tickers.py | supplier name → ticker (STUB: SEC current list) | config, httpx, dotenv | pipeline |
| src/subchain/fundamentals.py | SEC company facts → shares/float as-of filing date | config, httpx | pipeline |
| src/subchain/study.py | market cap, CAR, eligible placebo/baseline dates, own baseline, paired effect, date/supplier-clustered bootstrap | config, prices | pipeline |
| src/subchain/pipeline.py | study orchestration; 5-seed gate (paired placebo); writes events_/candidates_/placebo_/placebo_controls_/shuffled_/baseline_{label}.parquet | all above | `subchain skeleton`, `subchain all` |

Data flow (Phase 1): data/raw/war_contracts_FY*.jsonl → announcements → primes (USAspending) → links (data/tables/subawards.parquet) → tickers (SEC) → shares/float (SEC company facts) → market cap + CAR (Tiingo) → placebo table

## Update 2026-11-29
| src/subchain/rules.py | SPEC award-size, IDV, eligibility, prime-base, intra-group rules (pure) | config | pipeline, tests |
- announcements.py now splits merged multi-award paragraphs (`split_awards`), drops CORRECTION notes; rows carry `segment_index`; event_id = article_paragraph_segment.
- links.py returns prime_parent_uei/name, n_subawards, prime_base_usd, prime_base_n_subawards.
- tickers.py reads data/raw/tiingo/meta/supported_tickers.csv (+ .retrieved_utc), exchange_on().
- New table: data/tables/candidates_skeleton.parquet (pre-shock candidates with eligibility fields).
- Tests: tests/test_rules.py, tests/test_announcements.py (`uv run pytest -q`).

## Update 2026-11-29 (task 2)
| src/subchain/secbulk.py | SEC submissions.zip → sec_entities.parquet / sec_names.parquet (resumable chunks) | config | tickers |
| src/subchain/tickers.py | `Mapper`: name+date → CIK → ticker/exchange/status (replaces SEC-current stub) | config, secbulk tables, Tiingo supported_tickers | pipeline, tests |
- New raw files (one-time, timestamped): data/raw/sec/bulk/cik-lookup-data.txt, submissions.zip (1.58 GB); data/raw/tiingo/meta/supported_tickers.csv.
- New tables: data/tables/sec_entities.parquet, sec_names.parquet, sec_entities_parts/ (build cache).
- fundamentals.shares_series: dei shares, gaps filled from us-gaap weighted-average basic shares.
- Config keys added: TICKER_ACTIVE_SLACK_DAYS, DELISTED_END_BEFORE/AFTER_LAST_FILING_DAYS, FORMER_NAME_STALE_YEARS.
- audits/ticker_audit_2026-11-29.csv: 50 random matches for Mike's manual audit (criterion 6).

## Update 2026-11-29 (task 3)
| src/subchain/checks.py | assert_point_in_time (criterion 2) | pandas | pipeline, tests |
- rules.shock_fraction/is_event; study.car_from_returns/net_long/holding_days (car() uses them); subawards.usable_from; build_subawards_table(csv_files=); supplier_links(subawards_path=) returns max_usable_from; asof_values(column='filed').

## Update 2026-11-29 (task 4)
- study.shuffle_links; pipeline step 6 (shuffled-link placebo); prices.load_prices is lru_cached; config SHUFFLED_DRAWS_PER_EVENT.

## Update 2026-11-29 (task 5, part 1)
- pipeline.run_study(start, end, label, placebo window); CLI `skeleton`, `all`, `prices` (src/subchain/__init__.py).
- prices: OFFLINE cache-only mode for study runs; fetch_needed() reads data/tables/needed_tickers_<label>.csv; writes <TICKER>.unavailable / .mismatch.csv; request counts in data/raw/tiingo/request_log.json.
- checks.assert_not_test_set (events after SPLIT_VALIDATION_END refused unless final_run).
- tools/fetch_subawards.py drives usaspending.step_subawards_fy; logs/ (git-ignored).
- Config: SUBAWARD_FISCAL_YEARS, TIINGO_MAX_REQUESTS_PER_HOUR/_PER_DAY, PRICE_COVERAGE_SLACK_DAYS.

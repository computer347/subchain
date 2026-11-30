"""Every tunable value, path and limit for subchain. Edit here, nowhere else."""
from pathlib import Path

# --- paths ---
ROOT_DIR = Path(__file__).resolve().parents[2]          # repo root
DATA_DIR = ROOT_DIR / "data"                             # all data (git-ignored)
RAW_DIR = DATA_DIR / "raw"                               # untouched downloads / API caches
ANNOUNCEMENTS_RAW_GLOB = "war_contracts_FY*.jsonl"       # browser-harvested DoD daily posts
TABLES_DIR = DATA_DIR / "tables"                         # normalised parquet tables

# --- study period and split (SPEC.md "Data") ---
EVENT_START_DATE = "2014-10-01"                          # first event date (FY2015)
EVENT_END_DATE = "2025-09-30"                            # last event date (FY2025)
SPLIT_EXPLORE_END = "2021-09-30"                         # FY2015-FY2021 explore
SPLIT_VALIDATION_END = "2023-09-30"                      # FY2022-FY2023 validation; after = TEST (do not touch)

# --- event definition ---
ANNOUNCEMENT_MIN_USD = 7_500_000                         # DoD announcement threshold
SHOCK_MIN_FRACTION_OF_MCAP = 0.01                        # implied pass-through / supplier mcap
LINK_LOOKBACK_MONTHS = 36                                # trailing window for supplier link weights

# --- return windows (trading days after entry close at D+1) ---
H1_WINDOW_DAYS = 20
H2_WINDOW_DAYS = 60
ENTRY_LAG_DAYS = 1                                       # entry at close of D+1

# --- costs ---
LONG_ROUND_TRIP_COST_BP = 20
SHORT_ROUND_TRIP_COST_BP = 50
SHORT_BORROW_ANNUAL_PCT = 5.0

# --- benchmarks ---
BENCHMARK_PRIMARY_TIINGO = "ITA"                          # Tiingo symbol for the primary benchmark
BENCHMARK_ROBUSTNESS_TIINGO = "IWM"

# --- external APIs ---
USASPENDING_BASE_URL = "https://api.usaspending.gov/api/v2"
STOOQ_DAILY_URL = "https://stooq.com/q/d/l/?s={symbol}&i=d"
SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
HTTP_TIMEOUT_S = 60
HTTP_MAX_RETRIES = 4
HTTP_PAUSE_S = 0.5                                       # politeness pause between API calls
TIINGO_BASE_URL = "https://api.tiingo.com/tiingo/daily"     # EOD prices (free Starter plan)
TIINGO_SUPPORTED_TICKERS_URL = "https://apimedia.tiingo.com/docs/tiingo/daily/supported_tickers.zip"  # incl. delisted, with start/end dates
PRICE_START_DATE = "2011-10-01"                          # covers 36-month lookback before first event
PRICE_END_DATE = "2025-12-31"                            # last event + 60 trading days
SKELETON_EVENT_START = "2016-01-01"                      # Phase 1 sample window (explore split)
SKELETON_EVENT_END = "2016-03-31"
USASPENDING_AWARD_ID_BATCH = 50                          # award_ids per search request
SEC_COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
SEC_PAUSE_S = 0.15                                       # SEC fair-access limit is 10 requests/second
SHOCK_PREFILTER_FRACTION_OF_FLOAT = 0.005                # cheap pre-filter before fetching prices (half the real threshold)
PLACEBO_DRAWS_PER_SUPPLIER = 20                          # random non-event dates per supplier
BASELINE_DRAWS_PER_SUPPLIER = 40                         # own-placebo baseline: random non-event dates per supplier (SPEC metric)
BASELINE_MIN_USABLE_CARS = 10                            # fewer usable baseline CARs -> supplier dropped (never adjusted by 0)
RANDOM_SEED = 20261126                                   # all randomness seeded
GATE_SEEDS = [RANDOM_SEED, 1, 2, 3, 4]                   # SPEC criteria 3-4 must hold on each (fixed before the run)
BOOTSTRAP_RESAMPLES = 2000                               # CI resamples, clustered by event date
SUPPLIER_MIN_MCAP_USD = 50_000_000                       # eligibility: market cap at event
SUPPLIER_MIN_PRICE_USD = 2.0                             # eligibility: unadjusted close at event
SUPPLIER_EXCHANGES = ("NYSE", "NASDAQ", "AMEX", "NYSE MKT")  # eligibility, Tiingo labels; AMEX/NYSE MKT = NYSE American; no OTC
PRIME_MIN_SUBAWARD_BASE_USD = 10_000_000                 # prime's trailing sub-award dollars
PRIME_MIN_SUBAWARD_COUNT = 5                             # prime's trailing sub-award count
EXCLUDE_IDV_AND_MULTIPLE_AWARD = True                    # award-size rule: ceilings are not events
TICKER_ACTIVE_SLACK_DAYS = 10                           # a ticker is 'current' if its Tiingo listing ends within this of the file date
DELISTED_END_BEFORE_LAST_FILING_DAYS = 180               # delisted: Tiingo listing must end within this before the last 10-K/10-Q...
DELISTED_END_AFTER_LAST_FILING_DAYS = 400                # ...or this after it
FORMER_NAME_STALE_YEARS = 5                              # a former SEC name still matches this long after the rename (sub-award records lag)
SHUFFLED_DRAWS_PER_EVENT = 20                            # shuffled-link placebo: random unlinked suppliers per real event
SUBAWARD_FISCAL_YEARS = list(range(2011, 2024))          # action FY2011-FY2023 (36-month lookback for FY2015 events)
TIINGO_MAX_REQUESTS_PER_HOUR = 45                        # free tier ~50/h; keep a margin
TIINGO_MAX_REQUESTS_PER_DAY = 900                        # free tier ~1,000/day
TIINGO_NETWORK_MAX_RETRIES = 6  # per ticker on dropped connection/DNS failure; backoff 1,2,4..32 min (~1 h)
TIINGO_NETWORK_BACKOFF_BASE_S = 60
PRICE_COVERAGE_SLACK_DAYS = 45                           # fetched series must cover the listing period within this

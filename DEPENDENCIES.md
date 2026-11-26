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
| src/subchain/subawards.py | sub-award CSV → data/tables/subawards.parquet with usable_from | config, duckdb, usaspending | (pipeline) |

Env var added: TIINGO_API_KEY (prices.py, required).
External: Tiingo EOD API (token auth; raises with HTTP status). war.gov harvested via built-in browser (no script access; 403).

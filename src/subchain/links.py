"""Point-in-time supplier links: for prime P at event date D, each supplier's share of P's sub-award dollars
over sub-awards that became public in (D - LINK_LOOKBACK_MONTHS, D]  (SPEC worked example: 30/1000 -> w=0.03).
Also returns the prime's trailing base (dollars and count of sub-awards) for the SPEC minimum-base rule."""
import duckdb
import pandas as pd

from subchain import config
from subchain.subawards import SUBAWARDS_PARQUET


def supplier_links(events: pd.DataFrame, subawards_path=SUBAWARDS_PARQUET) -> pd.DataFrame:
    """events: columns event_id, event_date, prime_uei -> one row per (event, supplier) with link weight and the
    latest usable_from among the sub-awards used (for the point-in-time assertion)."""
    con = duckdb.connect()
    con.register("ev", events[["event_id", "event_date", "prime_uei"]])
    return con.execute(f"""
        WITH s AS (
          SELECT ev.event_id, ev.event_date, ev.prime_uei,
                 nullif(sa.prime_parent_uei, '') AS prime_parent_uei,
                 coalesce(nullif(sa.prime_parent_name, ''), sa.prime_name) AS prime_parent_name,
                 coalesce(nullif(sa.sub_parent_uei, ''), sa.sub_uei) AS supplier_uei,
                 coalesce(nullif(sa.sub_parent_name, ''), sa.sub_name) AS supplier_name,
                 sa.subaward_amount_usd AS amt, sa.usable_from
          FROM ev JOIN '{subawards_path}' sa ON sa.prime_uei = ev.prime_uei
          WHERE sa.usable_from <= CAST(ev.event_date AS DATE)
            AND sa.usable_from >  CAST(ev.event_date AS DATE) - INTERVAL {config.LINK_LOOKBACK_MONTHS} MONTH
            AND sa.subaward_amount_usd > 0
        ),
        agg AS (
          SELECT event_id, event_date, prime_uei, supplier_uei, any_value(supplier_name) AS supplier_name,
                 any_value(prime_parent_uei) AS prime_parent_uei, any_value(prime_parent_name) AS prime_parent_name,
                 sum(amt) AS supplier_usd, max(amt) AS largest_subaward_usd, count(*) AS n_subawards,
                 max(usable_from) AS max_usable_from
          FROM s GROUP BY ALL
        )
        SELECT *, supplier_usd / sum(supplier_usd) OVER (PARTITION BY event_id) AS link_weight,
               sum(supplier_usd) OVER (PARTITION BY event_id) AS prime_base_usd,
               sum(n_subawards) OVER (PARTITION BY event_id) AS prime_base_n_subawards
        FROM agg
        WHERE supplier_uei IS DISTINCT FROM prime_uei
    """).df()

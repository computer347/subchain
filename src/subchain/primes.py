"""Identify the prime contractor behind each announced award by looking its PIID up in USAspending."""
import json
import time

import httpx
import pandas as pd

from subchain import config

PRIME_CACHE_DIR = config.RAW_DIR / "usaspending" / "prime_lookup"
_CONTRACT_TYPES = ["A", "B", "C", "D"]
_IDV_TYPES = ["IDV_A", "IDV_B", "IDV_B_A", "IDV_B_B", "IDV_B_C", "IDV_C", "IDV_D", "IDV_E"]
_FIELDS = ["Award ID", "Recipient Name", "Recipient UEI", "generated_internal_id", "Start Date"]


def _search(client: httpx.Client, piids: list[str], types: list[str]) -> list[dict]:
    results, page = [], 1
    while True:
        body = {"limit": 100, "page": page, "fields": _FIELDS,
                "filters": {"award_type_codes": types, "award_ids": piids}}
        for attempt in range(config.HTTP_MAX_RETRIES):
            r = client.post(f"{config.USASPENDING_BASE_URL}/search/spending_by_award/", json=body)
            if r.status_code == 200:
                break
            time.sleep(2 ** attempt)
        else:
            raise RuntimeError(f"USAspending award search failed: HTTP {r.status_code} {r.text[:200]}")
        data = r.json()
        results += data["results"]
        if not data["page_metadata"].get("hasNext"):
            return results
        page += 1


def lookup_primes(piids: list[str]) -> pd.DataFrame:
    """PIID -> recipient name/UEI. Cached per batch. Contracts searched first, IDVs for the rest."""
    PRIME_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    piids = sorted(set(piids))
    rows = []
    with httpx.Client(timeout=config.HTTP_TIMEOUT_S) as client:
        for i in range(0, len(piids), config.USASPENDING_AWARD_ID_BATCH):
            batch = piids[i : i + config.USASPENDING_AWARD_ID_BATCH]
            cache = PRIME_CACHE_DIR / f"{batch[0]}_{batch[-1]}_{len(batch)}.json"
            if cache.exists():
                found = json.loads(cache.read_text())
            else:
                found = _search(client, batch, _CONTRACT_TYPES)
                missing = sorted(set(batch) - {r["Award ID"] for r in found})
                if missing:
                    found += _search(client, missing, _IDV_TYPES)
                cache.write_text(json.dumps(found))
                time.sleep(config.HTTP_PAUSE_S)
            rows += found
    df = pd.DataFrame(rows, columns=["Award ID", "Recipient Name", "Recipient UEI", "generated_internal_id", "Start Date"])
    return df.rename(columns={"Award ID": "piid", "Recipient Name": "prime_name_usas",
                              "Recipient UEI": "prime_uei", "generated_internal_id": "award_key",
                              "Start Date": "award_start_date"})

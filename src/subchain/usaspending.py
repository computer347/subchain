"""Fetch DoD contract sub-awards from USAspending bulk download, one fiscal year per file, cached."""
import time
import zipfile
from pathlib import Path

import httpx

from subchain import config

SUBAWARD_DIR = config.RAW_DIR / "usaspending" / "subawards"


def _post_json(client: httpx.Client, url: str, payload: dict) -> dict:
    for attempt in range(config.HTTP_MAX_RETRIES):
        r = client.post(url, json=payload)
        if r.status_code == 200:
            return r.json()
        time.sleep(2 ** attempt)
    raise RuntimeError(f"USAspending POST {url} failed: HTTP {r.status_code} {r.text[:300]}")


def fetch_subawards_fy(fiscal_year: int, force: bool = False) -> Path:
    """Download all DoD procurement sub-awards with action date in `fiscal_year`. Returns the CSV dir."""
    out_dir = SUBAWARD_DIR / f"FY{fiscal_year}"
    if out_dir.exists() and any(out_dir.glob("*.csv")) and not force:
        return out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "filters": {
            "prime_and_sub_award_types": {"prime_awards": [], "sub_awards": ["procurement"]},
            "sub_award_types": ["procurement"],
            "agencies": [{"type": "awarding", "tier": "toptier", "name": "Department of Defense"}],
            "date_type": "action_date",
            "date_range": {"start_date": f"{fiscal_year - 1}-10-01", "end_date": f"{fiscal_year}-09-30"},
        },
        "file_format": "csv",
    }
    with httpx.Client(timeout=config.HTTP_TIMEOUT_S) as client:
        job = _post_json(client, f"{config.USASPENDING_BASE_URL}/bulk_download/awards/", payload)
        status_url = job["status_url"]
        while True:
            s = client.get(status_url).json()
            if s["status"] == "finished":
                break
            if s["status"] == "failed":
                raise RuntimeError(f"USAspending bulk job failed for FY{fiscal_year}: {s.get('message')}")
            time.sleep(10)
        zip_path = out_dir / job["file_name"]
        with client.stream("GET", job["file_url"], timeout=None) as r:
            r.raise_for_status()
            with zip_path.open("wb") as fh:
                for chunk in r.iter_bytes(1 << 20):
                    fh.write(chunk)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(out_dir)
    zip_path.unlink()
    (out_dir / "_retrieved_at.txt").write_text(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    return out_dir

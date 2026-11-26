"""Fetch DoD contract sub-awards from USAspending bulk download, one fiscal year per file, cached.

Resumable: `step_subawards_fy` submits the bulk job once (job JSON saved to disk), and each later
call polls it, then downloads and unzips when finished. Call it until it returns "done".
"""
import json
import time
import zipfile

import httpx

from subchain import config

SUBAWARD_DIR = config.RAW_DIR / "usaspending" / "subawards"


def _payload(fiscal_year: int) -> dict:
    return {
        "filters": {
            "prime_and_sub_award_types": {"prime_awards": [], "sub_awards": ["procurement"]},
            "sub_award_types": ["procurement"],
            "agencies": [{"type": "awarding", "tier": "toptier", "name": "Department of Defense"}],
            "date_type": "action_date",
            "date_range": {"start_date": f"{fiscal_year - 1}-10-01", "end_date": f"{fiscal_year}-09-30"},
        },
        "file_format": "csv",
    }


def step_subawards_fy(fiscal_year: int, max_wait_s: float = 120) -> str:
    """Advance the download for one FY. Returns 'done', 'running' or raises on failure."""
    out_dir = SUBAWARD_DIR / f"FY{fiscal_year}"
    out_dir.mkdir(parents=True, exist_ok=True)
    if (out_dir / "_retrieved_at.txt").exists():
        return "done"
    job_file = out_dir / "_job.json"
    with httpx.Client(timeout=config.HTTP_TIMEOUT_S) as client:
        if not job_file.exists():
            r = client.post(f"{config.USASPENDING_BASE_URL}/bulk_download/awards/", json=_payload(fiscal_year))
            if r.status_code != 200:
                raise RuntimeError(f"USAspending bulk submit FY{fiscal_year}: HTTP {r.status_code} {r.text[:300]}")
            job_file.write_text(r.text)
        job = json.loads(job_file.read_text())
        deadline = time.time() + max_wait_s
        while True:
            s = client.get(job["status_url"]).json()
            if s["status"] == "finished":
                break
            if s["status"] == "failed":
                job_file.unlink()
                raise RuntimeError(f"USAspending bulk job failed for FY{fiscal_year}: {s.get('message')}")
            if time.time() > deadline:
                return "running"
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
    return "done"

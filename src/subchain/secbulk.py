"""SEC bulk submissions.zip -> compact entity and name tables for date-aware name -> CIK -> ticker mapping.
Resumable: processes the zip in chunks and writes one Parquet part per chunk; rerun continues where it stopped."""
import json
import re
import zipfile

import pandas as pd

from subchain import config

BULK_DIR = config.RAW_DIR / "sec" / "bulk"
SUBMISSIONS_ZIP = BULK_DIR / "submissions.zip"
PARTS_DIR = config.TABLES_DIR / "sec_entities_parts"
ENTITIES_PARQUET = config.TABLES_DIR / "sec_entities.parquet"
NAMES_PARQUET = config.TABLES_DIR / "sec_names.parquet"
_PERIODIC_FORMS = {"10-K", "10-Q", "10-K405", "10-KT", "10-QT"}
_DOC_PREFIX = re.compile(r"^([a-z]{1,5})[-_]")  # 'cub-20200930x10k.htm' -> 'cub' (often the ticker)
_ISSUER_FORMS = {"10-K", "10-Q", "10-K405", "10-KSB", "10-QSB", "20-F", "40-F", "8-K"}


def _entity(d: dict) -> dict:
    r = d.get("filings", {}).get("recent", {})
    dates, forms = r.get("filingDate", []), r.get("form", [])
    older = [f.get("filingFrom") for f in d.get("filings", {}).get("files", [])]
    return {
        "cik": int(d["cik"]),
        "name": d.get("name"),
        "tickers": list(d.get("tickers") or []),
        "exchanges": [e or "" for e in (d.get("exchanges") or [])],
        "entity_type": d.get("entityType"),
        "sic": d.get("sic"),
        "first_filing": min([x for x in dates + older if x], default=None),
        "last_filing": max(dates, default=None),
        "last_periodic": max((d for d, f in zip(dates, forms) if f in _PERIODIC_FORMS), default=None),
        "files_issuer_reports": bool(_ISSUER_FORMS & set(forms)) or bool(older),
        "former_names": json.dumps(d.get("formerNames") or []),
        # candidate historical tickers: prefixes of periodic-report file names, most recent first
        "doc_prefixes": list(dict.fromkeys(
            m.group(1).upper() for f, doc in zip(forms, r.get("primaryDocument", []))
            if f in _PERIODIC_FORMS and (m := _DOC_PREFIX.match((doc or "").lower())))),
    }


def step_build_entities(chunk_files: int = 100_000) -> str:
    """Process the next unprocessed chunk of the zip. Returns 'done' or progress text. Call repeatedly."""
    PARTS_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(SUBMISSIONS_ZIP) as z:
        names = sorted(n for n in z.namelist() if n.startswith("CIK") and "-submissions-" not in n)
        n_chunks = (len(names) + chunk_files - 1) // chunk_files
        for i in range(n_chunks):
            part = PARTS_DIR / f"part_{i:03d}.parquet"
            if part.exists():
                continue
            rows = [_entity(json.loads(z.read(n))) for n in names[i * chunk_files : (i + 1) * chunk_files]]
            pd.DataFrame(rows).to_parquet(part, index=False)
            return f"chunk {i + 1}/{n_chunks} written"
    _finalise()
    return "done"


def _finalise() -> None:
    ent = pd.concat([pd.read_parquet(p) for p in sorted(PARTS_DIR.glob("part_*.parquet"))], ignore_index=True)
    ent.to_parquet(ENTITIES_PARQUET, index=False)
    # one row per (cik, name, valid_from, valid_to); current name valid from the end of the last former name
    rows = []
    for cik, name, former in zip(ent.cik, ent.name, ent.former_names):
        fn = json.loads(former)
        ends = [f["to"][:10] for f in fn if f.get("to")]
        rows.append((cik, name, max(ends) if ends else None, None, True))
        rows += [(cik, f["name"], (f.get("from") or "")[:10] or None, (f.get("to") or "")[:10] or None, False) for f in fn]
    names = pd.DataFrame(rows, columns=["cik", "name", "valid_from", "valid_to", "is_current"])
    for c in ("valid_from", "valid_to"):
        names[c] = pd.to_datetime(names[c], errors="coerce")
    names.to_parquet(NAMES_PARQUET, index=False)

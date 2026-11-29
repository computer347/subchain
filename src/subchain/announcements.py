"""Parse browser-harvested DoD daily contract posts into one row per award paragraph."""
import json
import re
from pathlib import Path

import pandas as pd

from subchain import config

_AWARD_VERB = re.compile(
    r"\s(?:is|are|was|were|has been|have been|has|have)\s+(?:each\s+)?(?:being\s+)?(?:been\s+)?(?:awarded|issued)\b",
    re.I,
)
_AMOUNT = re.compile(r"\$\s?([\d,]+(?:\.\d+)?)\s*(million|billion)?", re.I)
# DoD PIID: 6-char activity code, 2-digit FY, type letter, 4-char serial; hyphens optional (DFARS 204.16)
_PIID = re.compile(r"\b([A-Z0-9]{6})-?(\d{2})-?([A-Z])-?([A-Z0-9]{4})\b")
_BRANCH = re.compile(r"^[A-Z][A-Z .,&'/-]{2,80}$")


def parse_amount_usd(text: str) -> float | None:
    """First dollar figure in the paragraph, in USD. '$2.5 million' -> 2_500_000."""
    m = _AMOUNT.search(text)
    if not m:
        return None
    value = float(m.group(1).replace(",", ""))
    scale = {"million": 1e6, "billion": 1e9}.get((m.group(2) or "").lower(), 1)
    return value * scale


def parse_piids(text: str) -> list[str]:
    """DoD contract numbers anywhere in the paragraph, hyphens removed, in order of appearance."""
    out = []
    for m in _PIID.finditer(text):
        piid = "".join(m.groups())
        if not re.search(r"[A-Z]", m.group(1)):  # activity codes always contain a letter
            continue
        if piid not in out:
            out.append(piid)
    return out


def parse_competed(text: str) -> str:
    t = text.lower()
    if "not competitively procured" in t or "sole-source" in t or "sole source" in t:
        return "no"
    if "competitively procured" in t or re.search(r"\b(offers?|bids?|proposals?) (were |was )?received", t):
        return "yes"
    return "unknown"


def parse_paragraph(text: str, branch: str) -> dict | None:
    """One award paragraph -> row. Returns None for non-award text (headers, footnotes)."""
    verb = _AWARD_VERB.search(text)
    if not verb:
        return None
    return {
        "branch": branch,
        "awardee_text": text[: verb.start()].strip().rstrip(","),
        "amount_usd": parse_amount_usd(text),
        "piids": parse_piids(text),
        "is_modification": bool(re.search(r"\bmodification\b", text, re.I)),
        "competed": parse_competed(text),
        "is_multiple_award": bool(re.search(r"multiple[- ]award", text, re.I)),
        "text": text,
    }


# Each award paragraph ends "... is the contracting activity (PIID)." Used to split harvested paragraphs that hold
# several awards (lost paragraph breaks, mostly FY2017 posts).
_CONTRACTING_ACTIVITY_END = re.compile(
    r"(?:is|are|was|were|will be|serves? as) the contracting activit(?:y|ies)\b[^.]*?(?:\([^)]*\))?\s*\.", re.I
)


_CORRECTION = re.compile(r"\bCORRECTION:")


def split_awards(para: str) -> list[str]:
    """Split a paragraph after each contracting-activity sentence; a piece with no award verb stays with the
    award before it (footnotes like '*Small business'). 'CORRECTION:' notes revise earlier announcements and are
    dropped: everything from the marker to the end of the paragraph."""
    if (c := _CORRECTION.search(para)) is not None:
        para = para[: c.start()]
    pieces, start = [], 0
    for m in _CONTRACTING_ACTIVITY_END.finditer(para):
        pieces.append(para[start : m.end()])
        start = m.end()
    pieces.append(para[start:])
    out: list[str] = []
    for p in pieces:
        if not p.strip():
            continue
        if out and not _AWARD_VERB.search(p):
            out[-1] += p
        else:
            out.append(p)
    return [p.strip() for p in out]


def parse_post(post: dict) -> list[dict]:
    """One harvested daily post -> list of award rows (one per award, even when a paragraph holds several)."""
    rows, branch = [], ""
    for i, para in enumerate(post["paragraphs"]):
        if _BRANCH.match(para) and len(para.split()) <= 8:
            branch = para.strip()
            continue
        for j, piece in enumerate(split_awards(para)):
            row = parse_paragraph(piece, branch)
            if row is None:
                continue
            row.update(
                announcement_date=post["date_from_title"],
                article_id=post["article_id"],
                paragraph_index=i,
                segment_index=j,
            )
            rows.append(row)
    return rows


def load_announcements(raw_dir: Path = config.RAW_DIR) -> pd.DataFrame:
    """All harvested files -> DataFrame of award rows. Raises if no files are found."""
    files = sorted(raw_dir.glob(config.ANNOUNCEMENTS_RAW_GLOB))
    if not files:
        raise FileNotFoundError(f"No announcement files matching {config.ANNOUNCEMENTS_RAW_GLOB} in {raw_dir}")
    rows = []
    for f in files:
        with f.open() as fh:
            for line in fh:
                rows.extend(parse_post(json.loads(line)))
    df = pd.DataFrame(rows)
    df["announcement_date"] = pd.to_datetime(df["announcement_date"])
    return df

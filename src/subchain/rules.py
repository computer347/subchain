"""Event-definition and eligibility rules from SPEC.md ("Award size", "Supplier eligibility"). Pure functions."""
import math
import re

from subchain import config

_AMOUNT = re.compile(r"\$\s?([\d,]+(?:\.\d+)?)\s*(million|billion)?", re.I)
_AMOUNT_OF = re.compile(r"\bamount\s+of\s+(?=\$)", re.I)  # "funds in the amount of $X"
_TOTAL = re.compile(r"\b(?:totaling|totalling|total of|cumulative amount of|combined amount of)\b", re.I)
# "obligated at (the) time of (the/contract) award", "obligated on this award", "obligated at award"
_AT_AWARD = re.compile(
    r"\bobligated\s+(?:at\s+(?:the\s+)?time\s+of\s+(?:the\s+)?(?:contract\s+|this\s+)?award"
    r"|on\s+this\s+(?:award|contract|modification|order|task\s+order|delivery\s+order)"
    r"|at\s+award)",
    re.I,
)
_NO_FUNDS = re.compile(r"\bno\s+(?:contract\s+)?funds?\b[^.]{0,40}$", re.I)
# sentence break: ". " + capital, except after abbreviations that appear mid-sentence in DoD posts
_ABBREV = r"(?<!\bU\.S)(?<!\bSept)(?<!\bJan)(?<!\bFeb)(?<!\bAug)(?<!\bOct)(?<!\bNov)(?<!\bDec)(?<!\b[A-Z])"
_SENTENCE_BREAK = re.compile(_ABBREV + r"\.\s+(?=[A-Z])")


def _usd(m: re.Match) -> float:
    scale = {"million": 1e6, "billion": 1e9}.get((m.group(2) or "").lower(), 1)
    return float(m.group(1).replace(",", "")) * scale


def obligated_at_award_usd(text: str) -> float | None:
    """Dollars stated as obligated at the time of award; None if the paragraph doesn't say.
    Per obligation phrase: amounts in the same sentence *before* the phrase are summed - only those introduced by
    'amount of' when any are (keeps contract values and run-on headlines out) - unless a stated total
    ('totaling $X') is present, which wins. Several phrases in one paragraph are summed. 'No funds ...' -> 0."""
    found, total = False, 0.0
    for m in _AT_AWARD.finditer(text):
        found = True
        breaks = [b.end() for b in _SENTENCE_BREAK.finditer(text, 0, m.start())]
        clause = text[(breaks[-1] if breaks else 0) : m.start()]
        if _NO_FUNDS.search(clause) and not _AMOUNT.search(clause):
            continue
        t = _TOTAL.search(clause)
        if t and (after := _AMOUNT.search(clause, t.end())):
            total += _usd(after)
        elif anchors := [_AMOUNT.match(clause, a.end()) for a in _AMOUNT_OF.finditer(clause)]:
            total += sum(_usd(a) for a in anchors if a)  # only figures introduced by 'amount of'
        else:
            total += sum(_usd(a) for a in _AMOUNT.finditer(clause))
    return total if found else None


def is_idv(award_key: str | None) -> bool:
    """USAspending award keys start CONT_IDV_ for indefinite-delivery vehicles, CONT_AWD_ for contracts/orders."""
    return bool(award_key) and str(award_key).startswith("CONT_IDV_")


def award_size_usd(text: str, headline_usd: float | None, award_key: str | None, is_multiple_award: bool) -> float | None:
    """SPEC award size. None = not an event (IDV, multiple-award, or award type unknown).
    Otherwise obligated-at-award if stated, else the headline amount."""
    if is_multiple_award or not award_key or is_idv(award_key):
        return None
    obligated = obligated_at_award_usd(text)
    return obligated if obligated is not None else headline_usd


def _num(x) -> float | None:
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else float(x)


def supplier_eligible(mcap_usd, close_usd, exchange) -> bool:
    """Market cap >= SUPPLIER_MIN_MCAP_USD, unadjusted close >= SUPPLIER_MIN_PRICE_USD, exchange allowed."""
    mcap, close = _num(mcap_usd), _num(close_usd)
    if mcap is None or close is None or not isinstance(exchange, str):
        return False
    return (mcap >= config.SUPPLIER_MIN_MCAP_USD and close >= config.SUPPLIER_MIN_PRICE_USD
            and exchange.upper() in config.SUPPLIER_EXCHANGES)


def prime_base_ok(base_usd, n_subawards) -> bool:
    """Prime's trailing usable sub-award base >= PRIME_MIN_SUBAWARD_BASE_USD across >= PRIME_MIN_SUBAWARD_COUNT."""
    base, n = _num(base_usd), _num(n_subawards)
    return base is not None and n is not None and base >= config.PRIME_MIN_SUBAWARD_BASE_USD \
        and n >= config.PRIME_MIN_SUBAWARD_COUNT


def same_group(prime_cik, supplier_cik, prime_parent_uei, supplier_uei) -> bool:
    """Intra-group link: same listed company (CIK) or same parent entity (UEI)."""
    pc, sc = _num(prime_cik), _num(supplier_cik)
    if pc is not None and pc == sc:
        return True
    return bool(prime_parent_uei) and prime_parent_uei == supplier_uei


def shock_fraction(award_usd, link_weight, mcap_usd) -> float | None:
    """Implied pass-through (award x link weight) as a fraction of supplier market cap; None if mcap unknown."""
    award, w, mcap = _num(award_usd), _num(link_weight), _num(mcap_usd)
    if award is None or w is None or mcap is None or mcap <= 0:
        return None
    return award * w / mcap


def is_event(shock) -> bool:
    """SPEC: shock >= SHOCK_MIN_FRACTION_OF_MCAP."""
    s = _num(shock)
    return s is not None and s >= config.SHOCK_MIN_FRACTION_OF_MCAP

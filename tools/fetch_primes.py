"""Resolve every announced PIID in the explore+validation window (FY2015-FY2023) to its USAspending prime record.
Cached per batch by primes.lookup_primes, so a killed run resumes. Test-set PIIDs are not looked up."""
import time

from subchain import config
from subchain.announcements import load_announcements
from subchain.primes import lookup_primes

a = load_announcements()
a = a[(a.announcement_date >= config.EVENT_START_DATE) & (a.announcement_date <= config.SPLIT_VALIDATION_END)]
piids = sorted({p for ps in a.piids for p in ps})
print(f"{time.strftime('%H:%M:%S')} {len(a)} awards, {len(piids)} PIIDs", flush=True)
df = lookup_primes(piids)
print(f"{time.strftime('%H:%M:%S')} resolved {df.piid.nunique()} of {len(piids)} PIIDs "
      f"({df.award_key.str.startswith('CONT_IDV_').sum()} IDV rows)", flush=True)

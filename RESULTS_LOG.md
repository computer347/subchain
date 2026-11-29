# RESULTS LOG: subchain

Every results run anyone looks at, including failures. Date | split | hypothesis/variant | n events | metric | CI | note

- 2026-11-26 | explore (Jan–Mar 2016) | PLACEBO ONLY, H1 window +20 vs ITA | 360 placebo draws, 18 suppliers | mean −0.23% | CI [−1.22%, +0.78%] | skeleton sanity run; no real event returns computed
- 2026-11-29 | explore (Jan–Mar 2016) | PLACEBO ONLY, H1 window +20 vs ITA, with SPEC rules (IDV excluded, eligibility, prime base, intra-group) | 20 placebo draws, 1 supplier (1 event) | mean −0.54% | CI [−6.02%, +5.08%] | rules shrink 3-month sample from 26 to 1 event; no real event returns computed
- 2026-11-29 | explore (Jan–Mar 2016) | PLACEBO ONLY, H1 +20 vs ITA, SPEC rules + date-aware ticker mapper | 200 placebo draws, 10 suppliers (10 events) | mean −0.47% | CI [−1.81%, +0.89%] | mapper adds delisted suppliers; no real event returns computed

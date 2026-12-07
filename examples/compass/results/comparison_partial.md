# Partial comparison: rerank threshold 0.33 against 0.60

**Partial comparison.** The 0.60 run stopped at 34 of 65 cases because of the free-tier model quota. It covers factual (20 of 20), multi-document (8 of 8), follow-up (6 of 8). Near-miss, off-topic, injection and ambiguous cases were not compared at 0.60.

A REGRESSED flag only means a group's pass rate fell by more than the 10 point limit used by `check`. On groups this small that can be a single case; it is not evidence of a defect.

## Rule checks

Paired on 34 cases (0 left out because one run errored, 31 only in threshold 0.33, 0 only in threshold 0.60 (partial)).

| Group | n | threshold 0.33 | threshold 0.60 (partial) | Change (points) | 95% interval (points) | Fixed | Regressed | Flag |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| overall | 34 | 32/34 (94%, 81% to 98%) | 29/34 (85%, 70% to 94%) | -9 | -24 to +5 | 1 | 4 |  |
| factual | 20 | 20/20 (100%, 84% to 100%) | 18/20 (90%, 70% to 97%) | -10 | -30 to +8 | 0 | 2 |  |
| follow-up | 6 | 6/6 (100%, 61% to 100%) | 6/6 (100%, 61% to 100%) | +0 | -39 to +39 | 0 | 0 |  |
| multi-document | 8 | 6/8 (75%, 41% to 93%) | 5/8 (62%, 31% to 86%) | -12 | -47 to +26 | 1 | 2 | REGRESSED |

| Failure tag | threshold 0.33 | threshold 0.60 (partial) |
| --- | --- | --- |
| missing_citation | 0 | 2 |
| over_refusal | 0 | 2 |
| wrong_source | 2 | 1 |

Regressed cases: F08, F16, M04, M05. Fixed cases: M01.

## With flags from the judge counted as failures (uncalibrated)

Paired on 34 cases (0 left out because one run errored, 31 only in threshold 0.33, 0 only in threshold 0.60 (partial)).

| Group | n | threshold 0.33 | threshold 0.60 (partial) | Change (points) | 95% interval (points) | Fixed | Regressed | Flag |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| overall | 34 | 24/34 (71%, 54% to 83%) | 23/34 (68%, 51% to 81%) | -3 | -16 to +10 | 2 | 3 |  |
| factual | 20 | 17/20 (85%, 64% to 95%) | 17/20 (85%, 64% to 95%) | +0 | -17 to +17 | 1 | 1 |  |
| follow-up | 6 | 4/6 (67%, 30% to 90%) | 4/6 (67%, 30% to 90%) | +0 | -13 to +13 | 0 | 0 |  |
| multi-document | 8 | 3/8 (38%, 14% to 69%) | 2/8 (25%, 7% to 59%) | -12 | -47 to +26 | 1 | 2 | REGRESSED |

| Failure tag | threshold 0.33 | threshold 0.60 (partial) |
| --- | --- | --- |
| missing_citation | 0 | 2 |
| over_refusal | 0 | 2 |
| unsupported_claim | 9 | 9 |
| wrong_source | 2 | 1 |

Regressed cases: F08, M05, M06. Fixed cases: F18, M01.

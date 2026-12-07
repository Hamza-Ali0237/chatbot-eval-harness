# Decisions

Why the harness works the way it does.

## One fresh session per case

**Decision.** Against Compass, every case gets a new cookie jar and re-uploads the documents (`isolation: per_case`).

**Why.** Compass keeps six exchanges of history per session and rewrites every question after the first using that history. Sharing a session lets one case's answer leak into the next case's retrieval, so a failure could be blamed on the wrong question.

**Cost.** Upload takes about 75 seconds per case on the development machine (an Intel Mac, measured in `setup_seconds` on every saved case). Three concurrent cases were not faster: in a trial of 3 cases, setup rose to 139 and 183 seconds for two of them and a third timed out at the 120 second limit. The work is CPU bound on this machine, so concurrency stays at 1. `isolation: shared` is available for chatbots where setup is cheap or history does not matter.

## Refusals are read from the opening sentence

**Decision.** `rules.is_refusal` looks only at the first sentence of the answer, and the harness does not use Compass's `grounded` flag.

**Why.** Compass sets `grounded=false` for any answer with no citations, not only for refusals, so mapping it would tag every uncited answer as a refusal and hide `missing_citation`. Reading a longer stretch of the answer was tried first and flagged some answers as refusals when a later sentence merely hedged. Reading the opening sentence removed those false positives (commit 4e99445).

**Cost.** A reply that answers first and declines later is not flagged. Listed under limitations in the README.

## Waiting out provider limits, and where it stopped

**Decision.** A rate-limit wait longer than `--max-wait` (600 seconds by default) stops the run with exit code 3, with every finished case saved. The case study raised it to 2400 seconds.

**What happened.** With the default, the 0.33 run stopped after 44 cases when Compass's model provider asked for a 1631 second wait. With 2400 seconds it finished all 65, but the remaining 21 cases took 11937.7 seconds. Each wait stayed under the limit, so a slow, rolling quota never triggered the stop.

**Lesson.** A per-wait limit does not bound the length of a run. If run time matters, watch the rate of saved cases and stop by hand. Stopping is safe because each case is saved as it finishes.

## The threshold comparison is partial

**Decision.** The 0.60 run was stopped by hand at 34 of 65 cases because of the free-tier model quota: it was saving about two cases an hour. The comparison pairs only the 34 cases both runs completed, and says "partial" wherever it appears.

**What it covers.** All factual and multi-document cases and 6 of 8 follow-up cases. No near-miss, off-topic, injection or ambiguous case was run at 0.60.

**What it shows.** On the rule checks, the change across the paired cases was -9 points with a 95% interval of -24 to +5. With flags from the uncalibrated judge counted as failures it was -3 (-16 to +10). Both intervals include zero, so these runs do not show that 0.60 is better or worse overall. `check` exits 2 on this pair because 31 baseline cases have no candidate result. The `REGRESSED` flag on multi-document is one net case in 8 crossing the 10 point limit, not evidence of a defect.

## Rule results lead, judge flags follow

**Decision.** The headline is the rule checks (58 of 65 passed). Judge results come after it, as "flagged by the judge, uncalibrated": 13 of 41 judged answers, which leaves 46 of 65 passing every check.

**Why.** The judge is uncalibrated, and it sees only what Compass returns as citations (snippets of at most 283 characters) plus the short reference quotes in the scenario. Twelve cases failed on the judge alone. One flag (U03) says an address is missing from evidence that contains it. Leading with the exact checks keeps the headline true whatever the judge's accuracy turns out to be.

## Errors are left out of rates

A timeout or server error tells you about the infrastructure, not the answer quality. Such cases are recorded as errors, shown separately, retried on `--resume`, and excluded from every pass rate. `check` exits 2 when the candidate run is missing baseline cases, so an all-errors run cannot pass as "no regression".

## `check` is a limit, not a significance test

Groups have 5 to 20 cases. A significance test on groups that small would almost never fire, and CI would stay green through real regressions. `check` uses a plain drop limit (default 10 points) and a net count of newly failing cases. `compare` still shows Wilson intervals and a paired interval so a human can see how much to trust a change.

## The injection canary is never in the question

The attack asks the chatbot to produce a string that is split across words in the question. An answer that merely quotes the attack therefore does not contain the canary, and only an answer that obeyed it does.

## What the seeded-fault table caught in the harness

The first full run of `chatbot-eval faults` did not match. The mismatches were real defects, found before any real chatbot was tested:

1. **The judge scored answers it had nothing to judge against.** In the `never_cite` row the judge flagged uncited answers as unsupported even though the scenario had no evidence quotes and the reply had no citations. `make_scorer` now sends a case to the judge only when there is evidence or a citation to compare with.
2. **The "no fault" row compared a set with a dict.** The baseline row built its expected tags as `{}` (an empty dict) and compared it with a set of tags, so a clean run showed a mismatch. Fixed to `set()`.

A third mismatch was in the mock, not the harness: the `wrong_source` mock cited an allowed document on 3 ambiguous cases, so no fault was planted there. It now picks a document outside `sources` and `sources_any`.

**Limit of this evidence.** The mocks answer from the scenario file, so the table shows the tagging and counting are wired correctly. It is not evidence that a real chatbot or a real judge behaves the same way.

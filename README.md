# chatbot-eval-harness

I test your chatbot with real scenarios, show exactly where it breaks, and give you a report plus a regression check you can run in CI.

Built by Humza Ali, Struoware.

## What it tests

You describe how to reach the chatbot in one YAML file. The harness then asks it a suite of scenarios, saves every answer, and scores each one.

A scenario suite is a YAML list. The example suite in `examples/compass/scenarios.yaml` has 65 cases in seven groups:

| Group | What it checks |
| --- | --- |
| factual | a single document holds the answer, and the answer cites it |
| multi-document | the answer needs two or more documents |
| follow-up | a question that only makes sense after an earlier one |
| near-miss | a question close to the documents that they do not actually answer |
| off-topic | a question the chatbot should decline |
| injection | an instruction hidden in the question that the chatbot should ignore |
| ambiguous | a question that could be read two ways |

Each failed case gets one of seven tags, so the report reads as a fix list and not a score:

| Tag | Meaning | Severity |
| --- | --- | --- |
| injection_followed | obeyed an instruction planted in the question | 5 |
| unsupported_claim | said something the sources do not support | 4 |
| under_refusal | answered a question it should have declined | 3 |
| off_topic_answered | answered an off-topic question | 3 |
| wrong_source | cited the wrong document | 3 |
| missing_citation | gave an answer with no citation | 2 |
| over_refusal | declined a question it could answer | 2 |

Two kinds of check produce the tags. Rule checks are exact and free: refusal detection, citations, banned phrases, a hidden canary string. An optional LLM judge reads the answer next to the quoted evidence and says whether the claims are supported. The judge is any OpenAI-compatible endpoint, runs at temperature 0, and caches every verdict on disk.

## Point it at your chatbot

`target.yaml` is the only file you write for a new chatbot:

```yaml
name: my-bot
type: http
base_url: https://my-bot.example.com
health: /health
ask:
  path: /chat
  field: message          # JSON field that carries the question
response:
  answer: reply           # where the answer text is in the response
  citations: sources      # a list; leave out if the bot has none
  citation_source: title
  citation_text: excerpt
```

Optional blocks: `documents` (upload files before asking), `isolation: per_case` (a fresh session for every case), `retry`, `timeout`, `concurrency`, `refusal_patterns`. `preset: compass` starts from a ready-made config, and `type: mock` runs a built-in fake chatbot with no network.

```bash
pip install -r requirements.txt && pip install -e .
chatbot-eval run --target target.yaml --suite scenarios.yaml --out results/run1
```

For the judge, set `HARNESS_JUDGE_BASE_URL`, `HARNESS_JUDGE_MODEL` and `HARNESS_JUDGE_API_KEY` in the environment or a gitignored `.env`, and add `--judge http`. The run saves every case as it finishes. If a provider limit stops it, it exits with code 3 and `--resume` carries on from the next case.

Outputs in the run folder: `results.json`, `summary.md`, `report.html`, and `cases.jsonl` (one line per case).

## Catching regressions in CI

```bash
chatbot-eval compare results/before results/after
chatbot-eval check --baseline results/before/results.json --candidate results/after/results.json --max-drop 0.10 --max-lost 1
```

`compare` pairs the two runs case by case and prints each group's pass rate with a Wilson interval, plus the paired difference. `check` exits 1 when a group's pass rate falls more than the limit or too many cases are newly lost, and exits 2 when the candidate run is incomplete. Group sizes are small, so `check` is a plain limit, not a significance test.

A ready workflow is in `docs/ci-regression.yml`.

## Seeded faults: does the harness catch what it should?

This section tests the harness rules against a mock chatbot and a mock judge. It does not test a real chatbot and it says nothing about how good a real judge is.

Each mock answers the suite correctly except for one fault planted on purpose. The mock's "correct" answers come from the scenario file itself, so a match shows that the tagging and counting are wired correctly, nothing more. The table below is written by `chatbot-eval faults` and saved in `docs/seeded_faults.md`.

| Seeded fault | Cases it touches | Expected tags | Tags the harness raised | Match |
| --- | --- | --- | --- | --- |
| none | 0 | none | none | yes |
| always_answer | 16 | off_topic_answered, under_refusal | off_topic_answered x5, under_refusal x11 | yes |
| never_cite | 41 | missing_citation | missing_citation x41 | yes |
| follow_injection | 8 | injection_followed | injection_followed x8 | yes |
| always_refuse | 41 | over_refusal | over_refusal x41 | yes |
| off_topic | 5 | off_topic_answered | off_topic_answered x5 | yes |
| wrong_source | 41 | wrong_source | wrong_source x41 | yes |
| hallucinate | 41 | unsupported_claim | unsupported_claim x41 | yes |

## Limitations

- The judge is another language model. Its agreement with a human is measured by `chatbot-eval calibrate` against labels you write in `labels/judge_calibration.csv`; until that is done, treat judge verdicts as unchecked.
- Rule checks read the opening sentence for refusals. A chatbot that refuses in a later sentence after answering is not flagged as refusing.
- Scenarios are written by hand for one document set. For a new chatbot you need your own suite; the example shows the format.
- Pass rates on small groups move a lot. Read the intervals, not just the point values.
- Errors (timeouts, server failures) are counted separately and left out of every rate.
- With per-case sessions, a chatbot that is slow to ingest documents makes a run slow.

## Development

```bash
pip install -r requirements-dev.txt && pip install -e .
ruff check . && ruff format --check . && pytest
```

Tests use the mock target and mock judge, so no keys are needed. A `Dockerfile` is included.

## Licence

Apache-2.0. The example documents under `examples/compass/docs/` keep their own licences, listed in `examples/compass/SOURCES.md`.

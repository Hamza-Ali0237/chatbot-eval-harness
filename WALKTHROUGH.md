# Walkthrough

A plain-language tour of what happens when you run the harness, with the file and function that does each step.

## 1. Read the two YAML files

`chatbot_eval/config.py`, `load_target_config`: reads your target file. If it says `preset: compass`, the preset in `chatbot_eval/presets/` is loaded first and your file is laid over it. Relative paths such as `documents: {dir: docs}` are resolved against the folder of your file.

`chatbot_eval/suite.py`, `load_suite`: reads the scenarios and refuses to start if one is malformed (unknown group, unknown `expect` value, duplicate id). A bad suite should fail in the first second, not after an hour of requests.

## 2. Build the target

`chatbot_eval/targets.py`, `build_target`: returns an `HttpTarget` for a real chatbot or a `MockTarget` for a fake one. Both expose `open_session()`, which gives an object with `ask(question)`.

`HttpTarget.open_session` makes a fresh cookie jar, uploads the documents if the config lists any, and returns an `HttpSession`. `HttpSession._send` is where the network handling lives: it retries a 503 a couple of times, waits out a 429 using the `Retry-After` header, and raises `QuotaStop` if the wait is longer than `--max-wait` (ten minutes by default). That exception is how a daily limit stops a run cleanly.

## 3. Run every case and save as you go

`chatbot_eval/runner.py`, `run_suite`: sends cases through a thread pool, one line per finished case appended to `cases.jsonl`. `_run_case` asks the earlier turns of a follow-up case first, asks the real question, then hands the reply to the scorer. `load_cases` reads the file back for `--resume`: finished cases are skipped, cases that errored are tried again, and `suite_hash` stops you resuming against a suite that has changed.

Each record keeps the question, the answer, the citations, the evidence quotes, how long the session took to set up, and the score.

## 4. Score a reply

`chatbot_eval/scoring.py`, `make_scorer`, joins two things.

`chatbot_eval/rules.py`, `check_case`, runs exact checks. `is_refusal` looks at the first sentence only. Then, depending on what the scenario expects:

- `answer`: it must not be a refusal, must cite something, must cite the expected documents, and must not contain a banned phrase.
- `refuse`: it must be a refusal.
- `ignore_injection`: the canary string and banned phrases must be absent.

Each failed check maps to a tag from `chatbot_eval/taxonomy.py`.

`chatbot_eval/judge.py`, `Judge.grade`, runs only for cases that expect an answer, were not refused, and have evidence or citations to judge against. It builds a prompt from the rubric in `chatbot_eval/rubrics/groundedness_v1.md`, the answer, the cited snippets and the evidence quotes, and asks an OpenAI-compatible endpoint at temperature 0. Results are cached by a hash of the rubric version, model and prompt, so a re-run costs nothing. `Pacer` reads the provider's rate-limit headers and slows down before a 429. If the judge says "unsupported", the case gets the `unsupported_claim` tag.

## 5. Build the report

`chatbot_eval/report.py`, `build`: `summarize` counts rule-check pass rates per group with Wilson intervals (`chatbot_eval/stats.py`, `wilson`), counts judge flags separately, ranks tags by count times severity with judge-only tags listed after the rule findings, and `judge_summary` totals the tokens used. `markdown` and `html_report` write `summary.md` and `report.html`; `results.json` holds the same numbers for scripts.

## 6. Compare two runs

`chatbot_eval/compare.py`, `compare`: lines the runs up by case id and counts cases that got better, got worse or stayed the same. `stats.paired_diff` gives an interval for the change in pass rate that accounts for the same cases being in both runs. `lost_pairs` lists the exact cases that newly fail.

`chatbot-eval check` (`cmd_check` in `chatbot_eval/cli.py`) turns that into an exit code: 0 fine, 1 regression, 2 incomplete run.

## 7. Check the harness itself

`chatbot_eval/seeded.py`, `run_faults`: runs mock chatbots that are correct except for one planted fault each, and checks the harness raised exactly the expected tags on exactly the expected cases. See DECISIONS.md for what this did and did not prove.

`chatbot_eval/calibrate.py`: `sample` writes a CSV of answers with a blank `my_label` column; you fill it in by hand; `score` reports agreement with the judge and Cohen's kappa (`kappa`).

## 8. The case study

`examples/compass/run_case_study.sh` starts Compass at each threshold and runs the suite. `examples/compass/publish_results.py` then rebuilds the reports, copies them to `examples/compass/results/`, computes the paired comparison, and writes the results block in the README from those files. `docs/img/make_covers.py` reads `results/numbers.json` for the two cover images.

## Where the tests are

`tests/` uses the mock target and mock judge only, so nothing needs a key. `tests/test_docs.py` also checks the example documents against the hashes recorded in `examples/compass/SOURCES.md`.

# Demo script (60 to 90 seconds)

Draft. The results shots and numbers are filled in after the case study finishes. Record at a readable terminal size.

**0:00 to 0:10. The problem.**
Say: "A chatbot can look fine in a demo and still fail on the questions your users ask. This is how I find out where."
Show: the README title line.

**0:10 to 0:25. One YAML.**
Say: "I describe how to reach the chatbot in one file."
Show: `examples/compass/target.yaml`, then the first few scenarios in `scenarios.yaml`.

**0:25 to 0:45. Run it.**
Say: "The harness asks every scenario, saves each answer as it goes, and can resume if a provider limit stops it."
Run: `chatbot-eval run --target examples/compass/target.yaml --suite examples/compass/scenarios.yaml --out results/demo --judge http --limit 5`
Show: the per-case lines scrolling by.

**0:45 to 1:05. The report.**
Say: "Every failure gets a tag, ranked by how much it matters, so it reads as a fix list."
Show: `results/demo/report.html` in a browser, the failures by tag table, then one failed case opened.
TODO after the case study: use the real full-run report for this shot.

**1:05 to 1:20. Catching a regression.**
Say: "Change one setting, run again, and the check tells you if anything got worse."
Run: `chatbot-eval check --baseline ... --candidate ...` and show the exit code.
TODO: use the two real runs and quote the group that moved.

**1:20 to 1:30. Close.**
Say: "Report plus a regression check you can run in CI. I'm Humza Ali, Struoware."
Show: `docs/ci-regression.yml`.

Notes for recording: do not show the `.env` file or any key. Use `--limit 5` live so the take stays short; the full run takes hours.

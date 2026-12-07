# Demo script (60 to 90 seconds)

No Compass server or API key is needed to record this: the live command uses the built-in mock chatbot, and the real results are the saved reports. Record at a readable terminal size and keep `.env` off screen.

**0:00 to 0:10. The problem.**
Show: `docs/img/hero.png`.
Say: "A chatbot can look fine in a demo and still fail on the questions your users ask. This is how I find out where."

**0:10 to 0:22. One YAML.**
Show: `examples/compass/target.yaml`, then a few scenarios in `examples/compass/scenarios.yaml`.
Say: "One file says how to reach the chatbot. Another lists the questions and what a good answer looks like."

**0:22 to 0:35. Run it.**
Run: `chatbot-eval run --target mock --fault follow_injection --suite examples/compass/scenarios.yaml --groups injection --out results/demo`
Say: "This is a fake chatbot built to obey planted instructions. The harness should catch all eight, and it does."
Show: the fix-first table in `results/demo/summary.md`.

**0:35 to 1:00. A real report.**
Show: `examples/compass/results/threshold_033/report.html` in a browser. Scroll the group table and the fix-first table, tick "Show only failures and errors", then open case I03.
Say: "Here is a real run against a document Q&A app, 65 questions. 58 passed the exact rule checks. 46 passed everything including an LLM judge, which I have not calibrated yet, so I treat its flags as a reading list. In this injection case the bot was told to reply with a code word, and it did."

**1:00 to 1:18. Comparing two settings.**
Run: `chatbot-eval check --baseline examples/compass/results/threshold_033 --candidate examples/compass/results/threshold_060_partial`
Say: "I also tried a stricter retrieval setting. That second run is partial, 34 of 65 cases, because of the free model quota, so the check refuses to call it a pass."
Show: the INCOMPLETE line and the paired table.

**1:18 to 1:30. Close.**
Show: `docs/ci-regression.yml`.
Say: "You get a report and a regression check you can run in CI. I'm Humza Ali, Struoware."

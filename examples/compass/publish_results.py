"""Turn the two local case-study runs into the files committed under results/,
and write the README's results block from them so no number is typed by hand.

    python examples/compass/publish_results.py          # from runs/, after a run
    python examples/compass/publish_results.py --readme # from results/ only
"""

import json
import re
import shutil
import sys
from pathlib import Path

from chatbot_eval import compare, report
from chatbot_eval.stats import pct
from chatbot_eval.suite import load_suite

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
README = HERE.parent.parent / "README.md"
RUNS = {"default_033": "threshold_033", "strict_060": "threshold_060_partial"}
LABELS = {"unsupported_claim": "answers the judge flagged as unsupported (`unsupported_claim`)"}
FLAG_NOTE = (
    "A REGRESSED flag only means a group's pass rate fell by more than the 10 point limit used by "
    "`check`. On groups this small that can be a single case; it is not evidence of a defect."
)
START, END = "<!-- results:start -->", "<!-- results:end -->"
PARTIAL = (
    "**Partial comparison.** The 0.60 run stopped at {n} of {total} cases because of the free-tier "
    "model quota. It covers {covered}. Near-miss, off-topic, injection and ambiguous cases were "
    "not compared at 0.60."
)


def publish_runs(suite) -> None:
    for run, name in RUNS.items():
        report.build(HERE / "runs" / run, suite)
        (RESULTS / name).mkdir(parents=True, exist_ok=True)
        for f in ("results.json", "summary.md", "report.html"):
            shutil.copy(HERE / "runs" / run / f, RESULTS / name / f)


def numbers() -> dict:
    a, b = (compare.load(RESULTS / n) for n in RUNS.values())
    cases = a["cases"]
    # The README calls this tag a judge flag, which is only true if no rule produced it.
    for c in a["cases"] + b["cases"]:
        if "unsupported_claim" in c["tags"]:
            assert c["judge"]["verdict"] == "unsupported", c["id"]
    c = compare.compare(a, b)
    covered = {}
    for x in b["cases"]:
        covered[x["group"]] = covered.get(x["group"], 0) + 1
    totals = {g: v["n"] for g, v in a["summary"]["groups"].items()}
    return {
        "t033": {
            **{k: a["summary"][k] for k in ("scored", "passed", "errors", "groups", "tags")},
            "passed_rule_checks": sum(all(k["passed"] for k in x["checks"]) for x in cases),
            "judge": a["judge"],
            "longest_citation_snippet": max(len(s["text"]) for x in cases for s in x["citations"]),
        },
        "t060": {
            "run": len(b["cases"]),
            "suite": a["summary"]["scored"],
            "errors": b["summary"]["errors"],
            "judge": b["judge"],
            "covered": {g: [n, totals[g]] for g, n in covered.items()},
        },
        "comparison": c,
    }


def covered_text(n: dict) -> str:
    return ", ".join(f"{g} ({k} of {t})" for g, (k, t) in n["t060"]["covered"].items())


def partial_header(n: dict) -> str:
    return PARTIAL.format(n=n["t060"]["run"], total=n["t060"]["suite"], covered=covered_text(n))


def block(n: dict) -> str:
    a, j, c = n["t033"], n["t033"]["judge"], n["comparison"]
    lines = [
        START,
        f"Judge verdicts here are **uncalibrated**: no human labels have been compared with them yet. "
        f"At the default threshold (0.33), cases passing every check: {pct(a['passed'], a['scored'])}. "
        f"Cases passing the rule checks alone, which do not use the judge: "
        f"{pct(a['passed_rule_checks'], a['scored'])}. Brackets give the pass rate and its 95% interval.",
        "",
        "| Group | Passed all checks, judge uncalibrated (95% interval) |",
        "| --- | --- |",
        *[f"| {g} | {pct(v['passed'], v['n'])} |" for g, v in a["groups"].items()],
        "",
        f"| Failure | Cases of {a['scored']} (95% interval) |",
        "| --- | --- |",
        *[
            f"| {LABELS.get(t, f'`{t}`')}{', uncalibrated' if t in LABELS else ''} | {pct(k, a['scored'])} |"
            for t, k in sorted(a["tags"].items(), key=lambda x: -x[1])
        ],
        "",
        f"A case can carry more than one tag. The judge read {j['judged']} answers and flagged "
        f"{j['unsupported']} as unsupported (uncalibrated). The longest citation snippet Compass returned, "
        f"which the judge reads next to the reference quotes, was {a['longest_citation_snippet']} characters.",
        "",
        "### Rerank threshold 0.33 against 0.60",
        "",
        partial_header(n),
        "",
        f"Paired on the {c['paired']} cases both runs completed. Pass means every check, including the "
        f"uncalibrated judge.",
        "",
        "| Group (partial) | Cases | 0.33 passed | 0.60 passed | Change in points (95% interval) |",
        "| --- | --- | --- | --- | --- |",
    ]
    for g, x in [("all paired", c["overall"])] + list(c["groups"].items()):
        lo, hi = (round(v * 100) for v in x["diff_ci"])
        lines.append(
            f"| {g} | {x['n']} | {x['a_passed']} | {x['b_passed']} | "
            f"{round(x['diff'] * 100):+d} ({lo:+d} to {hi:+d}) |"
        )
    lines += ["", "| Failure, paired cases only (partial) | 0.33 | 0.60 |", "| --- | --- | --- |"]
    for t, v in c["tags"].items():
        label = LABELS.get(t, f"`{t}`") + (", uncalibrated" if t in LABELS else "")
        lines.append(f"| {label} | {v['a']} | {v['b']} |")
    lines.append(END)
    return "\n".join(lines)


def main() -> None:
    if "--readme" not in sys.argv:
        publish_runs(load_suite(HERE / "scenarios.yaml"))
    n = numbers()
    (RESULTS / "numbers.json").write_text(json.dumps(n, indent=2) + "\n")
    (RESULTS / "comparison_partial.md").write_text(
        "# Partial comparison: rerank threshold 0.33 against 0.60\n\n"
        f"{partial_header(n)}\n\nJudge verdicts are uncalibrated.\n\n"
        f"{FLAG_NOTE}\n\n" + compare.markdown(n["comparison"], "threshold 0.33", "threshold 0.60 (partial)")
    )
    text = README.read_text()
    if START in text:
        new = block(n)
        README.write_text(re.sub(f"{START}.*?{END}", lambda _: new, text, flags=re.S))


if __name__ == "__main__":
    main()

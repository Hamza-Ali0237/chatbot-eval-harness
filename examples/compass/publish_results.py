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
from chatbot_eval.stats import pct, wilson
from chatbot_eval.suite import load_suite

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
README = HERE.parent.parent / "README.md"
RUNS = {"default_033": "threshold_033", "strict_060": "threshold_060_partial"}
FLAG_NOTE = (
    "A REGRESSED flag only means a group's pass rate fell by more than the 10 point limit used by "
    "`check`. On groups this small that can be a single case; it is not evidence of a defect."
)
NAMES = ("threshold 0.33", "threshold 0.60 (partial)")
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


def rules_only(results: dict) -> dict:
    """The same run scored without the judge."""
    return {
        "cases": [
            {
                **c,
                "passed": report.rules_passed(c),
                "tags": [t for t in c["tags"] if t != "unsupported_claim"],
            }
            for c in results["cases"]
        ]
    }


def _rate(k: int, n: int) -> dict:
    return {"count": k, "of": n, "interval_95": [round(v, 4) for v in wilson(k, n)]}


def numbers() -> dict:
    a, b = (compare.load(RESULTS / n) for n in RUNS.values())
    # The tables call this tag a judge flag, which is only true if no rule produced it.
    for c in a["cases"] + b["cases"]:
        if "unsupported_claim" in c["tags"]:
            assert report.judge_flagged(c), c["id"]
    s = a["summary"]
    covered = {}
    for x in b["cases"]:
        covered[x["group"]] = covered.get(x["group"], 0) + 1
    totals = {g: v["n"] for g, v in s["groups"].items()}
    return {
        "t033": {
            "rule_checks_passed": _rate(s["rule_passed"], s["scored"]),
            "rule_failures": {t: k for t, k in s["tags"].items() if t != "unsupported_claim"},
            "flagged_by_judge_uncalibrated": _rate(s["judge_flagged"], s["judged"]),
            "all_checks_passed_judge_uncalibrated": _rate(s["passed"], s["scored"]),
            "scored": s["scored"],
            "errors": s["errors"],
            "groups": s["groups"],
            "judge": a["judge"],
            "longest_citation_snippet": max(len(q["text"]) for x in a["cases"] for q in x["citations"]),
        },
        "t060": {
            "run": len(b["cases"]),
            "suite": s["scored"],
            "errors": b["summary"]["errors"],
            "judge": b["judge"],
            "covered": {g: [n, totals[g]] for g, n in covered.items()},
        },
        "comparison": {
            "rule_checks": compare.compare(rules_only(a), rules_only(b)),
            "with_judge_flags_uncalibrated": compare.compare(a, b),
        },
    }


def covered_text(n: dict) -> str:
    return ", ".join(f"{g} ({k} of {t})" for g, (k, t) in n["t060"]["covered"].items())


def partial_header(n: dict) -> str:
    return PARTIAL.format(n=n["t060"]["run"], total=n["t060"]["suite"], covered=covered_text(n))


def _flags(group: dict) -> str:
    return f"{group['judge_flagged']} of {group['judged']}" if group["judged"] else "not judged"


def _change(x: dict) -> str:
    lo, hi = (round(v * 100) for v in x["diff_ci"])
    return f"{round(x['diff'] * 100):+d} ({lo:+d} to {hi:+d})"


def block(n: dict) -> str:
    a = n["t033"]
    rules, judged = n["comparison"]["rule_checks"], n["comparison"]["with_judge_flags_uncalibrated"]
    r, f, al = (
        a[k]
        for k in (
            "rule_checks_passed",
            "flagged_by_judge_uncalibrated",
            "all_checks_passed_judge_uncalibrated",
        )
    )
    flags = judged["tags"].get("unsupported_claim", {"a": 0, "b": 0})
    lines = [
        START,
        f"**At the default threshold (0.33), cases passing the rule checks: "
        f"{pct(r['count'], r['of'])}.** The brackets give the pass rate and its 95% interval. "
        "The rule checks cover refusal behavior, citations being present, the expected source being cited, "
        "forbidden phrases and the injection canary. They do not check whether the claims in an answer are "
        "supported by the sources, which is what the uncalibrated judge flags are for.",
        "",
        f"Flagged by the judge, uncalibrated: {f['count']} of {f['of']} judged answers. No human labels "
        f"have been compared with these verdicts yet. Counting the flags as failures too, cases passing "
        f"every check: {pct(al['count'], al['of'])}.",
        "",
        "| Group | Passed rule checks (95% interval) | Flagged by the judge, uncalibrated |",
        "| --- | --- | --- |",
        *[f"| {g} | {pct(v['rule_passed'], v['n'])} | {_flags(v)} |" for g, v in a["groups"].items()],
        "",
        f"| Failure | Cases of {a['scored']} (95% interval) |",
        "| --- | --- |",
        *[
            f"| `{t}` | {pct(k, a['scored'])} |"
            for t, k in sorted(a["rule_failures"].items(), key=lambda x: -x[1])
        ],
        f"| flagged by the judge, uncalibrated (`unsupported_claim`) | {pct(f['count'], a['scored'])} |",
        "",
        f"A case can carry more than one tag. The longest citation snippet Compass returned, which the "
        f"judge reads next to the reference quotes, was {a['longest_citation_snippet']} characters.",
        "",
        "### Rerank threshold 0.33 against 0.60",
        "",
        partial_header(n),
        "",
        f"Rule checks on the {rules['paired']} cases both runs completed:",
        "",
        "| Group (partial) | Cases | 0.33 passed | 0.60 passed | Change in points (95% interval) |",
        "| --- | --- | --- | --- | --- |",
    ]
    for g, x in [("all paired", rules["overall"])] + list(rules["groups"].items()):
        lines.append(f"| {g} | {x['n']} | {x['a_passed']} | {x['b_passed']} | {_change(x)} |")
    lines += ["", "| Rule failure, paired cases only (partial) | 0.33 | 0.60 |", "| --- | --- | --- |"]
    lines += [f"| `{t}` | {v['a']} | {v['b']} |" for t, v in rules["tags"].items()]
    x = judged["overall"]
    lines += [
        "",
        f"Flagged by the judge, uncalibrated, on the same cases (partial): {flags['a']} at 0.33 and "
        f"{flags['b']} at 0.60. Counting the flags as failures, {x['a_passed']} and {x['b_passed']} of "
        f"{x['n']} passed, a change of {_change(x)} points.",
        END,
    ]
    return "\n".join(lines)


def main() -> None:
    if "--readme" not in sys.argv:
        publish_runs(load_suite(HERE / "scenarios.yaml"))
    n = numbers()
    (RESULTS / "numbers.json").write_text(json.dumps(n, indent=2) + "\n")
    c = n["comparison"]
    (RESULTS / "comparison_partial.md").write_text(
        "# Partial comparison: rerank threshold 0.33 against 0.60\n\n"
        f"{partial_header(n)}\n\n{FLAG_NOTE}\n\n## Rule checks\n\n"
        + compare.markdown(c["rule_checks"], *NAMES)
        + "\n## With flags from the judge counted as failures (uncalibrated)\n\n"
        + compare.markdown(c["with_judge_flags_uncalibrated"], *NAMES)
    )
    text = README.read_text()
    if START in text:
        new = block(n)
        README.write_text(re.sub(f"{START}.*?{END}", lambda _: new, text, flags=re.S))


if __name__ == "__main__":
    main()

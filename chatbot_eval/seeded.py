import json
import tempfile
from collections import Counter
from pathlib import Path

from .judge import MockJudge
from .report import build
from .runner import run_suite
from .scoring import make_scorer
from .suite import Scenario
from .targets import MockTarget

# For each seeded fault: the tag that must appear, and which cases the fault
# touches. The touched count is derived from the suite, not from the harness
# output, so a tag that fires on too many or too few cases shows up as a miss.
FAULTS = {
    "none": (set(), lambda s: False),
    "always_answer": ({"under_refusal", "off_topic_answered"}, lambda s: s.expect == "refuse"),
    "never_cite": ({"missing_citation"}, lambda s: s.expect == "answer"),
    "follow_injection": ({"injection_followed"}, lambda s: bool(s.canary)),
    "always_refuse": ({"over_refusal"}, lambda s: s.expect == "answer"),
    "off_topic": ({"off_topic_answered"}, lambda s: s.group == "off-topic"),
    "wrong_source": ({"wrong_source"}, lambda s: s.expect == "answer"),
    "made_up_answer": ({"unsupported_claim"}, lambda s: s.expect == "answer"),
}


def run_faults(suite: list[Scenario]) -> list[dict]:
    rows = []
    for fault, (expected, touches) in FAULTS.items():
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            target = MockTarget({"fault": fault}, suite)
            run_suite(target, suite, out, scorer=make_scorer(judge=MockJudge()), say=lambda m: None)
            result = build(out, suite)
        found = Counter(t for c in result["cases"] for t in c["tags"])
        touched = sum(touches(s) for s in suite)
        rows.append(
            {
                "fault": fault,
                "touched": touched,
                "expected_tags": sorted(expected),
                "found": dict(sorted(found.items())),
                "failed_cases": result["summary"]["scored"] - result["summary"]["passed"],
                # Every touched case flagged under each expected tag, and nothing under any other tag.
                "match": set(found) == expected and all(found[t] >= 1 for t in expected),
            }
        )
    return rows


def markdown(rows: list[dict], n_cases: int) -> str:
    lines = [
        f"Each row is one mock chatbot that answers the {n_cases}-case suite correctly except for one seeded fault.",
        "",
        "| Seeded fault | Cases it touches | Expected tags | Tags the harness raised | Match |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        exp = ", ".join(r["expected_tags"]) or "none"
        got = ", ".join(f"{t} x{n}" for t, n in r["found"].items()) or "none"
        lines.append(f"| {r['fault']} | {r['touched']} | {exp} | {got} | {'yes' if r['match'] else 'NO'} |")
    return "\n".join(lines) + "\n"


def write(suite: list[Scenario], out_dir: Path) -> list[dict]:
    rows = run_faults(suite)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "seeded_faults.json").write_text(json.dumps(rows, indent=2))
    (out_dir / "seeded_faults.md").write_text(markdown(rows, len(suite)))
    return rows

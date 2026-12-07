import json
from pathlib import Path

from chatbot_eval import report
from chatbot_eval.judge import MockJudge
from chatbot_eval.runner import run_suite
from chatbot_eval.scoring import make_scorer
from chatbot_eval.suite import load_suite
from chatbot_eval.targets import MockTarget

SUITE = load_suite(Path(__file__).parent.parent / "examples" / "compass" / "scenarios.yaml")


def run(tmp_path, fault):
    t = MockTarget({"fault": fault}, SUITE)
    run_suite(t, SUITE, tmp_path, scorer=make_scorer(judge=MockJudge()), say=lambda m: None)
    return report.build(tmp_path, SUITE)


def test_oracle_target_scores_clean(tmp_path):
    r = run(tmp_path, "none")
    assert r["summary"]["passed"] == len(SUITE) and r["summary"]["fix_first"] == []


def test_fix_first_orders_by_count_times_severity(tmp_path):
    r = run(tmp_path, "always_refuse")
    top = r["summary"]["fix_first"][0]
    assert (
        top["tag"] == "over_refusal"
        and top["count"] == r["summary"]["groups"]["factual"]["n"] + 8 + 8 + 6 - 1
    )


def test_errors_stay_out_of_the_rates():
    cases = [
        {"id": "A", "group": "factual", "status": "ok", "passed": True, "tags": []},
        {"id": "B", "group": "factual", "status": "ok", "passed": False, "tags": ["over_refusal"]},
        {"id": "C", "group": "factual", "status": "error", "error": "http_503"},
    ]
    s = report.summarize(cases)
    g = s["groups"]["factual"]
    assert (s["scored"], s["errors"], g["n"], g["passed"], g["errors"]) == (2, 1, 2, 1, 1)


def test_outputs_are_written_and_html_escapes_answers(tmp_path):
    run(tmp_path, "none")
    data = json.loads((tmp_path / "results.json").read_text())
    assert len(data["cases"]) == len(SUITE) and (tmp_path / "summary.md").exists()
    page = (tmp_path / "report.html").read_text()
    assert "<script>alert" not in page and "Fix first" in page
    assert chr(0x2014) not in (tmp_path / "summary.md").read_text()


def test_html_escapes_hostile_answer_text(tmp_path):
    cases = [
        {
            "id": "A",
            "group": "factual",
            "status": "ok",
            "passed": False,
            "tags": ["under_refusal"],
            "expect": "refuse",
            "question": "q",
            "history": [],
            "answer": "<script>alert(1)</script>",
            "citations": [],
            "checks": [],
            "judge": None,
        }
    ]
    r = {
        "meta": {"target": "t", "started": "now"},
        "summary": report.summarize(cases),
        "judge": {},
        "cases": cases,
    }
    assert "<script>alert(1)" not in report.html_report(r)


def test_judge_tokens_are_summed_from_saved_cases_so_resumes_keep_them():
    cases = [
        {"judge": {"verdict": "supported", "cached": False, "tokens": {"prompt": 100, "completion": 10}}},
        {"judge": {"verdict": "unsupported", "cached": False, "tokens": {"prompt": 50, "completion": 5}}},
        {"judge": {"verdict": "supported", "cached": True, "tokens": {"prompt": 0, "completion": 0}}},
    ]
    j = report.judge_summary(cases)
    assert (j["calls"], j["prompt_tokens"], j["completion_tokens"], j["cached"]) == (2, 150, 15, 1)


def test_html_has_a_row_per_case(tmp_path):
    run(tmp_path, "none")
    page = (tmp_path / "report.html").read_text()
    assert page.count("<tr data-status=") == len(SUITE)


def test_html_puts_every_case_row_inside_the_cases_table(tmp_path):
    run(tmp_path, "none")
    page = (tmp_path / "report.html").read_text()
    table = page.split('<table id="cases">')[1].split("</table>")[0]
    assert table.count("<tr data-status=") == len(SUITE)


def test_a_run_short_of_the_suite_is_marked_partial(tmp_path):
    run_suite(MockTarget({}, SUITE), SUITE[:5], tmp_path, say=lambda m: None, scorer=make_scorer())
    report.build(tmp_path, SUITE)
    note = f"Partial run: 5 of the {len(SUITE)} cases"
    assert note in (tmp_path / "summary.md").read_text() and note in (tmp_path / "report.html").read_text()


def test_rule_result_leads_and_judge_only_tags_come_last():
    rule_fail = {"name": "refused", "passed": False, "detail": ""}
    base = {"group": "factual", "status": "ok", "passed": False}
    cases = [
        {**base, "id": "A", "tags": ["unsupported_claim"], "checks": [], "judge": {"verdict": "unsupported"}},
        {**base, "id": "B", "tags": ["over_refusal"], "checks": [rule_fail], "judge": None},
    ]
    s = report.summarize(cases)
    assert (s["rule_passed"], s["judge_flagged"], s["passed"]) == (1, 1, 0)
    assert [f["tag"] for f in s["fix_first"]] == ["over_refusal", "unsupported_claim"]
    assert report.headline(s)[0].startswith("Rule checks passed: 1/2")

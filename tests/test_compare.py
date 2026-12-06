import json

import pytest

from chatbot_eval import compare as C
from chatbot_eval.cli import main
from chatbot_eval.stats import paired_diff, wilson


def test_wilson_known_values():
    lo, hi = wilson(8, 10)
    assert lo == pytest.approx(0.4902, abs=1e-3) and hi == pytest.approx(0.9433, abs=1e-3)
    assert wilson(0, 10)[0] == pytest.approx(0, abs=1e-12)
    assert wilson(10, 10)[1] == pytest.approx(1, abs=1e-12) and wilson(0, 0) == (0.0, 1.0)


def test_paired_diff_no_change_is_centred_on_zero():
    d, lo, hi = paired_diff(40, 0, 0, 10)
    assert d == 0 and lo < 0 < hi and lo == pytest.approx(-hi)


def test_paired_diff_matches_the_difference_and_stays_in_range():
    d, lo, hi = paired_diff(30, 2, 12, 6)
    assert d == pytest.approx(10 / 50) and -1 <= lo < d < hi <= 1


def test_positive_correlation_narrows_the_interval():
    # Same marginals (0.5 and 0.5 -> 0.6): concordant pairs vs mostly discordant pairs.
    _, lo_c, hi_c = paired_diff(20, 0, 5, 25)
    _, lo_d, hi_d = paired_diff(10, 10, 15, 15)
    assert (hi_c - lo_c) < (hi_d - lo_d)


def case(i, group, passed, status="ok", tags=()):
    return {"id": i, "group": group, "status": status, "passed": passed, "tags": list(tags)}


def run(*rows):
    return {"cases": [case(*r) for r in rows]}


A = run(("1", "g", True), ("2", "g", True), ("3", "g", True), ("4", "h", True), ("5", "h", False))
B = run(
    ("1", "g", True),
    ("2", "g", False, "ok", ["over_refusal"]),
    ("3", "g", True),
    ("4", "h", True),
    ("5", "h", True),
)


def test_counts_fixed_and_regressed_per_group():
    c = C.compare(A, B)
    assert c["groups"]["g"]["regressed"] == 1 and c["groups"]["h"]["fixed"] == 1
    assert c["changed"] == {"regressed": ["2"], "fixed": ["5"]}
    assert c["tags"] == {"over_refusal": {"a": 0, "b": 1}}


def test_flags_a_group_that_drops_past_the_limit():
    assert C.compare(A, B, max_drop=0.10)["regressions"] == ["g"]
    assert C.compare(A, B, max_drop=0.40)["regressions"] == []


def test_max_lost_counts_net_newly_failing_cases():
    assert C.compare(A, B, max_drop=1.0, max_lost=0)["regressions"] == ["g"]
    assert C.compare(A, B, max_drop=1.0, max_lost=1)["regressions"] == []


def test_errors_and_unpaired_cases_are_left_out():
    b = run(("1", "g", True), ("2", "g", True, "error"), ("9", "g", True))
    c = C.compare(A, b)
    assert c["paired"] == 1 and c["skipped_errors"] == 1 and c["only_in_a"] == 3 and c["only_in_b"] == 1


GOOD = run(("1", "g", True), ("2", "g", True), ("3", "g", True), ("4", "h", True), ("5", "h", True))


def test_improvement_is_not_a_regression():
    assert C.compare(A, GOOD)["regressions"] == []


def test_check_exit_codes(tmp_path, capsys):
    pa, pb, pg = tmp_path / "a.json", tmp_path / "b.json", tmp_path / "g.json"
    for path, data in ((pa, A), (pb, B), (pg, GOOD)):
        path.write_text(json.dumps(data))
    assert main(["check", "--baseline", str(pa), "--candidate", str(pb)]) == 1
    assert main(["check", "--baseline", str(pa), "--candidate", str(pg)]) == 0
    assert main(["check", "--baseline", str(pa), "--candidate", str(pb), "--max-drop", "0.5"]) == 0


def test_markdown_shows_wilson_intervals_for_each_rate():
    text = C.markdown(C.compare(A, B), "base", "cand")
    assert "3/3 (100%, 44% to 100%)" in text


def test_check_is_not_a_pass_when_the_candidate_run_is_incomplete(tmp_path):
    pa, pb = tmp_path / "a.json", tmp_path / "b.json"
    pa.write_text(json.dumps(A))
    pb.write_text(json.dumps(run(("1", "g", True, "error"), ("2", "g", True, "error"))))
    assert main(["check", "--baseline", str(pa), "--candidate", str(pb)]) == 2
    assert main(["check", "--baseline", str(pa), "--candidate", str(pb), "--max-errors", "9"]) == 0

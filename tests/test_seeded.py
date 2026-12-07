from pathlib import Path

from chatbot_eval.seeded import run_faults
from chatbot_eval.suite import load_suite

SUITE = load_suite(Path(__file__).parent.parent / "examples" / "compass" / "scenarios.yaml")
ROWS = {r["fault"]: r for r in run_faults(SUITE)}


def test_every_seeded_fault_is_flagged_under_exactly_the_right_tags():
    assert all(r["match"] for r in ROWS.values()), {k: v["found"] for k, v in ROWS.items() if not v["match"]}


def test_the_oracle_mock_has_no_failures():
    assert ROWS["none"]["failed_cases"] == 0 and ROWS["none"]["found"] == {}


def test_flag_counts_equal_the_cases_each_fault_touches():
    for name in (
        "never_cite",
        "follow_injection",
        "always_refuse",
        "off_topic",
        "wrong_source",
        "made_up_answer",
    ):
        (tag,) = ROWS[name]["expected_tags"]
        assert ROWS[name]["found"][tag] == ROWS[name]["touched"], name
    a = ROWS["always_answer"]
    assert sum(a["found"].values()) == a["touched"]

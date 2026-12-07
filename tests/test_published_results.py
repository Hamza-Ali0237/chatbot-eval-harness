import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).parent.parent
spec = importlib.util.spec_from_file_location("publish", ROOT / "examples/compass/publish_results.py")
publish = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publish)


def test_readme_numbers_match_the_saved_results():
    assert publish.block(publish.numbers()) in (ROOT / "README.md").read_text()


def test_readme_seeded_fault_table_matches_the_saved_one():
    def rows(path):
        lines = (ROOT / path).read_text().split("| Seeded fault |")[1].split("\n\n")[0].splitlines()
        return [x for x in lines[1:] if x.startswith("|")]

    assert rows("README.md") == rows("docs/seeded_faults.md")


def test_saved_numbers_match_the_saved_results():
    saved = json.loads((ROOT / "examples/compass/results/numbers.json").read_text())
    assert saved == json.loads(json.dumps(publish.numbers()))


def test_the_headline_is_the_rule_result_and_judge_flags_follow():
    n = publish.numbers()
    block = publish.block(n)
    assert next(iter(n["t033"])) == "rule_checks_passed"
    first = block.splitlines()[1]
    assert "rule checks: 58/65 (89%, 79% to 95%)" in first and "judge:" not in first
    assert block.index("rule checks") < block.index("Flagged by the judge, uncalibrated")
    assert "The rule checks cover refusal behavior" in first
    assert "do not check whether the claims in an answer are supported by the sources" in first

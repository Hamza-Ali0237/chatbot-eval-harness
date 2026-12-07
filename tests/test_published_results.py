import importlib.util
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

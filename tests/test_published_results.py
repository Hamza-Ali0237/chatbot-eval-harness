import importlib.util
from pathlib import Path

ROOT = Path(__file__).parent.parent
spec = importlib.util.spec_from_file_location("publish", ROOT / "examples/compass/publish_results.py")
publish = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publish)


def test_readme_numbers_match_the_saved_results():
    assert publish.block(publish.numbers()) in (ROOT / "README.md").read_text()

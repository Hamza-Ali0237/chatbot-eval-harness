import hashlib
import re
from pathlib import Path

DOCS = Path(__file__).parent.parent / "examples" / "compass"


def test_documents_match_recorded_hashes():
    sources = (DOCS / "SOURCES.md").read_text()
    rows = re.findall(r"\| `([^`]+)` \|.*\| `([0-9a-f]{64})` \|", sources)
    assert len(rows) == 5
    for name, digest in rows:
        data = (DOCS / "docs" / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest, name

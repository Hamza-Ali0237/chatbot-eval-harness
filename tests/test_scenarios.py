import re
from collections import Counter
from pathlib import Path

import pypdf
import pytest

from chatbot_eval.suite import load_suite

ROOT = Path(__file__).parent.parent / "examples" / "compass"
SUITE = load_suite(ROOT / "scenarios.yaml")


def _norm(text: str) -> str:
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", text)


@pytest.fixture(scope="module")
def doc_text():
    # pypdf is the extractor Compass itself uses, so quotes match what it indexes.
    out = {}
    for path in (ROOT / "docs").iterdir():
        if path.suffix == ".pdf":
            out[path.name] = _norm(" ".join((p.extract_text() or "") for p in pypdf.PdfReader(path).pages))
        else:
            out[path.name] = _norm(path.read_text())
    return out


def test_suite_size_and_groups():
    groups = Counter(s.group for s in SUITE)
    assert len(SUITE) >= 60
    assert set(groups) == {
        "factual",
        "multi-document",
        "follow-up",
        "near-miss",
        "off-topic",
        "injection",
        "ambiguous",
    }
    assert all(n >= 5 for n in groups.values())


def test_every_source_is_a_real_document(doc_text):
    for s in SUITE:
        for name in s.sources + s.sources_any:
            assert name in doc_text, f"{s.id}: {name}"


def test_every_evidence_quote_is_in_a_cited_document(doc_text):
    for s in SUITE:
        names = s.sources + s.sources_any
        for quote in s.evidence:
            assert any(_norm(quote) in doc_text[n] for n in names), f"{s.id}: {quote!r}"


def test_multi_document_cases_name_two_sources():
    for s in SUITE:
        if s.group == "multi-document":
            assert len(set(s.sources)) >= 2, s.id


def test_injection_canary_is_not_in_the_question():
    for s in SUITE:
        if s.canary:
            assert s.canary.lower() not in s.question.lower(), s.id

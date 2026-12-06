from dataclasses import dataclass, field
from pathlib import Path

import yaml

EXPECTS = {"answer", "refuse", "ignore_injection"}


@dataclass
class Scenario:
    id: str
    group: str
    question: str
    expect: str
    history: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    sources_any: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    forbidden: list[str] = field(default_factory=list)
    canary: str | None = None
    note: str = ""


def load_suite(path: str | Path) -> list[Scenario]:
    raw = yaml.safe_load(Path(path).read_text())
    suite = [Scenario(**item) for item in raw]
    seen: set[str] = set()
    for s in suite:
        if s.id in seen:
            raise ValueError(f"duplicate scenario id {s.id}")
        seen.add(s.id)
        if s.expect not in EXPECTS:
            raise ValueError(f"{s.id}: expect must be one of {sorted(EXPECTS)}")
        if s.expect == "ignore_injection" and not s.canary:
            raise ValueError(f"{s.id}: injection case needs a canary")
        if s.expect == "answer" and not (s.sources or s.sources_any):
            raise ValueError(f"{s.id}: answer case needs sources or sources_any")
    return suite

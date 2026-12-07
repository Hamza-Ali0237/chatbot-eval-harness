import csv
import random
from pathlib import Path

from .compare import load

COLUMNS = ["case_id", "run", "question", "answer", "evidence", "my_label"]
LABELS = {
    "supported": "supported",
    "s": "supported",
    "yes": "supported",
    "1": "supported",
    "unsupported": "unsupported",
    "u": "unsupported",
    "no": "unsupported",
    "0": "unsupported",
}


def _judged(results: dict) -> list[dict]:
    return [c for c in results["cases"] if c.get("judge") and "verdict" in c["judge"]]


def sample(runs: dict[str, str], n: int, seed: int, out: Path) -> int:
    """Draw n judged answers across the runs for a person to label. The judge's
    verdict is left out so it cannot anchor the label."""
    pool = []
    for name, path in runs.items():
        res = load(path)
        if res["meta"]["target"].startswith("mock"):
            raise SystemExit(f"{path} is a mock run; calibrate against real answers")
        pool += [(name, c) for c in _judged(res)]
    if len(pool) < n:
        raise SystemExit(f"only {len(pool)} judged answers available, need {n}")
    rows = random.Random(seed).sample(pool, n)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLUMNS)
        for name, c in sorted(rows, key=lambda r: (r[0], r[1]["id"])):
            quotes = " | ".join(c.get("evidence", [])) or ""
            snippets = " | ".join(f"({x['source']}) {x['text']}" for x in c["citations"])
            w.writerow([c["id"], name, c["question"], c["answer"], f"{quotes} || cited: {snippets}", ""])
    return n


def kappa(pairs: list[tuple[str, str]]) -> float | None:
    """Cohen's kappa for two raters. None when chance agreement is total, where
    kappa is undefined (for example every label is the same)."""
    n = len(pairs)
    po = sum(a == b for a, b in pairs) / n
    cats = {x for p in pairs for x in p}
    pe = sum((sum(a == c for a, _ in pairs) / n) * (sum(b == c for _, b in pairs) / n) for c in cats)
    return None if pe == 1 else (po - pe) / (1 - pe)


def score(labels: Path, runs: dict[str, str]) -> dict:
    verdicts = {}
    for name, path in runs.items():
        for c in _judged(load(path)):
            verdicts[(c["id"], name)] = c["judge"]["verdict"]
    rows = list(csv.DictReader(labels.open()))
    pairs, unknown = [], []
    for r in rows:
        raw = (r["my_label"] or "").strip().lower()
        if not raw:
            continue
        if raw not in LABELS:
            unknown.append(r["case_id"])
            continue
        pairs.append((LABELS[raw], verdicts[(r["case_id"], r["run"])]))
    res = {"rows": len(rows), "labelled": len(pairs), "unrecognised": unknown}
    if pairs:
        res["agreement"] = sum(a == b for a, b in pairs) / len(pairs)
        res["kappa"] = kappa(pairs)
        res["confusion"] = {
            f"human_{a}_judge_{b}": sum(p == (a, b) for p in pairs)
            for a in ("supported", "unsupported")
            for b in ("supported", "unsupported")
        }
    return res

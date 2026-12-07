import json
from collections import Counter
from pathlib import Path

from .stats import paired_diff, pct, wilson


def load(path: str | Path) -> dict:
    p = Path(path)
    return json.loads((p / "results.json" if p.is_dir() else p).read_text())


def _cell(cases: list[tuple[dict, dict]]) -> dict:
    """Counts and intervals for one set of paired cases."""
    n11 = sum(a["passed"] and b["passed"] for a, b in cases)
    n10 = sum(a["passed"] and not b["passed"] for a, b in cases)
    n01 = sum(not a["passed"] and b["passed"] for a, b in cases)
    n00 = len(cases) - n11 - n10 - n01
    n = len(cases)
    ka, kb = n11 + n10, n11 + n01
    d, lo, hi = paired_diff(n11, n10, n01, n00)
    return {
        "n": n,
        "a_passed": ka,
        "b_passed": kb,
        "a_rate": ka / n if n else None,
        "b_rate": kb / n if n else None,
        "a_ci": wilson(ka, n),
        "b_ci": wilson(kb, n),
        "diff": d,
        "diff_ci": (lo, hi),
        "fixed": n01,
        "regressed": n10,  # failed before and pass now, passed before and fail now
    }


def compare(a: dict, b: dict, max_drop: float = 0.10, max_lost: int | None = None) -> dict:
    """Pairs cases by id. A case that errored in either run is left out of
    both, so an outage is never read as a regression."""
    ca, cb = {c["id"]: c for c in a["cases"]}, {c["id"]: c for c in b["cases"]}
    ids = [i for i in ca if i in cb and ca[i]["status"] == "ok" and cb[i]["status"] == "ok"]
    pairs = {i: (ca[i], cb[i]) for i in ids}
    groups: dict[str, list] = {}
    for pair in pairs.values():
        groups.setdefault(pair[0]["group"], []).append(pair)
    out = {
        "paired": len(ids),
        "only_in_a": len(set(ca) - set(cb)),
        "only_in_b": len(set(cb) - set(ca)),
        "skipped_errors": len([i for i in ca if i in cb]) - len(ids),
        "overall": _cell(list(pairs.values())),
        "groups": {g: _cell(p) for g, p in groups.items()},
    }
    tags_a = Counter(t for x, _ in pairs.values() for t in x["tags"])
    tags_b = Counter(t for _, y in pairs.values() for t in y["tags"])
    out["tags"] = {t: {"a": tags_a[t], "b": tags_b[t]} for t in sorted(set(tags_a) | set(tags_b))}
    out["changed"] = {
        "regressed": [i for i, (x, y) in pairs.items() if x["passed"] and not y["passed"]],
        "fixed": [i for i, (x, y) in pairs.items() if not x["passed"] and y["passed"]],
    }
    # Groups hold only a handful of cases, so the gate is a plain drop limit,
    # not a significance test: one lost case in six is already a 17 point drop.
    flags = []
    for name, cell in {"overall": out["overall"], **out["groups"]}.items():
        drop = (cell["a_rate"] or 0) - (cell["b_rate"] or 0)
        if cell["n"] and (
            drop > max_drop + 1e-9 or (max_lost is not None and cell["regressed"] - cell["fixed"] > max_lost)
        ):
            flags.append(name)
    # Baseline cases the candidate run could not answer; a check on such a run proves nothing.
    out["lost_pairs"] = sum(1 for x in ca.values() if x["status"] == "ok") - len(ids)
    out["limits"] = {"max_drop": max_drop, "max_lost": max_lost}
    out["regressions"] = flags
    return out


def _pp(x: float) -> str:
    return f"{x * 100:+.0f}"


def markdown(c: dict, name_a: str = "A", name_b: str = "B") -> str:
    rows = [("overall", c["overall"])] + sorted(c["groups"].items())
    lines = [
        f"Paired on {c['paired']} cases ({c['skipped_errors']} left out because one run errored, "
        f"{c['only_in_a']} only in {name_a}, {c['only_in_b']} only in {name_b}).",
        "",
        f"| Group | n | {name_a} | {name_b} | Change (points) | 95% interval (points) | Fixed | Regressed | Flag |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for g, x in rows:
        lines.append(
            f"| {g} | {x['n']} | {pct(x['a_passed'], x['n'])} | {pct(x['b_passed'], x['n'])} | {_pp(x['diff'])} | "
            f"{_pp(x['diff_ci'][0])} to {_pp(x['diff_ci'][1])} | {x['fixed']} | {x['regressed']} | "
            f"{'REGRESSED' if g in c['regressions'] else ''} |"
        )
    if c["tags"]:
        lines += ["", "| Failure tag | " + name_a + " | " + name_b + " |", "| --- | --- | --- |"]
        lines += [f"| {t} | {v['a']} | {v['b']} |" for t, v in c["tags"].items()]
    lines += [
        "",
        f"Regressed cases: {', '.join(c['changed']['regressed']) or 'none'}. "
        f"Fixed cases: {', '.join(c['changed']['fixed']) or 'none'}.",
    ]
    return "\n".join(lines) + "\n"

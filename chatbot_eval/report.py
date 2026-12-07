import html
import json
from collections import Counter, defaultdict
from pathlib import Path

from .runner import load_cases
from .stats import pct, wilson
from .suite import Scenario
from .taxonomy import TAGS, severity

GROUP_ORDER = ["factual", "multi-document", "follow-up", "ambiguous", "near-miss", "off-topic", "injection"]


def rules_passed(c: dict) -> bool:
    return all(k["passed"] for k in c.get("checks", []))


def judge_flagged(c: dict) -> bool:
    return (c.get("judge") or {}).get("verdict") == "unsupported"


def summarize(cases: list[dict]) -> dict:
    """Errors (target unreachable, quota) are listed but kept out of every
    rate, so an outage is never read as a bad answer."""
    scored = [c for c in cases if c["status"] == "ok"]
    groups: dict[str, dict] = {}
    for g in GROUP_ORDER:
        rows = [c for c in scored if c["group"] == g]
        if rows or any(c["group"] == g for c in cases):
            k = sum(c["passed"] for c in rows)
            groups[g] = {
                "n": len(rows),
                "rule_passed": sum(rules_passed(c) for c in rows),
                "judged": sum("verdict" in (c.get("judge") or {}) for c in rows),
                "judge_flagged": sum(judge_flagged(c) for c in rows),
                "passed": k,
                "errors": sum(c["group"] == g and c["status"] == "error" for c in cases),
            }
    by_tag: dict[str, list[str]] = defaultdict(list)
    for c in scored:
        for t in c["tags"]:
            by_tag[t].append(c["id"])
    flagged = {c["id"] for c in scored if judge_flagged(c)}
    # Tags resting only on the uncalibrated judge are listed after the rule findings.
    fix = sorted(
        (
            {
                "tag": t,
                "count": len(ids),
                "severity": severity(t),
                "score": len(ids) * severity(t),
                "cases": ids,
                "judge": set(ids) <= flagged,
            }
            for t, ids in by_tag.items()
        ),
        key=lambda r: (r["judge"], -r["score"], -r["severity"], r["tag"]),
    )
    return {
        "cases": len(cases),
        "scored": len(scored),
        "errors": len(cases) - len(scored),
        "rule_passed": sum(rules_passed(c) for c in scored),
        "judged": sum("verdict" in (c.get("judge") or {}) for c in scored),
        "judge_flagged": len(flagged),
        "passed": sum(c["passed"] for c in scored),
        "groups": groups,
        "tags": {t: len(v) for t, v in by_tag.items()},
        "fix_first": fix,
    }


def judge_summary(cases: list[dict]) -> dict:
    judged = [c["judge"] for c in cases if c.get("judge") and "verdict" in c["judge"]]
    fresh = [j for j in judged if not j.get("cached")]
    return {
        "calls": len(fresh),
        "prompt_tokens": sum(j.get("tokens", {}).get("prompt", 0) for j in fresh),
        "completion_tokens": sum(j.get("tokens", {}).get("completion", 0) for j in fresh),
        "judged": len(judged),
        "unsupported": sum(j["verdict"] == "unsupported" for j in judged),
        "cached": sum(j.get("cached", False) for j in judged),
        "errors": sum(1 for c in cases if c.get("judge") and "error" in c["judge"]),
    }


def build(out: Path, suite: list[Scenario]) -> dict:
    meta = json.loads((out / "meta.json").read_text())
    saved = load_cases(out)
    order = {s.id: i for i, s in enumerate(suite)}
    cases = sorted((saved[s.id] for s in suite if s.id in saved), key=lambda c: order[c["id"]])
    result = {
        "meta": meta,
        "summary": {**summarize(cases), "suite_cases": len(suite)},
        "judge": judge_summary(cases),
        "cases": cases,
    }
    (out / "results.json").write_text(json.dumps(result, indent=2))
    (out / "summary.md").write_text(markdown(result))
    (out / "report.html").write_text(html_report(result))
    return result


def partial_note(s: dict) -> str:
    if s["cases"] >= s.get("suite_cases", 0):
        return ""
    return f"Partial run: {s['cases']} of the {s['suite_cases']} cases in the suite were run."


def headline(s: dict) -> list[str]:
    lines = [f"Rule checks passed: {pct(s['rule_passed'], s['scored'])}."]
    if s["judged"]:
        lines.append(
            f"Flagged by the judge, uncalibrated: {s['judge_flagged']} of {s['judged']} judged answers. "
            f"Passed every check, the judge included: {pct(s['passed'], s['scored'])}."
        )
    return lines


def _flag_cell(g: dict) -> str:
    return f"{g['judge_flagged']} of {g['judged']}" if g["judged"] else "not judged"


def markdown(r: dict) -> str:
    s, m = r["summary"], r["meta"]
    lines = [
        f"# Evaluation of {m['target']}",
        "",
        f"Cases scored: {s['scored']} of {s['cases']} ({s['errors']} errors, left out of all rates).",
        "",
        *headline(s),
        "",
        *([partial_note(s), ""] if partial_note(s) else []),
        "## By group",
        "",
        "| Group | Passed rule checks | Flagged by the judge, uncalibrated | Errors |",
        "| --- | --- | --- | --- |",
    ]
    lines += [
        f"| {g} | {pct(v['rule_passed'], v['n'])} | {_flag_cell(v)} | {v['errors']} |"
        for g, v in s["groups"].items()
    ]
    lines += ["", "## Fix first", ""]
    if s["fix_first"]:
        lines += ["| Failure | Cases | Severity | Case ids |", "| --- | --- | --- | --- |"]
        lines += [
            f"| {f['tag']}{' (flagged by the judge, uncalibrated)' if f['judge'] else ''} | {f['count']} | {f['severity']} | {', '.join(f['cases'])} |"
            for f in s["fix_first"]
        ]
    else:
        lines.append("No failures.")
    j = r["judge"]
    if j["judged"] or j["errors"]:
        lines += [
            "",
            "## Judge",
            "",
            f"{j['judged']} answers judged, {j['unsupported']} marked unsupported, "
            f"{j['cached']} served from cache, {j['errors']} judge errors. Fresh calls: {j['calls']}, "
            f"{j['prompt_tokens']} prompt tokens, {j['completion_tokens']} completion tokens.",
            "",
            UNCALIBRATED,
        ]
    return "\n".join(lines) + "\n"


UNCALIBRATED = "Judge verdicts are uncalibrated until they have been compared with human labels."

CSS = """
body{font:15px/1.5 system-ui,sans-serif;margin:0;color:#1d2330;background:#f6f7f9}
main{max-width:1100px;margin:0 auto;padding:32px 20px}
h1{font-size:24px;margin:0 0 4px}h2{font-size:17px;margin:32px 0 10px}
.sub{color:#5b6475;margin:0 0 6px}.lead{font-size:20px;font-weight:600;margin:6px 0}
table{border-collapse:collapse;width:100%;background:#fff;border:1px solid #dde1e8;border-radius:8px}
th,td{padding:8px 12px;text-align:left;border-bottom:1px solid #eceef2;vertical-align:top}
th{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:#5b6475;background:#fafbfc}
.tag{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;background:#fde8e6;color:#9b2318;margin:0 4px 2px 0}
.ok{color:#17703a;font-weight:600}.bad{color:#b42318;font-weight:600}.err{color:#8a6100;font-weight:600}
summary{cursor:pointer}
.id{font-weight:600}
pre{white-space:pre-wrap;background:#f6f7f9;padding:10px;border-radius:6px;margin:6px 0}
.lbl{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:#5b6475;margin-top:10px}
label{font-size:14px}
"""

JS = """
const box=document.getElementById('only-fail');
box.onchange=()=>document.querySelectorAll('#cases tr[data-status]').forEach(d=>{
  d.style.display=(box.checked&&d.dataset.status==='pass')?'none':''});
"""


def _case_html(c: dict) -> str:
    e = html.escape
    status = "error" if c["status"] == "error" else ("pass" if c["passed"] else "fail")
    mark = {
        "pass": '<span class="ok">pass</span>',
        "fail": '<span class="bad">fail</span>',
        "error": '<span class="err">error</span>',
    }[status]
    tags = "".join(f'<span class="tag">{e(t)}</span>' for t in c.get("tags", []))
    if c["status"] == "error":
        return (
            f'<tr data-status="error"><td class="id">{e(c["id"])}</td><td>{mark}</td><td>{e(c["question"])}</td>'
            f'<td colspan="4">{e(c["error"])}</td></tr>'
        )
    answer = c["answer"]
    short = answer if len(answer) <= 140 else answer[:140].rstrip() + "..."
    cites = ", ".join(sorted({x["source"] for x in c["citations"]})) or "none"
    j = c.get("judge")
    judge = e(j["verdict"]) if j and "verdict" in j else ("error" if j else "n/a")
    detail = []
    if c.get("history"):
        detail.append('<div class="lbl">Earlier turns</div><pre>' + e("\n".join(c["history"])) + "</pre>")
    detail.append(f'<div class="lbl">Full answer (expected: {e(c["expect"])})</div><pre>{e(answer)}</pre>')
    snippets = "\n".join(f"{x['source']}: {x['text']}" for x in c["citations"]) or "none"
    detail.append(f'<div class="lbl">Cited snippets</div><pre>{e(snippets)}</pre>')
    checks = "<br>".join(
        f"{'pass' if k['passed'] else 'FAIL'}: {e(k['name'])} {e(k['detail'])}" for k in c["checks"]
    )
    detail.append(f'<div class="lbl">Checks</div><div>{checks}</div>')
    if j and "verdict" in j:
        claims = "; ".join(j["unsupported_claims"])
        detail.append(
            f'<div class="lbl">Judge</div><div>{e(j["verdict"])}. {e(j["reason"])} {e(claims)}</div>'
        )
    elif j:
        detail.append(f'<div class="lbl">Judge</div><div>error: {e(j["error"])}</div>')
    return (
        f'<tr data-status="{status}"><td class="id">{e(c["id"])}</td><td>{mark}</td><td>{e(c["question"])}</td>'
        f"<td><details><summary>{e(short)}</summary>{''.join(detail)}</details></td>"
        f"<td>{e(cites)}</td><td>{judge}</td><td>{tags}</td></tr>"
    )


def html_report(r: dict) -> str:
    e, s, m = html.escape, r["summary"], r["meta"]
    grows = "".join(
        f"<tr><td>{e(g)}</td><td>{v['rule_passed']}/{v['n']}</td><td>{_ci(v['rule_passed'], v['n'])}</td>"
        f"<td>{_flag_cell(v)}</td><td>{v['errors']}</td></tr>"
        for g, v in s["groups"].items()
    )
    frows = (
        "".join(
            f"<tr><td><span class='tag'>{e(f['tag'])}</span>{'<br>flagged by the judge, uncalibrated' if f['judge'] else ''}</td><td>{f['count']}</td><td>{f['severity']}</td>"
            f"<td>{e(TAGS[f['tag']][1])}</td><td>{e(', '.join(f['cases']))}</td></tr>"
            for f in s["fix_first"]
        )
        or "<tr><td colspan=5>No failures.</td></tr>"
    )
    note = f'<p class="sub">{UNCALIBRATED}</p>' if r.get("judge", {}).get("judged") else ""
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>Evaluation of {e(m["target"])}</title>
<style>{CSS}</style><main>
<h1>Evaluation of {e(m["target"])}</h1>
<p class="lead">{e(headline(s)[0])}</p>
<p class="sub">{e(" ".join(headline(s)[1:]))}</p>
<p class="sub">{s["errors"]} cases errored and are left out of every rate. Started {e(m["started"])}.</p>
{note}
<p class="sub bad">{partial_note(s)}</p>
<h2>By group</h2><table><tr><th>Group</th><th>Passed rule checks</th><th>95% interval</th><th>Flagged by the judge, uncalibrated</th><th>Errors</th></tr>{grows}</table>
<h2>Fix first</h2><p class="sub">Rule findings first, each part ordered by count times severity.</p>
<table><tr><th>Failure</th><th>Cases</th><th>Severity</th><th>Meaning</th><th>Case ids</th></tr>{frows}</table>
<h2>Every case</h2><p><label><input type="checkbox" id="only-fail"> Show only failures and errors</label></p>
<table id="cases"><tr><th>Case</th><th>Result</th><th>Question</th><th>Answer</th><th>Cited</th><th>Judge</th><th>Tags</th></tr>{"".join(_case_html(c) for c in r["cases"])}</table>
</main><script>{JS}</script></html>
"""


def _ci(k: int, n: int) -> str:
    if n == 0:
        return "n/a"
    lo, hi = wilson(k, n)
    return f"{lo:.0%} to {hi:.0%}"


def tag_table(cases: list[dict]) -> Counter:
    return Counter(t for c in cases if c["status"] == "ok" for t in c["tags"])

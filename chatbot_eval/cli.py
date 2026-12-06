import argparse
import json
import sys
from pathlib import Path

from . import calibrate as cal
from . import compare as cmp
from . import report
from .config import load_target_config
from .judge import Judge, MockJudge, load_env
from .runner import run_suite
from .scoring import make_scorer
from .seeded import write as write_faults
from .suite import load_suite
from .targets import build_target


def cmd_run(a) -> int:
    suite = load_suite(a.suite)
    if a.groups:
        suite = [s for s in suite if s.group in a.groups]
    if a.limit:
        suite = suite[: a.limit]
    cfg = load_target_config(a.target)
    if a.max_wait is not None:
        cfg["retry"] = {**cfg.get("retry", {}), "max_wait": a.max_wait}
    if a.fault:
        cfg["fault"] = a.fault
    target = build_target(cfg, suite)
    if not target.health():
        print(f"{target.name} did not answer its health check", file=sys.stderr)
        return 2
    out = Path(a.out)
    judge = None
    if a.judge == "mock":
        judge = MockJudge()
    elif a.judge == "http":
        judge = Judge.from_env(
            a.judge_cache or out / "judge_cache",
            **({"max_wait": a.max_wait} if a.max_wait is not None else {}),
        )
    scorer = make_scorer(cfg.get("refusal_patterns", []), judge)
    res = run_suite(target, suite, out, scorer=scorer, resume=a.resume, suite_path=a.suite)
    report.build(out, suite)
    print(f"done: {res['ok']} ok, {res['error']} errors in {res['seconds']}s")
    if res["stopped"]:
        print(f"stopped on a quota wait ({res['stopped']}). Run again with --resume.", file=sys.stderr)
        return 3
    return 0


def cmd_faults(a) -> int:
    rows = write_faults(load_suite(a.suite), Path(a.out))
    print(Path(a.out, "seeded_faults.md").read_text())
    return 0 if all(r["match"] for r in rows) else 1


def cmd_compare(a) -> int:
    c = cmp.compare(cmp.load(a.a), cmp.load(a.b), a.max_drop, a.max_lost)
    text = cmp.markdown(c, a.a_name, a.b_name)
    print(text)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text)
        Path(a.out).with_suffix(".json").write_text(json.dumps(c, indent=2))
    return 0


def cmd_check(a) -> int:
    c = cmp.compare(cmp.load(a.baseline), cmp.load(a.candidate), a.max_drop, a.max_lost)
    print(cmp.markdown(c, "baseline", "candidate"))
    if c["lost_pairs"] > a.max_errors:
        print(
            f"INCOMPLETE: {c['lost_pairs']} baseline cases have no usable candidate result "
            f"(errors or missing). Not a pass.",
            file=sys.stderr,
        )
        return 2
    if c["regressions"]:
        print(f"FAIL: regression in {', '.join(c['regressions'])}", file=sys.stderr)
        return 1
    print("ok: no group dropped past the limit")
    return 0


def _runs(items) -> dict:
    return dict(i.split("=", 1) for i in items)


def cmd_calibrate(a) -> int:
    runs = _runs(a.run)
    if a.action == "sample":
        n = cal.sample(runs, a.n, a.seed, Path(a.labels))
        print(f"wrote {n} answers to {a.labels}. Fill in my_label with supported or unsupported.")
        return 0
    r = cal.score(Path(a.labels), runs)
    if not r["labelled"]:
        print(f"Judge calibration is pending: 0 of {r['rows']} answers labelled.")
        return 0
    print(
        f"labelled {r['labelled']} of {r['rows']}; agreement {r['agreement']:.0%}; "
        f"Cohen's kappa {'undefined' if r['kappa'] is None else format(r['kappa'], '.2f')}"
    )
    print(json.dumps(r["confusion"], indent=2))
    if r["unrecognised"]:
        print("unrecognised labels in: " + ", ".join(r["unrecognised"]), file=sys.stderr)
    return 0


def _limits(p):
    p.add_argument(
        "--max-drop", type=float, default=0.10, help="largest allowed fall in a pass rate (0.10 = 10 points)"
    )
    p.add_argument("--max-lost", type=int, help="largest allowed net count of newly failing cases in a group")


def main(argv=None) -> int:
    load_env()
    p = argparse.ArgumentParser(prog="chatbot-eval")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run a scenario suite against a target")
    r.add_argument("--target", required=True, help="YAML file or preset name")
    r.add_argument("--suite", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--judge", choices=["none", "mock", "http"], default="none")
    r.add_argument("--judge-cache", help="default: <out>/judge_cache")
    r.add_argument("--resume", action="store_true")
    r.add_argument(
        "--max-wait",
        type=float,
        help="longest rate-limit wait in seconds to sleep out, target and judge (default 600); longer stops the run",
    )
    r.add_argument("--groups", nargs="*")
    r.add_argument("--limit", type=int)
    r.add_argument("--fault", help="for the mock target: the fault to seed")
    r.set_defaults(fn=cmd_run)
    f = sub.add_parser("faults", help="seed known faults into mock chatbots and check the harness flags them")
    f.add_argument("--suite", required=True)
    f.add_argument("--out", required=True)
    f.set_defaults(fn=cmd_faults)
    c = sub.add_parser("compare", help="paired comparison of two runs")
    c.add_argument("a", help="results.json or run directory")
    c.add_argument("b")
    c.add_argument("--a-name", default="A")
    c.add_argument("--b-name", default="B")
    c.add_argument("--out", help="write the table here (and a .json beside it)")
    _limits(c)
    c.set_defaults(fn=cmd_compare)
    k = sub.add_parser("check", help="exit 1 if a group regressed past the limit")
    k.add_argument("--baseline", required=True)
    k.add_argument("--candidate", required=True)
    k.add_argument(
        "--max-errors", type=int, default=0, help="baseline cases allowed to lack a candidate result"
    )
    _limits(k)
    k.set_defaults(fn=cmd_check)
    b = sub.add_parser(
        "calibrate", help="sample answers for hand labelling, or score the labels against the judge"
    )
    b.add_argument("action", choices=["sample", "score"])
    b.add_argument("--run", action="append", required=True, metavar="NAME=PATH")
    b.add_argument("--labels", default="labels/judge_calibration.csv")
    b.add_argument("--n", type=int, default=40)
    b.add_argument("--seed", type=int, default=1)
    b.set_defaults(fn=cmd_calibrate)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())

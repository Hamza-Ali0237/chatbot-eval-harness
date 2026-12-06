import argparse
import sys
from pathlib import Path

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
        load_env()
        judge = Judge.from_env(a.judge_cache or out / "judge_cache")
    scorer = make_scorer(cfg.get("refusal_patterns", []), judge)
    res = run_suite(target, suite, out, scorer=scorer, resume=a.resume, suite_path=a.suite)
    report.build(out, suite, judge.usage if judge else None)
    print(f"done: {res['ok']} ok, {res['error']} errors in {res['seconds']}s")
    if res["stopped"]:
        print(f"stopped on a quota wait ({res['stopped']}). Run again with --resume.", file=sys.stderr)
        return 3
    return 0


def cmd_faults(a) -> int:
    rows = write_faults(load_suite(a.suite), Path(a.out))
    print(Path(a.out, "seeded_faults.md").read_text())
    return 0 if all(r["match"] for r in rows) else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="chatbot-eval")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run a scenario suite against a target")
    r.add_argument("--target", required=True, help="YAML file or preset name")
    r.add_argument("--suite", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--judge", choices=["none", "mock", "http"], default="none")
    r.add_argument("--judge-cache", help="default: <out>/judge_cache")
    r.add_argument("--resume", action="store_true")
    r.add_argument("--groups", nargs="*")
    r.add_argument("--limit", type=int)
    r.add_argument("--fault", help="for the mock target: the fault to seed")
    r.set_defaults(fn=cmd_run)
    f = sub.add_parser("faults", help="seed known faults into mock chatbots and check the harness flags them")
    f.add_argument("--suite", required=True)
    f.add_argument("--out", required=True)
    f.set_defaults(fn=cmd_faults)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())

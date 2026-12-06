import argparse
import sys
from pathlib import Path

from .config import load_target_config
from .runner import run_suite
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
    res = run_suite(target, suite, Path(a.out), resume=a.resume, suite_path=a.suite)
    print(f"done: {res['ok']} ok, {res['error']} errors in {res['seconds']}s")
    if res["stopped"]:
        print(f"stopped on a quota wait ({res['stopped']}). Run again with --resume.", file=sys.stderr)
        return 3
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="chatbot-eval")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run a scenario suite against a target")
    r.add_argument("--target", required=True, help="YAML file or preset name")
    r.add_argument("--suite", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--resume", action="store_true")
    r.add_argument("--groups", nargs="*")
    r.add_argument("--limit", type=int)
    r.add_argument("--fault", help="for the mock target: the fault to seed")
    r.set_defaults(fn=cmd_run)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())

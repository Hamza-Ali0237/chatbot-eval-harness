import hashlib
import json
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from .suite import Scenario
from .targets import QuotaStop, TargetError

Scorer = Callable[[Scenario, dict], dict]


def suite_hash(suite: list[Scenario]) -> str:
    blob = json.dumps([vars(s) for s in suite], sort_keys=True).encode()
    return hashlib.sha256(blob).hexdigest()[:16]


def load_cases(out: Path) -> dict[str, dict]:
    """Latest saved record per case id. A case that errored earlier and was
    retried on resume appears twice; the later line wins."""
    path = out / "cases.jsonl"
    cases: dict[str, dict] = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                cases[rec["id"]] = rec
    return cases


class _Sessions:
    def __init__(self, target):
        self.target, self.local, self.opened = target, threading.local(), []

    def get(self):
        if self.target.isolation == "per_case":
            return self.target.open_session()
        if not hasattr(self.local, "s"):
            self.local.s = self.target.open_session()
            self.opened.append(self.local.s)
        return self.local.s

    def release(self, session):
        if self.target.isolation == "per_case":
            session.close()

    def close_all(self):
        for s in self.opened:
            s.close()


def _run_case(sc: Scenario, sessions: _Sessions, scorer: Scorer | None) -> dict:
    rec = {
        "id": sc.id,
        "group": sc.group,
        "expect": sc.expect,
        "question": sc.question,
        "history": sc.history,
        "evidence": sc.evidence,
        "status": "ok",
    }
    session = None
    try:
        # Opening the session uploads the documents, which can fail too.
        t0 = time.monotonic()
        session = sessions.get()
        rec["setup_seconds"] = round(time.monotonic() - t0, 2)
        for q in sc.history:
            session.ask(q)
        reply = session.ask(sc.question)
        rec.update(
            answer=reply.answer,
            citations=reply.citations,
            refused_flag=reply.refused,
            latency=round(reply.latency, 3),
        )
        if scorer:
            rec.update(scorer(sc, rec))
    except TargetError as e:
        rec.update(status="error", error=str(e), error_kind=e.kind)
    finally:
        if session is not None:
            sessions.release(session)
    return rec


def run_suite(
    target,
    suite: list[Scenario],
    out: Path,
    scorer: Scorer | None = None,
    resume: bool = False,
    say=print,
    suite_path: str = "",
) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    meta_path, cases_path = out / "meta.json", out / "cases.jsonl"
    h = suite_hash(suite)
    done: dict[str, dict] = {}
    if resume and meta_path.exists():
        if json.loads(meta_path.read_text())["suite_hash"] != h:
            raise SystemExit("the suite changed since this run started; start a new run directory")
        done = {k: v for k, v in load_cases(out).items() if v["status"] == "ok"}
    elif cases_path.exists() and cases_path.stat().st_size:
        raise SystemExit(f"{out} already holds a run; pass --resume or use another --out")
    if not (resume and meta_path.exists()):
        meta_path.write_text(
            json.dumps(
                {
                    "target": target.name,
                    "suite": Path(suite_path).name,
                    "suite_hash": h,
                    "started": datetime.now(UTC).isoformat(timespec="seconds"),
                },
                indent=2,
            )
        )

    todo = [s for s in suite if s.id not in done]
    say(f"{len(done)} cases already saved, {len(todo)} to run against {target.name}")
    lock, stop = threading.Lock(), threading.Event()
    sessions, counts = _Sessions(target), {"ok": 0, "error": 0}
    stopped = ""

    def work(sc: Scenario):
        nonlocal stopped
        if stop.is_set():
            return
        try:
            rec = _run_case(sc, sessions, scorer)
        except QuotaStop as e:
            stopped = str(e)
            stop.set()
            return
        with lock:
            with cases_path.open("a") as f:
                f.write(json.dumps(rec) + "\n")
                f.flush()
            counts[rec["status"]] += 1
            say(f"  {sc.id} {rec['status']}" + (f" ({rec['error']})" if rec["status"] == "error" else ""))

    t0 = time.monotonic()
    try:
        with ThreadPoolExecutor(max_workers=max(1, target.concurrency)) as pool:
            list(pool.map(work, todo))
    finally:
        sessions.close_all()
    return {
        "ok": counts["ok"],
        "error": counts["error"],
        "stopped": stopped,
        "seconds": round(time.monotonic() - t0, 1),
    }

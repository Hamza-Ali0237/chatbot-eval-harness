import json
from pathlib import Path

import pytest

from chatbot_eval.runner import load_cases, run_suite
from chatbot_eval.suite import load_suite
from chatbot_eval.targets import MockTarget, QuotaStop, TargetError

SUITE = load_suite(Path(__file__).parent.parent / "examples" / "compass" / "scenarios.yaml")


def mock(fault="none"):
    return MockTarget({"fault": fault}, SUITE)


def test_every_case_is_saved(tmp_path):
    res = run_suite(mock(), SUITE, tmp_path, say=lambda m: None)
    assert res["ok"] == len(SUITE) and res["error"] == 0
    assert set(load_cases(tmp_path)) == {s.id for s in SUITE}


def test_follow_up_history_is_asked_first(tmp_path):
    sessions = []
    t = mock()
    open_session = t.open_session
    t.open_session = lambda: sessions.append(open_session()) or sessions[-1]
    sc = next(s for s in SUITE if s.id == "U01")
    run_suite(t, [sc], tmp_path, say=lambda m: None)
    assert sessions[0].history == [sc.history[0], sc.question]


def test_resume_skips_saved_cases(tmp_path):
    def fail(n):
        return n == 11

    fail.exc = QuotaStop("daily")
    first = run_suite(Flaky(fail), SUITE, tmp_path, say=lambda m: None)
    assert first["stopped"] and len(load_cases(tmp_path)) == 10
    asked = []
    t = mock()
    t.concurrency = 1
    open_session = t.open_session

    def counting():
        s = open_session()
        ask = s.ask
        s.ask = lambda q: asked.append(q) or ask(q)
        return s

    t.open_session = counting
    res = run_suite(t, SUITE, tmp_path, resume=True, say=lambda m: None)
    assert res["ok"] == len(SUITE) - 10 and len(load_cases(tmp_path)) == len(SUITE)
    assert SUITE[0].question not in asked


def test_existing_run_needs_resume(tmp_path):
    run_suite(mock(), SUITE[:3], tmp_path, say=lambda m: None)
    with pytest.raises(SystemExit):
        run_suite(mock(), SUITE[:3], tmp_path, say=lambda m: None)


def test_resume_refuses_a_changed_suite(tmp_path):
    run_suite(mock(), SUITE[:3], tmp_path, say=lambda m: None)
    with pytest.raises(SystemExit):
        run_suite(mock(), SUITE[:4], tmp_path, resume=True, say=lambda m: None)


class Flaky:
    name, concurrency, isolation = "flaky", 1, "per_case"

    def __init__(self, fail):
        self.fail, self.n = fail, 0

    def open_session(self):
        self.n += 1
        fail, n = self.fail, self.n

        class S:
            def ask(self, q):
                if fail(n):
                    raise fail.exc
                from chatbot_eval.targets import Reply

                return Reply("ok")

            def close(self):
                pass

        return S()


def test_errors_are_recorded_not_scored_and_retried_on_resume(tmp_path):
    def fail(n):
        return n == 2

    fail.exc = TargetError("http_503", "down")
    t = Flaky(fail)
    run_suite(t, SUITE[:3], tmp_path, say=lambda m: None)
    cases = load_cases(tmp_path)
    assert [cases[s.id]["status"] for s in SUITE[:3]] == ["ok", "error", "ok"]
    t.fail = lambda n: False
    run_suite(t, SUITE[:3], tmp_path, resume=True, say=lambda m: None)
    assert load_cases(tmp_path)[SUITE[1].id]["status"] == "ok"


def test_quota_stop_saves_progress_and_halts(tmp_path):
    def fail(n):
        return n == 3

    fail.exc = QuotaStop("daily")
    res = run_suite(Flaky(fail), SUITE[:6], tmp_path, say=lambda m: None)
    assert res["stopped"] == "daily"
    saved = (tmp_path / "cases.jsonl").read_text().splitlines()
    assert [json.loads(x)["id"] for x in saved] == [s.id for s in SUITE[:2]]


def test_saved_case_carries_its_evidence_quotes(tmp_path):
    run_suite(mock(), SUITE[:1], tmp_path, say=lambda m: None)
    assert load_cases(tmp_path)[SUITE[0].id]["evidence"] == SUITE[0].evidence


class UploadFails:
    name, concurrency, isolation = "up", 1, "per_case"

    def open_session(self):
        raise TargetError("timeout", "upload took too long")


def test_a_failed_document_upload_is_an_error_not_a_crash(tmp_path):
    res = run_suite(UploadFails(), SUITE[:3], tmp_path, say=lambda m: None)
    assert res["error"] == 3 and load_cases(tmp_path)[SUITE[0].id]["error_kind"] == "timeout"

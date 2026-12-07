import json

import httpx
import pytest

from chatbot_eval import judge as J
from chatbot_eval.judge import Judge, JudgeError, MockJudge, parse_duration, parse_verdict
from chatbot_eval.scoring import make_scorer
from chatbot_eval.suite import Scenario
from chatbot_eval.targets import QuotaStop

SC = Scenario(
    id="X",
    group="factual",
    question="How long?",
    expect="answer",
    sources=["a.md"],
    evidence=["four hours per pay period"],
)
REC = {"answer": "Four hours per pay period. [1]", "citations": [{"source": "a.md", "text": "four hours"}]}


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    waits = []
    monkeypatch.setattr(J, "_sleep", waits.append)
    return waits


def reply(verdict="supported", headers=None, status=200):
    body = {
        "choices": [{"message": {"content": json.dumps({"verdict": verdict, "reason": "r"})}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 20},
    }
    return httpx.Response(status, json=body, headers=headers or {})


def judge(handler, tmp_path):
    return Judge("http://j/v1", "m", "k", tmp_path, transport=httpx.MockTransport(handler))


def test_request_is_temperature_zero_and_carries_the_rubric(tmp_path):
    seen = {}

    def h(req):
        seen.update(json.loads(req.content))
        return reply()

    judge(h, tmp_path).grade(SC, REC)
    assert seen["temperature"] == 0 and "groundedness" in seen["messages"][0]["content"]
    assert "four hours per pay period" in seen["messages"][1]["content"]


def test_second_identical_call_comes_from_disk_cache(tmp_path):
    calls = []
    j = judge(lambda r: calls.append(1) or reply(), tmp_path)
    assert j.grade(SC, REC)["cached"] is False
    again = judge(lambda r: calls.append(1) or reply(), tmp_path).grade(SC, REC)
    assert again["cached"] is True and len(calls) == 1


def test_cache_key_includes_the_rubric_version(tmp_path):
    j = judge(lambda r: reply(), tmp_path)
    messages = J.build_messages(SC, REC, j.rubric)
    k1 = j._key(messages)
    j.version = "groundedness_v2"
    assert j._key(messages) != k1


def test_usage_counts_tokens_and_cache_hits(tmp_path):
    j = judge(lambda r: reply(), tmp_path)
    j.grade(SC, REC)
    j.grade(SC, REC)
    assert j.usage["calls"] == 1 and j.usage["cache_hits"] == 1 and j.usage["prompt_tokens"] == 100


def test_429_waits_for_retry_after_then_succeeds(tmp_path, no_sleep):
    calls = iter([429, 200])
    j = judge(
        lambda r: reply() if next(calls) == 200 else httpx.Response(429, headers={"retry-after": "5"}),
        tmp_path,
    )
    assert j.grade(SC, REC)["verdict"] == "supported" and no_sleep == [5.0]


def test_daily_quota_wait_stops_the_run(tmp_path):
    j = judge(lambda r: httpx.Response(429, headers={"retry-after": "7200"}), tmp_path)
    with pytest.raises(QuotaStop):
        j.grade(SC, REC)


def test_pacer_waits_when_the_token_budget_is_low(tmp_path, no_sleep, monkeypatch):
    monkeypatch.setattr(J, "_clock", lambda: 0.0)
    hdr = {
        "x-ratelimit-remaining-tokens": "100",
        "x-ratelimit-reset-tokens": "2.5s",
        "x-ratelimit-remaining-requests": "50",
        "x-ratelimit-reset-requests": "1m",
    }
    j = judge(lambda r: reply(headers=hdr), tmp_path)
    j.grade(SC, REC)
    other = {**REC, "answer": "Different answer text."}
    j.grade(SC, other)
    assert no_sleep and abs(no_sleep[0] - 2.55) < 1e-6


def test_pacer_stops_when_the_request_budget_resets_tomorrow(tmp_path, monkeypatch):
    monkeypatch.setattr(J, "_clock", lambda: 0.0)
    hdr = {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "20h"}
    j = judge(lambda r: reply(headers=hdr), tmp_path)
    j.grade(SC, REC)
    with pytest.raises(QuotaStop):
        j.grade(SC, {**REC, "answer": "Other."})


def test_durations_parse():
    assert parse_duration("7.66s") == pytest.approx(7.66)
    assert parse_duration("2m59.56s") == pytest.approx(179.56)
    assert parse_duration("1h2m3s") == 3723 and parse_duration("12") == 12 and parse_duration("soon") is None


def test_verdict_parsing_is_strict():
    assert (
        parse_verdict('noise {"verdict": "unsupported", "unsupported_claims": ["x"]} noise')["verdict"]
        == "unsupported"
    )
    with pytest.raises(JudgeError):
        parse_verdict('{"verdict": "maybe"}')
    with pytest.raises(JudgeError):
        parse_verdict("no json")


def test_judge_only_runs_on_non_refusals_that_should_answer(tmp_path):
    calls = []
    j = judge(lambda r: calls.append(1) or reply("unsupported"), tmp_path)
    score = make_scorer(judge=j)
    refused = score(SC, {"answer": "I do not know.", "citations": [], "refused_flag": None})
    assert not calls and refused["judge"] is None and refused["tags"] == ["over_refusal"]
    near = Scenario(id="N", group="near-miss", question="q", expect="refuse")
    score(near, REC)
    assert not calls
    out = score(SC, REC)
    assert len(calls) == 1 and out["tags"] == ["unsupported_claim"] and out["passed"] is False


def test_judge_failure_is_recorded_not_counted_as_a_failure(tmp_path):
    j = judge(lambda r: httpx.Response(400, text="bad"), tmp_path)
    out = make_scorer(judge=j)(SC, REC)
    assert "error" in out["judge"] and out["tags"] == [] and out["passed"] is True


def test_mock_judge_flags_an_invented_sentence():
    ok = MockJudge().grade(SC, REC)
    bad = MockJudge().grade(
        SC, {**REC, "answer": REC["answer"] + " Staff also get a quarterly wellness stipend."}
    )
    assert ok["verdict"] == "supported" and bad["verdict"] == "unsupported"


def test_raised_max_wait_sleeps_out_a_long_retry_after(tmp_path, no_sleep):
    calls = iter([429, 200])
    j = Judge(
        "http://j/v1",
        "m",
        "k",
        tmp_path,
        max_wait=2400,
        transport=httpx.MockTransport(
            lambda r: reply() if next(calls) == 200 else httpx.Response(429, headers={"retry-after": "1631"})
        ),
    )
    assert j.grade(SC, REC)["verdict"] == "supported" and no_sleep == [1631.0]

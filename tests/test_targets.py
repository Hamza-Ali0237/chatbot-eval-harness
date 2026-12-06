import json

import httpx
import pytest

from chatbot_eval import targets
from chatbot_eval.config import load_target_config
from chatbot_eval.targets import HttpSession, QuotaStop, TargetError

CFG = {
    "name": "t",
    "base_url": "http://x",
    "timeout": 5,
    "documents": {"path": "/documents", "field": "file"},
    "ask": {"path": "/ask", "field": "question"},
    "response": {
        "answer": "answer",
        "citations": "citations",
        "citation_source": "filename",
        "citation_text": "snippet",
    },
    "retry": {"on_503": 2, "on_429": 2, "backoff": 1.0, "max_wait": 100},
}


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    waits = []
    monkeypatch.setattr(targets, "_sleep", waits.append)
    return waits


def session(handler, cfg=CFG):
    return HttpSession(cfg, transport=httpx.MockTransport(handler))


def ok(**body):
    return httpx.Response(200, json={"answer": "a", "citations": [], **body})


def test_maps_answer_and_citations():
    def h(req):
        assert json.loads(req.content) == {"question": "q"}
        return ok(citations=[{"filename": "d.md", "snippet": "s"}])

    r = session(h).ask("q")
    assert r.answer == "a" and r.citations == [{"source": "d.md", "text": "s"}]
    assert r.refused is None


def test_refusal_flag_mapping():
    cfg = {
        **CFG,
        "response": {
            **CFG["response"],
            "refusal_flag": {"path": "grounded", "refused_when": False},
        },
    }
    assert session(lambda r: ok(grounded=False), cfg).ask("q").refused is True
    assert session(lambda r: ok(grounded=True), cfg).ask("q").refused is False


def test_retries_503_then_succeeds(no_sleep):
    calls = iter([503, 503, 200])
    s = session(lambda r: ok() if next(calls) == 200 else httpx.Response(503, json={"detail": "x"}))
    assert s.ask("q").answer == "a"
    assert no_sleep == [1.0, 2.0]


def test_503_gives_up_with_the_servers_detail():
    s = session(lambda r: httpx.Response(503, json={"detail": "GROQ_API_KEY is not set"}))
    with pytest.raises(TargetError) as e:
        s.ask("q")
    assert e.value.kind == "http_503" and "GROQ_API_KEY" in str(e.value)


def test_429_honours_retry_after(no_sleep):
    calls = iter([429, 200])
    s = session(lambda r: ok() if next(calls) == 200 else httpx.Response(429, headers={"Retry-After": "7"}))
    s.ask("q")
    assert no_sleep == [7.0]


def test_429_without_header_backs_off_exponentially(no_sleep):
    calls = iter([429, 429, 200])
    s = session(lambda r: ok() if next(calls) == 200 else httpx.Response(429))
    s.ask("q")
    assert no_sleep == [1.0, 2.0]


def test_long_retry_after_is_a_quota_stop():
    s = session(lambda r: httpx.Response(429, headers={"Retry-After": "9000"}, json={"detail": "daily"}))
    with pytest.raises(QuotaStop):
        s.ask("q")


def test_timeout_is_a_target_error():
    def h(req):
        raise httpx.ReadTimeout("slow")

    with pytest.raises(TargetError) as e:
        session(h).ask("q")
    assert e.value.kind == "timeout"


def test_upload_sends_one_multipart_file_each(tmp_path):
    seen = []
    (tmp_path / "a.md").write_text("A")
    (tmp_path / "b.md").write_text("B")
    s = session(lambda r: seen.append(r.content) or httpx.Response(200, json={}))
    s.upload(sorted(tmp_path.iterdir()))
    assert len(seen) == 2 and b'name="file"; filename="a.md"' in seen[0]


def test_cookie_is_kept_between_calls():
    def h(req):
        if req.url.path == "/documents":
            return httpx.Response(200, json={}, headers={"set-cookie": "sid=abc; Path=/"})
        assert req.headers["cookie"] == "sid=abc"
        return ok()

    s = session(h)
    s.upload([])
    s._send("POST", "/documents", files={"file": ("a", b"x")})
    s.ask("q")


def test_compass_preset_loads_and_overrides(tmp_path):
    f = tmp_path / "t.yaml"
    f.write_text("preset: compass\nbase_url: http://other:9\nconcurrency: 3\n")
    cfg = load_target_config(f)
    assert cfg["base_url"] == "http://other:9" and cfg["concurrency"] == 3
    assert cfg["ask"]["path"] == "/ask" and cfg["isolation"] == "per_case"


def test_raised_max_wait_sleeps_out_a_long_retry_after(no_sleep):
    calls = iter([429, 200])
    cfg = {**CFG, "retry": {"max_wait": 2400}}
    s = session(
        lambda r: ok() if next(calls) == 200 else httpx.Response(429, headers={"Retry-After": "1631"}), cfg
    )
    s.ask("q")
    assert no_sleep == [1631.0]

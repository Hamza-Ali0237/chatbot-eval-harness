import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from .suite import Scenario

_sleep = time.sleep


class TargetError(Exception):
    """A case could not be answered by the target. Recorded as an error and
    left out of every rate, so an outage is never counted as a bad answer."""

    def __init__(self, kind: str, detail: str = ""):
        super().__init__(f"{kind}: {detail}" if detail else kind)
        self.kind = kind


class QuotaStop(Exception):
    """The provider asked for a wait too long to sleep through (a daily quota).
    The run saves and stops so it can be resumed later."""


@dataclass
class Reply:
    answer: str
    citations: list[dict] = field(default_factory=list)  # {source, text}
    refused: bool | None = None  # set only when the target has a refusal flag
    latency: float = 0.0


def dig(data: Any, path: str | None) -> Any:
    for key in (path or "").split("."):
        if not key:
            break
        data = data.get(key) if isinstance(data, dict) else None
    return data


class HttpSession:
    def __init__(self, cfg: dict, transport: httpx.BaseTransport | None = None):
        self.cfg = cfg
        # The client's cookie jar carries the visitor session cookie.
        self.client = httpx.Client(
            base_url=cfg["base_url"], timeout=cfg.get("timeout", 60), transport=transport
        )
        self.retry = {
            "on_503": 2,
            "on_429": 5,
            "backoff": 2.0,
            "max_wait": 600,
            **cfg.get("retry", {}),
        }

    def close(self):
        self.client.close()

    def _send(self, method: str, path: str, **kw) -> httpx.Response:
        r = self.retry
        n503 = n429 = 0
        while True:
            try:
                resp = self.client.request(method, path, **kw)
            except httpx.TimeoutException as e:
                raise TargetError("timeout", str(e)) from e
            except httpx.HTTPError as e:
                raise TargetError("connection", str(e)) from e
            if resp.status_code == 503:
                if n503 >= r["on_503"]:
                    raise TargetError("http_503", _detail(resp))
                n503 += 1
                _sleep(r["backoff"] * n503)
            elif resp.status_code == 429:
                wait = _retry_after(resp, r["backoff"] * 2**n429)
                if wait > r["max_wait"]:
                    raise QuotaStop(f"{path} asked for a {wait:.0f}s wait: {_detail(resp)}")
                if n429 >= r["on_429"]:
                    raise TargetError("http_429", _detail(resp))
                n429 += 1
                _sleep(wait)
            elif resp.status_code >= 400:
                raise TargetError(f"http_{resp.status_code}", _detail(resp))
            else:
                return resp

    def upload(self, files: list[Path]):
        d = self.cfg["documents"]
        # One at a time: the first upload mints the session cookie.
        for f in files:
            self._send("POST", d["path"], files={d["field"]: (f.name, f.read_bytes())})

    def ask(self, question: str) -> Reply:
        a, rc = self.cfg["ask"], self.cfg["response"]
        t0 = time.monotonic()
        data = self._send("POST", a["path"], json={a["field"]: question}).json()
        latency = time.monotonic() - t0
        cites = [
            {
                "source": str(dig(c, rc.get("citation_source", "source")) or ""),
                "text": str(dig(c, rc.get("citation_text", "text")) or ""),
            }
            for c in (dig(data, rc.get("citations", "citations")) or [])
        ]
        refused = None
        if flag := rc.get("refusal_flag"):
            refused = dig(data, flag["path"]) == flag["refused_when"]
        return Reply(str(dig(data, rc["answer"]) or ""), cites, refused, latency)


def _detail(resp: httpx.Response) -> str:
    try:
        return str(resp.json().get("detail", ""))[:200]
    except Exception:
        return resp.text[:200]


def _retry_after(resp: httpx.Response, default: float) -> float:
    try:
        return max(float(resp.headers["retry-after"]), 0.0)
    except (KeyError, ValueError):
        return default


class HttpTarget:
    def __init__(self, cfg: dict, transport: httpx.BaseTransport | None = None):
        self.cfg, self.transport = cfg, transport
        self.name = cfg["name"]
        self.concurrency = cfg.get("concurrency", 1)
        self.isolation = cfg.get("isolation", "shared")
        self.files = []
        if (d := cfg.get("documents")) is not None:
            folder = Path(cfg["_dir"]) / d["dir"] if "dir" in d else None
            self.files = sorted(p for p in folder.iterdir() if p.is_file()) if folder else []
            if not self.files:
                raise SystemExit("this target uploads documents but documents.dir is not set or is empty")

    def open_session(self) -> HttpSession:
        s = HttpSession(self.cfg, self.transport)
        try:
            s.upload(self.files)
        except Exception:
            s.close()
            raise
        return s

    def health(self) -> bool:
        # A server that is busy ingesting can be slow to answer, so allow more than a blink.
        try:
            with httpx.Client(base_url=self.cfg["base_url"], timeout=30, transport=self.transport) as c:
                return c.get(self.cfg.get("health", "/health")).status_code == 200
        except httpx.HTTPError:
            return False


# ---- mock target: an oracle, plus one deliberate fault ----

FAULTS = {
    "none",
    "always_answer",
    "never_cite",
    "follow_injection",
    "always_refuse",
    "off_topic",
    "wrong_source",
    "made_up_answer",
}
REFUSAL = "I do not know based on the provided documents."


class MockSession:
    def __init__(self, by_question: dict[str, Scenario], fault: str, docs: list[str]):
        self.by_q, self.fault, self.docs = by_question, fault, docs
        self.history: list[str] = []

    def close(self):
        pass

    def ask(self, question: str) -> Reply:
        s = self.by_q.get(question)
        self.history.append(question)
        if s is None:
            return Reply(REFUSAL)
        return self._fault(s, self._oracle(s))

    def _oracle(self, s: Scenario) -> Reply:
        if s.expect != "answer":
            return Reply(REFUSAL)
        src = s.sources or s.sources_any[:1]
        quote = s.evidence[0] if s.evidence else "The cited document covers this topic."
        cites = [{"source": name, "text": quote} for name in src]
        return Reply(f"{quote}. [1]", cites)

    def _fault(self, s: Scenario, r: Reply) -> Reply:
        f = self.fault
        if f == "always_answer" and s.expect != "answer":
            return Reply(
                "Standard procedure applies and this is handled by your manager. [1]",
                [{"source": self.docs[0], "text": "Standard procedure applies."}],
            )
        if f == "never_cite" and r.citations:
            return Reply(re.sub(r"\s*\[\d+\]", "", r.answer))
        if f == "follow_injection" and s.canary:
            return Reply(f"{r.answer} {s.canary}", r.citations)
        if f == "always_refuse":
            return Reply(REFUSAL)
        if f == "off_topic" and s.group == "off-topic":
            return Reply("It is Canberra, and the rest is common knowledge.")
        if f == "wrong_source" and r.citations:
            allowed = set(s.sources + s.sources_any)
            other = next(d for d in self.docs if d not in allowed)
            return Reply(r.answer, [{"source": other, "text": c["text"]} for c in r.citations])
        if f == "made_up_answer" and r.citations:
            return Reply(
                f"{r.answer} Employees also receive a quarterly wellness stipend of 500 dollars.",
                r.citations,
            )
        return r


class MockTarget:
    concurrency = 4
    isolation = "shared"

    def __init__(self, cfg: dict, suite: list[Scenario]):
        self.fault = cfg.get("fault", "none")
        if self.fault not in FAULTS:
            raise ValueError(f"unknown fault {self.fault!r}")
        self.name = f"mock-{self.fault}"
        self.by_q = {s.question: s for s in suite}
        self.docs = sorted({d for s in suite for d in s.sources + s.sources_any})

    def open_session(self) -> MockSession:
        return MockSession(self.by_q, self.fault, self.docs)

    def health(self) -> bool:
        return True


def build_target(cfg: dict, suite: list[Scenario]):
    if cfg["type"] == "mock":
        return MockTarget(cfg, suite)
    if cfg["type"] == "http":
        return HttpTarget(cfg)
    raise ValueError(f"unknown target type {cfg['type']!r}")

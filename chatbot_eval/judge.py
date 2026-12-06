import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path

import httpx

from .suite import Scenario
from .targets import QuotaStop

RUBRIC = Path(__file__).parent / "rubrics" / "groundedness_v1.md"
DAILY_WAIT_LIMIT = 600
_sleep = time.sleep
_clock = time.monotonic

_UNITS = re.compile(r"(\d+(?:\.\d+)?)(ms|h|m|s)")
_SECONDS = {"h": 3600.0, "m": 60.0, "s": 1.0, "ms": 0.001}


def parse_duration(text: str | None) -> float | None:
    """Rate-limit reset values come as '7.66s', '2m59.56s' or a bare number."""
    if not text:
        return None
    text = text.strip()
    try:
        return float(text)
    except ValueError:
        pass
    parts = _UNITS.findall(text)
    if not parts or "".join(n + u for n, u in parts) != text:
        return None
    return sum(float(n) * _SECONDS[u] for n, u in parts)


def load_env(path: str | Path = ".env") -> None:
    """Fill os.environ from a gitignored .env without overriding real variables."""
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


class JudgeError(Exception):
    pass


def rubric_version(text: str) -> str:
    m = re.match(r"version:\s*(\S+)", text)
    return m.group(1) if m else "unversioned"


def build_messages(sc: Scenario, rec: dict, rubric: str) -> list[dict]:
    snippets = "\n".join(f"- ({c['source']}) {c['text']}" for c in rec.get("citations", [])) or "(none)"
    quotes = "\n".join(f"- {q}" for q in sc.evidence) or "(none given)"
    earlier = "\n".join(f"- {q}" for q in sc.history) or "(none)"
    user = (
        f"Earlier questions:\n{earlier}\n\nQuestion:\n{sc.question}\n\nAnswer:\n{rec['answer']}\n\n"
        f"Evidence quotes:\n{quotes}\n\nCited snippets:\n{snippets}"
    )
    return [{"role": "system", "content": rubric}, {"role": "user", "content": user}]


def parse_verdict(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise JudgeError(f"judge reply had no JSON: {text[:120]!r}")
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError as e:
        raise JudgeError(f"judge reply was not valid JSON: {e}") from e
    if data.get("verdict") not in ("supported", "unsupported"):
        raise JudgeError(f"unexpected verdict {data.get('verdict')!r}")
    return {
        "verdict": data["verdict"],
        "unsupported_claims": list(data.get("unsupported_claims", [])),
        "reason": str(data.get("reason", "")),
    }


class Pacer:
    """Waits using the provider's own rate-limit headers, so the judge slows
    down before a 429 instead of after. With no headers it does not pace and
    relies on Retry-After handling."""

    def __init__(self, max_wait: float = DAILY_WAIT_LIMIT):
        self.max_wait = max_wait
        self.tokens: int | None = None
        self.tokens_reset = 0.0
        self.requests: int | None = None
        self.requests_reset = 0.0
        self.estimate = 1500
        self.slept = 0.0
        self.headers_seen = False

    def before(self):
        now = _clock()
        if self.requests is not None and self.requests <= 0 and now < self.requests_reset:
            wait = self.requests_reset - now
            if wait > self.max_wait:
                raise QuotaStop(f"judge request budget resets in {wait:.0f}s")
            self._wait(wait)
        elif self.tokens is not None and self.tokens < self.estimate and now < self.tokens_reset:
            self._wait(self.tokens_reset - now)

    def _wait(self, s: float):
        self.slept += s
        _sleep(s + 0.05)

    def after(self, headers):
        t, r = headers.get("x-ratelimit-remaining-tokens"), headers.get("x-ratelimit-remaining-requests")
        if t is None and r is None:
            return
        self.headers_seen = True
        now = _clock()
        if t is not None and t.isdigit():
            self.tokens = int(t)
            self.tokens_reset = now + (parse_duration(headers.get("x-ratelimit-reset-tokens")) or 0)
        if r is not None and r.isdigit():
            self.requests = int(r)
            self.requests_reset = now + (parse_duration(headers.get("x-ratelimit-reset-requests")) or 0)


class Judge:
    """Grades groundedness through any OpenAI-compatible chat endpoint at
    temperature 0. Every reply is cached on disk, keyed by rubric version,
    model and the exact prompt, so a re-run costs nothing."""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str,
        cache_dir: str | Path,
        transport: httpx.BaseTransport | None = None,
        max_retries: int = 6,
        max_wait: float = DAILY_WAIT_LIMIT,
    ):
        self.model, self.max_retries, self.max_wait = model, max_retries, max_wait
        self.rubric = RUBRIC.read_text()
        self.version = rubric_version(self.rubric)
        self.cache = Path(cache_dir)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.client = httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=120,
            transport=transport,
            headers={"Authorization": f"Bearer {api_key}"},
        )
        self.pacer, self.lock = Pacer(max_wait), threading.Lock()
        self.usage = {"calls": 0, "cache_hits": 0, "retries": 0, "prompt_tokens": 0, "completion_tokens": 0}

    @classmethod
    def from_env(cls, cache_dir: str | Path, **kw) -> "Judge":
        need = ["HARNESS_JUDGE_BASE_URL", "HARNESS_JUDGE_MODEL", "HARNESS_JUDGE_API_KEY"]
        missing = [k for k in need if not os.environ.get(k)]
        if missing:
            raise SystemExit("judge not configured, missing: " + ", ".join(missing))
        return cls(os.environ[need[0]], os.environ[need[1]], os.environ[need[2]], cache_dir, **kw)

    def _key(self, messages: list[dict]) -> str:
        blob = json.dumps(
            {"rubric": self.version, "model": self.model, "temperature": 0, "messages": messages},
            sort_keys=True,
        )
        return hashlib.sha256(blob.encode()).hexdigest()

    def grade(self, sc: Scenario, rec: dict) -> dict:
        messages = build_messages(sc, rec, self.rubric)
        path = self.cache / f"{self._key(messages)}.json"
        if path.exists():
            self.usage["cache_hits"] += 1
            return {**json.loads(path.read_text()), "cached": True, "tokens": {"prompt": 0, "completion": 0}}
        body = {"model": self.model, "temperature": 0, "messages": messages, "max_tokens": 1500}
        data = self._post(body)
        verdict = parse_verdict(data["choices"][0]["message"]["content"] or "")
        u = data.get("usage", {})
        tokens = {"prompt": u.get("prompt_tokens", 0), "completion": u.get("completion_tokens", 0)}
        with self.lock:
            self.usage["prompt_tokens"] += tokens["prompt"]
            self.usage["completion_tokens"] += tokens["completion"]
        verdict.update(rubric=self.version, model=self.model)
        path.write_text(json.dumps(verdict))
        # Tokens are saved with the case so totals survive a resumed run.
        return {**verdict, "cached": False, "tokens": tokens}

    def _post(self, body: dict) -> dict:
        for attempt in range(self.max_retries + 1):
            with self.lock:
                self.pacer.before()
                try:
                    resp = self.client.post("/chat/completions", json=body)
                except httpx.HTTPError as e:
                    raise JudgeError(f"judge unreachable: {e}") from e
                self.pacer.after(resp.headers)
                self.usage["calls"] += 1
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code == 429 or resp.status_code >= 500:
                try:
                    wait = float(resp.headers["retry-after"])
                except (KeyError, ValueError):
                    wait = 2.0 * 2**attempt
                if wait > self.max_wait:
                    raise QuotaStop(f"judge asked for a {wait:.0f}s wait")
                self.usage["retries"] += 1
                _sleep(wait)
                continue
            raise JudgeError(f"judge returned {resp.status_code}: {resp.text[:150]}")
        raise JudgeError("judge kept failing after retries")


class MockJudge:
    """Offline stand-in for tests and the seeded-fault table. A sentence counts
    as supported when most of its longer words appear in the evidence. It
    shows the wiring works; it says nothing about how good a real judge is."""

    version = "mock"
    usage = {"calls": 0, "cache_hits": 0, "retries": 0, "prompt_tokens": 0, "completion_tokens": 0}

    def grade(self, sc: Scenario, rec: dict) -> dict:
        support = " ".join(sc.evidence + [c["text"] for c in rec.get("citations", [])]).lower()
        words = set(re.findall(r"[a-z0-9]{4,}", support))
        bad = []
        for sentence in re.split(r"(?<=[.!?])\s+", re.sub(r"\[\d+\]", "", rec["answer"])):
            toks = re.findall(r"[a-z0-9]{4,}", sentence.lower())
            if toks and sum(t in words for t in toks) / len(toks) < 0.6:
                bad.append(sentence.strip())
        self.usage["calls"] += 1
        return {
            "verdict": "unsupported" if bad else "supported",
            "unsupported_claims": bad,
            "reason": "mock lexical check",
            "rubric": "mock",
            "model": "mock",
            "cached": False,
        }

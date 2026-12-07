#!/usr/bin/env bash
# Runs the scenario suite against a local Compass twice, then compares.
#
#   examples/compass/run_case_study.sh
#
# Looks for the Compass checkout and Python 3.12 environments in ENV_DIR, a
# folder next to this repository (default ../chatbot-eval-env, see
# docs/CASE_STUDY.md). COMPASS_DIR, PY and MAX_WAIT override the defaults.
# MAX_WAIT is the longest rate-limit wait slept out, in seconds; a longer
# wait is treated as a daily cap and stops the run with exit code 3.
#
# Safe to re-run: finished runs are skipped and a run that stopped on a quota
# wait continues where it left off. Keys come from the environment, this repo's
# gitignored .env, or (for Compass) backend/.env in the Compass checkout.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
ENV_DIR="${ENV_DIR:-$ROOT/../chatbot-eval-env}"
COMPASS_DIR="${COMPASS_DIR:-$ENV_DIR/compass}"
PY="${PY:-$ENV_DIR/py312/bin/python}"
MAX_WAIT="${MAX_WAIT:-2400}"
[ -d "$ENV_DIR/venv/bin" ] && PATH="$ENV_DIR/venv/bin:$PATH"
[ -d "$COMPASS_DIR/backend" ] && [ -x "$PY" ] || { echo "no Compass checkout or Python at $ENV_DIR (see docs/CASE_STUDY.md)" >&2; exit 1; }
[ -f "$ROOT/.env" ] && { set -a; . "$ROOT/.env"; set +a; }
missing=""
for v in HARNESS_JUDGE_BASE_URL HARNESS_JUDGE_MODEL HARNESS_JUDGE_API_KEY; do
  [ -n "${!v:-}" ] || missing="$missing $v"
done
[ -n "${GROQ_API_KEY:-}" ] || grep -q '^GROQ_API_KEY=.' "$COMPASS_DIR/backend/.env" 2>/dev/null \
  || missing="$missing GROQ_API_KEY"
[ -z "$missing" ] || { echo "missing settings:$missing (set them in the environment or .env)" >&2; exit 1; }
RUNS="$HERE/runs"
PORT=8000

run_one() {
  local name=$1 threshold=$2
  [ -f "$RUNS/$name/.done" ] && { echo "$name already done"; return 0; }
  # Rate limits are raised because the harness paces itself and retries on 429.
  (cd "$COMPASS_DIR/backend" && \
    COMPASS_RERANK_THRESHOLD="$threshold" COMPASS_ASK_RATE_MAX=100000 COMPASS_GLOBAL_ASK_RATE_MAX=100000 \
    exec "$PY" -m uvicorn app.main:app --port "$PORT" >"$RUNS/$name.server.log" 2>&1) &
  local pid=$!
  until curl -sf "http://127.0.0.1:$PORT/health" >/dev/null; do
    kill -0 "$pid" 2>/dev/null || { tail -n 20 "$RUNS/$name.server.log"; echo "Compass did not start"; exit 1; }
    sleep 2
  done
  local resume=""
  [ -f "$RUNS/$name/cases.jsonl" ] && resume="--resume"
  chatbot-eval run --target "$HERE/target.yaml" --suite "$HERE/scenarios.yaml" \
    --out "$RUNS/$name" --judge http --judge-cache "$RUNS/judge_cache" --max-wait "$MAX_WAIT" $resume
  local rc=$?
  kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null
  [ $rc -eq 0 ] && touch "$RUNS/$name/.done"
  return $rc
}

mkdir -p "$RUNS"
run_one default_033 0.33 || { echo "stopped on $?; run this script again later to resume"; exit 3; }
run_one strict_060 0.60 || { echo "stopped on $?; run this script again later to resume"; exit 3; }

chatbot-eval compare "$RUNS/default_033" "$RUNS/strict_060" --a-name "threshold 0.33" \
  --b-name "threshold 0.60" --out "$RUNS/comparison.md"

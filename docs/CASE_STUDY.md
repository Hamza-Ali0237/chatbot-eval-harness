# Case study: Compass at two rerank thresholds

Compass is a document Q&A app (https://github.com/Hamza-Ali0237/compass). Its retrieval has a rerank threshold: if the best passage scores below it, Compass declines without calling the language model. The default is 0.33. This study runs the same 65 scenarios at 0.33 and at 0.60, then compares the two runs case by case.

## What you need

- A Compass checkout and Python 3.12 (Compass needs it; on Intel macOS there is no onnxruntime wheel for 3.13).
- A free Groq key for Compass itself (`GROQ_API_KEY`).
- A judge endpoint: any OpenAI-compatible chat API. Set `HARNESS_JUDGE_BASE_URL`, `HARNESS_JUDGE_MODEL` and `HARNESS_JUDGE_API_KEY` in your shell or a gitignored `.env` in this repository. Use a different model from the one Compass answers with, so the judge is not grading its own style.

## Setup

```bash
git clone https://github.com/Hamza-Ali0237/compass ~/compass
# Python 3.12 from conda (or any 3.12). Upgrade pip first and prefer wheels:
# on an older Intel Mac, bcrypt otherwise tries to build from source and needs Rust.
conda create -p ~/compass-env python=3.12 -y
~/compass-env/bin/pip install --upgrade pip
~/compass-env/bin/pip install --only-binary=:all: -r ~/compass/backend/requirements.txt

python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt && pip install -e . --no-deps
```

This install sequence was run end to end on the machine that built the harness (Intel macOS, conda Python 3.12).

## Run both settings

```bash
COMPASS_DIR=~/compass PY=~/compass-env/bin/python examples/compass/run_case_study.sh
```

The script starts Compass at 0.33, runs the suite, stops it, starts it again at `COMPASS_RERANK_THRESHOLD=0.60`, runs the suite, and writes `examples/compass/runs/comparison.md`. It raises `COMPASS_ASK_RATE_MAX` and `COMPASS_GLOBAL_ASK_RATE_MAX` for the local server because the harness paces itself and retries on 429.

If a provider quota stops a run, the script exits with code 3 and every finished case is already saved. Run the same command again later and it resumes. Judge replies are cached in `examples/compass/runs/judge_cache`, so a repeat costs nothing.

Each case gets its own session (fresh cookie, the five documents uploaded again). Uploading the five documents took about 85 seconds per case on the Intel Mac used to build the harness (Compass embeds on the CPU during the upload), so expect around 90 minutes per run of 65 cases there, mostly setup. The per-case `setup_seconds` is saved in each result. Compass keeps chat history per session and rewrites every question after the first, so a shared session would let one case change the next.

## Run one setting by hand

```bash
cd ~/compass/backend && COMPASS_RERANK_THRESHOLD=0.60 ~/compass-env/bin/python -m uvicorn app.main:app --port 8000
# in another shell, from this repository
chatbot-eval run --target examples/compass/target.yaml --suite examples/compass/scenarios.yaml \
  --out examples/compass/runs/strict_060 --judge http --judge-cache examples/compass/runs/judge_cache
```

Add `--resume` after a stop. Use `--limit 5` first to check the wiring.

## Compare

```bash
chatbot-eval compare examples/compass/runs/default_033 examples/compass/runs/strict_060 \
  --a-name "threshold 0.33" --b-name "threshold 0.60"
chatbot-eval check --baseline examples/compass/runs/default_033 --candidate examples/compass/runs/strict_060
```

`compare` pairs cases by id and reports, per group, the pass counts, the change in points, a 95% interval for the change (Newcombe's paired method, with Wilson intervals for each rate), and which cases were fixed or lost. A case that errored in either run is left out of both. `check` exits 1 when any group's pass rate falls more than `--max-drop` (default 10 points) or loses more than `--max-lost` cases on balance.

## Judge calibration

The judge is only as good as its agreement with a person. After the runs finish:

```bash
chatbot-eval calibrate sample --run t033=examples/compass/runs/default_033 --run t060=examples/compass/runs/strict_060
# open labels/judge_calibration.csv and fill my_label with supported or unsupported for each row
chatbot-eval calibrate score --run t033=examples/compass/runs/default_033 --run t060=examples/compass/runs/strict_060
```

The sample leaves out the judge's verdict so it cannot anchor the label. Until the labels are filled in, `calibrate score` prints that calibration is pending.

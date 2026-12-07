# Case study: Compass at two rerank thresholds

Compass is a document Q&A app (https://github.com/Hamza-Ali0237/compass). Its retrieval has a rerank threshold: if the best passage scores below it, Compass declines without calling the language model. The default is 0.33. This study runs the same 65 scenarios at 0.33 and at 0.60, then compares the two runs case by case. The 0.60 run is partial (34 of 65 cases), see below.

## What you need

- A Compass checkout and Python 3.12 (Compass needs it; on Intel macOS there is no onnxruntime wheel for 3.13).
- A free Groq key for Compass itself (`GROQ_API_KEY`).
- A judge endpoint: any OpenAI-compatible chat API. Set `HARNESS_JUDGE_BASE_URL`, `HARNESS_JUDGE_MODEL` and `HARNESS_JUDGE_API_KEY` in your shell or a gitignored `.env` in this repository. Use a different model from the one Compass answers with, so the judge is not grading its own style.

## Setup

Keep the Compass checkout and the Python environments in a folder next to this repository, not inside it and not in a temporary directory. The run script looks there by default.

```bash
ENV=../chatbot-eval-env && mkdir -p $ENV
git clone https://github.com/Hamza-Ali0237/compass $ENV/compass
# Python 3.12 from conda (or any 3.12). Upgrade pip first and prefer wheels:
# on an older Intel Mac, bcrypt otherwise tries to build from source and needs Rust.
conda create -p $ENV/py312 python=3.12 -y
$ENV/py312/bin/pip install --upgrade pip
$ENV/py312/bin/pip install --only-binary=:all: -r $ENV/compass/backend/requirements.txt
# Compass reads its own key from backend/.env (GROQ_API_KEY=...); keep that file out of git.
$ENV/py312/bin/python -m venv $ENV/venv
$ENV/venv/bin/pip install -r requirements-dev.txt && $ENV/venv/bin/pip install -e . --no-deps
```

This install sequence was run end to end on the machine that built the harness (Intel macOS, conda Python 3.12).

## Run both settings

```bash
examples/compass/run_case_study.sh
```

The script starts Compass at 0.33, runs the suite, stops it, starts it again at `COMPASS_RERANK_THRESHOLD=0.60`, runs the suite, and writes `examples/compass/runs/comparison.md`. It raises `COMPASS_ASK_RATE_MAX` and `COMPASS_GLOBAL_ASK_RATE_MAX` for the local server because the harness paces itself and retries on 429.

The script sleeps out any rate-limit wait of up to 40 minutes (`MAX_WAIT=2400`, passed to `chatbot-eval run --max-wait`; the default for a plain run is 600 seconds). A longer wait is treated as a daily cap: the script exits with code 3 and every finished case is already saved. Run the same command again later and it resumes. Judge replies are cached in `examples/compass/runs/judge_cache`, so a repeat costs nothing.

Each case gets its own session (fresh cookie, the five documents uploaded again). Uploading the five documents took about 85 seconds per case on the Intel Mac used to build the harness (Compass embeds on the CPU during the upload), so expect around 90 minutes per run of 65 cases there, mostly setup. The per-case `setup_seconds` is saved in each result. Compass keeps chat history per session and rewrites every question after the first, so a shared session would let one case change the next.

## Run one setting by hand

```bash
cd ../chatbot-eval-env/compass/backend && COMPASS_RERANK_THRESHOLD=0.60 ../../py312/bin/python -m uvicorn app.main:app --port 8000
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

## What was run, and finishing the rest

The 0.33 run completed all 65 cases. The 0.60 run was stopped at 34 cases (F01 to U06) because of the free-tier model quota: Compass's provider kept returning rate-limit waits and the run was saving about two cases an hour. Saved files are in `examples/compass/results/`, and the comparison there is partial.

The run logs are not committed. These are the two lines from them that the timing notes in `DECISIONS.md` rely on:

```
stopped on a quota wait (/ask asked for a 1631s wait: Our language model provider is rate limiting us right now. Please try again in a moment.). Run again with --resume.
done: 21 ok, 0 errors in 11937.7s
```

To finish the remaining 31 cases later, from the repository root:

```bash
examples/compass/run_case_study.sh && ../chatbot-eval-env/venv/bin/python examples/compass/publish_results.py
```

The script skips the finished 0.33 run and resumes 0.60 from `examples/compass/runs/strict_060`. That folder is local and not committed, so this resumes only on the machine that holds it; elsewhere the script starts both runs from the beginning. After it finishes, update the partial wording in the README, `DECISIONS.md` and `publish_results.py`.

## Judge calibration

The judge is only as good as its agreement with a person. `labels/judge_calibration.csv` holds 40 judged answers from the 0.33 run with a blank `my_label` column. Until it is filled in, every judge-based count is uncalibrated.

```bash
# fill my_label with supported or unsupported for each row, then
chatbot-eval calibrate score --run t033=examples/compass/results/threshold_033
```

The sample leaves out the judge's verdict so it cannot anchor the label. While the labels are blank, `calibrate score` prints that calibration is pending.

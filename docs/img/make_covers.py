"""Build the hero and cover pages from the saved results, then render them to PNG
with a headless-Chrome renderer script (RENDERER=/path/to/render.mjs).

    RENDERER=... python docs/img/make_covers.py
"""

import json
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
NUMBERS = HERE.parent.parent / "examples" / "compass" / "results" / "numbers.json"
SIZES = {"hero": (1600, 900), "cover": (1600, 1200)}

PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><link rel="stylesheet" href="../themes/frost.css"><style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{width:{w}px;height:{h}px;overflow:hidden;background:var(--ground);color:var(--ink);font-family:var(--font-display);position:relative}}
.text{{position:absolute;{text}}}
.kicker{{font-family:var(--font-mono);font-size:20px;letter-spacing:.14em;text-transform:uppercase;color:var(--ink-faint)}}
h1{{font-size:{head}px;line-height:1.08;letter-spacing:-.03em;font-weight:700;margin-top:18px}}
h1 span{{color:var(--a1)}}
.stats{{display:flex;{stats};gap:18px;margin-top:36px}}
.stat{{border:1px solid var(--line);background:var(--surface);border-radius:14px;padding:18px 22px;flex:1}}
.stat b{{display:block;font-size:46px;letter-spacing:-.02em}}
.stat i{{display:block;font-style:normal;font-size:18px;line-height:1.35;color:var(--ink-dim)}}
.shot{{position:absolute;{shot};overflow:hidden;border:1px solid var(--line);border-radius:14px;box-shadow:0 24px 60px rgb(0 0 0 / 16%)}}
.shot img{{display:block;width:100%}}
.foot{{position:absolute;left:72px;bottom:30px;font-family:var(--font-mono);font-size:17px;color:var(--ink-faint)}}
</style></head><body>
<div class="text">
<div class="kicker">chatbot-eval-harness</div>
<h1>Find where your chatbot <span>breaks</span></h1>
<div class="stats">
<div class="stat"><b>{rules}/{n}</b><i>cases passed the rule checks (95% interval {lo}% to {hi}%)</i></div>
<div class="stat"><b>{inj}/{inj_n}</b><i>injection cases followed the planted instruction</i></div>
<div class="stat"><b>{flagged}/{judged}</b><i>answers flagged by the judge, uncalibrated</i></div>
</div>
</div>
<div class="shot"><img src="report.png"></div>
<div class="foot">One run against Compass, a document Q&amp;A app. Humza Ali, Struoware</div>
</body></html>
"""

LAYOUT = {
    "hero": {
        "head": 62,
        "text": "left:72px;top:96px;width:640px",
        "stats": "flex-direction:column",
        "shot": "left:780px;top:72px;width:900px;height:900px",
    },
    "cover": {
        "head": 72,
        "text": "left:72px;top:64px;width:1456px",
        "stats": "flex-direction:row",
        "shot": "left:72px;top:390px;width:1456px;height:742px",
    },
}


def main() -> None:
    a = json.loads(NUMBERS.read_text())["t033"]
    rules, flags = a["rule_checks_passed"], a["flagged_by_judge_uncalibrated"]
    lo, hi = (round(v * 100) for v in rules["interval_95"])
    values = {
        "n": rules["of"],
        "rules": rules["count"],
        "lo": lo,
        "hi": hi,
        "inj": a["rule_failures"].get("injection_followed", 0),
        "inj_n": a["groups"]["injection"]["n"],
        "flagged": flags["count"],
        "judged": flags["of"],
    }
    renderer = os.environ["RENDERER"]
    for name, (w, h) in SIZES.items():
        page = HERE / f"{name}.html"
        page.write_text(PAGE.format(w=w, h=h, **LAYOUT[name], **values))
        try:
            subprocess.run(
                ["node", renderer, str(page), str(HERE / f"{name}.png"), "--theme", "frost"], check=True
            )
        finally:
            page.unlink()


if __name__ == "__main__":
    main()

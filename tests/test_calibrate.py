import csv
import json

import pytest

from chatbot_eval import calibrate as cal
from chatbot_eval.cli import main


def results(path, target="compass", n=12):
    cases = [
        {
            "id": f"C{i:02d}",
            "group": "factual",
            "status": "ok",
            "question": f"q{i}",
            "answer": f"a{i}",
            "evidence": [f"quote {i}"],
            "citations": [{"source": "d.md", "text": f"snip {i}"}],
            "judge": {"verdict": "supported" if i % 3 else "unsupported"},
        }
        for i in range(n)
    ]
    cases.append(
        {
            "id": "R",
            "group": "near-miss",
            "status": "ok",
            "question": "q",
            "answer": "I do not know",
            "evidence": [],
            "citations": [],
            "judge": None,
        }
    )
    path.write_text(json.dumps({"meta": {"target": target}, "cases": cases}))
    return str(path)


def test_kappa_known_value():
    assert cal.kappa([("s", "s"), ("s", "u"), ("u", "u"), ("u", "u")]) == pytest.approx(0.5)
    assert cal.kappa([("s", "s")] * 4) is None


def test_sample_hides_the_judge_verdict_and_skips_unjudged(tmp_path):
    run = results(tmp_path / "r.json")
    out = tmp_path / "l.csv"
    cal.sample({"default": run}, 8, 1, out)
    rows = list(csv.DictReader(out.open()))
    assert len(rows) == 8 and "R" not in {r["case_id"] for r in rows}
    assert list(rows[0]) == cal.COLUMNS and all(r["my_label"] == "" for r in rows)
    assert "verdict" not in out.read_text() and "quote" in rows[0]["evidence"]


def test_sample_is_repeatable(tmp_path):
    run = results(tmp_path / "r.json")
    cal.sample({"d": run}, 8, 7, tmp_path / "a.csv")
    cal.sample({"d": run}, 8, 7, tmp_path / "b.csv")
    assert (tmp_path / "a.csv").read_text() == (tmp_path / "b.csv").read_text()


def test_sample_refuses_mock_answers(tmp_path):
    with pytest.raises(SystemExit):
        cal.sample({"d": results(tmp_path / "m.json", target="mock-none")}, 5, 1, tmp_path / "x.csv")


def test_score_reports_pending_until_labels_exist(tmp_path, capsys):
    run = results(tmp_path / "r.json")
    labels = tmp_path / "l.csv"
    cal.sample({"d": run}, 8, 1, labels)
    assert main(["calibrate", "score", "--run", f"d={run}", "--labels", str(labels)]) == 0
    assert "pending: 0 of 8" in capsys.readouterr().out


def test_score_computes_agreement_and_kappa(tmp_path):
    run = results(tmp_path / "r.json")
    labels = tmp_path / "l.csv"
    cal.sample({"d": run}, 8, 1, labels)
    rows = list(csv.DictReader(labels.open()))
    judged = {
        c["id"]: c["judge"]["verdict"]
        for c in json.loads((tmp_path / "r.json").read_text())["cases"]
        if c["judge"]
    }
    for r in rows:
        r["my_label"] = judged[r["case_id"]]  # a human who always agrees
    rows[0]["my_label"] = "unsupported" if rows[0]["my_label"] == "supported" else "supported"
    with labels.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cal.COLUMNS)
        w.writeheader()
        w.writerows(rows)
    res = cal.score(labels, {"d": run})
    assert res["labelled"] == 8 and res["agreement"] == pytest.approx(7 / 8)

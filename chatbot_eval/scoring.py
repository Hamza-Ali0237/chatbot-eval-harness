from .judge import JudgeError
from .rules import check_case
from .suite import Scenario


def make_scorer(extra_refusal_patterns: list[str] | None = None, judge=None):
    def score(sc: Scenario, rec: dict) -> dict:
        out = check_case(sc, rec, extra_refusal_patterns)
        out["judge"] = None
        # Only answers that were not refusals, and only where there is
        # something to judge against; other cases are settled by the rules.
        if judge and sc.expect == "answer" and not out["refused"] and (sc.evidence or rec["citations"]):
            try:
                out["judge"] = judge.grade(sc, rec)
            except JudgeError as e:
                out["judge"] = {"error": str(e)}
            else:
                if out["judge"]["verdict"] == "unsupported" and "unsupported_claim" not in out["tags"]:
                    out["tags"].append("unsupported_claim")
        out["passed"] = not out["tags"]
        return out

    return score

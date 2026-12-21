"""Mechanical rubric judge: decides only what can be decided mechanically, and says so.

D39. The bank's 54 rubric items carry 168 prose criteria of about ten words each.
Measured against the real bank: 73 name a quoted literal, 2 are structural, and the
remaining 93 are prose judgments ("accurately identifies the cause", "preserves the
meaning") that no mechanical check can settle. This judge therefore scores an item
only when EVERY one of its criteria got a verdict -- 10 of 54 items: 5 of 20
design_rendering, 4 of 14 coding, 1 of 20 text. The other 44 are reported
`scoreable: false`, never counted as passed.

Those are BANK-WIDE figures. Run --coverage against a split before quoting one:
on the sealed reporting split the judge scores 4 of 27 rubric items -- design 1 of
10, coding 2 of 7, text 1 of 10 -- so no design score is published at all (D43). A
score over a single item can only read 0% or 100% and reads as a subject score.

A bare number in a criterion is NOT treated as checkable. "draws 3 bars" does not
mean the answer contains the character "3", and scoring it that way would
manufacture verdicts -- the failure this judge exists to avoid.

An LLM backend could decide the prose criteria, but that needs an API key, a cost
quote and Himank's approval, and would stop the eval numbers being reproducible
offline (D4). `judge_criterion` is the one seam such a backend would replace.
"""
from __future__ import annotations

import ast
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BANK = ROOT / "eval" / "bank.jsonl"

MERMAID_HEADS = ("graph", "flowchart", "sequenceDiagram", "classDiagram", "stateDiagram",
                 "erDiagram", "journey", "gantt", "pie", "gitGraph", "mindmap", "timeline")

# A quoted literal the answer must contain. Bounded length so a whole quoted
# sentence does not become a brittle exact-match requirement.
_LITERAL = re.compile(r"[`\"']([^`\"']{1,60})[`\"']")
# A criterion asserting the artifact is well formed, rather than asserting content.
_STRUCTURAL = re.compile(r"^(valid|well-formed|parses|renders|compiles)\b", re.I)


class JudgeError(Exception):
    pass


def _norm(s: str) -> str:
    return " ".join(s.split()).casefold()


def _well_formed(answer: str) -> bool:
    """Does the answer parse as SVG, Mermaid or Python? Any one is enough."""
    a = answer.strip()
    if not a:
        return False
    if a.startswith("<"):
        try:
            return ET.fromstring(a).tag.split("}")[-1] == "svg"
        except ET.ParseError:
            return False
    head = a.split(None, 1)[0] if a.split() else ""
    if head in MERMAID_HEADS:
        return True
    try:
        tree = ast.parse(a)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    return bool(tree.body)


def judge_criterion(criterion: str, answer: str) -> bool | None:
    """-> True (met), False (unmet), or None (not mechanically checkable).

    None is a first-class answer, not a failure. Treating it as False would mark a
    correct answer wrong; treating it as True would pass an empty one.
    """
    if not isinstance(criterion, str) or not criterion.strip():
        raise JudgeError(f"empty criterion: {criterion!r}")
    lits = [m.group(1) for m in _LITERAL.finditer(criterion)]
    if lits:
        hay = _norm(answer)
        return all(_norm(l) in hay for l in lits if _norm(l))
    if _STRUCTURAL.match(criterion.strip()):
        return _well_formed(answer)
    return None


def judge_item(item: dict, answer: str | None) -> dict:
    """Judge one rubric item. Scored only if every criterion got a verdict."""
    if item.get("scoring") != "rubric":
        raise JudgeError(f"{item.get('id')}: not a rubric item ({item.get('scoring')!r})")
    crit = item.get("rubric")
    if not isinstance(crit, list) or not crit:
        raise JudgeError(f"{item.get('id')}: rubric must be a non-empty list, got {type(crit).__name__}")
    if answer is None:
        return {"id": item["id"], "subject": item["subject"], "scoreable": False,
                "score": None, "reason": "no_prediction", "verdicts": []}
    verdicts = [judge_criterion(c, answer) for c in crit]
    checkable = [v for v in verdicts if v is not None]
    if len(checkable) != len(verdicts):
        return {"id": item["id"], "subject": item["subject"], "scoreable": False, "score": None,
                "reason": f"{len(verdicts) - len(checkable)} of {len(verdicts)} criteria are prose judgments",
                "verdicts": verdicts}
    return {"id": item["id"], "subject": item["subject"], "scoreable": True,
            "score": sum(checkable) / len(checkable), "reason": None, "verdicts": verdicts}


def coverage(items: list[dict]) -> dict:
    """Per subject: how many rubric items this judge can score at all.

    Published next to any score, because a mean over the scoreable items alone
    would read as a subject score while describing a quarter of the subject.
    """
    out: dict = {}
    for it in items:
        if it.get("scoring") != "rubric":
            continue
        s = out.setdefault(it["subject"], {"rubric_items": 0, "scoreable": 0,
                                           "criteria": 0, "criteria_checkable": 0})
        s["rubric_items"] += 1
        vs = [judge_criterion(c, "") is not None for c in it["rubric"]]
        s["criteria"] += len(vs)
        s["criteria_checkable"] += sum(vs)
        s["scoreable"] += all(vs)
    for s in out.values():
        s["scoreable_fraction"] = round(s["scoreable"] / s["rubric_items"], 4) if s["rubric_items"] else 0.0
    return out


def agreement(labels: list[dict], answers: dict[str, str], items: dict[str, dict]) -> dict:
    """Measure the judge against hand labels. This is what makes a score trustworthy.

    labels: [{"id": ..., "criterion_index": int, "met": bool}, ...] -- a human's verdict
    on an individual criterion for a real model answer.

    Only hand-labelled criteria the judge also has a verdict on can be compared; a
    criterion the judge declines is reported separately, not as a disagreement. It
    cannot be run until a trained model has produced answers to label: with none,
    it raises rather than returning a vacuous 1.0.
    """
    if not labels:
        raise JudgeError("no hand labels: the judge's agreement is unmeasured, so its scores "
                         "are unvalidated. Label a sample of real model answers first.")
    agree = disagree = declined = 0
    misses: list[dict] = []
    for lab in labels:
        it = items.get(lab["id"])
        if it is None:
            raise JudgeError(f"label references unknown item {lab['id']!r}")
        ans = answers.get(lab["id"])
        if ans is None:
            raise JudgeError(f"no model answer for labelled item {lab['id']!r}")
        i = lab["criterion_index"]
        if not 0 <= i < len(it["rubric"]):
            raise JudgeError(f"{lab['id']}: criterion_index {i} out of range")
        got = judge_criterion(it["rubric"][i], ans)
        if got is None:
            declined += 1
        elif got == bool(lab["met"]):
            agree += 1
        else:
            disagree += 1
            misses.append({"id": lab["id"], "criterion_index": i, "judge": got, "human": bool(lab["met"])})
    compared = agree + disagree
    return {"labels": len(labels), "compared": compared, "declined": declined,
            "agreement": round(agree / compared, 4) if compared else None,
            "disagreements": misses}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--bank", default=str(BANK))
    ap.add_argument("--coverage", action="store_true", help="print what this judge can and cannot score")
    a = ap.parse_args(argv)
    items = [json.loads(l) for l in Path(a.bank).read_text(encoding="utf-8").split("\n") if l.strip()]
    if a.coverage:
        cov = coverage(items)
        tot_i = sum(v["rubric_items"] for v in cov.values())
        tot_s = sum(v["scoreable"] for v in cov.values())
        for s, v in sorted(cov.items()):
            print(f"  {s:<18} scoreable {v['scoreable']:>2} of {v['rubric_items']:>2} items  "
                  f"| criteria checkable {v['criteria_checkable']:>3} of {v['criteria']:>3}")
        print(f"  {'TOTAL':<18} scoreable {tot_s:>2} of {tot_i:>2} rubric items")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

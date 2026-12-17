"""Offline scenario checks on an already rated blind evaluation.

Term coverage is deliberately independent of semantic correctness.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.evaluate_subtitle_prompts import CORPUS_SHA, FOCUS_SHA, corpus, digest, dump, profiles
from scripts.score_subtitle_prompts import reveal, summarize


def validate(cases):
    cells = Counter()
    seen = set()
    for k, case in cases.items():
        scene, split = case["scene"], case["split"]
        if (case["id"] != k or scene not in {"general", "game", "film"} or split not in {"dev", "holdout"}
                or case["categories"] not in (["fragment"], ["name"]) or not case["key_meanings"]
                or not case["text"].strip() or case["text"] in seen):
            raise ValueError(f"Invalid scenario or repeated text in {k}")
        seen.add(case["text"])
        cells[(scene, split, case["categories"][0])] += 1
        groups, blocked = case["required"], case["forbidden"]
        if not groups or not isinstance(groups, list) or not isinstance(blocked, list):
            raise ValueError(f"Invalid term list in {k}")
        required = set()
        for alternatives in [*groups, blocked]:
            if (not isinstance(alternatives, list) or not alternatives
                    or any(not isinstance(a, str) or not a.strip() for a in alternatives)):
                raise ValueError(f"Missing term alternatives in {k}")
        for alternatives in groups:
            required.update(alternatives)
        if required.intersection(blocked):
            raise ValueError(f"Conflicting terms in {k}")
    if len(cells) != 12 or len(set(cells.values())) != 1:
        raise ValueError("Balance scenes, categories and splits")


def contains(text, term):
    # Latin identifiers must stand alone, even when surrounded by CJK text.
    part = r"[A-Za-z0-9_]"
    left = rf"(?<!{part})" if re.match(part, term[0]) else ""
    right = rf"(?!{part})" if re.match(part, term[-1]) else ""
    flags = 0 if any(c.isupper() for c in term) else re.IGNORECASE
    return re.search(left + re.escape(term) + right, text, flags) is not None


def term_check(case, text):
    missing = [group for group in case["required"] if not any(contains(text, t) for t in group)]
    forbidden = [term for term in case["forbidden"] if contains(text, term)]
    return dict(passed=not (missing or forbidden), missing=missing, forbidden=forbidden)


def score(cases, rows):
    validate(cases)
    if Counter(r["id"] for r in rows) != Counter(cases.keys()):
        raise ValueError("Score every item exactly once")
    versions = profiles("v3" if "v3_pass" in rows[0] else "v2")
    terms = {r["id"]: {v: term_check(cases[r["id"]], r[v + "_output"]) for v in versions} for r in rows}

    def group(items):
        report = summarize(items)
        for v in versions:
            tests = [terms[r["id"]][v] for r in items]
            report[v]["term_passed"] = sum(t["passed"] for t in tests)
            report[v]["forbidden_hits"] = sum(bool(t["forbidden"]) for t in tests)
            report[v]["disagreements"] = [
                r["id"] for t, r in zip(tests, items, strict=True) if t["passed"] != r[v + "_pass"]]
        return report

    return dict(schema=1, corpus=FOCUS_SHA, overall=group(rows),
                scene={scene: group([r for r in rows if r["scene"] == scene]) for scene in ("general", "game", "film")},
                split={split: group([r for r in rows if r["split"] == split]) for split in ("dev", "holdout")},
                terms=terms)


def template(folder):
    sheet = json.loads((folder / "blind.json").read_text("utf8"))
    ids = Counter(row["id"] for row in sheet)
    if ids != Counter(corpus(FOCUS_SHA if len(sheet) == 24 else CORPUS_SHA).keys()):
        raise ValueError("Wait for a complete sheet")
    path = folder / "ratings.template.json"
    with path.open("x", encoding="utf8") as f:
        json.dump(dict(sheet=digest(sheet), rubric={}, scores=[
            dict(id=row["id"], A=None, B=None, reason_a="", reason_b="") for row in sheet]), f, indent=2)


def run(folder):
    def read(name):
        return json.loads((folder / (name + ".json")).read_text("utf8"))

    cases = corpus(FOCUS_SHA)
    state = read("sealed")
    if state["corpus"] != FOCUS_SHA:
        raise ValueError("Scenario glossary requires the focus corpus")
    rows = reveal(cases, state, read("blind"), read("ratings"))
    result = score(cases, rows)
    dump(folder / "terms.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--template", action="store_true", help="Prepare blank ratings before revealing versions")
    args = parser.parse_args()
    if args.template:
        template(args.folder)
    else:
        print(run(args.folder)["overall"])

"""Lock a blind sheet before revealing per-model metrics from fresh V1 requests."""
import argparse
from collections import Counter
import json
from math import comb
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.evaluate_v1_models import (LETTERS, MODEL, MODELS, blind_rows, digest, dump, fixtures, validate)
from scripts.score_subtitle_prompts import latency

RUBRIC = (
    "Pass only if all critical facts, speaker roles, timing, negation, quantities, conditions and directions "
    "are retained in the requested language. Accept synonymous phrasing and conventional game terms. "
    "The source takes precedence over incomplete hints. Fail empty or misleading additions. "
    "For focus items also require incomplete clauses to remain incomplete and names to keep their spelling."
)


def sheet_template(sheet, letters=LETTERS):
    return dict(sheet=digest(sheet), rubric=RUBRIC, scores={r["id"]: dict.fromkeys(letters) for r in sheet})


def verify(sheet, ratings, letters=LETTERS):
    if (ratings["sheet"] != digest(sheet) or ratings["rubric"] != RUBRIC
            or set(ratings["scores"]) != {r["id"] for r in sheet}):
        raise ValueError("Changed or incomplete rating sheet")
    for row in sheet:
        reasons = ratings["scores"][row["id"]]
        if set(reasons) != set(letters):
            raise ValueError("Rate all candidates")
        seen = {}
        for letter in letters:
            value, reason = row[letter], reasons[letter]
            if not isinstance(reason, str) or not reason.strip() or (not value.strip() and reason == "ok"):
                raise ValueError("Enter ok or a specific failure reason")
            if seen.setdefault(value, reason == "ok") != (reason == "ok"):
                raise ValueError("Identical outputs must get identical decisions")


def summarize(rows, models=MODELS):
    result = {}
    for m in models:
        scores = [r["models"][m] for r in rows]
        returned = [x for x in scores if x["usage"] is not None]
        wins = sum(r["models"][m]["pass"] and not r["models"][MODEL]["pass"] for r in rows)
        losses = sum(r["models"][MODEL]["pass"] and not r["models"][m]["pass"] for r in rows)
        n = wins + losses
        probability = min(1., 2 * sum(comb(n, i) for i in range(min(wins, losses) + 1)) / (2**n))
        result[m] = dict(
            n=len(rows), passed=sum(x["pass"] for x in scores), improved=wins, regressed=losses,
            mcnemar_p=round(probability, 6), returned=len(returned),
            faster=sum(r["models"][m]["ms"] < r["models"][MODEL]["ms"] for r in rows
                       if r["models"][m]["ms"] is not None and r["models"][MODEL]["ms"] is not None),
            **(latency([x["ms"] for x in returned]) if returned else dict(p50_ms=None, p95_ms=None)),
            finish=dict(Counter(x["finish"] for x in scores)),
            **{k: sum(x["usage"][k] for x in returned) for k in ("prompt_tokens", "completion_tokens", "total_tokens")})
    return result


def reveal(cases, state, sheet, ratings, models=MODELS, letters=LETTERS):
    validate(cases, state["plan"], models)
    verify(sheet, ratings, letters)
    if len(sheet) != len(cases) or blind_rows(cases, state, models, letters) != sheet:
        raise ValueError("Incomplete or changed collection")
    rows = []
    for p in state["plan"]:
        idx = p["id"]
        case, scores = cases[idx], {}
        for letter, m in zip(letters, p["labels"], strict=True):
            record = state["results"][idx][m]
            usage = record["usage"]
            if record["model"] != m:
                raise ValueError("Unexpected model")
            if usage is None:
                if record["finish"] != "unavailable" or record["output"] or record["ms"] is not None:
                    raise ValueError("Missing usage for a delivered response")
            elif usage["total_tokens"] != usage["prompt_tokens"] + usage["completion_tokens"]:
                raise ValueError("Inconsistent usage")
            reason = ratings["scores"][idx][letter]
            scores[m] = {**record, "pass": reason == "ok", "reason": reason, "letter": letter}
        rows.append(dict(id=idx, text=case["text"], facts=case["key_meanings"], scene=case["scene"],
                         direction=case["source_lang"] + "-" + case["target_lang"],
                         group="focus" if idx.startswith("focus-") else "main", models=scores))
    result = dict(overall=summarize(rows, models), ratings_hash=digest(ratings), attempts={})
    for field in ("group", "direction", "scene"):
        result[field] = {key: summarize([r for r in rows if r[field] == key], models) for key in sorted({r[field] for r in rows})}
    for m in models:
        attempts = [a for a in state["attempts"] if a["model"] == m]
        result["attempts"][m] = dict(Counter(str(a["status"]) for a in attempts))
        if attempts:
            first, elapsed = {}, Counter()
            for a in attempts:
                first.setdefault(a["id"], a)
                elapsed[a["id"]] += a.get("ms", 0)
            result["overall"][m]["first_attempt_passed"] = sum(
                r["models"][m]["pass"] and first[r["id"]]["status"] == 200 for r in rows)
            result["overall"][m]["request_time_including_retries"] = latency(list(elapsed.values()))
            result["overall"][m]["first_attempt_latency"] = latency([a["ms"] for a in first.values()])
            result["overall"][m]["first_pass_under_1s"] = sum(
                r["models"][m]["pass"] and first[r["id"]]["status"] == 200 and first[r["id"]]["ms"] <= 1000
                for r in rows)
    return sorted(rows, key=lambda r: r["id"]), result


def main(folder, action):
    def read(name):
        return json.loads((folder / (name + ".json")).read_text("utf8"))

    sheet = read("blind")
    if Counter(r["id"] for r in sheet) != Counter(fixtures().keys()):
        raise ValueError("Wait for all pairs")
    if action == "template":
        with (folder / "ratings.json").open("x", encoding="utf8") as f:
            json.dump(sheet_template(sheet), f, indent=2)
        return
    ratings = read("ratings")
    verify(sheet, ratings)
    if action == "lock":
        with (folder / "ratings.sha256").open("x", encoding="ascii") as f:
            f.write(digest(ratings))
        return
    if (folder / "ratings.sha256").read_text(encoding="ascii") != digest(ratings):
        raise ValueError("Ratings changed")
    rows, result = reveal(fixtures(), read("sealed"), sheet, ratings)
    dump(folder / "review.json", rows)
    dump(folder / "summary.json", result)
    print(json.dumps(result["overall"], indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("action", choices=("template", "lock", "reveal"))
    opt = parser.parse_args()
    main(opt.folder, opt.action)

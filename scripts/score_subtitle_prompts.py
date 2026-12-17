"""Reveal paired prompt results only after scoring a complete blind sheet."""
import argparse
from collections import Counter
import csv
import json
from math import ceil, comb
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.evaluate_subtitle_prompts import CORPUS_SHA, FOCUS_SHA, MODEL, corpus, digest, dump, grade_sheet, payload, profiles


def latency(ms):
    return dict(p50_ms=round(median(ms), 2), p95_ms=sorted(ms)[ceil(.95 * len(ms)) - 1])


def summarize(rows):
    candidate = "v3" if "v3_pass" in rows[0] else "v2"
    n = len(rows)
    wins = sum(r[candidate + "_pass"] and not r["v1_pass"] for r in rows)
    losses = sum(r["v1_pass"] and not r[candidate + "_pass"] for r in rows)
    m = wins + losses
    p = min(1., 2 * sum(comb(m, i) for i in range(min(wins, losses) + 1)) / (2**m))
    result = dict(count=n, improved=wins, regressed=losses, mcnemar_exact_p=round(p, 5),
                  candidate=candidate,
                  paired_delta_ms=round(median(r[candidate + "_ms"] - r["v1_ms"] for r in rows), 2))
    result[candidate + "_faster"] = sum(r[candidate + "_ms"] < r["v1_ms"] for r in rows)
    for v in profiles(candidate):
        passed = sum(r[v + "_pass"] for r in rows)
        totals = {k: sum(r[v + "_" + k] for r in rows)
                  for k in ("prompt_tokens", "completion_tokens", "total_tokens")}
        result[v] = dict(passed=passed, pct=round(100 * passed / n, 2),
                         **latency([r[v + "_ms"] for r in rows]), **totals)
    return result


def reveal(cases, state, sheet, ratings):
    candidate = state.get("candidate", "v2")
    versions = profiles(candidate)
    plan = state["plan"]
    results = state["results"]
    if (state["model"] != MODEL or state["corpus"] not in (CORPUS_SHA, FOCUS_SHA)
            or Counter(x["id"] for x in plan) != Counter(cases.keys())
            or any(p["left"] not in versions or p["first"] not in versions for p in plan)
            or len(sheet) != len(cases) or grade_sheet(cases, plan, results, candidate) != sheet
            or ratings["sheet"] != digest(sheet)
            or Counter(x["id"] for x in ratings["scores"]) != Counter(cases.keys())):
        raise ValueError("Incomplete or mismatched blind evaluation")
    scores = {r["id"]: r for r in ratings["scores"]}
    rows = []
    for p in plan:
        idx = p["id"]
        case, score = cases[idx], scores[idx]
        row = dict(id=idx, direction=case["source_lang"] + "-" + case["target_lang"],
                   split=case["split"], scene=case["scene"], text=case["text"],
                   facts=" / ".join(case["key_meanings"]), first=p["first"], A=p["left"])
        for v in versions:
            side = "A" if p["left"] == v else "B"
            reason = score["reason_" + side.lower()]
            if type(score[side]) is not bool or not isinstance(reason, str) or (not score[side] and not reason.strip()):
                raise ValueError("Both sides need verdicts and each failure needs a reason")
            if p["hashes"][v] != digest(payload(case, v)):
                raise ValueError("Prompt differs from recorded version")
            record = results[idx + "/" + v]
            row[v + "_pass"] = score[side]
            row[v + "_reason"] = reason
            for key in ("output", "ms", "finish"):
                row[v + "_" + key] = record[key]
            for key, count in record["usage"].items():
                row[v + "_" + key] = count
        rows.append(row)
    return sorted(rows, key=lambda r: r["id"])


def report(folder):
    def read(name):
        return json.loads((folder / (name + ".json")).read_text("utf8"))

    state, ratings = read("sealed"), read("ratings")
    cases = corpus(state["corpus"])
    rows = reveal(cases, state, read("blind"), ratings)
    result = dict(model=MODEL, rubric=ratings["rubric"], ratings_hash=digest(ratings),
                  statuses=dict(Counter(str(a["status"]) for a in state["attempts"])),
                  overall=summarize(rows))
    for key in ("direction", "split", "scene", "first"):
        result[key] = {value: summarize([r for r in rows if r[key] == value])
                       for value in sorted({r[key] for r in rows})}
    result["categories"] = {
        cat: summarize([r for r in rows if cat in cases[r["id"]]["categories"]])
        for cat in sorted({t for c in cases.values() for t in c["categories"]})}
    result["finish"] = dict(Counter(item["finish"] for item in state["results"].values()))
    result["missing_usage_attempts"] = len(state["attempts"]) - len(state["results"])
    dump(folder / "summary.json", result)
    with (folder / "review.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: "'" + x if isinstance(x, str) and x.lstrip().startswith(("=", "+", "-", "@"))
                             else x for k, x in row.items()})
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(report(parser.parse_args().folder)["overall"])

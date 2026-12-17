"""V1 first-response model comparison. No app settings are modified."""
import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
import sys
import time

import aiohttp

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.evaluate_subtitle_prompts import (
    CORPUS_SHA, FOCUS_SHA, MODEL, URL, corpus, decode, digest, dump, is_placeholder_api_key, payload,
)

MODELS = (MODEL, "Qwen/Qwen2.5-7B-Instruct", "Qwen/Qwen3-30B-A3B-Instruct-2507",
          "THUDM/GLM-4-9B-0414", "deepseek-ai/DeepSeek-V4-Flash")
LETTERS = "ABCDE"


def fixtures():
    cases = {**corpus(CORPUS_SHA), **corpus(FOCUS_SHA)}
    if len(cases) != 120:
        raise ValueError("Review corpus")
    return cases


def request(case, model):
    if model not in MODELS:
        raise ValueError("Unexpected model")
    return {**payload(case, "v1"), "model": model}


def schedule(cases, models=MODELS):
    rng = secrets.SystemRandom()
    ids, order, plan = list(cases), list(models), []
    rng.shuffle(ids)
    for index, idx in enumerate(ids):
        if index % len(order) == 0:
            rng.shuffle(order)
        left = rng.sample(list(models), len(models))
        plan.append(dict(id=idx, order=order[:], labels=left, sha=digest(payload(cases[idx], "v1"))))
        order = order[1:] + order[:1]
    return plan


def validate(cases, plan, models=MODELS):
    if Counter(p["id"] for p in plan) != Counter(cases.keys()):
        raise ValueError("Incomplete plan")
    for p in plan:
        if (Counter(p["order"]) != Counter(models) or Counter(p["labels"]) != Counter(models)
                or p["sha"] != digest(payload(cases[p["id"]], "v1"))):
            raise ValueError("Changed request or model")
    for j in range(len(models)):
        if len(set(Counter(p["order"][j] for p in plan).values())) != 1:
            raise ValueError("Unbalanced order")


def blind_rows(cases, state, models=MODELS, letters=LETTERS):
    rows = []
    for p in state["plan"]:
        case = cases[p["id"]]
        results = state["results"].get(p["id"], {})
        if len(results) == len(models):
            rows.append(dict(id=p["id"], text=case["text"], facts=case["key_meanings"],
                             target=case["target_lang"], **{letter: results[m]["output"]
                             for letter, m in zip(letters, p["labels"], strict=True)}))
    return sorted(rows, key=lambda x: x["id"])


async def collect(folder, settings):
    cfg = json.loads(settings.read_text(encoding="utf-8-sig"))["translation"]
    key = str(cfg.get("api_key") or "").strip()
    if (cfg["endpoint"] != URL or cfg["model"] != MODEL or not key or is_placeholder_api_key(key)
            or not key.isascii() or not key.isprintable()):
        raise ValueError("Expected the configured default provider")
    cases = fixtures()
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / "sealed.json"
    state = (json.loads(file.read_text(encoding="utf8")) if file.exists()
             else dict(plan=schedule(cases), results={}, attempts=[]))
    plan, attempts = state["plan"], state["attempts"]
    validate(cases, plan)
    dump(file, state)
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12), trust_env=False) as session:
        for num, p in enumerate(plan, 1):
            idx = p["id"]
            results = state["results"].setdefault(idx, {})
            for model in p["order"]:
                if model in results:
                    continue
                body = request(cases[idx], model)
                while model not in results:
                    prior = [a for a in attempts if (a["id"], a["model"]) == (idx, model)]
                    retries = len(attempts) - len({(a["id"], a["model"]) for a in attempts})
                    if prior and (len(prior) >= 3 or retries >= 15):
                        # Preserve all failed rows, but never invent usage or retry indefinitely.
                        results[model] = dict(model=model, output="", usage=None, finish="unavailable", ms=None)
                        dump(file, state)
                        break
                    if len(attempts) >= len(cases) * len(MODELS) + 15:
                        raise RuntimeError("Attempt budget reached")
                    entry = dict(id=idx, model=model, status="reserved", when=datetime.now(timezone.utc).isoformat())
                    attempts.append(entry)
                    dump(file, state)
                    start = time.perf_counter()
                    try:
                        async with session.post(URL, json=body, headers={"Authorization": "Bearer " + key},
                                                allow_redirects=False) as response:
                            entry["status"] = response.status
                            if response.status == 200:
                                data = await response.json(content_type=None)
                                entry["ms"] = round((time.perf_counter() - start) * 1000, 2)
                                results[model] = dict(ms=entry["ms"], **decode(data, cases[idx], key, model=model))
                    except (asyncio.TimeoutError, aiohttp.ClientError) as exc:
                        entry["status"] = type(exc).__name__
                    finally:
                        entry.setdefault("ms", round((time.perf_counter() - start) * 1000, 2))
                        dump(file, state)
                    if model not in results:
                        if entry["status"] in (400, 401, 402, 403, 404, 422):
                            raise RuntimeError(f"HTTP {entry['status']}")
                        print("Delayed request", entry["status"], flush=True)
                        await asyncio.sleep(62 if entry["status"] == 429 else 2)
                    else:
                        await asyncio.sleep(.12)
            dump(folder / "blind.json", blind_rows(cases, state))
            if num == 1 or num % 5 == 0:
                print("Complete", num, "attempts", len(attempts), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--settings", type=Path, required=True)
    parser.add_argument("--run-live", action="store_true", required=True)
    args = parser.parse_args()
    asyncio.run(collect(args.output, args.settings))

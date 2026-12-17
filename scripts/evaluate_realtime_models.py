"""One-shot V1 subtitle comparison. Only pinned public text is sent."""
import argparse
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

import aiohttp

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.evaluate_v1_models import (
    MODEL, URL, blind_rows, decode, digest, dump, fixtures, is_placeholder_api_key, payload, schedule, validate,
)
from scripts.score_v1_models import reveal, sheet_template, verify

MODELS = (MODEL, "deepseek-ai/DeepSeek-V4.1-Flash", "zai-org/GLM-5.3-Flash",
          "Qwen/Qwen3.5-4B", "Qwen/Qwen3.5-35B-A3B", "XingChenAGI/Xing4.1-Preview")
LETTERS = "ABCDEF"


def request(case, model):
    if model not in MODELS:
        raise ValueError("Unknown model")
    body = payload(case, "v1")
    if model != MODEL:
        body.update(model=model, enable_thinking=False)
    return body


def result(data, case, key, model):
    parsed = decode(data, case, key, model=model)
    usage = data["usage"]
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", usage.get("prompt_cache_hit_tokens"))
    if cached is not None and not (type(cached) is int and 0 <= cached <= usage["prompt_tokens"]):
        raise ValueError("Invalid cache usage")
    return dict(**parsed, cached=cached, reasoning=bool(data["choices"][0]["message"].get("reasoning_content")),
                reasoning_tokens=(usage.get("completion_tokens_details") or {}).get("reasoning_tokens"))


def sheet(cases, state):
    return blind_rows(cases, state, MODELS, LETTERS)


def checkpoint(path, data):
    # On Windows an external reader can briefly prevent the atomic rename.
    for delay in (.02, .05, .1, .2, .4):
        try:
            dump(path, data)
            return
        except PermissionError:
            time.sleep(delay)
    dump(path, data)


async def collect(folder, settings, *, resume=False):
    config = json.loads(settings.read_text("utf-8-sig"))["translation"]
    key = str(config.get("api_key") or "").strip()
    if (config["endpoint"] != URL or config["model"] != MODEL or not key
            or is_placeholder_api_key(key) or not key.isascii() or not key.isprintable()):
        raise ValueError("Expected default provider")
    cases = fixtures()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "sealed.json"
    if resume:
        state = json.loads(path.read_text("utf8"))
        plan = state["plan"]
        validate(cases, plan, MODELS)
        done = {(idx, m) for idx, records in state["results"].items() for m in records}
        if (len(done) != len(state["attempts"])
                or done != {(a["id"], a["model"]) for a in state["attempts"]}
                or any(a["sha"] != digest(request(cases[a["id"]], a["model"])) for a in state["attempts"])):
            raise ValueError("Inconsistent checkpoint")
        if (folder / "ratings.sha256").exists():
            raise ValueError("Cannot resume a locked review")
    else:
        plan = schedule(cases, MODELS)
        state = dict(plan=plan, attempts=[], results={idx: {} for idx in cases})
        validate(cases, plan, MODELS)
        # Reserve a new output before the first request. Never overwrite a paid run.
        with path.open("x", encoding="utf8") as f:
            json.dump(state, f)
        done = set()
    limits = {model: asyncio.Semaphore(2) for model in MODELS}

    async def run(session, idx, model):
        async with limits[model]:
            body = request(cases[idx], model)
            record = dict(id=idx, model=model, when=datetime.now(timezone.utc).isoformat(), sha=digest(body))
            start = time.perf_counter()
            parsed = None
            try:
                async with session.post(URL, json=body, headers={"Authorization": "Bearer " + key},
                                        allow_redirects=False) as response:
                    record["status"] = response.status
                    if response.status == 200:
                        data = await response.json(content_type=None)
                        record["ms"] = round((time.perf_counter() - start) * 1000, 2)
                        parsed = result(data, cases[idx], key, model)
            except (asyncio.TimeoutError, aiohttp.ClientError, ValueError, KeyError, TypeError, IndexError) as exc:
                record["status"] = type(exc).__name__
            record.setdefault("ms", round((time.perf_counter() - start) * 1000, 2))
            state["attempts"].append(record)
            state["results"][idx][model] = (
                dict(ms=record["ms"], **parsed) if parsed is not None
                else dict(model=model, ms=None, output="", finish="unavailable", usage=None))
            complete = len(state["results"][idx]) == len(MODELS)
            if complete or len(state["attempts"]) % 12 == 0:
                checkpoint(path, state)
            if complete:
                rows = sheet(cases, state)
                checkpoint(folder / "blind.json", rows)
                if len(rows) % 5 == 0:
                    print("Completed", len(rows), "attempts", len(state["attempts"]), flush=True)
            if record["status"] in (400, 401, 402, 403, 404, 422, 429):
                checkpoint(path, state)
                raise RuntimeError(f"HTTP {record['status']}")
            await asyncio.sleep(.12)

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12), trust_env=False) as session:
        await asyncio.gather(*(run(session, p["id"], m) for p in plan for m in p["order"]
                               if (p["id"], m) not in done))
    checkpoint(path, state)
    checkpoint(folder / "blind.json", sheet(cases, state))


def grade(folder, action):
    def read(name):
        return json.loads((folder / (name + ".json")).read_text("utf8"))

    cases, rows = fixtures(), read("blind")
    if sorted(r["id"] for r in rows) != sorted(cases):
        raise ValueError("Wait for all six responses per case")
    if action == "template":
        with (folder / "ratings.json").open("x", encoding="utf8") as f:
            json.dump(sheet_template(rows, LETTERS), f, indent=2)
        return
    ratings = read("ratings")
    verify(rows, ratings, LETTERS)
    lock = folder / "ratings.sha256"
    if action == "lock":
        with lock.open("x", encoding="ascii") as f:
            f.write(digest(ratings))
        return
    if lock.read_text("ascii") != digest(ratings):
        raise ValueError("Ratings changed after lock")
    state = read("sealed")
    attempts = state["attempts"]
    expected = {(idx, m) for idx in cases for m in MODELS}
    if len(attempts) != len(expected) or {(a["id"], a["model"]) for a in attempts} != expected:
        raise ValueError("Expected one attempt per model per case")
    for a in attempts:
        if a["sha"] != digest(request(cases[a["id"]], a["model"])):
            raise ValueError("Request changed")
    detail, summary = reveal(cases, state, rows, ratings, MODELS, LETTERS)
    dump(folder / "review.json", detail)
    dump(folder / "summary.json", summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("action", choices=("collect", "template", "lock", "reveal"))
    parser.add_argument("--run-live", action="store_true")
    parser.add_argument("--settings", type=Path)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.action == "collect":
        if not args.run_live or not args.settings:
            parser.error("Live run requires --run-live and --settings")
        asyncio.run(collect(args.folder, args.settings, resume=args.resume))
    else:
        grade(args.folder, args.action)

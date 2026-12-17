"""Opt-in paired API evaluation using pinned public fixtures only."""
import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import secrets
import sys
import time

import aiohttp

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.evaluate_multilingual_online import DEFAULT_CORPUS, load_cases
from voxgo.translation.base import (TranslationConfig, TranslationRequest, TranslationResult,
                                    clean_translation_output, guard_translation_result, is_placeholder_api_key)
from voxgo.translation.prompt import build_chat_payload

CORPUS_SHA = "c45b8aa581e6dff94e2a1430b61c777e91f6d951ef8971559b9c0e6bcea4ce2a"
URL = "https://api.siliconflow.cn/v1/chat/completions"
MODEL = "tencent/Hunyuan-MT-7B"
FOCUS_SHA = "004c069f8034b53428100fde779f9dfad8728ef62d735c7923adfacd69006f13"
FOCUS = ROOT / "tests/assets/subtitle_focus.json"


def corpus(sha):
    path = FOCUS if sha == FOCUS_SHA else DEFAULT_CORPUS
    raw = path.read_bytes()
    lf = raw.replace(b"\r\n", b"\n")
    if sha not in (CORPUS_SHA, FOCUS_SHA) or not any(
            hashlib.sha256(data).hexdigest() == sha for data in (lf, lf.replace(b"\n", b"\r\n"))):
        raise ValueError("Public corpus changed")
    rows = json.loads(raw) if sha == FOCUS_SHA else load_cases()
    cases = {c["id"]: c for c in rows}
    if len(cases) != (24 if sha == FOCUS_SHA else 96):
        raise ValueError("Unexpected corpus")
    return cases


def dump(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(path)


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def payload(case, version):
    config = TranslationConfig(subtitle_prompt=version, context_messages=0, enable_local_phrase_cache=False,
                               source_lang=case["source_lang"], target_lang=case["target_lang"])
    if (config.model, config.endpoint, config.max_tokens) != (MODEL, URL, 512):
        raise ValueError("Benchmark needs review after a model or budget change")
    return build_chat_payload(config, TranslationRequest(case["text"], config.source_lang, config.target_lang))


def profiles(candidate):
    if candidate not in ("v2", "v3"):
        raise ValueError("Unknown candidate")
    return "v1", candidate


def schedule(cases, candidate="v2"):
    versions = profiles(candidate)
    rng = secrets.SystemRandom()
    cases = cases.copy()
    rng.shuffle(cases)
    first = list(versions) * (len(cases) // 2)
    rng.shuffle(first)
    return [dict(id=c["id"], first=v, left=rng.choice(versions),
                 hashes={p: digest(payload(c, p)) for p in versions})
            for c, v in zip(cases, first, strict=True)]


def grade_sheet(cases, plan, results, candidate="v2"):
    versions = profiles(candidate)
    rows = []
    for item in plan:
        idx = item["id"]
        if not all(f"{idx}/{v}" in results for v in versions):
            continue
        case = cases[idx]
        left, right = versions if item["left"] == "v1" else versions[::-1]
        rows.append(dict(id=idx, text=case["text"], facts=case["key_meanings"],
                         target=case["target_lang"], A=results[f"{idx}/{left}"]["output"],
                         B=results[f"{idx}/{right}"]["output"]))
    return sorted(rows, key=lambda r: r["id"])


def decode(data, case, key, *, model=MODEL):
    if data.get("model") != model:
        raise ValueError("Unexpected response model")
    choice = data["choices"][0]
    usage = {k: data["usage"][k] for k in ("prompt_tokens", "completion_tokens", "total_tokens")}
    if not all(type(v) is int and v >= 0 for v in usage.values()):
        raise ValueError("Missing usage")
    if usage["total_tokens"] != usage["prompt_tokens"] + usage["completion_tokens"]:
        raise ValueError("Inconsistent usage")
    text = choice["message"].get("content") or ""
    checked = guard_translation_result(TranslationResult(text, case["source_lang"], case["target_lang"],
                                                         "openai_compatible"))
    output = clean_translation_output(checked.translated)
    if choice.get("finish_reason") != "stop" or checked.failure_reason or output.startswith(("[翻译", "[未翻译]")):
        output = ""
    if key and key in output:
        raise ValueError("Invalid response")
    return dict(output=output, usage=usage, finish=choice.get("finish_reason"), model=model)


async def collect(folder, settings, sha=CORPUS_SHA, candidate="v2"):
    versions = profiles(candidate)
    cases = corpus(sha)
    total = 2 * len(cases)
    config = json.loads(settings.read_text(encoding="utf-8-sig"))["translation"]
    key = str(config.get("api_key") or "").strip()
    if (config.get("model") != MODEL or config.get("endpoint") != URL or not key
            or is_placeholder_api_key(key) or not key.isascii() or not key.isprintable()):
        raise ValueError("A matching local default translation configuration is required")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "sealed.json"
    if path.exists():
        state = json.loads(path.read_text(encoding="utf8"))
    else:
        state = dict(corpus=sha, model=MODEL, candidate=candidate,
                     plan=schedule(list(cases.values()), candidate), results={}, attempts=[])
        dump(path, state)
    plan, results, attempts = state["plan"], state["results"], state["attempts"]
    if (state["corpus"] != sha or state["model"] != MODEL or state.get("candidate", "v2") != candidate
            or Counter(p["id"] for p in plan) != Counter(cases.keys())):
        raise ValueError("Mismatched plan")
    # Validate the entire plan before any request, including resumed runs.
    for p in plan:
        if (p["left"] not in versions or p["first"] not in versions
                or p["hashes"] != {v: digest(payload(cases[p["id"]], v)) for v in versions}):
            raise ValueError("Request changed during evaluation")
    timeout = aiohttp.ClientTimeout(total=12)
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    async with aiohttp.ClientSession(timeout=timeout, trust_env=False) as session:
        for item in plan:
            case = cases[item["id"]]
            for version in sorted(versions, key=lambda v: v != item["first"]):
                name = case["id"] + "/" + version
                body = payload(case, version)
                while name not in results:
                    if len(attempts) >= total + 8 or sum(a["name"] == name for a in attempts) >= 3:
                        raise RuntimeError("Request budget reached")
                    attempt = dict(name=name, when=datetime.now(timezone.utc).isoformat(), status="reserved")
                    attempts.append(attempt)
                    dump(path, state)
                    start = time.perf_counter()
                    try:
                        async with session.post(URL, json=body, headers=headers, allow_redirects=False) as response:
                            attempt["status"] = response.status
                            if response.status == 200:
                                data = await response.json(content_type=None)
                                elapsed = round((time.perf_counter() - start) * 1000, 2)
                                results[name] = dict(ms=elapsed, **decode(data, case, key))
                    except (asyncio.TimeoutError, aiohttp.ClientError) as exc:
                        attempt["status"] = type(exc).__name__
                    finally:
                        dump(path, state)
                    if name not in results:
                        print("Request stopped or delayed", attempt["status"], "completed", len(results), flush=True)
                        if attempt["status"] not in (429, 502, 503, 504):
                            raise RuntimeError("Incomplete request, inspect status before resuming")
                        await asyncio.sleep(65 if attempt["status"] == 429 else 4)
                    elif len(results) % 12 == 0 or len(results) == 1:
                        print("Completed", len(results), "of", total, flush=True)
                    await asyncio.sleep(.2)
            dump(folder / "blind.json", grade_sheet(cases, plan, results, candidate))
    print("Complete pairs", len(results) // 2, "attempts", len(attempts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-live", action="store_true", required=True)
    parser.add_argument("--settings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--focus", action="store_true")
    parser.add_argument("--candidate", choices=("v2", "v3"), default="v2")
    opts = parser.parse_args()
    asyncio.run(collect(opts.output, opts.settings, FOCUS_SHA if opts.focus else CORPUS_SHA, opts.candidate))

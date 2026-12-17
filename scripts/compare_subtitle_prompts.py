"""Render paired requests from public fixtures only. Never send or read real user settings."""
import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.evaluate_multilingual_online import load_cases
from voxgo.translation.base import TranslationConfig, TranslationRequest
from voxgo.translation.prompt import build_chat_payload


def compare(cases, candidate="v2"):
    if candidate not in ("v2", "v3"):
        raise ValueError("Unknown candidate")
    base = TranslationConfig(context_messages=0, enable_local_phrase_cache=False)
    rows = []
    totals = {}
    for index, case in enumerate(cases):
        source, target = case["source_lang"], case["target_lang"]
        request = TranslationRequest(case["text"], source, target)
        variants = []
        for version in (("v1", candidate) if index % 2 == 0 else (candidate, "v1")):
            config = replace(base, source_lang=source, target_lang=target, subtitle_prompt=version)
            body = build_chat_payload(config, request)
            size = sum(len(msg["content"]) for msg in body["messages"])
            totals[version] = totals.get(version, 0) + size
            encoded = json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf8")
            variants.append(dict(profile=version, message_characters=size,
                                 request_sha256=hashlib.sha256(encoded).hexdigest(), payload=body))
        rows.append(dict(id=case["id"], direction=f"{source}->{target}", split=case["split"],
                         categories=case["categories"], variants=variants))
    return dict(schema=1, mode="offline_first_request", network_calls=0, quality_assessed=False,
                pairs=len(rows), directions=sorted({r["direction"] for r in rows}),
                message_characters=totals, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--candidate", choices=("v2", "v3"), default="v2")
    args = parser.parse_args()
    report = compare(load_cases(), args.candidate)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}))


if __name__ == "__main__":
    main()

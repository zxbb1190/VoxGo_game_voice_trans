"""Read one live chat response. Previews are ephemeral, never history entries."""
import json
import re
import time

from voxgo.runtime.scheduler import mark_translation_content
from .base import TranslationConfig, clean_translation_output, normalized_chat_endpoint

_STREAM_MODELS = (TranslationConfig.model, "Qwen/Qwen3-30B-A3B-Instruct-2507")
_MAX_BYTES = 2 * 1024 * 1024
_END = re.compile(r"[\s,;:!?。！？，、；：…]|[^\W\d_]\.(?:\s|$)")


def supports_preview(config, endpoint):
    return (config.incremental_subtitles is True and endpoint == TranslationConfig.endpoint
            and config.model in _STREAM_MODELS and config.subtitle_prompt == "v1")


def supports_parallel_subtitles(config, impact):
    return (impact != "ultra_low" and config.provider == "openai_compatible"
            and supports_preview(config, normalized_chat_endpoint(config.endpoint)))


def preview_text(raw, target):
    # Withhold incomplete tags, reasoning, split Unicode and instruction echoes.
    if ("<" in raw or ">" in raw or "\ufffd" in raw or "\u2047" in raw
            or raw.lstrip().lower().startswith(("[", "请将", "please translate", "translate the"))):
        return ""
    if target not in ("zh", "ja"):
        # A Latin token may be part of a word or a number.
        end = max((m.end() for m in _END.finditer(raw)), default=0)
        raw = raw[:end]
    text = clean_translation_output(raw)
    if len(text) < 4 or text[-1:].isdigit():
        return ""
    return text


async def read_stream(content, target, progress):
    """aiohttp yields whole SSE lines even if the transport splits UTF-8."""
    last, raw, finish, usage = "", "", "", {}
    last_update = None
    size = 0
    async for line in content:
        size += len(line)
        if size > _MAX_BYTES:
            raise ValueError("Subtitle response too large")
        if not line.startswith(b"data:"):
            continue
        body = line[5:].strip()
        if body == b"[DONE]":
            break
        if not body:
            continue
        try:
            event = json.loads(body)
        except (ValueError, UnicodeError):
            raise ValueError("Invalid subtitle stream") from None
        if not isinstance(event, dict) or "error" in event:
            raise ValueError("Invalid subtitle event")
        if event.get("usage"):
            usage = event["usage"]
        choices = event.get("choices")
        if not choices:
            continue
        if not isinstance(choices, list) or not isinstance(choices[0], dict):
            raise ValueError("Invalid subtitle choices")
        choice = choices[0]
        delta = choice.get("delta") or {}
        if not isinstance(delta, dict):
            raise ValueError("Invalid subtitle delta")
        part = delta.get("content") or ""
        if finish or not isinstance(part, str):
            raise ValueError("Invalid subtitle sequence")
        now = time.monotonic()
        if part.strip():
            mark_translation_content(now)
        raw += part
        finish = choice.get("finish_reason") or ""
        if not part or finish or (last_update is not None and now - last_update < .09):
            continue
        text = preview_text(raw, target)
        if text and text.startswith(last) and len(text) > len(last):
            progress(text)
            last_update, last = now, text
    if finish not in ("stop", "length"):
        raise ValueError("Incomplete subtitle stream")
    return {"choices": [{"message": {"content": raw}, "finish_reason": finish}], "usage": usage}

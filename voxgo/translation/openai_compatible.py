import asyncio
import json
import re

import aiohttp
from voxgo.network import ProxySettings
import time

from loguru import logger

from .base import (
    ProviderTestResult,
    TranslationConfig,
    TranslationRequest,
    TranslationResult,
    TranslatorProvider,
    endpoint_requires_api_key,
    is_placeholder_api_key,
    normalized_chat_endpoint,
    short_error_text,
)
from .prompt import translation_system_prompt
from voxgo.languages import translation_direction_error
from .failures import classify_api_failure


# Shared by per-utterance provider instances. Cache only after a successful fallback.
_legacy_limits = set()


def _rejects_completion_limit(status, body):
    if status not in (400, 422):
        return False
    try:
        error = json.loads(body)["error"]
    except (KeyError, ValueError, TypeError):
        return False
    if not isinstance(error, dict):
        return False
    message = str(error.get("message", "")).lower()
    rejected = str(error.get("code", "")).lower() in {"unsupported_parameter", "unknown_parameter"}
    if error.get("param") == "max_completion_tokens":
        return rejected or any(word in message for word in ("not supported", "unsupported", "unrecognized", "unknown"))
    return bool(re.search(r"(?:unknown|unsupported|unrecognized) (?:request )?(?:argument|parameter|field)[^a-z_]{1,8}max_completion_tokens\b", message))


class OpenAICompatibleProvider(TranslatorProvider):
    name = "openai_compatible"

    def __init__(self, config: TranslationConfig):
        super().__init__(config)
        self._context = []
        self._contexts = {}
        self._context_generation = 0

    async def test(self) -> ProviderTestResult:
        return ProviderTestResult(ok=True, message="Provider is configured")

    def requires_api_key(self) -> bool:
        return endpoint_requires_api_key(self.config.endpoint)

    def _language_name(self, language: str) -> str:
        return {"en": "英文", "zh": "中文", "ja": "日文", "ko": "韩文", "ru": "俄文"}[language]

    async def translate(self, request: TranslationRequest, session) -> TranslationResult:
        error = translation_direction_error(self.name, request.source_lang, request.target_lang)
        if error:
            return TranslationResult(error, request.source_lang, request.target_lang, self.name)
        pair = (request.source_lang, request.target_lang)
        generation = self._context_generation
        context = self._contexts.setdefault(pair, [])
        current_message = {
            "role": "user",
            "content": (
                f"请将 <source_text> 中的{self._language_name(request.source_lang)}"
                f"翻译成{self._language_name(request.target_lang)}，只输出译文。\n"
                f"<source_text>{request.text}</source_text>"
            ),
        }

        max_ctx = max(0, self.config.context_messages * 2)
        if max_ctx and len(context) > max_ctx:
            del context[:-max_ctx]

        messages = [
            {"role": "system", "content": translation_system_prompt(*pair)},
            *(context if max_ctx else []),
            current_message,
        ]
        headers = {"Content-Type": "application/json"}
        if not is_placeholder_api_key(self.config.api_key):
            headers["Authorization"] = f"Bearer {self.config.api_key.strip()}"

        endpoint = normalized_chat_endpoint(self.config.endpoint)
        key = (endpoint, self.config.model)
        limit = "max_tokens" if key in _legacy_limits else "max_completion_tokens"
        payload = {"model": self.config.model, "messages": messages, "stream": False, limit: self.config.max_tokens}
        start_time = time.monotonic()

        try:
            options = ProxySettings.from_config(self.config).request_options(endpoint)
            # At most one parameter negotiation and one reasoning-budget retry.
            for attempt in range(3):
                if attempt:
                    remaining = self.config.timeout_seconds - (time.monotonic() - start_time)
                    if remaining <= 0:
                        raise asyncio.TimeoutError
                    options["timeout"] = aiohttp.ClientTimeout(total=remaining)
                async with session.post(endpoint, headers=headers, json=payload, **options) as response:
                    if response.status != 200:
                        status = response.status
                        error_text = await response.text()
                        if (attempt == 0 and limit == "max_completion_tokens"
                                and _rejects_completion_limit(status, error_text)):
                            payload = dict(payload)
                            payload["max_tokens"] = payload.pop(limit)
                            limit = "max_tokens"
                            continue
                        logger.error("翻译 API 错误: {}", status)
                        detail = short_error_text(error_text)
                        return TranslationResult(f"[翻译错误 {status}] {detail}", request.source_lang, request.target_lang,
                                                 self.name, failure_reason=classify_api_failure(status=status))
                    data = await response.json()
                    if limit == "max_tokens":
                        _legacy_limits.add(key)
                    choice = data["choices"][0]
                    message = choice.get("message") or {}
                    translation = (message.get("content") or "").strip()
                    reasoning = (message.get("reasoning_content") or "").strip()
                    elapsed = time.monotonic() - start_time
                    if choice.get("finish_reason") == "length":
                        usage = data.get("usage") or {}
                        details = usage.get("completion_tokens_details") or {}
                        # Some services exhaust the entire budget before producing text.
                        # Respect custom caps, and give ordinary partial outputs no replay.
                        if (payload[limit] == TranslationConfig.max_tokens
                                and (not translation or reasoning or details.get("reasoning_tokens"))):
                            payload = {**payload, limit: 2 * TranslationConfig.max_tokens}
                            logger.info("翻译输出预算不足，重试一次: {}={}", limit, payload[limit])
                            continue
                        # A nonempty prefix is not a complete translation. Keep
                        # the response for local diagnostics, but never publish
                        # it as a subtitle or reuse it as conversation context.
                        logger.warning("翻译 API 达到输出上限: {}={}", limit, payload[limit])
                        return TranslationResult(
                            translated="[翻译不完整] 服务商达到输出上限，未显示截断译文。请检查 max_tokens 设置。",
                            source_lang=request.source_lang,
                            target_lang=request.target_lang,
                            provider=self.name,
                            elapsed_seconds=elapsed,
                            raw=data,
                            failure_reason="other",
                        )
                    if not translation:
                        finish_reason = choice.get("finish_reason")
                        logger.warning(
                            "翻译 API 返回空 content: finish_reason={}, reasoning_len={}",
                            finish_reason,
                            len(reasoning),
                        )
                        if reasoning:
                            logger.debug(f"reasoning_content 预览: {reasoning[:200]}")
                    elif max_ctx and generation == self._context_generation:
                        context.extend([current_message, {"role": "assistant", "content": translation}])
                        if len(context) > max_ctx:
                            del context[:-max_ctx]
                    direction = f"{request.source_lang}->{request.target_lang}"
                    logger.info(f"翻译({direction}): {request.text[:50]}... → {translation[:50]}... ({elapsed:.2f}s)")
                    return TranslationResult(
                        translated=translation,
                        source_lang=request.source_lang,
                        target_lang=request.target_lang,
                        provider=self.name,
                        elapsed_seconds=elapsed,
                        raw=data,
                        failure_reason='' if translation else 'empty_result',
                    )

        except (aiohttp.ClientProxyConnectionError, aiohttp.ClientHttpProxyError):
            return TranslationResult("[翻译失败] 无法连接代理，请检查代理地址、端口和代理程序。",
                                     request.source_lang, request.target_lang, self.name, failure_reason="network")
        except asyncio.TimeoutError:
            logger.error("翻译 API 超时")
            return TranslationResult(
                f"[翻译超时] API 请求超过 {self.config.timeout_seconds:g} 秒，请检查网络或服务商状态",
                request.source_lang,
                request.target_lang,
                self.name,
                failure_reason='timeout',
            )
        except Exception as e:
            logger.error(f"翻译异常: {e}")
            return TranslationResult(f"[翻译失败] {str(e)[:180]}", request.source_lang, request.target_lang, self.name,
                                     failure_reason=classify_api_failure(e))

    def clear_context(self):
        self._context.clear()
        self._contexts.clear()
        self._context_generation += 1


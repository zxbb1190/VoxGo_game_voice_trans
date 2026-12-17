import asyncio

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
    clean_translation_output,
    guard_translation_result,
    short_error_text,
)
from .chat_options import rejected_option
from .history import SubtitleHistory
from .prompt import build_chat_payload
from voxgo.runtime.scheduler import translation_can_commit, translation_preview_callback
from .incremental import read_stream, supports_preview
from voxgo.languages import translation_direction_error
from .failures import classify_api_failure


# Shared by per-utterance provider instances. Cache only after a successful fallback.
_legacy_limits = set()
_unsupported_thinking = {}


class OpenAICompatibleProvider(TranslatorProvider):
    name = "openai_compatible"

    def __init__(self, config: TranslationConfig, *, history=None):
        super().__init__(config)
        self.history = history if history is not None else SubtitleHistory()

    async def test(self) -> ProviderTestResult:
        return ProviderTestResult(ok=True, message="Provider is configured")

    def requires_api_key(self) -> bool:
        return endpoint_requires_api_key(self.config.endpoint)

    async def translate(self, request: TranslationRequest, session) -> TranslationResult:
        error = translation_direction_error(self.name, request.source_lang, request.target_lang)
        if error:
            return TranslationResult(error, request.source_lang, request.target_lang, self.name)
        pair = (request.source_lang, request.target_lang)
        turn, context = self.history.begin(self.config, pair)
        headers = {"Content-Type": "application/json"}
        if not is_placeholder_api_key(self.config.api_key):
            headers["Authorization"] = f"Bearer {self.config.api_key.strip()}"

        endpoint = normalized_chat_endpoint(self.config.endpoint)
        key = (endpoint, self.config.model)
        legacy = key in _legacy_limits
        payload = build_chat_payload(self.config, request, context, legacy_limit=legacy)
        skipped = _unsupported_thinking.get(key)
        if skipped:
            payload.pop(skipped, None)
        rejected_thinking = None
        progress = translation_preview_callback()
        if progress and supports_preview(self.config, endpoint):
            payload["stream"] = True
        limit = "max_tokens" if legacy else "max_completion_tokens"
        start_time = time.monotonic()

        try:
            options = ProxySettings.from_config(self.config).request_options(endpoint)
            # Each negotiation removes a field. Only one budget retry is allowed
            # after a successful response, always within the original deadline.
            budget_retry = False
            for attempt in range(4):
                if attempt:
                    if not translation_can_commit():
                        raise asyncio.CancelledError
                    remaining = self.config.timeout_seconds - (time.monotonic() - start_time)
                    if remaining <= 0:
                        raise asyncio.TimeoutError
                    options["timeout"] = aiohttp.ClientTimeout(total=remaining)
                async with session.post(endpoint, headers=headers, json=payload, **options) as response:
                    if response.status != 200:
                        status = response.status
                        error_text = await response.text()
                        rejected = None if budget_retry else rejected_option(status, error_text, payload)
                        if rejected:
                            payload = dict(payload)
                            value = payload.pop(rejected)
                            if rejected == "max_completion_tokens":
                                limit = "max_tokens"
                                payload[limit] = value
                            else:
                                rejected_thinking = rejected
                                logger.info("服务商不支持关闭思考参数，使用原模型重试")
                            continue
                        logger.error("翻译 API 错误: {}", status)
                        detail = short_error_text(error_text)
                        return TranslationResult(f"[翻译错误 {status}] {detail}", request.source_lang, request.target_lang,
                                                 self.name, failure_reason=classify_api_failure(status=status))
                    if payload["stream"] and response.content_type == "text/event-stream":
                        data = await read_stream(response.content, request.target_lang, progress)
                    else:
                        data = await response.json()
                    choice = data["choices"][0]
                    if limit == "max_tokens":
                        _legacy_limits.add(key)
                    message = choice.get("message") or {}
                    translation = (message.get("content") or "").strip()
                    reasoning = (message.get("reasoning_content") or "").strip()
                    elapsed = time.monotonic() - start_time
                    if choice.get("finish_reason") == "length":
                        usage = data.get("usage") or {}
                        details = usage.get("completion_tokens_details") or {}
                        # Some services exhaust the entire budget before producing text.
                        # Respect custom caps, and give ordinary partial outputs no replay.
                        if (not budget_retry and payload[limit] == TranslationConfig.max_tokens
                                and (not translation or reasoning or details.get("reasoning_tokens"))):
                            budget_retry = True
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
                    if rejected_thinking and translation and choice.get("finish_reason") in (None, "stop"):
                        _unsupported_thinking[key] = rejected_thinking
                    if not translation:
                        finish_reason = choice.get("finish_reason")
                        logger.warning(
                            "翻译 API 返回空 content: finish_reason={}, reasoning_len={}",
                            finish_reason if finish_reason in {"stop", "length", "content_filter"} else "other",
                            len(reasoning),
                        )
                    direction = f"{request.source_lang}->{request.target_lang}"
                    logger.info(f"翻译({direction}): source_chars={len(request.text)}, result_chars={len(translation)} ({elapsed:.2f}s)")
                    result = TranslationResult(
                        translated=translation,
                        source_lang=request.source_lang,
                        target_lang=request.target_lang,
                        provider=self.name,
                        elapsed_seconds=elapsed,
                        raw=data,
                        failure_reason='' if translation else 'empty_result',
                    )
                    if (turn and translation and choice.get("finish_reason") in (None, "stop")
                            and translation_can_commit()):
                        checked = guard_translation_result(result)
                        cleaned = clean_translation_output(checked.translated)
                        if cleaned and not checked.failure_reason and not cleaned.startswith(("[翻译", "[未翻译]")):
                            self.history.complete(turn, payload["messages"][-1], cleaned)
                    return result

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
            logger.error(f"翻译异常: {type(e).__name__}")
            return TranslationResult(f"[翻译失败] {str(e)[:180]}", request.source_lang, request.target_lang, self.name,
                                     failure_reason=classify_api_failure(e))

    def clear_context(self):
        self.history.clear()

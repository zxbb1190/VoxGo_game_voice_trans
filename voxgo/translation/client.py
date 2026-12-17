import asyncio
from typing import List, Optional

import aiohttp
from loguru import logger

from voxgo.runtime.scheduler import begin_translation_request, translation_concurrency

from .base import (
    TranslationConfig,
    TranslationRequest,
    TranslationResult,
    detect_language,
    guard_translation_result,
    is_placeholder_api_key,
    local_phrase_cache_lookup,
    normalize_translation_provider,
    target_language,
    translation_direction_error,
)
from .history import SubtitleHistory
from .registry import create_provider


class GameTranslator:
    """VoxGo translator facade with plugin-style providers."""

    def __init__(self, config: TranslationConfig = None):
        self.config = config or TranslationConfig()
        self._session: Optional[aiohttp.ClientSession] = None
        self._request_semaphore: Optional[asyncio.Semaphore] = None
        self._request_semaphore_limit = 0
        self._request_semaphore_loop = None
        self._translation_count = 0
        self._total_time = 0
        self._provider_key = ""
        self._provider = None
        # Keep live subtitle snapshots separate from direct/test translations.
        self._snapshot_history = SubtitleHistory()

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=self.config.timeout_seconds))
        return self._session

    def _provider_name(self) -> str:
        return normalize_translation_provider(getattr(self.config, "provider", "openai_compatible"))

    def _current_provider(self):
        provider_key = self._provider_name()
        if self._provider is None or self._provider_key != provider_key or self._provider.config is not self.config:
            self._provider_key = provider_key
            self._provider = create_provider(self.config)
        return self._provider

    def detect_language(self, text: str, detected_language: str = "") -> str:
        return detect_language(text, self.config.source_lang, detected_language)

    def get_target_language(self, source_language: str) -> str:
        return target_language(self.config.target_lang, source_language)

    def _max_concurrent_requests(self) -> int:
        return translation_concurrency(self.config)

    @staticmethod
    def has_cached_phrase(text, detected_language, config):
        source = detect_language(text, config.source_lang, detected_language)
        target = target_language(config.target_lang, source)
        return bool(local_phrase_cache_lookup(text, source, target, config))

    def _translation_semaphore(self) -> asyncio.Semaphore:
        loop = asyncio.get_running_loop()
        limit = self._max_concurrent_requests()
        if (
            self._request_semaphore is None
            or self._request_semaphore_limit != limit
            or self._request_semaphore_loop is not loop
        ):
            self._request_semaphore = asyncio.Semaphore(limit)
            self._request_semaphore_limit = limit
            self._request_semaphore_loop = loop
        return self._request_semaphore

    async def translate_result(self, text: str, detected_language: str = ""):
        if not text or not text.strip():
            source_language = self.detect_language(text, detected_language)
            return None

        source_language = self.detect_language(text, detected_language)
        target = self.get_target_language(source_language)
        error = translation_direction_error(self._provider_name(), source_language, target)
        if error:
            return TranslationResult(error, source_language, target, self._provider_name())
        cached = self._local_cache_result(text, source_language, target, self.config)
        if cached:
            return cached

        provider = self._current_provider()
        if is_placeholder_api_key(self.config.api_key) and provider.requires_api_key():
            logger.warning("API Key 未配置，返回原文")
            source_language = self.detect_language(text, detected_language)
            target = self.get_target_language(source_language)
            return TranslationResult(provider.missing_api_key_message(), source_language, target, provider.name)

        request = TranslationRequest(text=text, source_lang=source_language, target_lang=target, detected_language=detected_language)
        async with self._translation_semaphore():
            session = await self._get_session()
            begin_translation_request()
            result = guard_translation_result(await provider.translate(request, session))
            if result.translated and not result.translated.startswith("["):
                self._translation_count += 1
                self._total_time += result.elapsed_seconds
            return result

    async def translate_result_with_config(
        self,
        text: str,
        detected_language: str = "",
        config: TranslationConfig = None,
    ):
        config = config or self.config
        if config is self.config:
            return await self.translate_result(text, detected_language)
        if not text or not text.strip():
            return None

        provider = create_provider(config, history=self._snapshot_history)
        source_language = detect_language(text, getattr(config, "source_lang", ""), detected_language)
        target = target_language(getattr(config, "target_lang", ""), source_language)
        error = translation_direction_error(provider.name, source_language, target)
        if error:
            return TranslationResult(error, source_language, target, provider.name)
        cached = self._local_cache_result(text, source_language, target, config)
        if cached:
            return cached
        if is_placeholder_api_key(getattr(config, "api_key", "")) and provider.requires_api_key():
            logger.warning("API Key 未配置，未发出翻译请求")
            return TranslationResult(provider.missing_api_key_message(), source_language, target, provider.name)

        request = TranslationRequest(
            text=text,
            source_lang=source_language,
            target_lang=target,
            detected_language=detected_language,
        )
        async with self._translation_semaphore():
            session = await self._get_session()
            begin_translation_request()
            result = guard_translation_result(await provider.translate(request, session))
            if result.translated and not result.translated.startswith("["):
                self._translation_count += 1
                self._total_time += result.elapsed_seconds
            return result

    def _local_cache_result(
        self,
        text: str,
        source_language: str,
        target_language_code: str,
        config: TranslationConfig,
    ):
        translated = local_phrase_cache_lookup(text, source_language, target_language_code, config)
        if not translated:
            return None
        logger.info(
            "translation cache hit: {}->{}, source_chars={}, result_chars={}",
            source_language or "unknown",
            target_language_code or "unknown",
            len(text),
            len(translated),
        )
        result = guard_translation_result(TranslationResult(
            translated=translated,
            source_lang=source_language,
            target_lang=target_language_code,
            provider="local_cache",
            elapsed_seconds=0.0,
        ))
        if not result.failure_reason:
            self._translation_count += 1
        return result

    async def translate(self, text: str, detected_language: str = "") -> str:
        result = await self.translate_result(text, detected_language)
        return "" if result is None else result.translated

    async def translate_batch(self, texts: List[str]) -> List[str]:
        tasks = [self.translate(text) for text in texts]
        return await asyncio.gather(*tasks)

    async def translate_streaming(self, text: str):
        result = await self.translate(text)
        yield result

    def get_stats(self) -> dict:
        avg_time = self._total_time / self._translation_count if self._translation_count > 0 else 0
        return {
            "total_translations": self._translation_count,
            "average_time": round(avg_time, 3),
            "total_time": round(self._total_time, 2),
        }

    def clear_context(self):
        self._snapshot_history.clear()
        if self._provider is not None and hasattr(self._provider, "clear_context"):
            self._provider.clear_context()

    async def close(self):
        self.clear_context()
        if self._session and not self._session.closed:
            await self._session.close()

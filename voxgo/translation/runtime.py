import asyncio
import concurrent.futures
import threading
import time
from typing import Optional

from loguru import logger

from voxgo.runtime.priority import apply_game_friendly_thread_priority
from voxgo.runtime.events import TranslationReady
from voxgo.runtime.work_items import LatencyTrace
from voxgo.translation import (
    GameTranslator,
    TranslationConfig,
    clean_translation_output,
    should_skip_translation_for_language,
)
from voxgo.translation.failures import classify_api_failure
from voxgo.translation.base import guard_translation_result


class TranslationRuntime:
    def __init__(self, event_bus, stats, latency_traces, overlay_getter):
        self._event_bus = event_bus
        self._stats = stats
        self._latency_traces = latency_traces
        self._overlay_getter = overlay_getter
        self._language_revision_getter = lambda: 0
        self._shutdown_requested = threading.Event()
        self._pending_lock = threading.RLock()
        self._pending = set()
        self._fallback_loops = set()
        self._request_generation = 0
        self._active_translations = {}
        self.analytics = None
        self.client: Optional[GameTranslator] = None
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.thread: Optional[threading.Thread] = None

    def _record_analytics(self, success, elapsed_ms=None, mode=None, failure_reason=None, provider=None,
                          source_lang='', target_lang='', usage_mode=None):
        try:
            if self.analytics:
                if callable(getattr(type(self.analytics), 'translation_result_with_language', None)):
                    self.analytics.translation_result_with_language(
                        success, elapsed_ms, mode, failure_reason, provider,
                        source_lang, target_lang, usage_mode)
                elif not success and mode == 'api':
                    self.analytics.translation_result(success, elapsed_ms, mode, failure_reason, provider)
                else:
                    self.analytics.translation_result(success, elapsed_ms, mode)
        except Exception:
            pass

    def initialize(self, config: TranslationConfig):
        if self._shutdown_requested.is_set():
            return
        self.client = GameTranslator(config)
        if self._shutdown_requested.is_set():
            return
        self.start_loop()

    def update_config(self, config: TranslationConfig):
        if self.client:
            self.client.config = config

    def clear_context(self):
        # Invalidate submissions that have not started, and cancel only tasks
        # belonging to the previous context. New-flow requests are not touched.
        with self._pending_lock:
            self._request_generation += 1
            tasks = tuple(self._active_translations)
        for task in tasks:
            loop = task.get_loop()
            try:
                loop.call_soon_threadsafe(task.cancel)
            except RuntimeError:
                pass  # The owning fallback loop has already closed.
        if self.client:
            self.client.clear_context()

    def set_language_revision_getter(self, getter):
        self._language_revision_getter = getter or (lambda: 0)

    def start_loop(self):
        if self.loop and self.loop.is_running():
            return

        def _run():
            apply_game_friendly_thread_priority("translation-loop")
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            self.loop.run_forever()

        self.thread = threading.Thread(target=_run, daemon=True)
        self.thread.start()
        while not self.loop or not self.loop.is_running():
            time.sleep(0.01)
        logger.info("翻译事件循环已启动")

    def translate_async(
        self,
        item_id: str,
        text: str,
        detected_language: str = "",
        language_probability: float = 0.0,
        source_lang: str = "",
        target_lang: str = "",
        language_revision: int = 0,
        trace: Optional[LatencyTrace] = None,
    ):
        if self._shutdown_requested.is_set():
            return
        if isinstance(language_probability, LatencyTrace) and trace is None:
            trace = language_probability
            language_probability = 0.0
        if isinstance(source_lang, LatencyTrace) and trace is None:
            trace = source_lang
            source_lang = ""
            target_lang = ""
            language_revision = 0
        with self._pending_lock:
            request_generation = self._request_generation
        if self.loop and self.loop.is_running():
            future = asyncio.run_coroutine_threadsafe(
                self._translate_and_publish(
                    item_id,
                    text,
                    detected_language,
                    trace,
                    language_probability,
                    source_lang,
                    target_lang,
                    language_revision,
                    request_generation=request_generation,
                ),
                self.loop,
            )
            with self._pending_lock:
                self._pending.add(future)
                if self._shutdown_requested.is_set():
                    future.cancel()
            future.add_done_callback(
                lambda done, current_item_id=item_id: self._handle_task_done(
                    current_item_id,
                    done,
                )
            )
            return

        def _run():
            try:
                self._run_in_private_event_loop(
                    self._translate_and_publish(
                        item_id,
                        text,
                        detected_language,
                        trace,
                        language_probability,
                        source_lang,
                        target_lang,
                        language_revision,
                        request_generation=request_generation,
                    )
                )
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                self._handle_error(item_id, exc)

        threading.Thread(target=_run, name="translation-fallback", daemon=True).start()

    def begin_shutdown(self):
        """Stop admission immediately and cancel submitted network requests."""
        self._shutdown_requested.set()
        with self._pending_lock:
            pending = tuple(self._pending)
            loops = tuple(self._fallback_loops)
        for future in pending:
            future.cancel()
        for loop in loops:
            if loop.is_running():
                try:
                    loop.call_soon_threadsafe(self._cancel_loop_tasks, loop)
                except RuntimeError:
                    # A fallback request can finish and close its private loop
                    # between the state check and cancellation scheduling.
                    pass

    @staticmethod
    def _cancel_loop_tasks(loop):
        for task in asyncio.all_tasks(loop):
            task.cancel()

    def close(self, cleanup_allowed: bool = True):
        self.begin_shutdown()
        if not cleanup_allowed:
            return False
        async def cleanup():
            current = asyncio.current_task()
            tasks = [task for task in asyncio.all_tasks() if task is not current]
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            if self.client:
                await self.client.close()
        if self.loop and self.loop.is_running():
            future = asyncio.run_coroutine_threadsafe(cleanup(), self.loop)
            try:
                future.result(timeout=3)
            except Exception:
                future.cancel()
                raise
            self.loop.call_soon_threadsafe(self.loop.stop)
        elif self.client:
            self._run_in_private_event_loop(self.client.close())
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=3)
            if self.thread.is_alive():
                return False
        if self.loop and not self.loop.is_closed():
            self.loop.close()
        with self._pending_lock:
            if self._fallback_loops:
                return False
        return True

    def _run_in_private_event_loop(self, coro):
        loop = asyncio.new_event_loop()
        with self._pending_lock:
            self._fallback_loops.add(loop)
        try:
            return loop.run_until_complete(coro)
        finally:
            loop.close()
            with self._pending_lock:
                self._fallback_loops.discard(loop)

    async def _translate_and_publish(
        self,
        item_id: str,
        text: str,
        detected_language: str = "",
        trace: Optional[LatencyTrace] = None,
        language_probability: float = 0.0,
        source_lang: str = "",
        target_lang: str = "",
        language_revision: int = 0,
        *,
        request_generation=None,
    ):
        task = asyncio.current_task()
        with self._pending_lock:
            stale = (request_generation is not None
                     and request_generation != self._request_generation)
            if not stale:
                self._active_translations[task] = item_id
        if stale:
            self._discard_cancelled_translation(item_id)
            return
        try:
            await self._translate_current(
                item_id, text, detected_language, trace, language_probability,
                source_lang, target_lang, language_revision,
            )
        except asyncio.CancelledError:
            self._discard_cancelled_translation(item_id)
            raise
        finally:
            with self._pending_lock:
                self._active_translations.pop(task, None)

    def _discard_cancelled_translation(self, item_id):
        self._latency_traces.pop(item_id, None)
        self._remove_overlay_item(item_id)
        self._stats["skipped_translations"] = self._stats.get("skipped_translations", 0) + 1

    async def _translate_current(
        self, item_id, text, detected_language="", trace=None,
        language_probability=0.0, source_lang="", target_lang="",
        language_revision=0,
    ):
        if self._shutdown_requested.is_set():
            return
        if not self.client:
            raise RuntimeError("翻译器未初始化")
        t0 = time.time()
        trace = trace or self._latency_traces.get(item_id)
        if trace:
            trace.translation_started_at = t0
            source_lang = source_lang or getattr(trace, "source_lang", "")
            target_lang = target_lang or getattr(trace, "target_lang", "")
            language_revision = language_revision or int(getattr(trace, "language_revision", 0) or 0)
        config = self._config_snapshot(source_lang, target_lang)
        if self._shutdown_requested.is_set():
            return
        if self._is_stale_language_flow(language_revision):
            if trace:
                trace.translation_finished_at = time.time()
            self._latency_traces.pop(item_id, None)
            self._remove_overlay_item(item_id)
            self._stats["skipped_translations"] = self._stats.get("skipped_translations", 0) + 1
            logger.info(
                "translation skipped: stale_language_flow, item_revision={}, current_revision={}, snapshot={}->{}, text={}",
                language_revision,
                int(self._language_revision_getter() or 0),
                source_lang or "unknown",
                target_lang or "unknown",
                text[:80],
            )
            return
        skip_reason = should_skip_translation_for_language(
            text,
            getattr(config, "source_lang", ""),
            detected_language,
            language_probability,
            config,
        )
        if skip_reason:
            if trace:
                trace.translation_finished_at = time.time()
            self._latency_traces.pop(item_id, None)
            self._stats["skipped_translations"] = self._stats.get("skipped_translations", 0) + 1
            logger.info(
                "translation skipped: {}, detected={}, expected={}, prob={:.2f}, text={}",
                skip_reason,
                detected_language or "unknown",
                getattr(config, "source_lang", "") or "unknown",
                float(language_probability or 0.0),
                text[:80],
            )
            return
        # Attribute to the task configuration, never the current mutable mode.
        provider = getattr(config, 'provider', '')
        mode = ('offline' if provider == 'local' else
                'api' if provider in ('openai_compatible', 'google') else None)
        if not hasattr(self.client, 'translate_result_with_config'):
            mode = None
        try:
            result = await self._translate_with_config_snapshot(config, text, detected_language)
        except Exception as exc:
            # Failed requests obey the same discard rule as completed results.
            if self._is_stale_language_flow(language_revision):
                self._latency_traces.pop(item_id, None)
                self._remove_overlay_item(item_id)
                self._stats['skipped_translations'] = self._stats.get('skipped_translations', 0) + 1
                return
            self._handle_error(item_id, exc, mode=mode, provider=provider,
                               source_lang=config.source_lang, target_lang=config.target_lang)
            return
        if getattr(result, 'provider', '') == 'local_cache':
            mode = None
        if self._shutdown_requested.is_set():
            return
        if self._is_stale_language_flow(language_revision):
            if trace:
                trace.translation_finished_at = time.time()
            self._latency_traces.pop(item_id, None)
            self._remove_overlay_item(item_id)
            self._stats["skipped_translations"] = self._stats.get("skipped_translations", 0) + 1
            logger.info(
                "translation result dropped: stale_language_flow, item_revision={}, current_revision={}, snapshot={}->{}, text={}",
                language_revision,
                int(self._language_revision_getter() or 0),
                source_lang or "unknown",
                target_lang or "unknown",
                text[:80],
            )
            return
        result = guard_translation_result(result)
        translated = clean_translation_output("" if result is None else result.translated)
        failure_reason = getattr(result, 'failure_reason', '')
        if trace:
            trace.translation_finished_at = time.time()
        if not translated or not translated.strip():
            failure_reason = 'empty_result'
            translated = f"[翻译为空] {text}"
            logger.warning("翻译返回空结果，显示识别文本")
        source_lang = getattr(result, "source_lang", detected_language or "")
        target_lang = getattr(result, "target_lang", "")

        elapsed = time.time() - t0
        if not translated.startswith('[未翻译]'):
            self._record_analytics(not translated.startswith('[翻译'), elapsed * 1000, mode=mode,
                                   failure_reason=failure_reason, provider=provider,
                                   source_lang=config.source_lang, target_lang=config.target_lang,
                                   usage_mode='cache' if getattr(result, 'provider', '') == 'local_cache' else mode)
        logger.info("translated: {} ({:.1f}s)", translated[:80], elapsed)
        self._event_bus.publish(
            TranslationReady(
                original=text,
                translated=translated,
                source_lang=source_lang,
                target_lang=target_lang,
                trace_id=item_id,
                language_revision=language_revision,
            )
        )

    def _config_snapshot(self, source_lang: str = "", target_lang: str = "") -> TranslationConfig:
        current = getattr(self.client, "config", TranslationConfig()) if self.client else TranslationConfig()
        return TranslationConfig(
            provider=getattr(current, "provider", TranslationConfig.provider),
            api_key=getattr(current, "api_key", TranslationConfig.api_key),
            local_model=getattr(current, "local_model", TranslationConfig.local_model),
            local_download_source=getattr(current, "local_download_source", "modelscope"),
            model=getattr(current, "model", TranslationConfig.model),
            proxy_mode=getattr(current, "proxy_mode", TranslationConfig.proxy_mode),
            proxy_host=getattr(current, "proxy_host", TranslationConfig.proxy_host),
            proxy_port=getattr(current, "proxy_port", TranslationConfig.proxy_port),
            endpoint=getattr(current, "endpoint", TranslationConfig.endpoint),
            max_tokens=getattr(current, "max_tokens", TranslationConfig.max_tokens),
            temperature=getattr(current, "temperature", TranslationConfig.temperature),
            source_lang=source_lang or getattr(current, "source_lang", TranslationConfig.source_lang),
            target_lang=target_lang or getattr(current, "target_lang", TranslationConfig.target_lang),
            context_messages=getattr(current, "context_messages", TranslationConfig.context_messages),
            timeout_seconds=getattr(current, "timeout_seconds", TranslationConfig.timeout_seconds),
            max_concurrent_requests=getattr(
                current,
                "max_concurrent_requests",
                TranslationConfig.max_concurrent_requests,
            ),
            skip_language_mismatch=getattr(current, "skip_language_mismatch", TranslationConfig.skip_language_mismatch),
            language_gate_min_probability=getattr(
                current,
                "language_gate_min_probability",
                TranslationConfig.language_gate_min_probability,
            ),
            language_gate_short_text_min_probability=getattr(
                current,
                "language_gate_short_text_min_probability",
                TranslationConfig.language_gate_short_text_min_probability,
            ),
            language_gate_short_text_chars=getattr(
                current,
                "language_gate_short_text_chars",
                TranslationConfig.language_gate_short_text_chars,
            ),
            enable_local_phrase_cache=getattr(
                current,
                "enable_local_phrase_cache",
                TranslationConfig.enable_local_phrase_cache,
            ),
            local_phrase_cache=getattr(current, "local_phrase_cache", TranslationConfig.local_phrase_cache),
        )

    async def _translate_with_config_snapshot(self, config: TranslationConfig, text: str, detected_language: str):
        if hasattr(self.client, "translate_result_with_config"):
            return await self.client.translate_result_with_config(text, detected_language, config)
        return await self.client.translate_result(text, detected_language)

    def _is_stale_language_flow(self, language_revision: int) -> bool:
        current = int(self._language_revision_getter() or 0)
        return bool(language_revision and current and language_revision != current)

    def _remove_overlay_item(self, item_id: str):
        overlay = self._overlay_getter()
        if overlay and hasattr(overlay, "remove_translation"):
            overlay.remove_translation(item_id)

    def _handle_task_done(self, item_id: str, future):
        with self._pending_lock:
            self._pending.discard(future)
        try:
            future.result()
        except (asyncio.CancelledError, concurrent.futures.CancelledError):
            return
        except Exception as exc:
            logger.exception("异步翻译任务失败: {}", exc)
            self._handle_error(item_id, exc, already_logged=True)

    def _handle_error(self, item_id: str, exc: Exception, already_logged: bool = False, mode=None, provider=None,
                      source_lang='', target_lang=''):
        if self._shutdown_requested.is_set():
            return
        if not already_logged:
            logger.exception("翻译任务失败: {}", exc)
        self._stats["errors"] += 1
        self._record_analytics(False, mode=mode, failure_reason=classify_api_failure(exc), provider=provider,
                               source_lang=source_lang, target_lang=target_lang)
        trace = self._latency_traces.get(item_id)
        if trace and not trace.translation_finished_at:
            trace.translation_finished_at = time.time()
        overlay = self._overlay_getter()
        if overlay:
            overlay.update_translation(item_id, f"[翻译失败] {str(exc)[:180]}")

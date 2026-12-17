import asyncio
import concurrent.futures
import threading
import time
from typing import Optional

from loguru import logger

from voxgo.config.manager import translation_snapshot
from voxgo.runtime.scheduler import (
    SkipTranslation, TranslationJob, TranslationScheduler, TranslationTicket, begin_translation_request,
)
from voxgo.runtime.priority import apply_game_friendly_thread_priority
from voxgo.runtime.events import TranslationPreview, TranslationReady
from voxgo.runtime.work_items import LatencyTrace
from voxgo.translation import (
    GameTranslator,
    TranslationConfig,
    TranslationResult,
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
        self._scheduler = TranslationScheduler()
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
        self.client = GameTranslator(translation_snapshot(config))
        if self._shutdown_requested.is_set():
            return
        self.start_loop()

    def update_config(self, config: TranslationConfig):
        if self.client:
            self.client.config = translation_snapshot(config)

    def clear_context(self):
        # Invalidate submissions that have not started, and cancel only tasks
        # belonging to the previous context. New-flow requests are not touched.
        with self._pending_lock:
            self._request_generation += 1
            waiting = self._scheduler.reset()
            tasks = tuple(self._active_translations)
        for job in waiting:
            self._discard_translation(job.item_id)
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
        trace = trace or self._latency_traces.get(item_id)
        with self._pending_lock:
            try:
                job = self._job(item_id, text, detected_language, trace, language_probability,
                                source_lang, target_lang, language_revision)
                dropped = self._scheduler.offer(job)
            except SkipTranslation as exc:
                self._discard_translation(item_id, str(exc))
                return
            if dropped is not None:
                self._discard_translation(dropped.item_id, "overload")
            if not self._scheduler.needs_worker(job):
                return
            # A worker takes its payload only once the loop runs. Even if the
            # loop stalls, newer speech can replace old jobs without spawning tasks.
            generation = self._request_generation
            coro = self._drain_translations(job.cached, generation)
            try:
                if self.loop and self.loop.is_running():
                    future = asyncio.run_coroutine_threadsafe(coro, self.loop)
                    self._pending.add(future)
                    future.add_done_callback(lambda done: self._handle_task_done(item_id, done))
                else:
                    threading.Thread(target=self._fallback, args=(coro,),
                                     name="translation-fallback", daemon=True).start()
            except RuntimeError:
                coro.close()
                self._scheduler.finish_worker(job.cached)
                self._scheduler.waiting.remove(job)
                self._discard_translation(item_id)

    def _fallback(self, coro):
        try:
            self._run_in_private_event_loop(coro)
        except asyncio.CancelledError:
            pass

    async def _drain_translations(self, cached, generation):
        while True:
            with self._pending_lock:
                if generation != self._request_generation or self._shutdown_requested.is_set():
                    return
                job = self._scheduler.take(cached)
                if job is None:
                    self._scheduler.finish_worker(cached)
                    return
                if self._scheduler.stale_waiter(job):
                    self._scheduler.release(job)
                    self._discard_translation(job.item_id, "expired")
                    continue
            try:
                with self._scheduler.watch_stall(job, self._pending_lock):
                    await self._translate_and_publish(job.item_id, job.text, job.detected_language,
                                                      job.trace, job.probability, language_revision=job.revision,
                                                      reservation=job)
            except asyncio.CancelledError:
                if generation != self._request_generation or self._shutdown_requested.is_set():
                    raise
                # A provider can cancel just its own request. Keep serving the queue.
            except Exception as exc:
                self._handle_error(job.item_id, exc)

    def _job(self, item_id, text, detected, trace, probability, source, target, revision, generation=None):
        if generation is None:
            generation = self._request_generation
        revision = revision or getattr(trace, "language_revision", 0)
        config = self._config_snapshot(
            source or getattr(trace, "source_lang", ""),
            target or getattr(trace, "target_lang", ""),
        )

        def current():
            return (not self._shutdown_requested.is_set()
                    and generation == self._request_generation
                    and not self._is_stale_language_flow(revision))

        start = (getattr(trace, "voice_end_monotonic", 0)
                 or getattr(trace, "detected_monotonic", 0) or time.monotonic())
        ticket = TranslationTicket(start + float(config.timeout_seconds), current)
        if isinstance(trace, LatencyTrace):
            trace.translation_queued_monotonic = time.monotonic()
            ticket.trace = trace
        if (config.incremental_subtitles and config.provider == "openai_compatible"
                and getattr(trace, "latency_mode", "") == "fast" and self._overlay_getter() is not None):
            def preview(partial):
                self._event_bus.publish(TranslationPreview(item_id, partial, revision))
            ticket.preview = preview
        cached = isinstance(self.client, GameTranslator) and self.client.has_cached_phrase(text, detected, config)
        return TranslationJob(item_id, text, detected, trace, probability, revision, config, ticket, cached, start)

    def begin_shutdown(self):
        """Stop admission immediately and cancel submitted network requests."""
        self._shutdown_requested.set()
        with self._pending_lock:
            waiting = self._scheduler.reset()
            pending = tuple(self._pending)
            loops = tuple(self._fallback_loops)
        for job in waiting:
            self._discard_translation(job.item_id)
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
        reservation=None,
    ):
        task = asyncio.current_task()
        trace = trace or self._latency_traces.get(item_id)
        try:
            with self._pending_lock:
                if reservation is None:
                    reservation = self._job(item_id, text, detected_language, trace, language_probability,
                                            source_lang, target_lang, language_revision, request_generation)
                    previous = self._scheduler.claim_direct(reservation, task)
                    if previous is not None:
                        self._active_translations.pop(previous, None)
                        previous.cancel()
                ticket, config = reservation.ticket, reservation.config
                ticket.remaining()
                self._active_translations[task] = item_id
            await self._translate_current(
                item_id, text, detected_language, trace, language_probability,
                language_revision or getattr(trace, "language_revision", 0), config, ticket,
            )
        except SkipTranslation as exc:
            self._discard_translation(item_id, str(exc))
        except asyncio.CancelledError:
            if reservation is not None and reservation.ticket.superseded:
                self._discard_translation(item_id, "stalled" if reservation.ticket.stalled else "overload")
                return
            self._discard_translation(item_id)
            raise
        finally:
            with self._pending_lock:
                self._active_translations.pop(task, None)
                if reservation is not None:
                    self._scheduler.release(reservation)

    def _discard_translation(self, item_id, reason="cancelled"):
        key = f"translation_{reason}"
        self._stats[key] = self._stats.get(key, 0) + 1
        self._latency_traces.pop(item_id, None)
        self._remove_overlay_item(item_id)
        self._stats["skipped_translations"] = self._stats.get("skipped_translations", 0) + 1

    async def _translate_current(
        self, item_id, text, detected_language, trace,
        language_probability, language_revision, config, ticket,
    ):
        if not self.client:
            raise RuntimeError("翻译器未初始化")
        t0 = time.time()
        if trace:
            trace.translation_started_at = t0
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
            self._discard_translation(item_id, "language_gate")
            logger.info(
                "translation skipped: {}, detected={}, expected={}, prob={:.2f}, chars={}",
                skip_reason,
                detected_language or "unknown",
                getattr(config, "source_lang", "") or "unknown",
                float(language_probability or 0.0),
                len(text),
            )
            return
        # Attribute to the task configuration, never the current mutable mode.
        provider = getattr(config, 'provider', '')
        mode = ('offline' if provider == 'local' else
                'api' if provider in ('openai_compatible', 'google') else None)
        if not hasattr(self.client, 'translate_result_with_config'):
            mode = None
        try:
            # Keep this task as the cancellation owner while it waits for a permit.
            async with ticket.run():
                # External adapters have no internal permit or request-start hook.
                if not isinstance(self.client, GameTranslator):
                    begin_translation_request()
                result = await self._translate_with_config_snapshot(config, text, detected_language)
        except SkipTranslation:
            raise
        except asyncio.TimeoutError:
            if not ticket.current():
                raise SkipTranslation("cancelled")
            if not ticket.started:
                raise SkipTranslation("expired")
            result = TranslationResult(
                "[翻译超时] 请检查网络或服务商状态", config.source_lang, config.target_lang,
                provider, failure_reason="timeout",
            )
        except Exception as exc:
            if not ticket.current():
                raise SkipTranslation("cancelled")
            # A provider exception must pass the same queued UI revision check
            # as a provider that returned a failure result.
            result = TranslationResult(
                f"[翻译失败] {str(exc)[:180]}", config.source_lang, config.target_lang,
                provider, failure_reason=classify_api_failure(exc),
            )
        if not ticket.current():
            raise SkipTranslation("cancelled")
        if ticket.superseded or getattr(result, 'failure_reason', '') != "timeout":
            ticket.remaining()
        if getattr(result, 'provider', '') == 'local_cache':
            mode = None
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
        logger.info("translated: chars={} ({:.1f}s)", len(translated), elapsed)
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
        return translation_snapshot(getattr(self.client, "config", None), source_lang, target_lang)

    async def _translate_with_config_snapshot(self, config, text, detected_language):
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
            logger.error("异步翻译任务失败: {}", type(exc).__name__)
            self._handle_error(item_id, exc, already_logged=True)

    def _handle_error(self, item_id: str, exc: Exception, already_logged: bool = False, mode=None, provider=None,
                      source_lang='', target_lang=''):
        if self._shutdown_requested.is_set():
            return
        if not already_logged:
            logger.error("翻译任务失败: {}", type(exc).__name__)
        self._stats["errors"] += 1
        self._record_analytics(False, mode=mode, failure_reason=classify_api_failure(exc), provider=provider,
                               source_lang=source_lang, target_lang=target_lang)
        trace = self._latency_traces.pop(item_id, None)
        if trace and not trace.translation_finished_at:
            trace.translation_finished_at = time.time()
        self._remove_overlay_item(item_id)

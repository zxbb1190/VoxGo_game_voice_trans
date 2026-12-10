"""
主程序 - VoxGo
整合音频捕获、语音识别、翻译和浮窗展示
"""

import argparse
import copy
import os
import signal
import sys
import threading
import time
from pathlib import Path
from typing import Optional

from voxgo.runtime.dll_paths import configure_local_dll_paths
from voxgo.runtime.instance import claim_desktop, watch_activation

configure_local_dll_paths()

from loguru import logger

from voxgo.app_info import APP_NAME, APP_VERSION
from voxgo.audio.capture import AudioConfig, LATENCY_MODE_BALANCED, LATENCY_MODE_FAST, audio_source_signature
from voxgo.asr.whisper_engine import (
    ModelDownloadProgress,
    SpeechRecognizer,
    WhisperConfig,
    normalize_model_download_endpoint,
    normalize_model_download_source,
)
from voxgo.asr.language_profiles import effective_speech_config, audio_runtime_signature
from voxgo.translation import (
    TranslationConfig,
    normalize_translation_provider,
    should_skip_translation_for_language,
)
from voxgo.update.checker import UpdateSettings
from voxgo.update.patch_client import displayed_version
from voxgo.i18n import language_label, normalize_ui_language, ui_text
from voxgo.config.loader import (
    apply_language_runtime_policy,
    load_config as load_app_config,
    migrate_runtime_defaults,
    save_user_settings,
    sync_language_flow,
    sync_whisper_vad_limit,
)
from voxgo.config.schema import (
    AppConfig,
    HotkeyConfig,
    OverlayConfig,
    RuntimeConfig,
    normalize_whisper_device as _normalize_whisper_device,
)
from voxgo.mobile.runtime import MobileRuntime
from voxgo.update.runtime import UpdateRuntime
from voxgo.runtime.banner import print_startup_banner
from voxgo.runtime.cuda_runtime import (
    cuda_device_available,
    detect_nvidia_gpu,
    download_and_install_cuda_runtime,
    has_local_cuda_runtime,
    resolve_cuda_runtime_download_url,
)
from voxgo.runtime.events import AppNotice, EventBus, TranscriptReady, TranslationReady
from voxgo.runtime.hotkeys import HotkeyManager
from voxgo.runtime.priority import (
    apply_game_friendly_process_priority,
    apply_game_friendly_thread_priority,
)
from voxgo.runtime.settings_controller import OverlaySettingsController
from voxgo.runtime.work_items import VisibleSubtitleLatency
from voxgo.diagnostics.reporter import DiagnosticsReporter
from voxgo.asr.pipeline import SpeechPipeline
from voxgo.audio.benchmark import BenchmarkAudioOptions, resolve_benchmark_audio_path
from voxgo.audio.runtime import AudioRuntime
from voxgo.translation.runtime import TranslationRuntime
from voxgo.ui.tray_controller import TrayController


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class VoxGoApp:

    def __init__(
        self,
        config_path: str = None,
        benchmark_audio: BenchmarkAudioOptions = None,
        benchmark_game_mode: bool = False,
        benchmark_profile: str = "",
        benchmark_asr_impact_mode: str = "",
    ):
        self._diagnostics = DiagnosticsReporter(PROJECT_ROOT)
        self._setup_logging()
        apply_game_friendly_process_priority()
        self.config = self._load_config(config_path)
        from voxgo.network import configure_proxy
        configure_proxy(self.config.translation)
        self._benchmark_audio = benchmark_audio
        self._benchmark_game_mode = bool(benchmark_game_mode)
        self._benchmark_profile = self._normalize_benchmark_profile(benchmark_profile)
        self._benchmark_asr_impact_mode = str(benchmark_asr_impact_mode or "").strip()
        if self._benchmark_game_mode:
            self._apply_benchmark_game_mode()
        if self._benchmark_profile:
            self._apply_benchmark_profile()
        if self._benchmark_audio:
            logger.info("benchmark audio mode enabled: {}", self._benchmark_audio.path)
        self._speech_recognizer: Optional[SpeechRecognizer] = None
        self._overlay = None
        self._mobile = MobileRuntime(
            self._notify_user,
            self._write_crash_report,
            lambda: self._stopping,
            on_view_connected=lambda: self._analytics_call("record_mobile_view_connected"),
        )
        self._qt_app = None
        self._tray = TrayController(self)
        self._settings_controller = OverlaySettingsController(self)
        self._audio = AudioRuntime(
            self._speech_runtime_config,
            self._on_speech_detected,
            self._notify_user,
            self._write_crash_report,
            benchmark_options=self._benchmark_audio,
            on_source_lost=self._on_audio_source_lost,
        )
        self._updates = UpdateRuntime(
            APP_VERSION,
            lambda: self.config,
            self._migrate_runtime_defaults,
            self._save_user_settings,
            self._notify_user,
        )
        self._audio_timer = None
        self._startup_thread: Optional[threading.Thread] = None
        self._cuda_runtime_download_thread: Optional[threading.Thread] = None
        self._startup_signals = None
        self._backend_ready = False
        self._running = False
        self._paused = False
        self._stopping = False
        self._shutdown_state = "idle"
        self._shutdown_thread = None
        self._shutdown_timer = None
        self._shutdown_errors = []
        self._translation_item_seq = 0
        self._hotkeys = HotkeyManager(self._notify_user)
        self._pending_notices = []
        self._event_bus = EventBus()
        self._event_bus.subscribe(AppNotice, self._handle_app_notice)
        self._event_bus.subscribe(TranscriptReady, self._handle_transcript_ready)
        self._event_bus.subscribe(TranslationReady, self._handle_translation_ready)
        self._latency_traces = {}
        self._visible_latency = VisibleSubtitleLatency()
        self._last_latency_summary = {}
        self._last_audio_device = (
            self.config.audio.input_device_id,
            self.config.audio.input_device_index,
            self.config.audio.input_device_name,
            self.config.audio.latency_mode,
            self.config.audio.chunk_duration_ms,
            self.config.audio.speech_threshold_blocks,
            self.config.audio.silence_limit_blocks,
            self.config.audio.max_buffer_blocks,
            self.config.audio.max_speech_seconds,
            self.config.audio.pre_roll_ms,
            self.config.audio.speech_idle_timeout_ms,
        )
        self._last_translation_settings = (
            normalize_translation_provider(self.config.translation.provider),
            self.config.translation.api_key,
            self.config.translation.model,
            self.config.translation.endpoint,
            self.config.translation.local_model,
        )
        self._last_language_flow = (
            self.config.translation.source_lang,
            self.config.translation.target_lang,
        )
        self._last_speech_audio_signature = audio_runtime_signature(self.config)
        self._last_audio_source = audio_source_signature(self.config.audio)
        self._last_multilingual_asr_strategy = getattr(self.config.whisper, "multilingual_asr_strategy", "legacy")
        self._language_flow_revision = 1
        self._last_whisper_device = _normalize_whisper_device(self.config.whisper.device)
        self._last_model_download_source = (
            normalize_model_download_source(
                getattr(self.config.whisper, "model_download_source", "modelscope"),
                getattr(self.config.whisper, "model_download_endpoint", ""),
            ),
            normalize_model_download_endpoint(
                getattr(self.config.whisper, "model_download_endpoint", "")
            ),
        )
        self._pending_model_download_progress = None
        self._stats = {
            "audio_chunks": 0, "speech_detected": 0,
            "transcriptions": 0, "translations": 0, "errors": 0,
            "dropped_speech": 0, "filtered_speech": 0,
            "skipped_translations": 0,
        }
        self._translation = TranslationRuntime(
            self._event_bus,
            self._stats,
            self._latency_traces,
            lambda: self._overlay,
        )
        self._translation.set_language_revision_getter(lambda: self._language_flow_revision)
        self._speech_pipeline = SpeechPipeline(
            self._speech_runtime_config,
            lambda: self._speech_recognizer,
            self._event_bus,
            self._stats,
            lambda: self._running,
            lambda: self._paused,
            self._next_translation_item_id,
            self._latency_traces,
            self._notify_user,
            lambda: self._language_flow_revision,
            self._analytics_call,
        )

    def _load_config(self, config_path: str = None) -> AppConfig:
        return load_app_config(config_path, self._runtime_dir())

    def _analytics_call(self, method, *args):
        if method == 'stop':
            try:
                basic = getattr(self, '_basic_telemetry', None)
                if basic:
                    basic.stop()
            except Exception:
                logger.debug('Basic telemetry stop failed')
        try:
            analytics = getattr(self, '_analytics', None)
            if analytics:
                getattr(analytics, method)(*args)
        except Exception:
            pass

    def _sync_analytics_activity(self):
        self._analytics_call('set_active',
            bool(getattr(self, '_running', False) and not self._paused and not getattr(self, '_stopping', False)),
            'offline' if getattr(getattr(self.config, 'translation', None), 'provider', '') == 'local' else 'api')

    def _migrate_runtime_defaults(self, config: AppConfig, preserve_existing_audio_tuning: bool = True):
        migrate_runtime_defaults(config, preserve_existing_audio_tuning=preserve_existing_audio_tuning)

    def _save_user_settings(self):
        saved = save_user_settings(self.config, self._runtime_dir())
        if saved is False:
            language = self._ui_language()
            consent_failed = getattr(self.config.app, '_telemetry_save_error', '') == 'consent_not_saved'
            self._notify_user(
                ui_text(language, "设置未保存", "Settings Not Saved"),
                ui_text(language,
                    "统计授权选择未能保存，请稍后重新应用设置。其他运行中的 VoxGo 和重启后的授权状态可能仍为原值。"
                    if consent_failed else "设置未能保存，请稍后重新应用设置。",
                    "The statistics choice could not be saved. Please apply Settings again. Other running VoxGo instances and future launches may still use the previous choice."
                    if consent_failed else "Settings could not be saved. Please apply Settings again."),
                ui_text(language, "警告", "Warning"),
            )
        return saved

    def _sync_language_flow(self, config: AppConfig = None):
        config = config or self.config
        result = sync_language_flow(config)
        apply_language_runtime_policy(config)
        return result

    def _sync_whisper_vad_limit(self, config: AppConfig = None):
        config = config or self.config
        sync_whisper_vad_limit(config)

    def _apply_benchmark_game_mode(self):
        self.config.audio.latency_mode = LATENCY_MODE_FAST
        self.config.whisper.device = "cpu"
        benchmark_asr_impact_mode = str(getattr(self, "_benchmark_asr_impact_mode", "") or "").strip()
        if benchmark_asr_impact_mode:
            self.config.whisper.asr_impact_mode = benchmark_asr_impact_mode
        self._migrate_runtime_defaults(self.config, preserve_existing_audio_tuning=False)
        self._sync_language_flow(self.config)
        self._sync_whisper_vad_limit(self.config)
        logger.info(
            "benchmark game mode override enabled: model={}, device={}, compute={}, cpu_threads={}, workers={}, translation_concurrency={}",
            self._effective_whisper_model_size(),
            self.config.whisper.device,
            self.config.whisper.compute_type,
            self.config.whisper.cpu_threads,
            self.config.whisper.num_workers,
            self.config.translation.max_concurrent_requests,
        )

    @staticmethod
    def _normalize_benchmark_profile(profile: str) -> str:
        profile = str(profile or "").strip().lower()
        aliases = {
            "d": "d",
            "gpu-float16": "d",
            "cuda-float16": "d",
            "e": "e",
            "gpu-int8-float16": "e",
            "cuda-int8-float16": "e",
            "int8-float16": "e",
            "int8_float16": "e",
        }
        return aliases.get(profile, profile)

    def _apply_benchmark_profile(self):
        compute_types = {
            "d": "float16",
            "e": "int8_float16",
        }
        compute_type = compute_types.get(self._benchmark_profile)
        if not compute_type:
            raise ValueError(f"Unsupported benchmark profile: {self._benchmark_profile}")

        self.config.audio.latency_mode = LATENCY_MODE_BALANCED
        self.config.whisper.device = "cuda"
        self.config.whisper.compute_type = compute_type
        self._migrate_runtime_defaults(self.config, preserve_existing_audio_tuning=False)
        self.config.whisper.device = "cuda"
        self.config.whisper.compute_type = compute_type
        self._sync_language_flow(self.config)
        self.config.whisper.device = "cuda"
        self.config.whisper.compute_type = compute_type
        self._sync_whisper_vad_limit(self.config)
        logger.info(
            "benchmark profile {} override enabled: model={}, device={}, compute={}, latency_mode={}",
            self._benchmark_profile.upper(),
            self._effective_whisper_model_size(),
            self.config.whisper.device,
            self.config.whisper.compute_type,
            self.config.audio.latency_mode,
        )

    def _translation_config_snapshot(self, source_lang: str = "", target_lang: str = "") -> TranslationConfig:
        base = self.config.translation
        snapshot = TranslationConfig(
            provider=getattr(base, "provider", TranslationConfig.provider),
            api_key=getattr(base, "api_key", TranslationConfig.api_key),
            model=getattr(base, "model", TranslationConfig.model),
            proxy_mode=getattr(base, "proxy_mode", TranslationConfig.proxy_mode),
            proxy_host=getattr(base, "proxy_host", TranslationConfig.proxy_host),
            proxy_port=getattr(base, "proxy_port", TranslationConfig.proxy_port),
            endpoint=getattr(base, "endpoint", TranslationConfig.endpoint),
            max_tokens=getattr(base, "max_tokens", TranslationConfig.max_tokens),
            temperature=getattr(base, "temperature", TranslationConfig.temperature),
            source_lang=source_lang or getattr(base, "source_lang", TranslationConfig.source_lang),
            target_lang=target_lang or getattr(base, "target_lang", TranslationConfig.target_lang),
            context_messages=getattr(base, "context_messages", TranslationConfig.context_messages),
            timeout_seconds=getattr(base, "timeout_seconds", TranslationConfig.timeout_seconds),
            max_concurrent_requests=getattr(
                base,
                "max_concurrent_requests",
                TranslationConfig.max_concurrent_requests,
            ),
            skip_language_mismatch=getattr(base, "skip_language_mismatch", TranslationConfig.skip_language_mismatch),
            language_gate_min_probability=getattr(
                base,
                "language_gate_min_probability",
                TranslationConfig.language_gate_min_probability,
            ),
            language_gate_short_text_min_probability=getattr(
                base,
                "language_gate_short_text_min_probability",
                TranslationConfig.language_gate_short_text_min_probability,
            ),
            language_gate_short_text_chars=getattr(
                base,
                "language_gate_short_text_chars",
                TranslationConfig.language_gate_short_text_chars,
            ),
            enable_local_phrase_cache=getattr(
                base,
                "enable_local_phrase_cache",
                TranslationConfig.enable_local_phrase_cache,
            ),
            local_phrase_cache=getattr(base, "local_phrase_cache", TranslationConfig.local_phrase_cache),
        )
        return snapshot

    def _handle_language_flow_changed(self, source_lang: str, target_lang: str):
        from voxgo.languages import translation_direction_error, whisper_model_error
        capability_error = translation_direction_error(
            self.config.translation.provider, source_lang, target_lang,
        ) or whisper_model_error(self._effective_whisper_model_size(), source_lang)
        if capability_error:
            self._notify_user("语言能力限制 / Language limitation", capability_error, "状态")
        previous_model = self._current_recognizer_model_size()
        self._language_flow_revision += 1
        self._translation.clear_context()
        self._translation.set_language_revision_getter(lambda: self._language_flow_revision)
        self._speech_pipeline.reset_for_language_switch(
            source_lang,
            target_lang,
            self._language_flow_revision,
        )
        cleared_audio_blocks = self._audio.clear_pending_audio()
        current_model = self._effective_whisper_model_size()
        if self._speech_recognizer and previous_model and current_model != previous_model:
            self._queue_recognizer_config()
            logger.info(
                "Whisper model will reload for language direction: {} -> {}",
                previous_model,
                current_model,
            )
        elif self._speech_recognizer:
            self._queue_recognizer_config()
        logger.info(
            "language flow changed: revision={}, direction={}->{}, cleared_audio_blocks={}",
            self._language_flow_revision,
            source_lang,
            target_lang,
            cleared_audio_blocks,
        )

    def _speech_runtime_config(self):
        return effective_speech_config(self.config)

    def _queue_recognizer_config(self):
        if not self._speech_recognizer:
            return
        config = self._speech_runtime_config().whisper
        model = str(config.active_model_size or config.model_size)
        if model != self._current_recognizer_model_size():
            self._notify_model_download_progress(ModelDownloadProgress("pending", model))
        if hasattr(self._speech_recognizer, "request_config"):
            self._speech_recognizer.request_config(config)
            prepare = getattr(getattr(self, "_speech_pipeline", None), "request_model_preparation", None)
            if prepare is not None:
                prepare()
        else:
            # Compatibility with integrations supplying their own recognizer.
            self._speech_recognizer.config = config

    def _effective_whisper_model_size(self) -> str:
        whisper = self._speech_runtime_config().whisper
        active = str(getattr(whisper, "active_model_size", "") or "").strip()
        if active:
            return active
        return str(getattr(whisper, "model_size", "small") or "small").strip() or "small"

    def _current_recognizer_model_size(self) -> str:
        if self._speech_recognizer:
            loaded = str(getattr(self._speech_recognizer, "_loaded_model_size", "") or "").strip()
            if loaded:
                return loaded
        if self._speech_recognizer and hasattr(self._speech_recognizer, "_effective_model_size"):
            return self._speech_recognizer._effective_model_size()
        return self._effective_whisper_model_size()

    def _refresh_cached_settings(self):
        self._last_speech_audio_signature = audio_runtime_signature(self.config)
        self._last_audio_source = audio_source_signature(self.config.audio)
        self._last_multilingual_asr_strategy = getattr(self.config.whisper, "multilingual_asr_strategy", "legacy")
        self._last_audio_device = (
            self.config.audio.input_device_id,
            self.config.audio.input_device_index,
            self.config.audio.input_device_name,
            self.config.audio.latency_mode,
            self.config.audio.chunk_duration_ms,
            self.config.audio.speech_threshold_blocks,
            self.config.audio.silence_limit_blocks,
            self.config.audio.max_buffer_blocks,
            self.config.audio.max_speech_seconds,
            self.config.audio.pre_roll_ms,
            self.config.audio.speech_idle_timeout_ms,
        )
        self._last_translation_settings = (
            normalize_translation_provider(self.config.translation.provider),
            self.config.translation.api_key,
            self.config.translation.model,
            self.config.translation.endpoint,
            self.config.translation.local_model,
        )
        self._last_language_flow = (
            self.config.translation.source_lang,
            self.config.translation.target_lang,
        )
        self._last_whisper_device = _normalize_whisper_device(self.config.whisper.device)
        self._last_model_download_source = (
            normalize_model_download_source(
                getattr(self.config.whisper, "model_download_source", "modelscope"),
                getattr(self.config.whisper, "model_download_endpoint", ""),
            ),
            normalize_model_download_endpoint(
                getattr(self.config.whisper, "model_download_endpoint", "")
            ),
        )

    def _setup_logging(self):
        self._diagnostics.setup_logging()

    def _runtime_dir(self) -> Path:
        return self._diagnostics.runtime_dir()

    def _write_crash_report(self, title: str, exc: Exception, detail: str = ""):
        self._diagnostics.write_crash_report(title, exc, detail)

    def _show_error_dialog(self, title: str, message: str):
        from voxgo.i18n import localize_text
        self._diagnostics.show_error_dialog(localize_text(self._ui_language(), title), localize_text(self._ui_language(), message))

    def _notify_user(self, title: str, message: str, level: str = "状态"):
        self._event_bus.publish(AppNotice(level=level, title=title, message=message))

    def _ui_language(self) -> str:
        return normalize_ui_language(getattr(getattr(getattr(self, "config", None), "app", None), "language", ""))

    def _handle_app_notice(self, event: AppNotice):
        from voxgo.i18n import localize_text
        language = self._ui_language()
        title = localize_text(language, (event.title or "").strip())
        message = localize_text(language, (event.message or "").strip())
        level = localize_text(language, (event.level or "状态").strip())
        if not title and not message:
            return
        original = f"[{level}] {title}" if title else f"[{level}]"
        if self._overlay:
            self._overlay.add_translation(original, message)
        else:
            self._pending_notices.append((original, message))

    def _handle_transcript_ready(self, event: TranscriptReady):
        if self._stopping:
            return
        self._stats["transcriptions"] += 1
        self._speech_pipeline.remember_transcript(event.text)
        trace = self._latency_traces.get(event.trace_id)
        if trace and trace.transcription_started_at and trace.transcription_finished_at:
            self._analytics_call('observe', 'asr',
                (trace.transcription_finished_at - trace.transcription_started_at) * 1000)
        language_probability = getattr(event, "language_probability", 0.0)
        event_revision = int(getattr(event, "language_revision", 0) or 0)
        source_lang = getattr(event, "source_lang", "") or getattr(self.config.translation, "source_lang", "")
        target_lang = getattr(event, "target_lang", "") or getattr(self.config.translation, "target_lang", "")
        if event_revision and event_revision != self._language_flow_revision:
            if trace:
                trace.translation_started_at = time.time()
                trace.translation_finished_at = trace.translation_started_at
                self._latency_traces.pop(event.trace_id, None)
            self._stats["skipped_translations"] = self._stats.get("skipped_translations", 0) + 1
            logger.info(
                "translation skipped: stale_language_flow, item_revision={}, current_revision={}, snapshot={}->{}, current={}->{}, text={}",
                event_revision,
                self._language_flow_revision,
                source_lang or "unknown",
                target_lang or "unknown",
                getattr(self.config.translation, "source_lang", "") or "unknown",
                getattr(self.config.translation, "target_lang", "") or "unknown",
                event.text[:80],
            )
            return
        gate_config = self._translation_config_snapshot(source_lang, target_lang)
        skip_reason = should_skip_translation_for_language(
            event.text,
            source_lang,
            event.language,
            language_probability,
            gate_config,
        )
        if skip_reason:
            if trace:
                trace.translation_started_at = time.time()
                trace.translation_finished_at = trace.translation_started_at
                self._latency_traces.pop(event.trace_id, None)
            self._stats["skipped_translations"] = self._stats.get("skipped_translations", 0) + 1
            logger.info(
                "translation skipped: {}, detected={}, expected={}, prob={:.2f}, text={}",
                skip_reason,
                event.language or "unknown",
                source_lang or "unknown",
                float(language_probability or 0.0),
                event.text[:80],
            )
            return
        if self._overlay:
            from voxgo.ui.chinese_text import recognition_display_text
            self._overlay.add_translation_with_id(
                event.trace_id, recognition_display_text(event.text, source_lang), "...正在翻译")
        experience = getattr(self, "_first_success", None)
        if experience:
            experience.transcript_received.emit(
                event.trace_id, event_revision or self._language_flow_revision,
                trace.speech_detected_at if trace else time.time())
        logger.info(
            "language gate accepted: detected={}, expected={}, prob={:.2f}, snapshot={}->{}, revision={}",
            event.language or "unknown",
            source_lang or "unknown",
            float(language_probability or 0.0),
            source_lang or "unknown",
            target_lang or "unknown",
            event_revision,
        )
        self._start_async_translation(
            event.trace_id,
            event.text,
            event.language,
            language_probability,
            source_lang,
            target_lang,
            event_revision,
            trace,
        )

    def _handle_translation_ready(self, event: TranslationReady):
        if self._stopping:
            return
        event_revision = int(getattr(event, "language_revision", 0) or 0)
        if event_revision and event_revision != self._language_flow_revision:
            self._latency_traces.pop(event.trace_id, None)
            if self._overlay and hasattr(self._overlay, "remove_translation"):
                self._overlay.remove_translation(event.trace_id)
            self._stats["skipped_translations"] = self._stats.get("skipped_translations", 0) + 1
            logger.info(
                "translation result ignored: stale_language_flow, item_revision={}, current_revision={}, source={}, target={}, text={}",
                event_revision,
                self._language_flow_revision,
                event.source_lang or "unknown",
                event.target_lang or "unknown",
                event.original[:80],
            )
            return
        translated = event.translated
        is_notice = translated.startswith("[翻译") or translated.startswith("[未翻译]")
        experience = getattr(self, "_first_success", None)
        if experience:
            experience.translation_received.emit(
                event.trace_id, event_revision or self._language_flow_revision, translated,
                translated if is_notice else ("翻译结果为空 / Empty translation" if not translated.strip() else ""))
        if is_notice:
            if translated.startswith("[翻译"):
                self._stats["errors"] += 1
            if self._overlay:
                self._overlay.update_translation(event.trace_id, translated, copyable=False)
            else:
                self._notify_user(
                    "翻译服务异常",
                    translated,
                    "错误" if translated.startswith("[翻译") else "提示",
                )
        else:
            self._stats["translations"] += 1
            if self._overlay:
                logger.info("更新浮窗翻译")
                self._overlay.update_translation(event.trace_id, translated, copyable=True)

        if self._mobile.server and not is_notice:
            from voxgo.ui.chinese_text import recognition_display_text
            self._broadcast_to_mobile(recognition_display_text(event.original, event.source_lang), translated)

    def _notify_model_download_progress(self, progress: ModelDownloadProgress):
        if getattr(self, "_stopping", False):
            return
        if self._overlay:
            self._overlay.set_model_preparation_progress(progress)
        else:
            self._pending_model_download_progress = progress

    def _notify_recognition_device_fallback(self, reason: str, message: str):
        logger.warning("recognition device fallback: reason={}, message={}", reason, message)
        recognizer = self._speech_recognizer
        if recognizer and recognizer.config.device == "auto" and self._startup_signals:
            self._startup_signals.auto_cpu_fallback.emit()
        self._notify_user("识别设备已降级到 CPU", message, "警告")

    def _prepare_cuda_runtime_for_gpu_selection(self, ui_language: str) -> bool:
        ui_language = normalize_ui_language(ui_language)
        if cuda_device_available() and has_local_cuda_runtime():
            return True

        detection = detect_nvidia_gpu()
        adapter_names = ", ".join(detection.adapter_names) or ui_text(
            ui_language,
            "未检测到显卡名称",
            "No display adapter name detected",
        )
        if not detection.has_nvidia:
            detail = ui_text(
                ui_language,
                f"当前显卡: {adapter_names}\nGPU 识别模式需要 NVIDIA CUDA，AMD/Intel 显卡暂不支持。已保持原来的识别设备。",
                f"Current GPU: {adapter_names}\nGPU recognition requires NVIDIA CUDA. AMD/Intel GPUs are not supported. VoxGo kept the previous recognition device.",
            )
            if detection.error:
                detail += ui_text(
                    ui_language,
                    f"\n检测详情: {detection.error}",
                    f"\nDetection detail: {detection.error}",
                )
            self._notify_user(
                ui_text(ui_language, "GPU 模式不可用", "GPU Mode Unavailable"),
                detail,
                ui_text(ui_language, "警告", "Warning"),
            )
            logger.warning(
                "CUDA device selection rejected: adapters={}, error={}",
                detection.adapter_names,
                detection.error,
            )
            return False

        if not has_local_cuda_runtime():
            self._start_cuda_runtime_download(ui_language, adapter_names)
        return True

    def _start_cuda_runtime_download(self, ui_language: str, adapter_names: str):
        if self._cuda_runtime_download_thread and self._cuda_runtime_download_thread.is_alive():
            self._notify_user(
                ui_text(ui_language, "CUDA 运行库下载中", "CUDA Runtime Downloading"),
                ui_text(
                    ui_language,
                    "已检测到 NVIDIA 显卡，CUDA 运行库正在后台下载。完成后重启 VoxGo 即可启用 GPU。",
                    "An NVIDIA GPU was detected. The CUDA runtime is downloading in the background. Restart VoxGo after it finishes to enable GPU.",
                ),
                ui_text(ui_language, "状态", "Status"),
            )
            return
        self._notify_user(
            ui_text(ui_language, "正在准备 GPU 模式", "Preparing GPU Mode"),
            ui_text(
                ui_language,
                f"已检测到 NVIDIA 显卡: {adapter_names}\n当前包未内置 CUDA DLL，VoxGo 将从发布页下载 CUDA 运行库。",
                f"NVIDIA GPU detected: {adapter_names}\nThis package does not include CUDA DLLs. VoxGo will download the CUDA runtime from the release page.",
            ),
            ui_text(ui_language, "状态", "Status"),
        )
        self._cuda_runtime_download_thread = threading.Thread(
            target=self._download_cuda_runtime_worker,
            args=(ui_language,),
            name="cuda-runtime-download",
            daemon=True,
        )
        self._cuda_runtime_download_thread.start()

    def _download_cuda_runtime_worker(self, ui_language: str):
        apply_game_friendly_thread_priority("cuda-runtime-download", lowest=True)
        last_notice_at = 0.0

        def _progress(downloaded: int, total: int):
            nonlocal last_notice_at
            now = time.time()
            if total <= 0 or now - last_notice_at < 10:
                return
            last_notice_at = now
            self._notify_user(
                ui_text(ui_language, "CUDA 运行库下载中", "CUDA Runtime Downloading"),
                ui_text(
                    ui_language,
                    f"{downloaded / 1024 / 1024:.0f} / {total / 1024 / 1024:.0f} MB",
                    f"{downloaded / 1024 / 1024:.0f} / {total / 1024 / 1024:.0f} MB",
                ),
                ui_text(ui_language, "状态", "Status"),
            )

        try:
            download_url = resolve_cuda_runtime_download_url()
            self._notify_user(
                ui_text(ui_language, "CUDA 运行库下载中", "CUDA Runtime Downloading"),
                download_url,
                ui_text(ui_language, "状态", "Status"),
            )
            result = download_and_install_cuda_runtime(progress_callback=_progress, url=download_url)
            logger.info(
                "CUDA runtime installed: dir={}, dlls={}, downloaded_bytes={}",
                result.runtime_dir,
                result.dlls,
                result.downloaded_bytes,
            )
            self._notify_user(
                ui_text(ui_language, "CUDA 运行库已安装", "CUDA Runtime Installed"),
                ui_text(
                    ui_language,
                    f"CUDA DLL 已安装到:\n{result.runtime_dir}\n重启 VoxGo 后将启用 NVIDIA GPU 识别。",
                    f"CUDA DLLs were installed to:\n{result.runtime_dir}\nRestart VoxGo to enable NVIDIA GPU recognition.",
                ),
                ui_text(ui_language, "状态", "Status"),
            )
        except Exception as exc:
            logger.exception("CUDA runtime download/install failed: {}", exc)
            self._notify_user(
                ui_text(ui_language, "CUDA 运行库下载失败", "CUDA Runtime Download Failed"),
                ui_text(
                    ui_language,
                    f"GPU 模式暂时无法启用，启动时会降级到 CPU。\n原因: {exc}",
                    f"GPU mode cannot be enabled yet. VoxGo will fall back to CPU on startup.\nReason: {exc}",
                ),
                ui_text(ui_language, "错误", "Error"),
            )

    def _flush_pending_notices(self):
        if not self._overlay:
            return
        for original, message in self._pending_notices:
            self._overlay.add_translation(original, message)
        self._pending_notices.clear()

    def _on_speech_detected(self, speech_segment):
        self._speech_pipeline.on_speech_detected(speech_segment)

    def _start_speech_worker(self):
        self._speech_pipeline.start()

    def _stop_speech_worker(self):
        return self._speech_pipeline.stop()

    def _clear_realtime_buffers(self, reason: str) -> tuple:
        audio_blocks = self._audio.clear_pending_audio()
        speech_items = self._speech_pipeline.clear_pending_work(reason)
        return audio_blocks, speech_items

    def _on_audio_source_lost(self):
        self._language_flow_revision += 1
        self._translation.clear_context()
        self._speech_pipeline.reset_for_language_switch(
            self.config.translation.source_lang, self.config.translation.target_lang,
            self._language_flow_revision)
        self._audio.clear_pending_audio()

    def _setup_hotkeys(self):
        self._hotkeys.setup(
            self.config.hotkeys,
            {
                "toggle_overlay": self._toggle_overlay,
                "clear_history": self._clear_history,
                "toggle_translation": self._toggle_translation,
                "toggle_lock": self._toggle_lock,
                "toggle_compact": self._toggle_compact_mode,
                "toggle_display_mode": self._toggle_display_mode,
                "hold_history": self._hold_history,
            },
        )

    def _remove_hotkeys(self):
        self._hotkeys.remove_all()

    def _toggle_overlay(self):
        if self._overlay:
            logger.info("触发热键: 切换浮窗")
            was_visible = self._overlay.isVisible()
            self._overlay._signals.toggle_visibility.emit()
            ui_language = self._ui_language()
            self._notify_user(
                ui_text(ui_language, "快捷键", "Hotkey"),
                ui_text(
                    ui_language,
                    f"已触发: {self.config.hotkeys.toggle_overlay}",
                    f"Triggered: {self.config.hotkeys.toggle_overlay}",
                ),
                ui_text(ui_language, "状态", "Status"),
            )
            self._sync_tray_state()
            if was_visible:
                self._tray.show_restore_hint()

    def _clear_history(self):
        if self._overlay:
            logger.info("触发热键: 清空历史")
            self._overlay._signals.clear_history.emit()
            self._notify_user("翻译历史", "已清空", "状态")

    def _toggle_translation(self):
        if getattr(self, "_stopping", False):
            return
        self._paused = not self._paused
        self._sync_analytics_activity()
        audio_blocks, speech_items = self._clear_realtime_buffers(
            "translation_paused" if self._paused else "translation_resumed"
        )
        logger.info(f"翻译{'暂停' if self._paused else '恢复'}")
        if self._overlay:
            self._overlay.set_paused(self._paused)
        self._sync_tray_state()
        logger.info(
            "translation toggle cleared realtime buffers: paused={}, audio_blocks={}, speech_items={}",
            self._paused,
            audio_blocks,
            speech_items,
        )
        ui_language = self._ui_language()
        self._notify_user(
            ui_text(ui_language, "翻译状态", "Translation Status"),
            ui_text(
                ui_language,
                "翻译已暂停" if self._paused else "翻译已恢复",
                "Translation paused" if self._paused else "Translation resumed",
            ),
            ui_text(ui_language, "状态", "Status"),
        )

    def _toggle_lock(self):
        if self._overlay:
            logger.info("触发热键: 锁定/解锁浮窗")
            self._overlay._signals.toggle_lock.emit()
            self._sync_tray_state()

    def _toggle_compact_mode(self):
        if self._overlay:
            logger.info("触发热键: 切换紧凑浮窗")
            self._overlay._signals.toggle_compact.emit()
            self._sync_tray_state()

    def _hold_history(self):
        if self._overlay and not self._stopping:
            self._overlay._signals.hold_history.emit(self.config.hotkeys.hold_history)

    def _toggle_display_mode(self):
        if self._overlay:
            self._overlay._signals.toggle_display_mode.emit()

    def _restore_existing_window(self):
        if self._stopping:
            return
        window = self._qt_app.activeModalWidget()
        if window is None:
            window = next((dialog for dialog in (self._overlay._first_run_wizard, self._overlay._settings_dialog)
                           if dialog is not None and dialog.isVisible()), self._overlay)
        if window.isMinimized():
            window.showNormal()
        else:
            window.show()
        window.raise_()
        window.activateWindow()
        self._sync_tray_state()

    def _start_qt(self):
        from PyQt5.QtWidgets import QApplication, QMenu, QSystemTrayIcon
        from PyQt5.QtCore import QObject, pyqtSignal, pyqtSlot, Qt, QTimer
        from PyQt5.QtGui import QIcon
        from voxgo.ui.overlay_window import GameOverlay

        class StartupSignals(QObject):
            backend_ready = pyqtSignal()
            backend_failed = pyqtSignal(str)
            auto_cpu_fallback = pyqtSignal()

            def __init__(self, owner):
                super().__init__()
                self._owner = owner

            @pyqtSlot()
            def finish_backend_startup(self):
                self._owner._finish_backend_startup()

            @pyqtSlot(str)
            def handle_backend_startup_failure(self, message: str):
                self._owner._handle_backend_startup_failure(message)

            @pyqtSlot()
            def update_auto_cpu_controls(self):
                app = self._owner
                if app.config.whisper.device == "auto" and app._speech_recognizer.runtime_device == "cpu":
                    app.config.whisper.auto_cpu_fallback = True
                    if app._overlay and app._overlay._settings_dialog:
                        app._overlay._settings_dialog.refresh_recognition_controls()

        self._qt_app = QApplication.instance() or QApplication(sys.argv)
        from voxgo.i18n import set_qt_ui_language
        set_qt_ui_language(self._ui_language())
        from voxgo.ui.theme import MessageStyle
        self._message_style = MessageStyle(self._qt_app)
        self._qt_app.installEventFilter(self._message_style)
        self._qt_app.setQuitOnLastWindowClosed(False)
        self._qt_app.setApplicationName(APP_NAME)
        self._qt_app.setApplicationDisplayName(APP_NAME)
        icon_path = PROJECT_ROOT / "assets" / "voxgo.ico"
        if icon_path.exists():
            self._qt_app.setWindowIcon(QIcon(str(icon_path)))
        self._app_icon = QIcon(str(icon_path)) if icon_path.exists() else QIcon()
        self._startup_signals = StartupSignals(self)
        self._startup_signals.auto_cpu_fallback.connect(self._startup_signals.update_auto_cpu_controls, Qt.QueuedConnection)
        self._startup_signals.backend_ready.connect(
            self._startup_signals.finish_backend_startup,
            Qt.QueuedConnection,
        )
        self._startup_signals.backend_failed.connect(
            self._startup_signals.handle_backend_startup_failure,
            Qt.QueuedConnection,
        )
        mobile_url = self._mobile.get_mobile_url()
        if mobile_url:
            self.config.overlay.mobile_url = mobile_url
        self._overlay = GameOverlay(
            config=self.config.overlay,
            hotkeys=self.config.hotkeys,
            audio_config=self.config.audio,
            translation_config=self.config.translation,
            audio_devices=[],
            whisper_config=self.config.whisper,
            app_config=self.config.app,
            debug_config=self.config.debug,
            update_config=self.config.update,
            app_version=displayed_version(APP_VERSION),
            runtime_dir=str(self._runtime_dir()),
            get_last_latency_summary=self._get_last_latency_summary,
            on_settings_changed=self._apply_overlay_settings,
            on_audio_devices_refresh=self._list_audio_devices,
            on_update_check_requested=self._request_update_check,
            on_update_version_ignored=self._ignore_update_version,
            on_pause_toggle_requested=self._toggle_translation,
            on_shutdown_requested=self._request_shutdown,
            on_overlay_updated=self._on_overlay_updated,
        )
        self._overlay.model_recovery_requested.connect(self._request_model_recovery)
        self._overlay.presentation_changed.connect(self._save_overlay_presentation)
        self._overlay.subtitle_mode_used.connect(lambda mode: self._analytics_call('record_subtitle_presented', mode))
        self._overlay.subtitle_first_paint.connect(self._on_subtitle_first_paint)
        from voxgo.ui.live_check import FirstSuccessController
        self._first_success = FirstSuccessController(self)
        if self._pending_model_download_progress is not None:
            self._overlay.set_model_preparation_progress(self._pending_model_download_progress)
            self._pending_model_download_progress = None
        self._overlay._on_close_requested = self._request_window_close
        if getattr(sys, 'frozen', False) and os.environ.get('VOXGO_TRIAL_TOKEN'):
            from voxgo.update.patch_client import wait_for_commit
            wait_for_commit()
        self._overlay.show()
        self._setup_tray_icon(QSystemTrayIcon, QMenu)
        self._tray_retry_timer = QTimer(self._qt_app)
        self._tray_retry_timer.timeout.connect(self._retry_tray_icon)
        self._tray_retry_timer.start(5000)
        self._flush_pending_notices()
        QTimer.singleShot(300, self._refresh_overlay_audio_devices)
        QTimer.singleShot(1200, lambda: self._request_update_check(manual=False))
        logger.info("浮窗已启动")

    def _retry_tray_icon(self):
        from PyQt5.QtWidgets import QSystemTrayIcon, QMenu
        if getattr(self, "_shutdown_state", "idle") == "complete":
            return
        if QSystemTrayIcon.isSystemTrayAvailable():
            self._tray.setup(QSystemTrayIcon, QMenu, self._qt_app,
                             getattr(self, "_app_icon", None), self._overlay)

    def _setup_tray_icon(self, tray_cls=None, menu_cls=None):
        if tray_cls is None or menu_cls is None:
            from PyQt5.QtWidgets import QMenu, QSystemTrayIcon
            tray_cls = QSystemTrayIcon
            menu_cls = QMenu
        tray_ready = self._tray.setup(
            tray_cls,
            menu_cls,
            self._qt_app,
            getattr(self, "_app_icon", None) or self._qt_app.windowIcon(),
            self._overlay,
        )
        if self._overlay:
            self._overlay._tray_available = bool(tray_ready)
            if hasattr(self._overlay, '_position_lock_button'):
                self._overlay._position_lock_button()
        if not tray_ready:
            ui_language = self._ui_language()
            hotkey = str(getattr(self.config.hotkeys, "toggle_overlay", "") or "").strip()
            detail = ui_text(
                ui_language,
                f"Windows 系统托盘不可用。请使用 {hotkey} 显示或隐藏浮窗。",
                f"The Windows system tray is unavailable. Use {hotkey} to show or hide the overlay.",
            )
            if self._tray.setup_error:
                detail += ui_text(
                    ui_language,
                    f"\n诊断: {self._tray.setup_error}",
                    f"\nDiagnostic: {self._tray.setup_error}",
                )
            self._notify_user(
                ui_text(ui_language, "系统托盘不可用", "System Tray Unavailable"),
                detail,
                ui_text(ui_language, "警告", "Warning"),
            )

    def _sync_tray_state(self):
        self._tray.sync_state(self._overlay)

    def _tray_toggle_overlay(self):
        self._toggle_overlay()

    def _save_overlay_presentation(self):
        if self._overlay:
            self.config.overlay = self._overlay.config
        self._save_user_settings()
        self._sync_tray_state()

    def _tray_toggle_display_mode(self):
        if self._overlay:
            self._overlay.toggle_display_mode()

    def _tray_toggle_lock(self):
        if self._overlay:
            self._overlay._toggle_lock()

    def _tray_toggle_compact_mode(self):
        if self._overlay:
            self._overlay.toggle_compact_mode()
            self.config.overlay = self._overlay.config
        self._save_user_settings()
        self._sync_tray_state()

    def _tray_open_settings(self):
        if self._overlay:
            self._overlay.show()
            self._overlay.raise_()
            self._overlay.show_settings()
        self._sync_tray_state()

    def _tray_reset_overlay_position(self):
        if self._overlay:
            self._overlay.reset_overlay_position()
            self._save_user_settings()
        self._sync_tray_state()

    def _tray_show_fullscreen_help(self):
        if self._overlay:
            self._overlay.show()
            self._overlay.raise_()
            self._overlay.show_fullscreen_help()
        self._sync_tray_state()

    def _handle_tray_activated(self, reason):
        try:
            from PyQt5.QtWidgets import QSystemTrayIcon
            if reason == QSystemTrayIcon.Trigger:
                self._tray_toggle_overlay()
        except Exception:
            return

    def _start_backend_after_setup(self):
        from voxgo.network import configure_proxy
        configure_proxy(self.config.translation)
        self._setup_attempted = True
        self._sync_language_flow()
        self._sync_whisper_vad_limit()
        self.config.app.setup_completed = True
        saved = self._save_user_settings()
        if saved is False:
            # A new installation must not start Full before setup is durable.
            self.config.app.setup_completed = False
        else:
            self._record_first_run_stage('saved')
            self._analytics_call('first_setup_saved')
        self._refresh_cached_settings()
        ui_language = self._ui_language()
        self._notify_user(
            ui_text(ui_language, "设置尚未保存" if saved is False else "设置已保存",
                    "Settings Not Saved" if saved is False else "Settings Saved"),
            ui_text(
                ui_language,
                "正在后台加载语音识别和翻译服务",
                "Loading speech recognition and translation services in the background",
            ),
            ui_text(ui_language, "状态", "Status"),
        )
        self._start_backend_thread()

    def _request_shutdown(self, *args, **kwargs):
        """Gate work immediately; keep Qt responsive while services are stopped."""
        if getattr(self, "_shutdown_state", "idle") in ("stopping", "complete") or (getattr(self, "_shutdown_thread", None) and self._shutdown_thread.is_alive()):
            return
        self._stopping = True
        experience = getattr(self, "_first_success", None)
        if experience:
            experience.stop()
        self._audio.cancel_recovery()
        self._paused = True
        self._running = False
        self._shutdown_state = "stopping"
        self._analytics_call('stop')
        self._shutdown_errors = []
        self._shutdown_started_at = time.monotonic()
        self._translation.begin_shutdown()
        if self._audio_timer:
            self._audio_timer.stop()
        if self._overlay:
            self._overlay.set_paused(True)
            try:
                monitors = self._overlay.prepare_shutdown()
                self._shutdown_monitors = getattr(self, "_shutdown_monitors", []) + monitors
            except Exception:
                logger.exception("Could not prepare all shutdown UI controls")
        self._sync_tray_state()
        from PyQt5.QtCore import QTimer
        if not getattr(self, "_shutdown_timer", None):
            self._shutdown_timer = QTimer(self._qt_app)
            self._shutdown_timer.timeout.connect(self._poll_shutdown)
        self._shutdown_thread = threading.Thread(
            target=self._cleanup_services, name="shutdown-cleanup", daemon=True,
        )
        self._shutdown_thread.start()
        self._shutdown_timer.start(100)

    def _cleanup_services(self):
        """Worker-only resource cleanup. Never manipulate Qt objects here."""
        errors = []
        def attempt(name, callback):
            try:
                result = callback()
                if result is False:
                    raise RuntimeError("service is still running")
                return True
            except Exception as exc:
                errors.append(f"{name}: {exc}")
                logger.warning("Shutdown cleanup failed for {}: {}", name, exc)
                return False
        attempt("audio", self._audio.stop)
        monitors_remaining = []
        for monitor in getattr(self, "_shutdown_monitors", []):
            if not attempt("audio test", monitor.stop):
                monitors_remaining.append(monitor)
        self._shutdown_monitors = monitors_remaining
        speech_stopped = attempt("speech", self._stop_speech_worker)
        attempt("hotkeys", self._remove_hotkeys)
        attempt("mobile", self._mobile.stop)
        startup = self._startup_thread
        if startup and startup.is_alive():
            startup.join(timeout=3)
        startup_done = not (startup and startup.is_alive())
        if not startup_done:
            errors.append("Startup is still loading; retry after it finishes")
        if self._speech_recognizer and speech_stopped and startup_done:
            attempt("recognizer", self._speech_recognizer.cleanup)
        attempt("translation", lambda: self._translation.close(cleanup_allowed=startup_done))
        # Native inference cannot be cancelled mid-call. Keep the recovery UI
        # alive until its executor exits, instead of leaving an invisible process.
        local_module = sys.modules.get("voxgo.translation.local")
        if local_module:
            attempt("local translation", local_module.shutdown_local_translation)
        main_thread = threading.main_thread()
        current_thread = threading.current_thread()
        remaining = [thread.name for thread in threading.enumerate()
                     if thread is not main_thread and thread is not current_thread
                     and not thread.daemon and thread.is_alive()]
        if remaining:
            errors.append("Background threads still running: " + ", ".join(remaining))
        self._shutdown_errors = errors

    def _poll_shutdown(self):
        if self._shutdown_thread and self._shutdown_thread.is_alive():
            if time.monotonic() - self._shutdown_started_at > 20 and self._shutdown_state != "failed":
                self._shutdown_state = "failed"
                self._sync_tray_state()
                self._notify_user("VoxGo", ui_text(self._ui_language(),
                    "退出超时，翻译已暂停。可从托盘强制退出。",
                    "Shutdown timed out. Translation is paused. You can force quit from the tray."))
                self._show_shutdown_recovery()
            return
        self._shutdown_timer.stop()
        if self._shutdown_errors:
            self._shutdown_state = "failed"
            self._sync_tray_state()
            self._notify_user("VoxGo", ui_text(self._ui_language(),
                "退出未完成，翻译已暂停。请从托盘重试退出。",
                "Shutdown is incomplete. Translation is paused. Please retry quitting from the tray."))
            if self._overlay:
                self._overlay.show()
            self._show_shutdown_recovery()
            return
        self._shutdown_state = "complete"
        if self._overlay:
            self._overlay._allow_close = True
            self._overlay.close()
        self._tray.hide()
        if self._qt_app:
            self._qt_app.quit()

    def _show_shutdown_recovery(self):
        from PyQt5.QtWidgets import QMessageBox
        if self._overlay:
            self._overlay.show()
            self._overlay.raise_()
        existing = getattr(self, "_shutdown_dialog", None)
        if existing and existing.isVisible():
            existing.raise_()
            return
        box = QMessageBox(self._overlay)
        box.setWindowTitle(ui_text(self._ui_language(), "退出未完成", "Shutdown incomplete"))
        box.setText(ui_text(self._ui_language(),
            "翻译已暂停，尚有后台资源未释放。可以稍后重试，或强制退出当前 VoxGo。",
            "Translation is paused, but some background resources have not stopped. Retry later or force quit this VoxGo process."))
        retry = box.addButton(ui_text(self._ui_language(), "重试退出", "Retry quit"), QMessageBox.AcceptRole)
        force = box.addButton(ui_text(self._ui_language(), "强制退出", "Force quit"), QMessageBox.DestructiveRole)
        box.addButton(QMessageBox.Cancel)
        def chosen(button):
            if button is retry:
                from PyQt5.QtCore import QTimer
                QTimer.singleShot(0, self._request_shutdown)
            elif button is force:
                from PyQt5.QtCore import QTimer
                QTimer.singleShot(0, self._force_shutdown)
        box.buttonClicked.connect(chosen)
        self._shutdown_dialog = box
        box.show()

    def _force_shutdown(self, *args):
        from PyQt5.QtWidgets import QMessageBox
        answer = QMessageBox.question(self._overlay, "VoxGo", ui_text(self._ui_language(),
            "强制退出当前 VoxGo 进程？尚未保存的内容可能丢失。",
            "Force quit this VoxGo process? Unsaved changes may be lost."),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer == QMessageBox.Yes:
            self._stopping = True
            self._paused = True
            self._running = False
            self._translation.begin_shutdown()
            os._exit(1)

    def _request_window_close(self):
        state = getattr(self, "_shutdown_state", "idle")
        if state == "failed":
            self._show_shutdown_recovery()
        elif state == "idle" and self._confirm_close_action():
            self._request_shutdown()

    def _minimize_to_tray(self):
        from PyQt5.QtWidgets import QSystemTrayIcon, QMessageBox
        self._setup_tray_icon()
        icon = self._tray.icon
        if not QSystemTrayIcon.isSystemTrayAvailable() or not icon or not icon.isVisible():
            QMessageBox.warning(self._overlay, APP_NAME, ui_text(self._ui_language(),
                "系统托盘不可用，浮窗将保持显示。请稍后重试或选择退出程序。",
                "The system tray is unavailable. The overlay will stay visible. Retry later or choose Quit."))
            return False
        self._overlay.hide()
        if hasattr(self._overlay, "_qr_popup"):
            self._overlay._qr_popup.hide()
        self._sync_tray_state()
        self._tray.show_restore_hint()
        return True

    def _confirm_close_action(self):
        """Ask whether the overlay close button should hide or quit."""
        try:
            from PyQt5.QtWidgets import QMessageBox, QCheckBox
            remember = getattr(self.config.app, "close_action_remember", False)
            action = getattr(self.config.app, "close_action", "ask")
            if remember and action in ("minimize", "quit"):
                if action == "minimize":
                    self._minimize_to_tray()
                    return False
                return True
            box = QMessageBox(self._overlay)
            box.setWindowTitle(ui_text(self._ui_language(), "关闭 VoxGo", "Close VoxGo"))
            box.setText(ui_text(self._ui_language(), "关闭按钮要执行什么操作？", "What should the close button do?"))
            box.setInformativeText(ui_text(self._ui_language(),
                "最小化后翻译保持当前状态，可在浮窗扫码用手机查看结果。退出会先停止翻译。可在设置中修改关闭行为。",
                "Minimizing keeps the current translation state. Scan the overlay QR code to view results on your phone. Quitting stops translation first. Change this choice in Settings."))
            minimize = box.addButton(ui_text(self._ui_language(), "最小化到托盘", "Minimize to tray"), QMessageBox.AcceptRole)
            quit_button = box.addButton(ui_text(self._ui_language(), "退出程序", "Quit VoxGo"), QMessageBox.DestructiveRole)
            cancel = box.addButton(QMessageBox.Cancel)
            box.setEscapeButton(cancel)
            checkbox = QCheckBox(ui_text(self._ui_language(), "以后不再提示", "Remember my choice"), box)
            box.setCheckBox(checkbox)
            box.exec_()
            if box.clickedButton() not in (minimize, quit_button):
                return False
            chosen = "minimize" if box.clickedButton() is minimize else "quit"
            if chosen == "minimize" and not self._minimize_to_tray():
                return False
            if checkbox.isChecked():
                self.config.app.close_action = chosen
                self.config.app.close_action_remember = True
                self._save_user_settings()
            if chosen == "minimize":
                return False
            return True
        except Exception as exc:
            logger.exception("关闭确认失败，保留浮窗: {}", exc)
            return False

    def _apply_overlay_settings(
        self,
        overlay_config: OverlayConfig,
        hotkey_config: HotkeyConfig,
        audio_config: AudioConfig,
        translation_config: TranslationConfig,
        whisper_config: WhisperConfig,
        app_config: RuntimeConfig,
        update_config: UpdateSettings,
    ):
        if self._stopping:
            return
        self._settings_controller.apply(
            overlay_config,
            hotkey_config,
            audio_config,
            translation_config,
            whisper_config,
            app_config,
            update_config,
        )

    def _start_mobile(self):
        self._mobile.start(self.config.websocket)

    def _start_backend_thread(self):
        if self._stopping:
            return
        if self._startup_thread and self._startup_thread.is_alive():
            return
        self._startup_thread = threading.Thread(
            target=self._initialize_backend_services,
            name="startup-loader",
            daemon=True,
        )
        self._startup_thread.start()
        logger.info("后台启动线程已启动")

    def _initialize_backend_services(self):
        apply_game_friendly_thread_priority("startup-loader")
        try:
            self._notify_user("语音识别模型", "正在后台加载 Whisper 模型，首次运行可能需要等待", "状态")
            self._speech_recognizer = SpeechRecognizer(
                copy.deepcopy(self._speech_runtime_config().whisper),
                self._notify_model_download_progress,
                self._notify_recognition_device_fallback,
                inference_device_callback=lambda device: self._analytics_call("record_asr_device", device),
                english_fast_path_used=lambda: self._analytics_call("record_english_fast_path", True, True),
            )
            if getattr(self, '_reset_whisper_cache', False):
                self._reset_whisper_cache = False
                from voxgo.asr.model_recovery import reset_model_cache
                reset_model_cache(self._speech_recognizer._model_dir,
                                  self._speech_recognizer._effective_model_size())
                self.config.whisper.local_files_only = False
                self._speech_recognizer.config.local_files_only = False
            self._translation.initialize(self.config.translation)
            self._speech_recognizer.initialize()
            if self._stopping:
                return
            self._backend_ready = True
            if self._startup_signals:
                self._startup_signals.backend_ready.emit()
        except Exception as e:
            self._stats["errors"] += 1
            self._write_crash_report("启动失败", e)
            logger.exception(f"启动失败: {e}")
            if self._startup_signals:
                self._startup_signals.backend_failed.emit(str(e))

    def _finish_backend_startup(self):
        if self._stopping or self._running:
            return
        self._setup_hotkeys()
        signal.signal(signal.SIGINT, lambda s, f: self._request_shutdown())
        signal.signal(signal.SIGTERM, lambda s, f: self._request_shutdown())

        self._running = True
        self._start_speech_worker()

        try:
            self._start_audio_capture()
        except Exception as e:
            self._stats["errors"] += 1
            self._show_audio_startup_warning(e)

        from PyQt5.QtCore import QTimer

        self._audio_timer = QTimer()
        self._audio_timer.timeout.connect(self._process_audio_tick)
        self._audio_timer.start(100)
        logger.info("后端服务已启动")
        # Startup presentation is optional; it must not prevent the capture
        # consumer timer from running after the model/worker have started.
        try:
            self._print_banner()
            self._notify_user(
                "程序已启动",
                ui_text(self._ui_language(),
                    "当前方向: {0} → {1}\n手机端: {2}", "Direction: {0} → {1}\nMobile: {2}").format(
                        language_label(self.config.translation.source_lang, self._ui_language()),
                        language_label(self.config.translation.target_lang, self._ui_language()), self._mobile.get_mobile_url()),
                "状态",
            )
        except Exception:
            logger.exception("后端已启动，启动提示显示失败")

    def _handle_backend_startup_failure(self, message: str):
        if self._stopping:
            return
        self._backend_ready = False
        self._running = False
        language = self._ui_language()
        title = ui_text(language, "语音服务暂不可用", "Speech service unavailable")
        detail = ui_text(language,
            "模型下载或加载失败，程序将保持运行。\n"
            "请打开设置 → 语音识别，检查网络、下载源和可用磁盘空间，选择重试加载。\n"
            "若仍失败，可选择重置模型缓存并重新下载，或换用较小模型 / CPU。\n"
            "其他设置和已下载的翻译模型不会被重置。\n\n",
            "Model download or loading failed. VoxGo will stay open.\n"
            "Open Settings → Speech Recognition, check network, download source and free disk space, "
            "then retry loading. Reset the model cache and download again if needed, "
            "or choose a smaller model / CPU. Other settings and translation models are preserved.\n\n")
        self._notify_user(title, detail + message, "错误")
        self._show_error_dialog(title, detail + message)

    def _request_model_recovery(self, reset=False):
        if self._stopping:
            return
        if self._startup_thread and self._startup_thread.is_alive():
            self._notify_user(ui_text(self._ui_language(), "模型恢复", "Model recovery"), ui_text(self._ui_language(), "模型正在加载或下载，请等待当前任务完成。", "Model loading or downloading is in progress. Please wait."), "状态")
            return
        if self._running or self._backend_ready:
            self._notify_user(ui_text(self._ui_language(), "模型恢复", "Model recovery"), ui_text(self._ui_language(), "模型正在使用中。请退出后重新启动；若加载失败，可在设置中重试或重置缓存。", "The model is in use. Restart VoxGo; if loading fails, retry or reset the cache in Settings."), "状态")
            return
        if self._speech_recognizer:
            try:
                self._speech_recognizer.cleanup()
            except Exception:
                self._notify_user(ui_text(self._ui_language(), "模型恢复", "Model recovery"), ui_text(self._ui_language(), "无法释放模型，请退出程序后重试。", "Could not release the model. Exit VoxGo and retry."), "错误")
                return
        self._reset_whisper_cache = bool(reset)
        self._start_backend_thread()

    def _start_audio_capture(self, notice_title: str = "音频捕获已启动", reuse_noise_gate: bool = False):
        self._audio.start(notice_title, reuse_noise_gate=reuse_noise_gate)

    def _restart_audio_capture(self, reuse_noise_gate: bool = False):
        def _handle_error(exc):
            self._stats["errors"] += 1
            self._show_audio_startup_warning(exc)

        self._audio.restart(_handle_error, reuse_noise_gate=reuse_noise_gate)

    def _list_audio_devices(self):
        return self._audio.list_devices()

    def _refresh_overlay_audio_devices(self):
        if self._overlay and not self._stopping:
            self._overlay.request_audio_device_refresh()

    def _request_update_check(self, manual: bool = False):
        self._updates.request(bool(manual), self._overlay, lambda: self._stopping)

    def _ignore_update_version(self, version: str):
        self._updates.ignore_version(version)

    def _show_audio_startup_warning(self, exc: Exception):
        detail = ui_text(self._ui_language(),
            f"音频采集未启动。请在设置中检查所选应用或播放设备，再打开帮助与反馈 → 自动检测。\n{exc}",
            f"Audio capture could not start. Check the selected app or playback device in Settings, then open Help & Feedback → Automatic diagnostics.\n{exc}")
        self._write_crash_report("音频采集启动失败", exc, detail)
        logger.exception(detail)
        self._notify_user("音频采集未启动", detail, "错误")

    def _next_translation_item_id(self) -> str:
        self._translation_item_seq += 1
        return f"translation-{self._translation_item_seq}"

    def _start_async_translation(
        self,
        item_id: str,
        text: str,
        detected_language: str = "",
        language_probability: float = 0.0,
        source_lang: str = "",
        target_lang: str = "",
        language_revision: int = 0,
        trace=None,
    ):
        self._translation.translate_async(
            item_id,
            text,
            detected_language,
            language_probability,
            source_lang,
            target_lang,
            language_revision,
            trace,
        )

    def _on_overlay_updated(self, item_id: str):
        trace = self._latency_traces.pop(item_id, None)
        if not trace:
            return
        trace.overlay_updated_at = time.time()
        self._last_latency_summary = trace.summary_ms()
        if trace.voice_end_monotonic:
            self._visible_latency.await_paint(item_id, trace.voice_end_monotonic, self._last_latency_summary)
        if getattr(self.config.debug, "enabled", False):
            logger.info(
                "[延迟] item={} wait={}ms recognition={}ms translation={}ms overlay={}ms total={}ms mode={} labels={} model={} device={} compute={} threads={} fast_path={}/{}",
                item_id,
                self._last_latency_summary.get("wait_ms", 0),
                self._last_latency_summary.get("recognition_ms", 0),
                self._last_latency_summary.get("translation_ms", 0),
                self._last_latency_summary.get("overlay_ms", 0),
                self._last_latency_summary.get("total_ms", 0),
                self._last_latency_summary.get("latency_mode", ""),
                self._last_latency_summary.get("candidate_labels", ""),
                self._last_latency_summary.get("whisper_model_size", ""),
                self._last_latency_summary.get("whisper_device", ""),
                self._last_latency_summary.get("whisper_compute_type", ""),
                self._last_latency_summary.get("whisper_cpu_threads", 0),
                self._last_latency_summary.get("fast_path_allowed", False),
                self._last_latency_summary.get("fast_path_ready", False),
            )

    def _on_subtitle_first_paint(self, item_id):
        elapsed = self._visible_latency.painted(item_id, time.monotonic())
        if elapsed is not None and self.config.debug.enabled:
            logger.info("[延迟] item={} voice_to_paint={}ms", item_id, elapsed)

    def _get_last_latency_summary(self) -> dict:
        return {**(self._visible_latency.last_painted_stages or self._last_latency_summary or {}),
                **self._visible_latency.summary()}

    def _broadcast_to_mobile(self, original: str, translated: str):
        self._mobile.broadcast_translation(original, translated)

    def _process_audio_tick(self):
        self._sync_analytics_activity()
        self._audio.process_tick(self._running, self._paused)

    def _print_banner(self):
        print_startup_banner(self.config, self._mobile.get_mobile_url())

    def _record_first_run_stage(self, stage):
        try:
            basic = getattr(self, '_basic_telemetry', None)
            if basic:
                basic.record_first_run(stage, self.config.app)
        except Exception:
            logger.debug('First-run telemetry unavailable')

    def start(self):
        # Basic has its own lifecycle; failure or revocation of Full cannot gate it.
        try:
            from voxgo.analytics.basic import BasicTelemetry
            self._basic_telemetry = BasicTelemetry(self._runtime_dir(), APP_VERSION)
            self._record_first_run_stage('started')
        except Exception:
            self._basic_telemetry = None
            logger.debug('Basic telemetry startup failed')
        try:
            from voxgo.analytics.client import AuthorizedAnalytics
            self._analytics = AuthorizedAnalytics(self._runtime_dir(), APP_VERSION, lambda: self.config.app,
                english_setting=lambda: self.config.whisper.pure_english_environment, mobile_view=True)
            self._translation.analytics = self._analytics
        except Exception:
            self._analytics = None
        logger.info("正在启动...")
        normal_exit = False
        try:
            self._start_mobile()
            self._start_qt()
            if getattr(self.config.app, "setup_completed", False):
                self._notify_user(
                    "正在启动",
                    "浮窗已显示，正在后台加载语音识别和翻译服务",
                    "状态",
                )
                self._start_backend_thread()
            else:
                self._notify_user(
                    "首次启动",
                    "请先完成翻译接口和音频设备测试",
                    "状态",
                )
                if self._overlay:
                    if self._overlay.show_first_run_wizard(self._start_backend_after_setup):
                        self._record_first_run_stage('wizard')

            watch_activation(self._qt_app, self._restore_existing_window)
            self._qt_app.exec_()
            normal_exit = True
        except KeyboardInterrupt:
            normal_exit = True
        except Exception as e:
            self._write_crash_report("启动失败", e)
            logger.exception(f"启动失败: {e}")
            self._notify_user("启动失败", str(e), "错误")
            self._show_error_dialog(
                f"{APP_NAME} 启动失败",
                f"程序启动失败，已在程序目录生成 crash_report.txt。\n\n{e}",
            )
        finally:
            self.stop()
            if normal_exit and getattr(self, '_shutdown_state', None) == 'complete':
                self._analytics_call('mark_clean_exit')

    def stop(self):
        """Synchronous fallback after Qt has ended (normal UI exit is asynchronous)."""
        self._analytics_call('stop')
        if getattr(self, "_shutdown_state", "idle") == "complete":
            return
        worker = getattr(self, "_shutdown_thread", None)
        if worker and worker.is_alive():
            return
        self._stopping = True
        self._paused = True
        self._running = False
        self._translation.begin_shutdown()
        if self._audio_timer:
            self._audio_timer.stop()
        self._cleanup_services()
        self._shutdown_state = "failed" if self._shutdown_errors else "complete"
        if self._shutdown_state == "complete":
            self._tray.hide()
        logger.info("Shutdown finished: {}", self._shutdown_state)


class _WindowedArgumentParser(argparse.ArgumentParser):
    def _print_message(self, message, file=None):
        # PyInstaller's windowed launcher has no stdout/stderr. Python 3.10's
        # argparse otherwise raises instead of exiting cleanly for --help.
        if file is None and sys.stderr is None:
            return
        super()._print_message(message, file)


def _parse_args(argv=None):
    parser = _WindowedArgumentParser(description=f"{APP_NAME} game voice translator")
    parser.add_argument("--config", default="", help="Path to config.json")
    parser.add_argument("--benchmark-audio", default="", help="Inject a fixed WAV/M4A file instead of capturing a real audio device")
    parser.add_argument("--benchmark-speech-seconds", type=float, default=4.0, help="Speech segment duration per benchmark loop")
    parser.add_argument("--benchmark-gap-seconds", type=float, default=3.0, help="Silent gap after each benchmark segment")
    parser.add_argument("--benchmark-duration-seconds", type=float, default=300.0, help="Total benchmark injection duration; 0 means unlimited")
    parser.add_argument("--benchmark-game-mode", action="store_true", help="Temporarily force Fast/Game Performance mode without saving user settings")
    parser.add_argument(
        "--benchmark-asr-impact-mode",
        default="",
        choices=["", "normal", "low", "ultra_low", "ultra-low"],
        help="Temporary ASR impact profile for benchmark game mode",
    )
    parser.add_argument(
        "--benchmark-profile",
        default="",
        choices=[
            "",
            "D",
            "d",
            "gpu-float16",
            "cuda-float16",
            "E",
            "e",
            "gpu-int8-float16",
            "cuda-int8-float16",
            "int8-float16",
            "int8_float16",
        ],
        help="Temporary benchmark profile override. D uses CUDA float16; E uses CUDA int8_float16",
    )
    args, remaining = parser.parse_known_args(argv)
    return args, remaining


def main(argv=None):
    args, qt_args = _parse_args(argv)
    if not claim_desktop():
        return
    if argv is None:
        sys.argv = [sys.argv[0], *qt_args]

    config_path = None
    if args.config:
        config_path = str(resolve_benchmark_audio_path(args.config, PROJECT_ROOT))
    default_config = PROJECT_ROOT / "config.json"
    if not config_path and default_config.exists():
        config_path = str(default_config)

    benchmark_audio = None
    if args.benchmark_audio:
        benchmark_audio = BenchmarkAudioOptions(
            path=resolve_benchmark_audio_path(args.benchmark_audio, PROJECT_ROOT),
            speech_seconds=max(0.05, float(args.benchmark_speech_seconds)),
            gap_seconds=max(0.0, float(args.benchmark_gap_seconds)),
            duration_seconds=max(0.0, float(args.benchmark_duration_seconds)),
        )

    app = VoxGoApp(
        config_path,
        benchmark_audio=benchmark_audio,
        benchmark_game_mode=bool(args.benchmark_game_mode),
        benchmark_profile=args.benchmark_profile,
        benchmark_asr_impact_mode=args.benchmark_asr_impact_mode,
    )
    app.start()


if __name__ == "__main__":
    main()

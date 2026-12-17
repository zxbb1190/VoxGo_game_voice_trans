"""Integration of the desktop session, worker snapshots and scheduled deliveries."""
import copy
import time
import threading
import unittest
from dataclasses import asdict
from unittest.mock import Mock, patch

from loguru import logger

from tests.test_speech_pipeline_candidates import _segment
from voxgo.app import VoxGoApp
from voxgo.audio.capture import AudioConfig, SystemAudioCapture
from voxgo.asr.whisper_engine import TranscriptionResult
from voxgo.config.loader import load_config
from voxgo.config.manager import speech_snapshot, translation_snapshot
from voxgo.runtime.events import TranscriptReady, TranslationReady
from voxgo.runtime.work_items import LatencyTrace, SpeechWorkItem
from voxgo.translation import GameTranslator
from voxgo.ui.config_models import _copy_translation_config


class RuntimeBoundaryTests(unittest.TestCase):
    def setUp(self):
        config = load_config("config.example.json")
        config.translation.api_key = ""
        config.translation.provider = "local"
        config.translation.local_phrase_cache = {"en:zh": {"sample": "例子"}}
        proxy = patch("voxgo.network.configure_proxy")
        proxy.start()
        self.addCleanup(proxy.stop)
        with patch.object(VoxGoApp, "_load_config", return_value=config), \
                patch.object(VoxGoApp, "_setup_logging"), patch("voxgo.app.apply_game_friendly_process_priority"):
            app = self.app = VoxGoApp()
        for name in ("_setup_hotkeys", "_notify_user", "_save_user_settings", "_restart_audio_capture",
                     "_sync_tray_state", "_analytics_call"):
            setattr(app, name, Mock())
        app._running = True
        app._overlay = Mock()
        app._translation.client = GameTranslator(translation_snapshot(config.translation))
        self.pipeline = app._speech_pipeline

    def apply(self, config):
        self.app._apply_overlay_settings(config.overlay, config.hotkeys, config.audio,
                                         config.translation, config.whisper, config.app, config.update)

    def enqueue(self):
        self.pipeline.on_speech_detected(_segment(duration_seconds=1., voice_duration_seconds=1.,
                                                  peak_rms_dbfs=-20., vad_confidence=1.))

    def test_provider_switch_invalidates_before_install_even_with_shared_edits(self):
        self.enqueue()
        self.assertEqual(self.pipeline._queue.qsize(), 1)
        app = self.app
        received = []
        install = app._translation.update_config

        def observe(config):
            received.append((app._session.blocked, app._session.revision,
                             self.pipeline._queue.qsize(), app._translation.client.config.provider))
            self.enqueue()
            install(config)

        app._translation.update_config = observe
        app.config.translation.provider = "openai_compatible"
        self.apply(app.config)
        self.assertEqual(received, [(True, 2, 0, "local")])
        self.assertTrue(self.pipeline._queue.empty())
        self.assertEqual(app._translation.client.config.provider, "openai_compatible")
        self.enqueue()
        self.assertEqual(self.pipeline._queue.get_nowait().language_revision, 2)

    def test_capture_lock_contention_drops_old_raw_and_partial_audio_only(self):
        runtime = self.app._audio
        cap = SystemAudioCapture(AudioConfig(sample_rate=16000, noise_calibration_seconds=0,
                                             silence_limit_blocks=1), initialize_portaudio=False)
        runtime.capture = cap
        cap.health_error = lambda: None
        cap._is_vad_speech = Mock(return_value=(True, 1.))
        old, new = b"\x00\x0a" * 1600, b"\x00\x0c" * 1600
        cap._enqueue_audio_block(old)
        runtime.process_tick(True, False)
        self.assertTrue(cap._speech_buffer)
        stale = time.perf_counter_ns()
        cap._enqueue_audio_block(old)
        ready, release = threading.Event(), threading.Event()

        def hold():
            with runtime._lock:
                ready.set()
                release.wait(2)

        thread = threading.Thread(target=hold)
        thread.start()
        try:
            self.assertTrue(ready.wait(1))
            self.app._toggle_translation()
            self.app._toggle_translation()
        finally:
            release.set()
            thread.join()
        cap._enqueue_audio_block(old, stale)
        cap._enqueue_audio_block(new)
        runtime.process_tick(True, False)
        self.assertEqual(b"".join(cap._speech_buffer), new)

    def test_route_fields_rotate_once_and_appearance_keeps_work(self):
        app = self.app
        self.enqueue()
        edited = copy.deepcopy(app.config)
        edited.overlay.opacity = .71
        self.apply(edited)
        self.assertEqual(app._session.revision, 1)
        self.assertEqual(self.pipeline._queue.qsize(), 1)
        for field, value in (("api_key", "fixture"), ("model", "another-model"),
                             ("endpoint", "http://127.0.0.1:1"), ("local_model", "another-local"),
                             ("proxy_mode", "direct"), ("proxy_host", "localhost"), ("proxy_port", 4321),
                             ("subtitle_prompt", "v2")):
            with self.subTest(field=field):
                before = app._session.revision
                edited = copy.deepcopy(app.config)
                setattr(edited.translation, field, value)
                self.apply(edited)
                self.assertEqual(app._session.revision, before + 1)
        edited = copy.deepcopy(app.config)
        edited.translation.source_lang, edited.translation.target_lang = "zh", "en"
        edited.audio.input_device_name = "fixture device"
        edited.translation.api_key = ""
        before = app._session.revision
        self.apply(edited)
        self.assertEqual(app._session.revision, before + 1)
        app._restart_audio_capture.assert_called_once()

    def test_parallel_setting_resets_existing_online_work_but_visual_edits_do_not(self):
        cfg = copy.deepcopy(self.app.config)
        cfg.translation.provider = "openai_compatible"
        cfg.translation.max_concurrent_requests = 1
        self.apply(cfg)
        revision = self.app._session.revision
        cfg = copy.deepcopy(self.app.config)
        cfg.translation.max_concurrent_requests = 2
        self.apply(cfg)
        self.assertEqual(self.app._session.revision, revision + 1)
        self.assertEqual(self.app._translation.client.config.max_concurrent_requests, 2)
        cfg = copy.deepcopy(self.app.config)
        cfg.overlay.opacity = .69
        self.apply(cfg)
        self.assertEqual(self.app._session.revision, revision + 1)
        self.app._restart_audio_capture.assert_not_called()

    def test_translation_snapshots_cover_every_field_and_isolate_nested_settings(self):
        app = self.app
        original = app.config.translation
        original.local_model = "fixture-local"
        original.api_key = "fixture-only"
        app._refresh_cached_settings()
        app._translation.update_config(original)
        for snapshot in (_copy_translation_config(original), app._translation_config_snapshot(),
                         app._translation._config_snapshot()):
            self.assertEqual(asdict(snapshot), asdict(original))
            snapshot.local_phrase_cache["en:zh"]["sample"] = "changed"
            self.assertEqual(original.local_phrase_cache["en:zh"]["sample"], "例子")
        self.assertEqual(app._settings.speech.translation.api_key, "")
        self.assertNotIn("fixture-only", repr(app._settings))
        self.assertIsNot(app._settings.speech.audio, app.config.audio)
        self.assertIsNot(app._settings.speech.whisper, app.config.whisper)

    def test_pause_during_inference_and_late_delivery_after_resume(self):
        app = self.app
        app._mobile = Mock()
        app._translation.translate_async = Mock()

        def pause(*args, **kwargs):
            app._toggle_translation()
            return TranscriptionResult("lost phrase", "en", .99, avg_logprob=-.1, segment_count=1)

        app._speech_recognizer = Mock()
        app._speech_recognizer.transcribe_audio_bytes_with_language.side_effect = pause
        self.enqueue()
        self.pipeline._process(self.pipeline._queue.get_nowait())
        self.assertTrue(app._paused)
        app._event_bus.publish(TranslationReady("old", "旧", "en", "zh", "paused", 1))
        app._toggle_translation()
        self.assertEqual(app._session.revision, 3)
        app._event_bus.publish(TranscriptReady("late", "en", "late", language_revision=1))
        app._event_bus.publish(TranslationReady("old", "旧", "en", "zh", "late", 1))
        app._translation.translate_async.assert_not_called()
        app._overlay.update_translation.assert_not_called()
        app._mobile.broadcast_translation.assert_not_called()
        self.assertEqual(app._stats["transcriptions"], 0)
        self.assertFalse(self.pipeline._recent_transcripts)
        app._event_bus.publish(TranslationReady("new", "新", "en", "zh", "new", 3))
        app._overlay.update_translation.assert_called_once_with("new", "新", copyable=True)
        app._mobile.broadcast_translation.assert_called_once()

    def test_recognition_cache_and_filter_logs_contain_no_subtitle_body(self):
        lines = []
        sink = logger.add(lines.append, level="INFO")
        try:
            app = self.app
            app._speech_recognizer = Mock()
            app._speech_recognizer.transcribe_audio_bytes_with_language.return_value = TranscriptionResult(
                "Secret sample sentence", "en", .99, avg_logprob=-.1, segment_count=1)
            app._translation.translate_async = Mock()
            self.enqueue()
            self.pipeline._process(self.pipeline._queue.get_nowait())
            config = app.config.translation
            config.local_phrase_cache = {"en:zh": {"Secret sample sentence": "秘密译文"}}
            result = app._translation.client._local_cache_result("Secret sample sentence", "en", "zh", config)
            self.assertEqual(result.translated, "秘密译文")
        finally:
            logger.remove(sink)
        content = "".join(lines)
        self.assertIn("[recognition]", content)
        self.assertIn("translation cache hit", content)
        self.assertNotIn("Secret sample sentence", content)
        self.assertNotIn("秘密译文", content)

    def test_mode_change_resizes_the_live_queue_and_shutdown_rejects_work(self):
        config = self.app._settings.speech
        config.audio.latency_mode = "fast"
        queue = self.pipeline._queue
        for mode, size in (("normal", 4), ("low", 3), ("ultra_low", 2), ("normal", 4)):
            config.whisper.asr_impact_mode = mode
            for _ in range(10):
                self.enqueue()
            self.assertIs(self.pipeline._queue, queue)
            self.assertEqual((queue.maxsize, queue.qsize()), (size, size))
        self.assertTrue(self.pipeline.stop())
        self.enqueue()
        self.assertTrue(queue.empty())

    def test_weak_expiry_before_admission_and_again_before_inference(self):
        config = self.app._settings.speech
        config.whisper.asr_impact_mode = "low"
        policy = self.pipeline._mode_policy(config)
        now = time.time()
        self.app._speech_recognizer = Mock()
        trace = LatencyTrace("weak", now - 10, now)
        self.pipeline._enqueue_with_backpressure(SpeechWorkItem(_segment(), trace, low_confidence=True), policy)
        self.assertTrue(self.pipeline._queue.empty())
        trace.detected_monotonic = time.monotonic()
        self.pipeline._enqueue_with_backpressure(SpeechWorkItem(_segment(), trace, low_confidence=True), policy)
        trace.detected_monotonic -= 10
        self.pipeline._process(self.pipeline._queue.get_nowait())
        self.app._speech_recognizer.transcribe_audio_bytes_with_language.assert_not_called()
        self.assertEqual(self.app._stats["dropped_speech"], 2)

    def test_fast_online_audio_past_the_configured_deadline_skips_even_a_strong_decode(self):
        app = self.app
        app.config.translation.provider = "openai_compatible"
        app.config.translation.timeout_seconds = 3.5
        app.config.translation.api_key = "never copied to the speech snapshot"
        isolated = speech_snapshot(app.config)
        self.assertEqual(isolated.translation.timeout_seconds, 3.5)
        self.assertFalse(isolated.translation.api_key)
        app._refresh_cached_settings()
        app._speech_recognizer = Mock()
        app._speech_recognizer.transcribe_audio_bytes_with_language.return_value = TranscriptionResult(
            text="", language="en")

        def process(age):
            seg = _segment(duration_seconds=1., voice_duration_seconds=1., peak_rms_dbfs=-20.,
                           latency_mode="fast", voice_end_monotonic=time.monotonic() - age if age else 0)
            self.pipeline._process(SpeechWorkItem(seg, LatencyTrace("strong", time.time(), time.time())))

        process(4)
        app._speech_recognizer.transcribe_audio_bytes_with_language.assert_not_called()
        self.assertEqual(app._stats["asr_expired"], 1)
        process(1)
        process(0)
        app.config.translation.provider = "local"
        app._refresh_cached_settings()
        process(4)
        self.assertEqual(app._speech_recognizer.transcribe_audio_bytes_with_language.call_count, 3)

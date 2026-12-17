"""Capture and queue contracts for the opt-in English profile. No model or audio device."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from scripts.benchmark_subtitle_paint import isolate_track, previous_pending
from voxgo.asr.language_profiles import audio_runtime_signature, effective_speech_config
from voxgo.asr.pipeline import SpeechPipeline
from voxgo.asr.quiet_speech import closed_short_turn, prepare_quiet_audio
from voxgo.audio.capture import SystemAudioCapture
from voxgo.config.loader import default_app_config
from voxgo.config.manager import speech_snapshot


class QuietSpeechTests(unittest.TestCase):
    def setUp(self):
        config = self.config = default_app_config()
        config.translation.source_lang = config.whisper.source_language = "en"
        config.audio.latency_mode = "fast"
        config.audio.sample_rate = 16000
        config.audio.silence_limit_blocks = 3
        config.audio.pre_roll_ms = 0
        config.whisper.device = "cpu"
        config.whisper.compute_type = "int8"
        config.whisper.active_model_size = "base"
        config.whisper.language = "auto"
        config.whisper.beam_size = 1
        config.whisper.experimental_english_fast = True
        self.audio = speech_snapshot(config).audio

    def test_strategy_is_runtime_only_and_changes_capture_signature(self):
        self.assertEqual(self.audio.speech_strategy, "english_fast")
        self.assertEqual(self.audio.diagnostics_latency_mode, "fast")
        self.assertFalse(hasattr(self.config.audio, "speech_strategy"))
        before = audio_runtime_signature(self.config)
        for obj, name, value in ((self.config.whisper, "experimental_english_fast", False),
                                 (self.config.whisper, "vad_filter", True),
                                 (self.config.translation, "source_lang", "ja"),
                                 (self.config.whisper, "device", "cuda"),
                                 (self.config.audio, "latency_mode", "balanced")):
            with self.subTest(name=name), patch.object(obj, name, value):
                self.assertFalse(getattr(effective_speech_config(self.config).audio, "speech_strategy", ""))
                self.assertNotEqual(before, audio_runtime_signature(self.config))

    def feed(self, levels, *, profile=True, energy_only=False):
        audio = self.audio if profile else self.config.audio
        capture = SystemAudioCapture(audio, initialize_portaudio=False)
        out = []
        capture.set_speech_callback(out.append)
        chunks = [np.full(1920, x, dtype="<i2").tobytes() for x in levels]
        with patch.object(capture, "_is_vad_speech",
                          side_effect=[(bool(x) and not energy_only, float(bool(x))) for x in levels]):
            for block in chunks:
                capture._enqueue_audio_block(block)
                capture.process_audio()
        return out, chunks

    def test_quiet_voice_kept_separate_and_exactly_one_copy_of_loud_onset(self):
        levels = [600] * 5 + [0] + [5000] * 7 + [0] * 3
        items, chunks = self.feed(levels)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0].reason, "speech_level_change")
        self.assertEqual(items[0].audio_data, b"".join(chunks[:6]))
        self.assertEqual(items[1].audio_data, b"".join(chunks[6:]))
        prepared = prepare_quiet_audio(items[0])
        self.assertEqual(prepared, items[0].audio_data + bytes(3840))
        self.assertEqual(b"".join(i.audio_data for i in items), b"".join(chunks))
        self.assertEqual(len(self.feed(levels, profile=False)[0]), 1)
        self.assertNotIn("speech_level_change", [i.reason for i in self.feed(levels, energy_only=True)[0]])

    def test_continuous_turn_cut_keeps_all_samples_once_in_the_opt_in_profile(self):
        levels = [4000] * 12 + [0] + [4000] * 9 + [0] * 3
        items, chunks = self.feed(levels)
        self.assertEqual(items[0].reason, "phrase_pause")
        self.assertEqual(items[0].audio_data, b"".join(chunks[:13]))
        self.assertEqual(items[1].audio_data, b"".join(chunks[13:]))
        self.assertEqual(len(items), 2)
        self.assertNotIn("phrase_pause", [i.reason for i in self.feed(levels, profile=False)[0]])

    def test_opening_pause_applies_only_once_and_resets_on_session_invalidation(self):
        capture = SystemAudioCapture(self.audio, initialize_portaudio=False)
        parts = []
        capture.set_speech_callback(parts.append)
        loud = np.full(1920, 3600, dtype="<i2")
        ending = loud.copy()
        ending[-800:] = 0  # 50 ms, below the regular 120 ms gate.
        blocks = [loud] * 11 + [ending] + [loud] * 11 + [ending] + [loud]
        with patch.object(capture, "_is_vad_speech", return_value=(True, 1.0)):
            for _ in range(2):
                capture.clear_pending_audio()
                parts.clear()
                for block in blocks:
                    capture._enqueue_audio_block(block.tobytes())
                    capture.process_audio()
                self.assertEqual(len(parts), 1)
                self.assertEqual(parts[0].reason, "phrase_pause")
                self.assertEqual(parts[0].audio_data + b"".join(capture._speech_buffer),
                                 b"".join(x.tobytes() for x in blocks))
                self.assertFalse(capture._opening_turn)
        with patch.object(capture, "_is_vad_speech", return_value=(False, 0.0)):
            for _ in range(9):
                capture._enqueue_audio_block(bytes(3840))
                capture.process_audio()
        self.assertTrue(capture._opening_turn)

    def test_opening_gate_keeps_a_nearly_complete_segment_together(self):
        self.audio.max_speech_seconds = 2.5  # Fast English preset.
        capture = SystemAudioCapture(self.audio, initialize_portaudio=False)
        parts = []
        capture.set_speech_callback(parts.append)
        loud = np.full(1920, 3500, dtype="<i2")
        ending = loud.copy()
        ending[-800:] = 0
        blocks = [loud] * 18 + [ending, loud, loud]
        with patch.object(capture, "_is_vad_speech", return_value=(True, 1.0)):
            for block in blocks:
                capture._enqueue_audio_block(block.tobytes())
                capture.process_audio()
        self.assertEqual(len(parts), 1)
        self.assertNotEqual(parts[0].reason, "phrase_pause")
        self.assertEqual(parts[0].audio_data, b"".join(x.tobytes() for x in blocks))

    def test_confirmed_short_speaker_does_not_rearm_the_opening_cut(self):
        capture = SystemAudioCapture(self.audio, initialize_portaudio=False)
        parts = []
        capture.set_speech_callback(parts.append)
        loud = np.full(1920, 3500, dtype="<i2")
        ending = loud.copy()
        ending[-800:] = 0
        blocks = [loud] * 4 + [loud * 0] * 3 + [loud] * 11 + [ending, loud]
        with patch.object(capture, "_is_vad_speech", side_effect=[(bool(b.max()), 1.) for b in blocks]):
            for block in blocks:
                capture._enqueue_audio_block(block.tobytes())
                capture.process_audio()
        self.assertEqual(len(parts), 1)
        self.assertAlmostEqual(parts[0].voice_duration_seconds, .48)
        self.assertFalse(capture._opening_turn)
        self.assertEqual(parts[0].audio_data + b"".join(capture._speech_buffer),
                         b"".join(x.tobytes() for x in blocks))

    def test_quiet_emphasis_is_not_a_new_speaker_even_after_a_large_rise(self):
        # Roughly -50 to -30 dBFS across a brief pause, both still quiet.
        items, chunks = self.feed([100] * 5 + [0] + [1000] * 7 + [0] * 3)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].audio_data, b"".join(chunks))
        self.assertNotEqual(items[0].reason, "speech_level_change")

    def test_short_breath_is_joined_only_for_quiet_vad_and_only_two_extra_blocks(self):
        levels = [600] * 5 + [0] * 4 + [600] * 4 + [0] * 3
        items, chunks = self.feed(levels)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].audio_data, b"".join(chunks))
        self.assertEqual(len(self.feed([600] * 5 + [0] * 5)[0]), 1)
        self.assertEqual(len(self.feed([3000] * 5 + [0] * 3)[0]), 1)
        self.assertEqual(len(self.feed([600] * 5 + [0] * 3, profile=False)[0]), 1)

    def test_denoise_is_length_preserving_and_never_converts_steady_noise_to_speech(self):
        for rate in (16000, 44100, 48000):
            rng = np.random.default_rng(947)
            samples = rng.normal(0, 35, rate * 2 + 7)
            samples[rate:2 * rate] += 600 * np.sin(np.arange(rate) * .35)
            item = SimpleNamespace(audio_data=samples.astype("<i2").tobytes(), sample_rate=rate, reason="end",
                                   peak_rms_dbfs=-35, voice_duration_seconds=1.2, vad_voice_blocks=9)
            filtered = prepare_quiet_audio(item)
            self.assertEqual(len(filtered), len(item.audio_data))
            self.assertNotEqual(filtered, item.audio_data)
            self.assertEqual(filtered, prepare_quiet_audio(item))
            for key, value in (("peak_rms_dbfs", -20), ("vad_voice_blocks", 1), ("sample_rate", 0),
                               ("audio_data", bytes(len(filtered))), ("voice_duration_seconds", .7)):
                with patch.object(item, key, value):
                    self.assertIs(prepare_quiet_audio(item), item.audio_data)

    def test_short_reuse_never_applies_to_arbitrary_cuts_or_noise(self):
        sample = SimpleNamespace(duration_seconds=1.08, voice_duration_seconds=.6, vad_confidence=.56,
                                 peak_rms_dbfs=-22, energy_threshold_dbfs=-40,
                                 reason="speech_reentry", confirmed_silence_seconds=0)
        self.assertTrue(closed_short_turn(sample))
        for key, value in (("duration_seconds", .8), ("duration_seconds", 1.25), ("reason", "cut"),
                           ("vad_confidence", .49), ("peak_rms_dbfs", -35), ("voice_duration_seconds", .36)):
            with self.subTest(key=key), patch.object(sample, key, value):
                self.assertFalse(closed_short_turn(sample))
        sample.reason = "silence"
        sample.confirmed_silence_seconds = .36
        self.assertTrue(closed_short_turn(sample))

    def test_early_admission_only_for_completed_turn_on_idle_worker(self):
        pipeline = SimpleNamespace(_recognition_busy=False, _queue=Mock())
        pipeline._queue.empty.return_value = True
        segment = SimpleNamespace(voice_duration_seconds=.6, confirmed_silence_seconds=0, reason="speech_reentry")
        item = SimpleNamespace(whisper_config_snapshot=self.config.whisper, trace=SimpleNamespace(latency_mode="fast"),
                               source_lang="en", whisper_language="auto", segment=segment)
        self.assertTrue(previous_pending(pipeline, item))
        self.assertFalse(SpeechPipeline._should_pending(pipeline, item))
        for obj, key, value in ((segment, "reason", "forced_split"), (segment, "voice_duration_seconds", .24),
                                (pipeline, "_recognition_busy", True), (item, "source_lang", "ko")):
            with patch.object(obj, key, value):
                self.assertTrue(SpeechPipeline._should_pending(pipeline, item))

    def test_replay_never_shares_repeat_filter_or_translation_context_with_next_track(self):
        app, qt = Mock(), Mock()
        app._speech_pipeline.reset_for_language_switch.return_value = 0
        isolate_track(app, qt)
        app._speech_pipeline.reset_for_language_switch.assert_called_once_with("en", "zh", app._session.revision)
        app._translation.clear_context.assert_called_once()
        app._overlay._signals.clear_history.emit.assert_called_once()
        qt.processEvents.assert_called_once()
        app._speech_pipeline.reset_for_language_switch.return_value = 1
        with self.assertRaises(RuntimeError):
            isolate_track(app, qt)

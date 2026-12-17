"""Real capture and worker scheduling with deterministic speech hypotheses."""
from collections import Counter
from dataclasses import replace
from itertools import count
import unittest
from unittest.mock import Mock, patch

import numpy as np

from voxgo.asr.incremental import IncrementalTranscript, stable_prefix, uncommitted_tail
from voxgo.asr.pipeline import SpeechPipeline
from voxgo.asr.quiet_speech import clear_short_callout
from voxgo.asr.whisper_engine import SpeechRecognizer, TranscriptionResult
from voxgo.audio.capture import SystemAudioCapture
from voxgo.config.loader import default_app_config
from voxgo.config.manager import speech_snapshot
from voxgo.runtime.events import EventBus, TranscriptReady


def fast_config(model="base"):
    cfg = default_app_config()
    cfg.audio.max_speech_seconds = 2.5
    cfg.audio.noise_calibration_seconds = 0
    cfg.whisper.source_language = "en"
    cfg.whisper.beam_size = 1
    cfg.whisper.active_model_size = model
    return cfg


class AgreementTests(unittest.TestCase):
    def test_only_confirmed_words_with_right_context(self):
        self.assertEqual(stable_prefix("On the left!", "on the left, near the door"), "on the left,")
        self.assertEqual(stable_prefix("I’m looking for mine", "I'm looking for nine"), "I'm looking for")
        self.assertFalse(stable_prefix("Do not go", "Do go ahead now"))
        self.assertFalse(stable_prefix("Go go go", "go go go go"))
        self.assertFalse(stable_prefix("go up", "go upstairs now"))
        self.assertFalse(stable_prefix("I need 1.2 seconds", "I need 1.5 seconds"))
        self.assertFalse(stable_prefix("That is +5", "That is -5 points"))
        self.assertEqual(stable_prefix("This will cost", "This will cost -5 points"), "This will cost")
        self.assertEqual(uncommitted_tail("This will cost", "This will cost -5 points."), "-5 points.")

    def test_tail_is_anchored_and_preserves_later_repetition(self):
        prefix = "We go left."
        self.assertEqual(uncommitted_tail(prefix, "We go left, then we go left."), "then we go left.")
        self.assertEqual(uncommitted_tail(prefix, "So we go left, then right."), "then right.")
        self.assertFalse(uncommitted_tail(prefix, "WE GO LEFT!"))
        self.assertEqual(uncommitted_tail(prefix, "Keep moving."), "Keep moving.")

    def test_session_and_utterance_identity_bound_agreement(self):
        state = IncrementalTranscript()
        w = object()
        self.assertFalse(state.observe(w, 1, "the blue team"))
        self.assertFalse(state.observe(w, 2, "the blue team is here"))
        self.assertFalse(state.observe(object(), 2, "the blue team is here now"))
        state.clear()
        self.assertIsNone(state.window)
        self.assertEqual(state.draft, "")


class ShortDecodeTests(unittest.TestCase):
    def setUp(self):
        cfg = fast_config("base.en").whisper
        cfg.language = "en"
        self.rec = SpeechRecognizer(cfg)
        self.rec._initialized = True
        self.rec._model = Mock()
        self.rec._model.transcribe.return_value = ([], Mock(language="en", language_probability=1.))

    def decode(self, ms, *, incremental=True, closed=True):
        self.rec.transcribe_audio_bytes_with_language(
            bytes(32 * ms), 16000, incremental=incremental, closed_short=closed)
        call = self.rec._model.transcribe.call_args
        return len(call.args[0]) // 16, call.kwargs

    def test_leading_pad_does_not_change_other_windows(self):
        self.assertEqual(self.decode(1200)[0], 1440)
        self.assertEqual(self.decode(1200, closed=False)[0], 1200)
        self.assertEqual(self.decode(1200, incremental=False)[0], 1200)
        self.assertEqual(self.decode(600)[0], 600)

    def test_brief_decoding_budget_does_not_change_long_or_legacy_speech(self):
        self.assertTrue(self.decode(600)[1]["without_timestamps"])
        self.assertNotIn("without_timestamps", self.decode(600, closed=False)[1])
        self.assertEqual(self.decode(1800, closed=False)[1]["max_new_tokens"], 96)
        self.assertNotIn("max_new_tokens", self.decode(2400, closed=False)[1])
        self.assertNotIn("max_new_tokens", self.decode(600, incremental=False)[1])


class AdaptiveCaptureTests(unittest.TestCase):
    def setUp(self):
        self.config = speech_snapshot(fast_config())
        self.segments = []
        self.cap = SystemAudioCapture(self.config.audio, initialize_portaudio=False)
        self.cap.set_speech_callback(self.segments.append)
        self.rate = self.cap.config.sample_rate
        self.raw = np.full(round(self.rate * .12), 6000, dtype="<i2").tobytes()

    def feed(self, n, *, audio=None, vad=True):
        with patch.object(self.cap, "_is_vad_speech", return_value=(vad, float(vad))):
            for _ in range(n):
                self.cap._enqueue_audio_block(self.raw if audio is None else audio)
                self.cap.process_audio()

    def test_short_turn_has_no_probe_or_hold(self):
        self.feed(6)
        self.feed(3, audio=bytes(len(self.raw)), vad=False)
        self.assertEqual(len(self.segments), 1)
        self.assertFalse(self.segments[0].partial)
        self.assertAlmostEqual(self.segments[0].confirmed_silence_seconds, .36)

    def test_continuous_segments_have_exact_pcm_and_bounded_snapshots(self):
        self.feed(42)
        a, b, final = self.segments
        self.assertTrue(a.partial and b.partial and not final.partial)
        self.assertIsNotNone(a.window)
        self.assertIs(a.window, b.window)
        self.assertIs(a.window, final.window)
        self.assertTrue(b.audio_data.startswith(a.audio_data))
        self.assertEqual(final.audio_data, self.raw * 42)
        self.assertLess(final.duration_seconds, 5.12)
        self.feed(28)
        self.assertEqual(len(self.segments), 4)
        self.assertIsNone(self.segments[-1].window)
        self.assertAlmostEqual(self.segments[-1].duration_seconds, 3.36)
        self.feed(28 * 2 + 16)
        self.assertTrue(self.segments[-1].partial)
        self.assertIsNot(self.segments[-1].window, final.window)

    def test_interior_quiet_boundary_and_fence(self):
        self.feed(23)
        w = self.segments[0].window
        self.feed(1, audio=bytes(len(self.raw)), vad=False)
        self.feed(1)
        final = self.segments[-1]
        self.assertEqual(final.reason, "phrase_pause")
        self.assertEqual(final.audio_data, self.raw * 23 + bytes(len(self.raw)))
        self.assertIs(final.window, w)
        self.feed(12)
        later = self.segments[-1].window
        self.cap.clear_pending_audio()
        self.feed(16)
        self.assertIsNot(later, self.segments[-1].window)
        self.assertEqual(self.segments[-1].audio_data, self.raw * 16)

    def test_short_burst_ending_after_reservation_never_starts_a_draft(self):
        self.feed(13)
        self.assertFalse(self.segments)
        self.feed(3, audio=bytes(len(self.raw)), vad=False)
        self.assertEqual(len(self.segments), 1)
        self.assertFalse(self.segments[0].partial)
        self.assertEqual(self.segments[0].audio_data, self.raw * 13 + bytes(len(self.raw) * 3))

    def test_callout_requires_a_confirmed_end_and_real_speech(self):
        self.feed(5)
        self.feed(3, audio=bytes(len(self.raw)), vad=False)
        turn, = self.segments
        self.assertTrue(clear_short_callout(turn))
        for attrs in (dict(partial=True), dict(peak_rms_dbfs=-35), dict(confirmed_silence_seconds=.24),
                      dict(vad_voice_blocks=1), dict(vad_confidence=.2), dict(voice_duration_seconds=.12)):
            with self.subTest(attrs=attrs):
                self.assertFalse(clear_short_callout(replace(turn, **attrs)))

    def test_trailing_level_drop_avoids_speculative_inference(self):
        self.feed(13)
        low = np.full(round(self.rate * .12), 900, dtype="<i2").tobytes()
        self.feed(4, audio=low)
        self.feed(3, audio=bytes(len(self.raw)), vad=False)
        self.assertTrue(self.segments)
        self.assertFalse(any(s.partial for s in self.segments))

    def test_callout_waits_in_existing_slot_and_pause_clears_it(self):
        import time
        self.pipeline([])
        self.segments.clear()
        self.feed(5)
        self.feed(3, audio=bytes(len(self.raw)), vad=False)
        turn, = self.segments
        self.pipe._last_transcription_finished_at = time.time()
        self.pipe.on_speech_detected(turn)
        self.assertTrue(self.pipe._queue.empty())
        self.assertIs(self.pipe._busy_weak_buffer.pending.segment, turn)
        self.assertEqual(self.pipe.clear_pending_work("pause"), 1)
        self.assertFalse(self.pipe._busy_weak_buffer.has_pending())

    def test_impossible_prefix_never_spends_confirmation(self):
        for text in ("Left now", "Run run run"):
            self.segments.clear()
            self.cap.clear_pending_audio()
            self.pipeline([text, "Run left now"])
            first, second, final = self.segments
            self.process(first)
            self.pipe.on_speech_detected(second)
            self.assertTrue(self.pipe._queue.empty())
            self.process(final)
            self.assertEqual([e.text for e in self.seen], ["Run left now"])

    def test_energy_only_never_extends(self):
        self.feed(21, vad=False)
        self.assertEqual(len(self.segments), 1)
        self.assertFalse(self.segments[0].partial)
        self.assertAlmostEqual(self.segments[0].duration_seconds, 2.52)

    def test_larger_models_only_adjust_segmentation(self):
        for model, blocks in [("small", 42), ("small.en", 30)]:
            with self.subTest(model=model):
                self.segments.clear()
                audio = speech_snapshot(fast_config(model)).audio
                self.cap = SystemAudioCapture(audio, initialize_portaudio=False)
                self.cap.set_speech_callback(self.segments.append)
                self.feed(blocks)
                self.assertEqual(len(self.segments), 1)
                self.assertFalse(self.segments[0].partial)
                self.assertEqual(self.segments[0].audio_data, self.raw * blocks)

    def test_profiles_do_not_modify_user_or_other_language_settings(self):
        cfg = fast_config()
        self.assertEqual(speech_snapshot(cfg).audio.speech_strategy, "english_incremental")
        self.assertFalse(hasattr(cfg.audio, "speech_strategy"))
        for owner, name, value in [(cfg.translation, "source_lang", "zh"), (cfg.whisper, "device", "cuda"),
                                   (cfg.whisper, "asr_impact_mode", "ultra_low"), (cfg.whisper, "vad_filter", True),
                                   (cfg.audio, "latency_mode", "custom"), (cfg.audio, "max_speech_seconds", 1.7)]:
            with self.subTest(name=name), patch.object(owner, name, value):
                self.assertFalse(getattr(speech_snapshot(cfg).audio, "speech_strategy", ""))
        self.assertEqual(speech_snapshot(fast_config("small")).audio.speech_strategy, "english_adaptive")

    def pipeline(self, results):
        self.feed(42)
        self.seen, self.traces, self.stats = [], {}, Counter()
        self.revision = 1
        bus = EventBus()
        bus.subscribe(TranscriptReady, self.seen.append)
        self.recognizer = Mock(spec=["transcribe_audio_bytes_with_language"])
        self.recognizer.transcribe_audio_bytes_with_language.side_effect = [
            TranscriptionResult(r, "en", .96) if isinstance(r, str) else r for r in results
        ]
        ids = count(1)
        self.pipe = SpeechPipeline(lambda: self.config, lambda: self.recognizer, bus, self.stats,
                                   lambda: True, lambda: False, lambda: str(next(ids)), self.traces,
                                   lambda *a: self.fail(str(a)), lambda: self.revision)

    def process(self, seg):
        self.pipe.on_speech_detected(seg)
        item = self.pipe._queue.get_nowait()
        self.pipe._process(item)
        self.pipe._queue.task_done()
        self.assertFalse(self.stats["errors"])

    def test_two_matching_decodes_commit_once_and_final_only_sends_tail(self):
        self.pipeline(["There are three now", "There are three people", "There are three people upstairs."])
        first, second, final = self.segments
        self.process(first)
        self.assertFalse(self.seen or self.traces)
        self.process(second)
        self.assertEqual([e.text for e in self.seen], ["There are three"])
        self.process(final)
        self.assertEqual([e.text for e in self.seen], ["There are three", "people upstairs."])
        self.assertEqual(self.stats["speech_detected"], 1)
        self.assertEqual(len(self.traces), 2)
        self.assertFalse(self.pipe._incremental.draft)

    def test_failed_agreement_keeps_full_final(self):
        self.pipeline(["Meet at the start", "Wait at the end", "Wait at the end, please."])
        for seg in self.segments:
            self.process(seg)
        self.assertEqual([e.text for e in self.seen], ["Wait at the end, please."])

    def test_full_result_already_committed_does_not_repeat(self):
        self.pipeline(["Help me out", "Help me out now", "Help me out."])
        for seg in self.segments:
            self.process(seg)
        self.assertEqual([e.text for e in self.seen], ["Help me out"])
        self.assertEqual(len(self.traces), 1)

    def test_pause_during_confirmation_discards_inflight_result(self):
        self.pipeline(["There are four"])
        first, second, _ = self.segments
        self.process(first)

        def interrupt(*args, **kwargs):
            self.pipe._is_paused = lambda: True
            self.pipe.clear_pending_work("pause")
            return TranscriptionResult("There are four left", "en", .99)

        self.recognizer.transcribe_audio_bytes_with_language.side_effect = interrupt
        self.process(second)
        self.assertFalse(self.seen or self.traces or self.pipe._incremental.draft)

    def test_slow_worker_or_queued_final_blocks_checkpoint(self):
        self.pipeline([])
        first, _, final = self.segments
        self.pipe._last_transcription_duration_seconds = 1.8
        self.pipe.on_speech_detected(first)
        self.assertTrue(self.pipe._queue.empty())
        self.pipe._last_transcription_duration_seconds = .7
        self.pipe.on_speech_detected(final)
        self.pipe.on_speech_detected(first)
        self.assertEqual(self.pipe._queue.qsize(), 1)
        self.assertIs(self.pipe._queue.get_nowait().segment, final)
        self.pipe._queue.task_done()

    def test_short_turn_uses_strategy_captured_with_language_snapshot(self):
        self.pipeline([])
        segment = replace(self.segments[-1], voice_duration_seconds=.48,
                          confirmed_silence_seconds=.36, window=None)
        _, _, active = self.pipe._normalize_work_item(segment, self.rate)
        self.config.audio.speech_strategy = ""
        _, _, legacy = self.pipe._normalize_work_item(segment, self.rate)
        self.pipe._apply_language_snapshot(active, self.config)
        self.assertFalse(self.pipe._should_pending(active))
        self.assertTrue(self.pipe._should_pending(legacy))

    def test_rejected_draft_cannot_publish_or_remove_final_words(self):
        self.pipeline([TranscriptionResult("we need to go", "fr", .99), "we need to go home"])
        a, b, final = self.segments
        self.process(a)
        self.pipe.on_speech_detected(b)
        self.assertTrue(self.pipe._queue.empty())
        self.process(final)
        self.assertEqual([e.text for e in self.seen], ["we need to go home"])

    def test_busy_worker_and_session_reset_suppress_speculation(self):
        self.pipeline(["We have no idea", "We have no idea how."])
        a, b, final = self.segments
        self.pipe._recognition_busy = True
        self.pipe.on_speech_detected(a)
        self.assertTrue(self.pipe._queue.empty())
        self.pipe._recognition_busy = False
        self.process(a)
        self.revision += 1
        self.pipe.reset_for_language_switch("en", "zh", self.revision)
        self.pipe.on_speech_detected(b)
        self.assertTrue(self.pipe._queue.empty())
        self.process(replace(final, window=object()))
        self.assertEqual([e.text for e in self.seen], ["We have no idea how."])

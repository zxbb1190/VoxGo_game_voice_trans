import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from faster_whisper import WhisperModel
import numpy as np

from scripts.benchmark_subtitle_paint import coverage, summarize
from scripts.complex_speech import Line, assemble, narration, sequences, speech_bounds
from voxgo.asr.encoder_reuse import EncoderReuse, experimental_english_model
from voxgo.asr.pipeline import SpeechPipeline
from voxgo.audio.capture import AudioConfig, SystemAudioCapture
from voxgo.asr.whisper_engine import SpeechRecognizer, WhisperConfig
from voxgo.config.loader import default_app_config, migrate_runtime_defaults, serialize_user_settings


class ComplexSpeechTests(unittest.TestCase):
    def test_clean_boundaries_and_overlap(self):
        speech = np.pad(np.full(3200, 20000, dtype=np.int16), 160)
        parts = [(dict(id=str(i), reference="try again"), speech, speech) for i in range(2)]
        pcm, lines = assemble(parts, [-100])
        self.assertEqual(lines[0].end - lines[1].start, 1600)
        self.assertEqual(lines[0].end - lines[0].start, 3200)
        self.assertEqual(pcm.max(), 32000)
        with self.assertRaises(ValueError):
            assemble(parts, [-200])
        with self.assertRaises(ValueError):
            speech_bounds(np.zeros(1600, dtype=np.int16))
        with self.assertRaises(ValueError):
            assemble([(parts[0][0], speech[:-1], speech)], [])

    def test_six_reserve_pairs_are_separate_from_the_original_tracks(self):
        clean = [dict(id=f"clean-{i}", reference="hello") for i in range(55)]
        noisy = [dict(id=f"noise-{i}-{row['id']}.wav", reference="hello", snr_db=i)
                 for i in (0, 20) for row in clean]
        def speakers(group):
            return [dict(id=f"{group}-{i}", reference="hello", category="speech",
                         speaker_id=f"{group}-{i}", subset="short") for i in range(30)]
        data = dict(balanced_clean=clean, balanced_noisy=noisy, ami_manifest=speakers("ami"),
                    librispeech_manifest=speakers("libri"))
        with patch("scripts.complex_speech.manifest", side_effect=lambda root, name: data[name]), \
                patch("scripts.complex_speech.load", return_value=np.full(8000, 1200, dtype="<i2")):
            self.assertEqual(sum(1 for _ in sequences(None)), 96)
            extra = [(g, i, a.uid, b.uid) for g, i, (_, (a, b)) in sequences(None, rounds=30) if i >= 24]
            self.assertEqual(extra, [(group, i, f"ami-{i}", f"libri-{i}")
                                     for i in range(24, 30) for group in ("speaker_change", "overlap")])
            with self.assertRaises(ValueError):
                list(sequences(None, rounds=31))

    def test_narration_preserves_internal_silence_and_records_first_paint(self):
        pcm = np.full(16000, 500, dtype=np.int16)
        pcm[1600:4800] = 0
        meta = dict(id="sample", category="speech", subset="longer", reference="sample")
        with patch("scripts.complex_speech.manifest", return_value=[meta]), \
                patch("scripts.complex_speech.load", return_value=pcm):
            [(group, index, (samples, lines))] = narration(None, 0, 1)
            self.assertEqual((group, index, len(lines)), ("narration", 0, 1))
            self.assertTrue(np.array_equal(samples[5760:21760], pcm))
            with self.assertRaises(ValueError):
                list(narration(None, 1, 2))
        sample = dict(voice_to_paint=500, recognition_ms=300, wait_ms=20, translation_ms=140, overlay_ms=40)
        group = summarize([dict(timings=[dict(sample, paint_at_ms=t) for t in (2000, 1700)],
                                outputs=2, cpu=1, wall=2, max_feed_delay_ms=1, asr=[], visible=[],
                                wer={"errors": 0, "reference_words": 1})])
        self.assertEqual(group["onset_to_first_paint"]["p50_ms"], 1340)

    def test_split_and_merged_subtitles_and_repeated_words(self):
        lines = [Line("1", "a", "please stay", 0, 1), Line("2", "b", "stay here", 1, 2)]
        self.assertEqual([r["matched"] for r in coverage(lines, [("a", "please stay stay here")])], [2, 2])
        rows = coverage(lines, [("a", "please"), ("b", "stay")])
        self.assertEqual(rows[0]["events"], ["a", "b"])
        self.assertEqual(rows[1]["matched"], 0)
        invisible = coverage(lines, [])
        stats = summarize([dict(timings=[], outputs=2, cpu=0, wall=1, max_feed_delay_ms=0, asr=rows,
                                visible=invisible, wer={"errors": 4, "reference_words": 4})])
        self.assertEqual(stats["visible"]["missing"], 2)
        self.assertEqual(stats["asr"]["missing"], 1)
        self.assertNotIn("voice_to_paint", stats)


    def test_capture_tail_only_counts_confirmed_silence_not_pre_roll_or_partial_end(self):
        cfg = AudioConfig(sample_rate=16000, silence_limit_blocks=3, channels=1)
        capture = SystemAudioCapture(cfg, initialize_portaudio=False)
        for blocks in (3, 2, 0):
            capture._speech_buffer = [bytes(3200)] * 8
            capture._speech_buffer_samples = 12800
            capture._speech_voice_samples = 6400
            capture._speech_voice_blocks = 4
            capture._silence_counter = blocks
            segment = capture._emit_speech_buffer("test")
            self.assertEqual(segment.confirmed_silence_seconds, .3 if blocks == 3 else 0)

    def test_short_wait_is_only_removed_after_full_silence_on_idle_english_fast(self):
        cfg = WhisperConfig(active_model_size="base", experimental_english_fast=True, beam_size=1, source_language="en")
        segment = SimpleNamespace(confirmed_silence_seconds=.36, voice_duration_seconds=.48, reason="silence")
        work = SimpleNamespace(whisper_config_snapshot=cfg, segment=segment, source_lang="en",
                               whisper_language="auto", trace=SimpleNamespace(latency_mode="fast"))
        pipeline = SimpleNamespace(_recognition_busy=False, _queue=Mock())
        pipeline._queue.empty.return_value = True
        self.assertFalse(SpeechPipeline._should_pending(pipeline, work))
        for item, name, value in ((cfg, "experimental_english_fast", False), (cfg, "device", "cuda"),
                                  (cfg, "asr_impact_mode", "ultra_low"), (cfg, "active_model_size", "tiny"),
                                  (work.trace, "latency_mode", "balanced"), (work, "whisper_language", "en"),
                                  (pipeline, "_recognition_busy", True), (work, "source_lang", "ja"),
                                  (segment, "confirmed_silence_seconds", .24), (segment, "voice_duration_seconds", .2)):
            with self.subTest(field=name), patch.object(item, name, value):
                self.assertTrue(SpeechPipeline._should_pending(pipeline, work))
        pipeline._queue.empty.return_value = False
        self.assertTrue(SpeechPipeline._should_pending(pipeline, work))


class EnglishReuseTests(unittest.TestCase):
    def setUp(self):
        self.cfg = WhisperConfig(source_language="en", active_model_size="base", beam_size=1)
        self.model = Mock(spec=WhisperModel)
        self.model.model = Mock(is_multilingual=True)
        self.model.feature_extractor = SimpleNamespace(nb_max_frames=3000, n_samples=480000)

    def test_threshold_boundary_mismatch_and_low_confidence_rechecks(self):
        for lang, probability, route in (("en", .8, "aligned"), ("en", .799, "uncertain"), ("ja", .99, "mismatch")):
            window = experimental_english_model(self.model, self.cfg, "cpu")
            window._stats.route = "candidate"
            self.model.model.detect_language.side_effect = [
                [[("<|" + lang + "|>", probability)]], [[("<|en|>", .35895)]]]
            _, prob, _ = window.detect_language(features=np.ones((80, 300), dtype=np.float32))
            self.assertEqual(window._stats.route, route)
            self.assertEqual(prob, probability if route == "aligned" else .35895)
            self.assertEqual(window._stats.calls, 1 if route == "aligned" else 2)

    def test_short_reuse_requires_closed_turn_and_stricter_confidence(self):
        for flag, size, expected in [(False, 16000, "short"), (True, 15199, "short"), (True, 16000, "candidate")]:
            window = experimental_english_model(self.model, self.cfg, "cpu", closed_short=flag)
            with patch.object(WhisperModel, "transcribe", return_value="ok"):
                window.transcribe(np.zeros(size, dtype=np.float32))
            self.assertEqual(window._stats.route, expected)
        for prob, expected in ((.89, "uncertain"), (.90, "aligned")):
            window = experimental_english_model(self.model, self.cfg, "cpu", closed_short=True)
            with patch.object(WhisperModel, "transcribe", return_value="ok"):
                window.transcribe(np.zeros(16000, dtype=np.float32))
            self.model.model.detect_language.side_effect = [[[("<|en|>", prob)]], [[("<|en|>", .35895)]]]
            _, actual, _ = window.detect_language(features=np.ones((80, 101), dtype=np.float32))
            self.assertEqual(window._stats.route, expected)
            self.assertEqual(actual, .35895 if expected == "uncertain" else prob)

    def test_product_profile_does_not_enable_cuda_or_other_settings(self):
        self.assertIs(experimental_english_model(self.model, self.cfg, "cuda"), self.model)
        for key, value in (("min_language_probability", .9), ("source_language", "ja"), ("active_model_size", "tiny"),
                           ("compute_type", "float32"), ("beam_size", 2), ("vad_filter", True),
                           ("pure_english_environment", True)):
            with self.subTest(key=key), patch.object(self.cfg, key, value):
                self.assertIs(experimental_english_model(self.model, self.cfg, "cpu"), self.model)
        self.cfg.compute_type = "float16"
        adapter = EncoderReuse(enabled=True, benchmark_cuda=True)
        self.assertIsNot(adapter(self.model, self.cfg, "cuda"), self.model)
        self.assertIs(EncoderReuse(enabled=True)(self.model, self.cfg, "cuda"), self.model)

    def test_default_off_explicit_bool_only_and_snapshot_changes(self):
        cfg = default_app_config()
        for flag in (False, "false", "true", 1, True):
            cfg.whisper.experimental_english_fast = flag
            migrate_runtime_defaults(cfg)
            self.assertIs(serialize_user_settings(cfg)["whisper"]["experimental_english_fast"], flag is True)
        recognizer = SpeechRecognizer(self.cfg)
        recognizer._model = self.model
        recognizer._runtime_device = "cpu"
        self.model.transcribe.return_value = ([], SimpleNamespace(language="en", language_probability=.8))
        with patch("voxgo.asr.encoder_reuse.experimental_english_model", return_value=self.model) as factory:
            for flag, language in ((False, None), (True, "en"), (True, None), (False, None)):
                recognizer.config.experimental_english_fast = flag
                recognizer._transcribe_audio_array(np.zeros(40000), language, None)
            factory.assert_called_once()

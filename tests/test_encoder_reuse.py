"""No model downloads. Exercise the pinned detector with synthetic inputs."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from faster_whisper import WhisperModel
from faster_whisper.audio import pad_or_trim
import numpy as np

from voxgo.asr.encoder_reuse import EncoderReuse
from voxgo.asr.whisper_engine import WhisperConfig


class EncoderReuseTests(unittest.TestCase):
    def setUp(self):
        self.model = Mock(spec=WhisperModel)
        self.model.feature_extractor = SimpleNamespace(n_samples=480000, nb_max_frames=3000)
        self.model.model = Mock(is_multilingual=True)
        self.model.encode.side_effect = lambda features: object()
        self.config = WhisperConfig(source_language="en")
        self.adapter = EncoderReuse(enabled=True)
        self.features = np.ones((80, 190), dtype=np.float32)
        self.decode = pad_or_trim(self.features[..., :-1])

    def detect(self, language, confidence):
        window = self.adapter(self.model, self.config, "cpu")
        self.adapter.last.route = "candidate"
        self.model.model.detect_language.side_effect = [
            [[("<|" + language + "|>", confidence)]], [[("<|en|>", .35895)]],
        ]
        return window, window.detect_language(features=self.features)

    def test_high_confidence_reuses_only_once_and_never_across_calls(self):
        window, (language, probability, _) = self.detect("en", .97)
        self.assertEqual((language, probability), ("en", .97))
        output = window.encode(self.decode)
        self.assertIs(output, self.model.model.detect_language.call_args.args[0])
        self.assertEqual((self.adapter.last.calls, self.adapter.last.reused), (1, 1))
        self.assertIsNot(output, window.encode(self.decode))
        fresh = self.adapter(self.model, self.config, "cpu")
        self.assertIsNot(output, fresh.encode(self.decode))
        self.assertEqual(self.model.encode.call_count, 3)

    def test_ambiguous_or_wrong_language_rechecks_original_window_before_decoding(self):
        for language, confidence in (("en", .27339), ("ja", .99), ("en", .8999)):
            with self.subTest(language=language, confidence=confidence):
                window, (lang, prob, _) = self.detect(language, confidence)
                self.assertEqual((lang, prob), ("en", .35895))
                self.assertTrue(np.array_equal(self.model.encode.call_args.args[0], pad_or_trim(self.features)))
                self.assertIs(window.encode(self.decode), self.model.model.detect_language.call_args_list[-2].args[0])
                self.assertEqual((self.adapter.last.calls, self.adapter.last.reused), (2, 1))

    def test_different_decoder_input_never_uses_cached_values(self):
        window, _ = self.detect("en", .999)
        altered = self.decode.copy()
        altered[0, 0] += .001
        window.encode(altered)
        self.assertEqual((self.adapter.last.calls, self.adapter.last.reused), (2, 0))

    def test_device_version_and_existing_language_policies_bypass_experiment(self):
        self.assertIs(self.adapter(self.model, self.config, "cuda"), self.model)
        with patch("voxgo.asr.encoder_reuse.__version__", "unknown"):
            self.assertIs(self.adapter(self.model, self.config, "cpu"), self.model)
        with patch.object(WhisperModel, "transcribe", return_value="baseline"):
            for samples, kwargs, route in [(8000, {}, "short"), (480001, {}, "long"),
                                           (40000, {"language": "en"}, "routing"),
                                           (40000, {"vad_filter": True}, "routing")]:
                window = self.adapter(self.model, self.config, "cpu")
                self.assertEqual(window.transcribe(np.zeros(samples), **kwargs), "baseline")
                self.assertEqual(self.adapter.last.route, route)
        self.model.model.is_multilingual = False
        self.assertIs(self.adapter(self.model, self.config, "cpu"), self.model)

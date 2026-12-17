"""Opt-in encoder experiment for faster-whisper 1.2.1. No global model mutations."""
from dataclasses import dataclass

import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.version import __version__


@dataclass
class EncodingStats:
    calls: int = 0
    reused: int = 0
    route: str = "baseline"


class EncoderReuse:
    """Inject into a single SpeechRecognizer for a paired offline measurement."""

    def __init__(self, *, enabled, benchmark_cuda=False, english_fast=False):
        self._benchmark_cuda = benchmark_cuda
        self._english_fast = english_fast
        self.enabled = enabled
        self.last = EncodingStats()

    def __call__(self, model, config, device, *, closed_short=False):
        self.last = EncodingStats()
        supported = (device == "cpu" and config.compute_type == "int8") or (
            self._benchmark_cuda and device == "cuda" and config.compute_type == "float16")
        if (__version__ != "1.2.1" or not supported
                or not isinstance(model, WhisperModel) or not model.model.is_multilingual):
            self.last.route = "unsupported"
            return model
        fast = self._english_fast and supports_english_fast(config, device)
        return _Window(model, config.source_language, self.last, self.enabled, fast, closed_short and fast)


def supports_english_fast(config, device):
    return (__version__ == "1.2.1" and device == "cpu" and config.compute_type == "int8"
            and config.source_language == "en" and config.active_model_size == "base"
            and config.language == "auto" and config.beam_size == 1 and config.asr_impact_mode in ("normal", "low")
            and isinstance(config.min_language_probability, (float, int)) and 0 <= config.min_language_probability <= .60
            and not config.pure_english_environment and not config.vad_filter)


def experimental_english_model(model, config, device, *, closed_short=False):
    """Only opt in for the measured Fast English profile. Never force a language."""
    if not supports_english_fast(config, device):
        return model
    return EncoderReuse(enabled=True, english_fast=True)(model, config, device, closed_short=closed_short)


class _Window(WhisperModel):
    """One call and its lazy segments share a window. No state on the loaded model."""

    MIN_SECONDS = 1.25
    MIN_PROBABILITY = 0.90
    # Only affects the decision to repeat language detection. All downstream
    # language, transcript and translation checks still run on every result.
    ENGLISH_PROBABILITY = 0.80

    def __init__(self, native, source, stats, enabled, fast, closed_short):
        self._closed_short = closed_short
        self._minimum = self.ENGLISH_PROBABILITY if fast else self.MIN_PROBABILITY
        # Inherit the pinned transcribe/detect/segment implementations. Delegate
        # loaded weights, tokenizer and feature extractor to the existing model.
        self._native = native
        self._source = source
        self._stats = stats
        self._enabled = enabled
        self._remember = False
        self._decoding = False
        self._cached = None

    def __getattr__(self, name):
        return getattr(self._native, name)

    def transcribe(self, audio, **kwargs):
        if not self._enabled:
            self._stats.route = "baseline"
        elif (not self._source or self._source == "auto" or kwargs.get("language")
              or kwargs.get("vad_filter") or kwargs.get("clip_timestamps") is not None
              or kwargs.get("multilingual") or kwargs.get("language_detection_segments", 1) != 1):
            self._stats.route = "routing"
        elif not isinstance(audio, np.ndarray) or audio.ndim != 1 or len(audio) < .95 * 16000:
            self._stats.route = "short"
        elif len(audio) < self.MIN_SECONDS * 16000:
            # Only a complete short turn with positive capture evidence is
            # eligible. Require stricter language confidence than longer audio.
            self._stats.route = "candidate" if self._closed_short else "short"
            self._minimum = self.MIN_PROBABILITY
        elif len(audio) >= self.feature_extractor.n_samples:
            self._stats.route = "long"
        else:
            self._stats.route = "candidate"
        return super().transcribe(audio, **kwargs)

    def detect_language(self, *, features, **kwargs):
        if (self._stats.route != "candidate" or features.ndim != 2
                or not 1 < features.shape[-1] <= self.feature_extractor.nb_max_frames):
            return super().detect_language(features=features, **kwargs)

        # The decoder excludes the final frame. Encode its exact input first.
        # If detection is uncertain, repeat *only* detection on the original
        # window. The decoder can still use the first encoding in both cases.
        self._remember = True
        try:
            candidate = super().detect_language(features=features[..., :-1], **kwargs)
        finally:
            self._remember = False
        language, probability, _ = candidate
        if language == self._source and probability >= self._minimum:
            self._stats.route = "aligned"
            result = candidate
        else:
            self._stats.route = "mismatch" if language != self._source else "uncertain"
            result = super().detect_language(features=features, **kwargs)
        self._decoding = True
        return result

    def encode(self, features):
        if self._decoding and self._cached is not None:
            (expected, output), self._cached = self._cached, None
            if features.dtype == expected.dtype and np.array_equal(expected, features):
                self._stats.reused += 1
                return output
            self._stats.route = "different_window"
        self._stats.calls += 1
        output = self._native.encode(features)
        if self._remember:
            self._cached = features.copy(), output
        return output

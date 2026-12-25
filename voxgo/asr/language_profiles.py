"""Source-specific speech runtime views; persisted legacy settings stay intact."""
from dataclasses import dataclass, fields, replace

from voxgo.audio.capture import AudioConfig, normalize_latency_mode
from voxgo.asr.whisper_engine import DEFAULT_VAD_PARAMS
from voxgo.languages import ONLINE_DIRECTIONS

LANGUAGE_AWARE = "language_aware"
LEGACY = "legacy"
SOURCE_SPEECH_STRATEGIES = {"ja": LEGACY, "ko": LEGACY, "ru": LANGUAGE_AWARE}


@dataclass
class LanguageAudioConfig(AudioConfig):
    # Internal event-time metadata, not a new telemetry field or a new preset.
    diagnostics_latency_mode: str = "custom"
    speech_strategy: str = ""
    game_scene: str = "general"


def normalize_multilingual_strategy(value):
    return LANGUAGE_AWARE if str(value or "").strip().lower() == LANGUAGE_AWARE else LEGACY


def effective_speech_config(config, *, experimental=False):
    """Resolve a fresh runtime view, never overwrite user/English/Chinese tuning.

    The client's source policy is internal: JA/KO compatibility, RU language-aware.
    The retired shared preference cannot override it. Only research tools may
    explicitly opt into historical profiles; this keyword is not a persisted
    setting or a product UI option.
    Fast/Balanced/Accurate and explicit Custom tuning remain unchanged.
    """
    source = config.translation.source_lang
    if (source == "en" and getattr(config.whisper, "experimental_english_fast", False) is True
            and normalize_latency_mode(config.audio.latency_mode) == "fast"):
        from voxgo.asr.encoder_reuse import supports_english_fast
        if supports_english_fast(config.whisper, config.whisper.device):
            audio = LanguageAudioConfig(**{f.name: getattr(config.audio, f.name) for f in fields(AudioConfig)},
                                        diagnostics_latency_mode="fast", speech_strategy="english_fast")
            return replace(config, audio=audio)
    # Keep the user's preset and maximum intact. Only the standard English
    # fast profile has a measured range for extending a voiced run.
    w = config.whisper
    if (source == "en" and w.source_language == "en" and w.device == "cpu" and w.compute_type == "int8"
            and w.asr_impact_mode in ("normal", "low") and not w.vad_filter
            and not w.experimental_english_fast and w.beam_size == 1
            and w.active_model_size in ("base", "base.en", "small", "small.en")
            and config.audio.latency_mode == "fast" and config.audio.max_speech_seconds == 2.5
            and config.audio.chunk_duration_ms == 120):
        # Larger decoders already take longer than the checkpoint interval.
        strategy = "english_incremental" if w.active_model_size in ("base", "base.en") else "english_adaptive"
        if w.active_model_size == "small.en":
            strategy = "english_adaptive_short"
        audio = LanguageAudioConfig(**{f.name: getattr(config.audio, f.name) for f in fields(AudioConfig)},
                                    diagnostics_latency_mode="fast", speech_strategy=strategy)
        from voxgo.game.profiles import selected
        scene = selected(config.translation)
        if (scene != "general" and w.active_model_size == "base" and not w.pure_english_environment):
            audio.game_scene = scene
            whisper = replace(w, game_scene=scene)
            return replace(config, audio=audio, whisper=whisper)
        return replace(config, audio=audio)
    strategy = (normalize_multilingual_strategy(getattr(config.whisper, "multilingual_asr_strategy", LEGACY))
                if experimental else SOURCE_SPEECH_STRATEGIES.get(source, LEGACY))
    if (source not in {"ja", "ko", "ru"} or (source, config.translation.target_lang) not in ONLINE_DIRECTIONS
            or config.translation.provider not in {"google", "openai_compatible"}
            or normalize_latency_mode(config.audio.latency_mode) != "fast"
            or getattr(config.whisper, "asr_impact_mode", "low") == "ultra_low"
            or strategy == LEGACY):
        return config
    audio = LanguageAudioConfig(**{field.name: getattr(config.audio, field.name) for field in fields(AudioConfig)},
                                speech_strategy=source + "_speech_v1")
    audio.max_speech_seconds = 4.5
    audio.pre_roll_ms = 450
    audio.speech_idle_timeout_ms = 450
    whisper = replace(config.whisper)
    # The inference snapshot describes the effective policy, not the retired
    # persisted preference. Never mutate the user's configuration object.
    whisper.multilingual_asr_strategy = strategy
    whisper.vad_parameters = dict(DEFAULT_VAD_PARAMS if config.whisper.vad_parameters is None else config.whisper.vad_parameters)
    whisper.vad_parameters["max_speech_duration_s"] = audio.max_speech_seconds
    # Only replace the built-in Fast base choice, not an explicitly selected
    # custom/English-only model. The latter still gets its capability error.
    selected = str(whisper.active_model_size or whisper.model_size)
    if source == "ko" and selected == "base" and whisper.model_size == "small":
        whisper.active_model_size = "small"
    whisper.beam_size = 3 if source == "ja" else 1
    return replace(config, audio=audio, whisper=whisper)


def audio_runtime_signature(config):
    audio = effective_speech_config(config).audio
    return tuple(getattr(audio, name) for name in (
        "input_device_id", "input_device_index", "input_device_name", "latency_mode",
        "chunk_duration_ms", "speech_threshold_blocks", "silence_limit_blocks",
        "max_buffer_blocks", "max_speech_seconds", "pre_roll_ms", "speech_idle_timeout_ms",
    )) + tuple(getattr(audio, name, default) for name, default in (
        ("game_scene", "general"), ("diagnostics_latency_mode", ""), ("speech_strategy", ""), ("source_mode", "system"),
        ("process_path", ""), ("process_id", 0), ("process_started", 0),
    ))

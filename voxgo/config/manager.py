"""The boundary between editable settings and independently owned runtime values."""
from copy import deepcopy
from dataclasses import dataclass, field, fields
from typing import TYPE_CHECKING

from voxgo.translation.base import TranslationConfig, normalize_translation_provider

if TYPE_CHECKING:
    from voxgo.config.schema import AppConfig


def translation_snapshot(config, source_lang="", target_lang="") -> TranslationConfig:
    """Copy every setting, including nested user phrases and future fields."""
    if isinstance(config, TranslationConfig):
        result = deepcopy(config)
    else:
        # Older integrations may supply only a subset of settings.
        result = TranslationConfig(**{
            field.name: deepcopy(getattr(config, field.name))
            for field in fields(TranslationConfig) if field.init and hasattr(config, field.name)
        })
    result.provider = normalize_translation_provider(result.provider, default=result.provider)
    result.source_lang = source_lang or result.source_lang
    result.target_lang = target_lang or result.target_lang
    return result


def recognition_snapshot(whisper):
    return deepcopy(whisper)


def speech_snapshot(config):
    """Resolve the source-specific policy once per settings change."""
    from voxgo.asr.language_profiles import effective_speech_config
    from voxgo.config.schema import AppConfig

    return effective_speech_config(AppConfig(
        audio=deepcopy(config.audio), whisper=recognition_snapshot(config.whisper),
        debug=deepcopy(config.debug),
        # Speech work needs the live deadline and language policy, never the key.
        translation=TranslationConfig(
            game_scene=getattr(config.translation, "game_scene", "general"),
            local_model=getattr(config.translation, "local_model", "opus-mt-en-zh"),
            provider=config.translation.provider, source_lang=config.translation.source_lang,
            target_lang=config.translation.target_lang, timeout_seconds=config.translation.timeout_seconds,
        ),
    ))


def translation_route(config):
    """Compare locally only. This tuple contains credentials and must never be logged."""
    return (
        normalize_translation_provider(config.provider), config.api_key, config.model,
        config.endpoint, config.local_model, config.proxy_mode, config.proxy_host, config.proxy_port,
        config.subtitle_prompt, config.context_messages, config.incremental_subtitles,
        getattr(config, "game_scene", "general"),
        config.max_concurrent_requests if config.provider == "openai_compatible" else None,
    )


@dataclass(frozen=True)
class RuntimeSettings:
    """Comparable settings from one apply. UI edits cannot change the previous view."""
    speech: "AppConfig" = field(repr=False, compare=False)
    route: tuple = field(repr=False)
    language: tuple
    audio: tuple
    source: tuple
    device: str
    download: tuple

    @classmethod
    def capture(cls, config):
        from voxgo.audio.capture import audio_source_signature
        from voxgo.asr.language_profiles import audio_runtime_signature
        from voxgo.asr.whisper_engine import normalize_model_download_endpoint, normalize_model_download_source
        from voxgo.config.schema import normalize_whisper_device

        speech = speech_snapshot(config)
        whisper = speech.whisper
        source = speech.translation.source_lang
        endpoint = whisper.model_download_endpoint
        return cls(
            speech=speech,
            route=translation_route(config.translation),
            language=(
                source, speech.translation.target_lang, whisper.language,
                whisper.active_model_size or whisper.model_size, bool(whisper.pure_english_environment),
                getattr(whisper, "game_scene", "general"),
                whisper.multilingual_asr_strategy if source in {"ja", "ko", "ru"} else "",
            ),
            audio=audio_runtime_signature(config),
            source=audio_source_signature(config.audio),
            device=normalize_whisper_device(whisper.device),
            download=(
                normalize_model_download_source(whisper.model_download_source, endpoint),
                normalize_model_download_endpoint(endpoint),
            ),
        )

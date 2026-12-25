import json
from pathlib import Path

from loguru import logger

from voxgo.audio.capture import (
    LATENCY_MODE_ACCURATE,
    LATENCY_MODE_BALANCED,
    LATENCY_MODE_FAST,
    AudioConfig,
    apply_english_realtime_latency_bias,
    SAFE_MAX_SPEECH_THRESHOLD_DBFS,
    apply_audio_latency_preset,
    infer_latency_mode,
    normalize_latency_mode,
)
from voxgo.mobile.server import WebSocketConfig
from voxgo.asr.whisper_engine import (
    DEFAULT_VAD_PARAMS,
    MODEL_DOWNLOAD_SOURCE_CUSTOM_HF_ENDPOINT,
    WhisperConfig,
    normalize_model_download_endpoint,
    normalize_model_download_source,
    sanitize_vad_parameters,
)
from voxgo.translation import TranslationConfig, normalize_translation_provider
from voxgo.update.checker import UpdateSettings, normalize_update_channel
from voxgo.i18n import UI_LANGUAGE_ZH, normalize_ui_language
from voxgo.languages import normalize_language_flow
from voxgo.config.models import DEFAULT_CPU_THREADS, DISPLAY_SETTING_NAMES, normalize_cpu_threads
from voxgo.runtime.cuda_runtime import uses_gpu_profile

from voxgo.config.schema import (
    OPPOSITE_LANGUAGE,
    AppConfig,
    DebugConfig,
    HotkeyConfig,
    OverlayConfig,
    RuntimeConfig,
    normalize_whisper_device,
)


CONFIG_SECTIONS = [
    "audio",
    "whisper",
    "translation",
    "overlay",
    "websocket",
    "hotkeys",
    "app",
    "debug",
    "update",
]
USER_SETTINGS_SECTIONS = ["audio", "overlay", "hotkeys", "translation", "whisper", "app", "debug", "update"]
RECOGNITION_DEVICE_POLICY_VERSION = 2
WHISPER_BEAM_SIZE_BY_LATENCY_MODE = {
    LATENCY_MODE_FAST: 1,
    LATENCY_MODE_BALANCED: 1,
    LATENCY_MODE_ACCURATE: 5,
}
GAME_PERFORMANCE_MODEL_SIZE = "base"
GAME_PERFORMANCE_ENGLISH_MODEL_SIZE = "base.en"
ASR_IMPACT_MODE_NORMAL = "normal"
ASR_IMPACT_MODE_LOW = "low"
ASR_IMPACT_MODE_ULTRA_LOW = "ultra_low"
ASR_IMPACT_MODES = {
    ASR_IMPACT_MODE_NORMAL,
    ASR_IMPACT_MODE_LOW,
    ASR_IMPACT_MODE_ULTRA_LOW,
}


def default_app_config() -> AppConfig:
    return AppConfig(
        audio=AudioConfig(),
        whisper=WhisperConfig(),
        translation=TranslationConfig(max_concurrent_requests=1),
        overlay=OverlayConfig(),
        websocket=WebSocketConfig(),
        hotkeys=HotkeyConfig(),
        app=RuntimeConfig(),
        debug=DebugConfig(),
        update=UpdateSettings(),
    )


def load_config(config_path: str = None, runtime_dir: Path = None) -> AppConfig:
    config = default_app_config()
    if config_path and Path(config_path).exists():
        try:
            with open(config_path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            apply_section_data(config, data, CONFIG_SECTIONS)
            migrate_legacy_model_download_settings(config, data.get("whisper", {}))
            migrate_runtime_defaults(
                config,
                preserve_existing_audio_tuning="latency_mode" not in data.get("audio", {}),
            )
            logger.info(f"已加载配置: {config_path}")
        except Exception as e:
            logger.error(f"配置加载失败: {e}")

    if runtime_dir is not None:
        if config_path and Path(config_path).exists():
            bundled = Path(runtime_dir) / '_internal' / 'config.json'
            config.app._telemetry_existing_config = (Path(config_path).resolve() != bundled.resolve()
                and Path(config_path).name != 'config.example.json')
        load_user_settings(config, Path(runtime_dir))
        from voxgo.analytics.migration import initialize_telemetry_v2
        initialize_telemetry_v2(config, Path(runtime_dir))
    migrate_runtime_defaults(config)
    sync_language_flow(config)
    apply_language_runtime_policy(config)
    sync_whisper_vad_limit(config)
    return config


def _use_pure_english_model(config: AppConfig, is_english_to_chinese: bool) -> bool:
    return bool(is_english_to_chinese and getattr(config.whisper, "pure_english_environment", False))


def _active_whisper_model_size(config: AppConfig, latency_mode: str, is_english_to_chinese: bool) -> str:
    impact_mode = normalize_asr_impact_mode(getattr(config.whisper, "asr_impact_mode", ASR_IMPACT_MODE_LOW))
    if _use_pure_english_model(config, is_english_to_chinese):
        if latency_mode == LATENCY_MODE_FAST and impact_mode == ASR_IMPACT_MODE_ULTRA_LOW:
            return "tiny.en"
        if latency_mode == LATENCY_MODE_FAST:
            fast_english = str(getattr(config.whisper, "fast_english_model_size", "") or "").strip()
            return fast_english or GAME_PERFORMANCE_ENGLISH_MODEL_SIZE
        return str(getattr(config.whisper, "english_model_size", "small.en") or "small.en").strip() or "small.en"
    if latency_mode == LATENCY_MODE_FAST:
        if impact_mode == ASR_IMPACT_MODE_ULTRA_LOW:
            return "tiny"
        fast_model = str(getattr(config.whisper, "fast_model_size", "") or "").strip()
        return fast_model or GAME_PERFORMANCE_MODEL_SIZE
    return ""


def normalize_asr_impact_mode(value: str) -> str:
    text = str(value or "").strip().lower().replace("-", "_")
    aliases = {
        "": ASR_IMPACT_MODE_LOW,
        "default": ASR_IMPACT_MODE_LOW,
        "balanced": ASR_IMPACT_MODE_LOW,
        "game": ASR_IMPACT_MODE_LOW,
        "fast": ASR_IMPACT_MODE_LOW,
        "ultra": ASR_IMPACT_MODE_ULTRA_LOW,
        "ultralow": ASR_IMPACT_MODE_ULTRA_LOW,
        "ultra_low": ASR_IMPACT_MODE_ULTRA_LOW,
        "minimum": ASR_IMPACT_MODE_ULTRA_LOW,
        "safe": ASR_IMPACT_MODE_ULTRA_LOW,
        "off": ASR_IMPACT_MODE_NORMAL,
        "none": ASR_IMPACT_MODE_NORMAL,
    }
    text = aliases.get(text, text)
    return text if text in ASR_IMPACT_MODES else ASR_IMPACT_MODE_LOW


def apply_game_performance_policy(config: AppConfig) -> bool:
    """Clamp runtime work for fast mode so games keep priority."""
    if normalize_latency_mode(getattr(config.audio, "latency_mode", LATENCY_MODE_BALANCED)) != LATENCY_MODE_FAST:
        return False
    config.whisper.compute_type = "int8"
    config.whisper.num_workers = 1
    # Only independent V1 subtitles on measured endpoints can overlap.
    # Keep explicit single-request limits and the lowest-impact profile serial.
    from voxgo.translation.incremental import supports_parallel_subtitles
    online = config.translation
    parallel = (supports_parallel_subtitles(online, config.whisper.asr_impact_mode)
                and online.max_concurrent_requests in (2, 3, 4))
    online.max_concurrent_requests = 2 if parallel else 1
    config.translation.context_messages = 0
    return True


def apply_language_runtime_policy(config: AppConfig):
    """Apply language-direction runtime choices after source/target are normalized."""
    latency_mode = _compatible_latency_mode(config)
    is_english_to_chinese = config.translation.source_lang == "en"
    if is_english_to_chinese:
        apply_english_realtime_latency_bias(config.audio, latency_mode)
    config.whisper.active_model_size = _active_whisper_model_size(config, latency_mode, is_english_to_chinese)
    apply_game_performance_policy(config)


def _compatible_latency_mode(config):
    device = normalize_whisper_device(config.whisper.device)
    config.whisper.device = device
    mode = normalize_latency_mode(config.audio.latency_mode)
    if mode == LATENCY_MODE_FAST and uses_gpu_profile(device, config.whisper.auto_cpu_fallback):
        config.audio.latency_mode = LATENCY_MODE_BALANCED
        config.whisper.compute_type = "auto"
        return apply_audio_latency_preset(config.audio)
    return mode


def apply_section_data(config: AppConfig, data: dict, sections: list):
    for section in sections:
        if section in data:
            target = getattr(config, section)
            for key, value in data[section].items():
                if hasattr(target, key):
                    # Retire the candidate setting without changing other tuning.
                    if section == "whisper" and key == "multilingual_asr_strategy":
                        value = "legacy"
                    setattr(target, key, value)
    if "app" in sections and "app" in data:
        settings = data["app"]
        if "community_invitation_dismissed" not in settings and settings.get("community_invitation_seen"):
            # Older builds conflated seen and dismissed. Preserve possible opt-outs.
            config.app.community_invitation_dismissed = True
        if "first_translation_at" not in settings and settings.get("first_subtitle_at"):
            config.app.first_translation_at = settings["first_subtitle_at"]


def load_user_settings(config: AppConfig, runtime_dir: Path):
    settings_path = Path(runtime_dir) / "user_settings.json"
    if not settings_path.exists():
        return
    try:
        with open(settings_path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        # Old Fast profiles saved their forced 1 as if it were a user choice.
        # New saves omit the retired auto_cpu_threads flag, including manual 1.
        whisper = data.get("whisper", {})
        if ("auto_cpu_threads" in whisper and whisper.get("cpu_threads") == 1
                and normalize_latency_mode(data.get("audio", {}).get("latency_mode")) == LATENCY_MODE_FAST
                and normalize_asr_impact_mode(whisper.get("asr_impact_mode")) in
                {ASR_IMPACT_MODE_LOW, ASR_IMPACT_MODE_ULTRA_LOW}):
            whisper.pop("cpu_threads")
        apply_section_data(config, data, USER_SETTINGS_SECTIONS)
        from voxgo.analytics.migration import read_consent_authority
        authority = read_consent_authority(Path(runtime_dir), data.get('app', {}))
        for key, value in authority.items():
            setattr(config.app, key, value)
        if "latency_mode" not in data.get("audio", {}):
            config.audio.latency_mode = ""
        migrate_legacy_model_download_settings(config, data.get("whisper", {}))
        migrate_runtime_defaults(
            config,
            preserve_existing_audio_tuning="latency_mode" not in data.get("audio", {}),
        )
        logger.info("已加载用户设置: {}", settings_path)
    except Exception as e:
        logger.warning("用户设置加载失败: {}", e)


def migrate_legacy_model_download_settings(config: AppConfig, whisper_data: dict):
    if not whisper_data:
        return
    endpoint = normalize_model_download_endpoint(whisper_data.get("model_download_endpoint", ""))
    if endpoint and "model_download_source" not in whisper_data:
        config.whisper.model_download_source = MODEL_DOWNLOAD_SOURCE_CUSTOM_HF_ENDPOINT


def migrate_runtime_defaults(config: AppConfig, preserve_existing_audio_tuning: bool = True):
    from voxgo.config.models import normalize_overlay_display
    normalize_overlay_display(config.overlay)
    if not getattr(config, "app", None):
        config.app = RuntimeConfig()
    config.app.language = normalize_ui_language(getattr(config.app, "language", UI_LANGUAGE_ZH))
    if not getattr(config, "update", None):
        config.update = UpdateSettings()
    from voxgo.game.profiles import normalize
    config.whisper.game_scene = "general"
    config.translation.game_scene = normalize(getattr(config.translation, "game_scene", "general"))
    config.translation.incremental_subtitles = getattr(config.translation, "incremental_subtitles", True) is True
    if getattr(config.translation, "subtitle_prompt", None) not in ("v1", "v2", "v3"):
        config.translation.subtitle_prompt = "v1"
    try:
        config.translation.context_messages = max(0, int(config.translation.context_messages))
    except (TypeError, ValueError, OverflowError):
        config.translation.context_messages = 0
    # Earlier packages wrote 80 even when the user never changed the limit.
    # Completion budgets can include reasoning tokens before any visible text.
    if getattr(config.translation, "max_tokens", None) in (None, 80, "80"):
        config.translation.max_tokens = TranslationConfig.max_tokens
    try:
        if float(getattr(config.translation, "timeout_seconds", 0) or 0) < 12:
            config.translation.timeout_seconds = 12
    except Exception:
        config.translation.timeout_seconds = 12
    # An invalid or empty setting must not enable parallel streaming in Fast mode.
    fast = normalize_latency_mode(config.audio.latency_mode) == LATENCY_MODE_FAST
    fallback = 1 if fast else 2
    try:
        limit = int(getattr(config.translation, "max_concurrent_requests", fallback) or fallback)
    except (TypeError, ValueError, OverflowError):
        limit = fallback
    config.translation.max_concurrent_requests = max(1, min(4, limit))
    config.translation.skip_language_mismatch = bool(
        getattr(config.translation, "skip_language_mismatch", True)
    )
    try:
        config.translation.language_gate_min_probability = max(
            0.0,
            min(1.0, float(getattr(config.translation, "language_gate_min_probability", 0.60) or 0.0)),
        )
    except Exception:
        config.translation.language_gate_min_probability = 0.60
    try:
        config.translation.language_gate_short_text_min_probability = max(
            0.0,
            min(1.0, float(getattr(config.translation, "language_gate_short_text_min_probability", 0.85) or 0.0)),
        )
    except Exception:
        config.translation.language_gate_short_text_min_probability = 0.85
    try:
        config.translation.language_gate_short_text_chars = max(
            0,
            min(32, int(getattr(config.translation, "language_gate_short_text_chars", 6) or 0)),
        )
    except Exception:
        config.translation.language_gate_short_text_chars = 6
    config.translation.enable_local_phrase_cache = bool(
        getattr(config.translation, "enable_local_phrase_cache", True)
    )
    if not isinstance(getattr(config.translation, "local_phrase_cache", None), dict):
        config.translation.local_phrase_cache = None
    if not getattr(config, "debug", None):
        config.debug = DebugConfig()
    if not hasattr(config.debug, "save_failed_audio"):
        config.debug.save_failed_audio = False
    if not hasattr(config.debug, "save_dropped_audio"):
        config.debug.save_dropped_audio = False
    if not hasattr(config.debug, "save_empty_asr_audio"):
        config.debug.save_empty_asr_audio = False
    if not hasattr(config.debug, "save_low_confidence_audio"):
        config.debug.save_low_confidence_audio = False
    if not hasattr(config.debug, "diagnostics_audio_dir"):
        config.debug.diagnostics_audio_dir = "diagnostics/audio"
    config.debug.diagnostics_audio_dir = str(
        getattr(config.debug, "diagnostics_audio_dir", "diagnostics/audio") or "diagnostics/audio"
    ).strip() or "diagnostics/audio"
    if not hasattr(config.whisper, "num_workers"):
        config.whisper.num_workers = 1
    if not hasattr(config.whisper, "fast_model_size"):
        config.whisper.fast_model_size = GAME_PERFORMANCE_MODEL_SIZE
    if not hasattr(config.whisper, "asr_impact_mode"):
        config.whisper.asr_impact_mode = ASR_IMPACT_MODE_LOW
    if not hasattr(config.whisper, "pure_english_environment"):
        config.whisper.pure_english_environment = False
    if not hasattr(config.whisper, "enable_english_model"):
        config.whisper.enable_english_model = False
    if not hasattr(config.whisper, "english_model_size"):
        config.whisper.english_model_size = "small.en"
    if not hasattr(config.whisper, "fast_english_model_size"):
        config.whisper.fast_english_model_size = ""
    if not hasattr(config.whisper, "active_model_size"):
        config.whisper.active_model_size = ""
    config.whisper.model_size = str(getattr(config.whisper, "model_size", "small") or "small").strip() or "small"
    config.whisper.fast_model_size = str(
        getattr(config.whisper, "fast_model_size", GAME_PERFORMANCE_MODEL_SIZE) or ""
    ).strip()
    config.whisper.asr_impact_mode = normalize_asr_impact_mode(
        getattr(config.whisper, "asr_impact_mode", ASR_IMPACT_MODE_LOW)
    )
    config.whisper.pure_english_environment = bool(getattr(config.whisper, "pure_english_environment", False))
    config.whisper.enable_english_model = config.whisper.pure_english_environment
    config.whisper.english_model_size = (
        str(getattr(config.whisper, "english_model_size", "small.en") or "").strip() or "small.en"
    )
    config.whisper.fast_english_model_size = (
        str(getattr(config.whisper, "fast_english_model_size", "") or "").strip()
    )
    if _coerce_bool(getattr(config.whisper, "auto_cpu_threads", False), False):
        config.whisper.cpu_threads = DEFAULT_CPU_THREADS
    config.whisper.experimental_english_fast = getattr(
        config.whisper, "experimental_english_fast", False) is True
    config.whisper.auto_cpu_threads = False
    config.whisper.cpu_threads = normalize_cpu_threads(getattr(config.whisper, "cpu_threads", None))
    try:
        config.whisper.num_workers = max(1, min(2, int(getattr(config.whisper, "num_workers", 1) or 1)))
    except Exception:
        config.whisper.num_workers = 1
    config.whisper.compute_type = str(getattr(config.whisper, "compute_type", "auto") or "auto").strip().lower() or "auto"
    if preserve_existing_audio_tuning:
        config.audio.latency_mode = infer_latency_mode(config.audio)
    else:
        config.audio.latency_mode = normalize_latency_mode(
            getattr(config.audio, "latency_mode", LATENCY_MODE_BALANCED)
        )
    _compatible_latency_mode(config)
    latency_mode = apply_audio_latency_preset(config.audio)
    is_english_to_chinese = str(getattr(config.translation, "source_lang", "") or "").strip().lower() == "en"
    if is_english_to_chinese:
        apply_english_realtime_latency_bias(config.audio, latency_mode)
    config.whisper.active_model_size = _active_whisper_model_size(config, latency_mode, is_english_to_chinese)
    apply_game_performance_policy(config)
    try:
        config.whisper.beam_size = max(
            1,
            min(5, int(getattr(config.whisper, "beam_size", 5) or 5)),
        )
    except Exception:
        config.whisper.beam_size = 5
    if latency_mode in WHISPER_BEAM_SIZE_BY_LATENCY_MODE:
        config.whisper.beam_size = WHISPER_BEAM_SIZE_BY_LATENCY_MODE[latency_mode]
    try:
        config.audio.chunk_duration_ms = max(
            60,
            min(1000, int(getattr(config.audio, "chunk_duration_ms", 200) or 200)),
        )
    except Exception:
        config.audio.chunk_duration_ms = 200
    try:
        config.audio.speech_threshold_blocks = max(
            1,
            min(20, int(getattr(config.audio, "speech_threshold_blocks", 2) or 2)),
        )
    except Exception:
        config.audio.speech_threshold_blocks = 2
    try:
        config.audio.silence_limit_blocks = max(
            1,
            min(50, int(getattr(config.audio, "silence_limit_blocks", 3) or 3)),
        )
    except Exception:
        config.audio.silence_limit_blocks = 3
    try:
        config.audio.max_buffer_blocks = max(
            10,
            min(1000, int(getattr(config.audio, "max_buffer_blocks", 120) or 120)),
        )
    except Exception:
        config.audio.max_buffer_blocks = 120
    try:
        config.audio.pre_roll_ms = max(
            0,
            min(2000, int(getattr(config.audio, "pre_roll_ms", 450) or 0)),
        )
    except Exception:
        config.audio.pre_roll_ms = 450
    try:
        config.audio.speech_idle_timeout_ms = max(
            100,
            min(3000, int(getattr(config.audio, "speech_idle_timeout_ms", 450) or 450)),
        )
    except Exception:
        config.audio.speech_idle_timeout_ms = 450
    try:
        config.whisper.min_language_probability = max(
            0.0,
            min(1.0, float(getattr(config.whisper, "min_language_probability", 0.35) or 0.0)),
        )
    except Exception:
        config.whisper.min_language_probability = 0.35
    try:
        config.audio.min_segment_seconds = max(
            0.0,
            min(3.0, float(getattr(config.audio, "min_segment_seconds", 0.35) or 0.0)),
        )
    except Exception:
        config.audio.min_segment_seconds = 0.35
    try:
        config.audio.min_segment_peak_margin_db = max(
            0.0,
            min(12.0, float(getattr(config.audio, "min_segment_peak_margin_db", 1.5) or 0.0)),
        )
    except Exception:
        config.audio.min_segment_peak_margin_db = 1.5
    try:
        config.audio.max_speech_threshold = min(
            SAFE_MAX_SPEECH_THRESHOLD_DBFS,
            float(
                getattr(
                    config.audio,
                    "max_speech_threshold",
                    SAFE_MAX_SPEECH_THRESHOLD_DBFS,
                )
                or SAFE_MAX_SPEECH_THRESHOLD_DBFS
            ),
        )
    except Exception:
        config.audio.max_speech_threshold = SAFE_MAX_SPEECH_THRESHOLD_DBFS
    try:
        config.audio.min_speech_threshold = float(
            getattr(config.audio, "min_speech_threshold", -45.0) or -45.0
        )
    except Exception:
        config.audio.min_speech_threshold = -45.0
    if config.audio.min_speech_threshold > config.audio.max_speech_threshold:
        config.audio.min_speech_threshold = config.audio.max_speech_threshold
    config.update.enabled = bool(getattr(config.update, "enabled", True))
    config.update.channel = normalize_update_channel(getattr(config.update, "channel", "stable"))
    try:
        config.update.last_check_at = float(getattr(config.update, "last_check_at", 0) or 0)
    except Exception:
        config.update.last_check_at = 0
    config.update.ignored_version = str(getattr(config.update, "ignored_version", "") or "").strip().lstrip("v")
    config.update.manifest_url = str(getattr(config.update, "manifest_url", "") or "").strip()


def save_user_settings(config: AppConfig, runtime_dir: Path):
    from voxgo.analytics.migration import persist_user_settings
    try:
        persist_user_settings(config, Path(runtime_dir), serialize_user_settings(config))
        config.app._telemetry_save_error = ''
        return True
    except Exception as e:
        config.app._telemetry_save_error = ('consent_not_saved' if getattr(config.app, '_telemetry_consent_changed', False)
                                            else 'settings_save_failed')
        logger.warning("用户设置保存失败: {}", e)
        return False


def serialize_user_settings(config: AppConfig) -> dict:
    return {
        "app": {
            "setup_completed": bool(getattr(config.app, "setup_completed", False)),
            "first_subtitle_at": getattr(config.app, "first_subtitle_at", ""),
            "first_translation_at": getattr(config.app, "first_translation_at", ""),
            "subtitle_check_completed": bool(getattr(config.app, "subtitle_check_completed", False)),
            "community_invitation_seen": bool(getattr(config.app, "community_invitation_seen", False)),
            "community_invitation_dismissed": bool(getattr(config.app, "community_invitation_dismissed", False)),
            "close_action": getattr(config.app, "close_action", "ask"),
            "close_action_remember": bool(getattr(config.app, "close_action_remember", False)),
            "telemetry_consent": getattr(config.app, 'telemetry_consent', 'unknown'),
            "telemetry_consent_version": getattr(config.app, 'telemetry_consent_version', 0),
            "telemetry_epoch": getattr(config.app, 'telemetry_epoch', ''),
            **{key: getattr(config.app, key, default) for key, default in (
                ('basic_install_seed', ''), ('basic_first_run_date', ''),
                ('telemetry_v2_migrated', False), ('telemetry_install_origin', 'historical_install'),
                ('full_telemetry_source', 'migration_unknown'))},
            "language": normalize_ui_language(getattr(config.app, "language", UI_LANGUAGE_ZH)),
            "recognition_device_policy_version": RECOGNITION_DEVICE_POLICY_VERSION,
        },
        "audio": {
            "source_mode": getattr(config.audio, "source_mode", "system"),
            "process_path": getattr(config.audio, "process_path", ""),
            "latency_mode": config.audio.latency_mode,
            "input_device_id": config.audio.input_device_id,
            "input_device_index": config.audio.input_device_index,
            "input_device_name": config.audio.input_device_name,
            "chunk_duration_ms": config.audio.chunk_duration_ms,
            "speech_threshold_blocks": config.audio.speech_threshold_blocks,
            "silence_limit_blocks": config.audio.silence_limit_blocks,
            "max_buffer_blocks": config.audio.max_buffer_blocks,
            "max_speech_seconds": config.audio.max_speech_seconds,
            "pre_roll_ms": config.audio.pre_roll_ms,
            "speech_idle_timeout_ms": config.audio.speech_idle_timeout_ms,
            "min_speech_threshold": config.audio.min_speech_threshold,
            "max_speech_threshold": config.audio.max_speech_threshold,
            "min_segment_seconds": config.audio.min_segment_seconds,
            "min_segment_peak_margin_db": config.audio.min_segment_peak_margin_db,
        },
        "overlay": {
            **{name: getattr(config.overlay, name) for name in DISPLAY_SETTING_NAMES},
            "font_size": config.overlay.font_size,
            "text_color": config.overlay.text_color,
            "original_text_color": config.overlay.original_text_color,
            "bg_color": config.overlay.bg_color,
            "bg_opacity": config.overlay.bg_opacity,
            "window_width": config.overlay.window_width,
            "window_height": config.overlay.window_height,
            "window_x": config.overlay.window_x,
            "window_y": config.overlay.window_y,
            "opacity": config.overlay.opacity,
            "show_original": config.overlay.show_original,
            "draggable": config.overlay.draggable,
            "locked": config.overlay.locked,
            "compact_mode": bool(getattr(config.overlay, "compact_mode", False)),
        },
        "hotkeys": {
            "toggle_overlay": config.hotkeys.toggle_overlay,
            "toggle_translation": config.hotkeys.toggle_translation,
            "clear_history": config.hotkeys.clear_history,
            "toggle_lock": config.hotkeys.toggle_lock,
            "toggle_compact": config.hotkeys.toggle_compact,
            "toggle_display_mode": config.hotkeys.toggle_display_mode,
            "hold_history": config.hotkeys.hold_history,
        },
        "whisper": {
            "multilingual_asr_strategy": "legacy",
            "model_size": str(getattr(config.whisper, "model_size", "small") or "small").strip() or "small",
            "fast_model_size": str(getattr(config.whisper, "fast_model_size", "") or "").strip(),
            "asr_impact_mode": normalize_asr_impact_mode(
                getattr(config.whisper, "asr_impact_mode", ASR_IMPACT_MODE_LOW)
            ),
            "pure_english_environment": bool(getattr(config.whisper, "pure_english_environment", False)),
            "enable_english_model": bool(getattr(config.whisper, "pure_english_environment", False)),
            "english_model_size": str(getattr(config.whisper, "english_model_size", "small.en") or "small.en").strip(),
            "fast_english_model_size": str(getattr(config.whisper, "fast_english_model_size", "") or "").strip(),
            "device": normalize_whisper_device(config.whisper.device),
            "compute_type": str(getattr(config.whisper, "compute_type", "auto") or "auto").strip() or "auto",
            "cpu_threads": normalize_cpu_threads(config.whisper.cpu_threads),
            "experimental_english_fast": getattr(config.whisper, "experimental_english_fast", False) is True,
            "num_workers": int(getattr(config.whisper, "num_workers", 1) or 1),
            "model_download_source": normalize_model_download_source(
                getattr(config.whisper, "model_download_source", "modelscope"),
                getattr(config.whisper, "model_download_endpoint", ""),
            ),
            "check_asr_updates": getattr(config.whisper, "check_asr_updates", True) is True,
            "download_asr_updates": getattr(config.whisper, "download_asr_updates", True) is True,
            "model_download_endpoint": normalize_model_download_endpoint(
                getattr(config.whisper, "model_download_endpoint", "")
            ),
        },
        "translation": {
            "provider": normalize_translation_provider(config.translation.provider),
            "api_key": config.translation.api_key,
            "proxy_mode": config.translation.proxy_mode,
            "proxy_host": config.translation.proxy_host,
            "proxy_port": config.translation.proxy_port,
            "game_scene": getattr(config.translation, "game_scene", "general"),
            "local_model": getattr(config.translation, "local_model", "opus-mt-en-zh"),
            "local_download_source": getattr(config.translation, "local_download_source", "modelscope"),
            "model": config.translation.model,
            "endpoint": config.translation.endpoint,
            "max_tokens": config.translation.max_tokens,
            "temperature": config.translation.temperature,
            "source_lang": config.translation.source_lang,
            "target_lang": config.translation.target_lang,
            "context_messages": config.translation.context_messages,
            "subtitle_prompt": config.translation.subtitle_prompt,
            "incremental_subtitles": config.translation.incremental_subtitles,
            "timeout_seconds": config.translation.timeout_seconds,
            "max_concurrent_requests": config.translation.max_concurrent_requests,
            "skip_language_mismatch": bool(getattr(config.translation, "skip_language_mismatch", True)),
            "language_gate_min_probability": float(
                getattr(config.translation, "language_gate_min_probability", 0.60) or 0.0
            ),
            "language_gate_short_text_min_probability": float(
                getattr(config.translation, "language_gate_short_text_min_probability", 0.85) or 0.0
            ),
            "language_gate_short_text_chars": int(
                getattr(config.translation, "language_gate_short_text_chars", 6) or 0
            ),
            "enable_local_phrase_cache": bool(getattr(config.translation, "enable_local_phrase_cache", True)),
            "local_phrase_cache": getattr(config.translation, "local_phrase_cache", None) or {},
        },
        "debug": {
            "enabled": bool(getattr(config.debug, "enabled", False)),
            "log_level": getattr(config.debug, "log_level", "INFO"),
            "save_audio_chunks": bool(getattr(config.debug, "save_audio_chunks", False)),
            "save_transcripts": bool(getattr(config.debug, "save_transcripts", False)),
            "save_failed_audio": bool(getattr(config.debug, "save_failed_audio", False)),
            "save_dropped_audio": bool(getattr(config.debug, "save_dropped_audio", False)),
            "save_empty_asr_audio": bool(getattr(config.debug, "save_empty_asr_audio", False)),
            "save_low_confidence_audio": bool(getattr(config.debug, "save_low_confidence_audio", False)),
            "diagnostics_audio_dir": str(
                getattr(config.debug, "diagnostics_audio_dir", "diagnostics/audio") or "diagnostics/audio"
            ),
        },
        "update": {
            "enabled": bool(getattr(config.update, "enabled", True)),
            "channel": normalize_update_channel(getattr(config.update, "channel", "stable")),
            "last_check_at": float(getattr(config.update, "last_check_at", 0) or 0),
            "ignored_version": str(getattr(config.update, "ignored_version", "") or "").strip().lstrip("v"),
            "manifest_url": str(getattr(config.update, "manifest_url", "") or "").strip(),
        },
    }


def sync_language_flow(config: AppConfig):
    source, target = normalize_language_flow(config.translation.source_lang, config.translation.target_lang)
    config.translation.source_lang = source
    config.translation.target_lang = target
    config.whisper.source_language = source
    # Keep translation direction separate from Whisper language forcing.  In the
    # normal en->zh flow, auto language detection prevents Chinese speech from
    # being forced into plausible English text and then entering translation.
    if source in {"ja", "ko", "ru"} or (source == "en" and not bool(getattr(config.whisper, "pure_english_environment", False))):
        config.whisper.language = "auto"
    else:
        config.whisper.language = source if source in OPPOSITE_LANGUAGE else "auto"
    return source, target


def _coerce_bool(value, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, str):
        text = value.strip().lower()
        if text in {"1", "true", "yes", "on", "y", "enabled", "enable"}:
            return True
        if text in {"0", "false", "no", "off", "n", "disabled", "disable"}:
            return False
    return bool(value)


def sync_whisper_vad_limit(config: AppConfig):
    vad_parameters = dict(config.whisper.vad_parameters or DEFAULT_VAD_PARAMS)
    vad_parameters["max_speech_duration_s"] = float(config.audio.max_speech_seconds or 8)
    config.whisper.vad_parameters = sanitize_vad_parameters(vad_parameters)

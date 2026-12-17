import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from voxgo.audio.capture import LATENCY_MODE_BALANCED, LATENCY_MODE_FAST
from voxgo.config.loader import (
    apply_language_runtime_policy,
    default_app_config,
    load_config,
    migrate_runtime_defaults,
    save_user_settings,
    serialize_user_settings,
    sync_language_flow,
    sync_whisper_vad_limit,
)
from voxgo.asr.whisper_engine import MODEL_DOWNLOAD_SOURCE_CUSTOM_HF_ENDPOINT


class ConfigLoaderTest(unittest.TestCase):
    def test_migrate_old_completion_budget_and_keep_custom_limits(self):
        for previous, expected in ((80, 512), ("80", 512), (96, 96), (1024, 1024)):
            config = default_app_config()
            config.translation.max_tokens = previous
            migrate_runtime_defaults(config)
            self.assertEqual(config.translation.max_tokens, expected)

    def test_default_config_uses_cpu_game_performance_profile(self):
        config = default_app_config()
        migrate_runtime_defaults(config, preserve_existing_audio_tuning=False)
        sync_language_flow(config)
        apply_language_runtime_policy(config)

        self.assertEqual(config.audio.latency_mode, LATENCY_MODE_FAST)
        self.assertEqual(config.whisper.active_model_size, "base")
        self.assertEqual(config.whisper.device, "cpu")
        self.assertEqual(config.whisper.compute_type, "int8")
        self.assertEqual(config.whisper.asr_impact_mode, "low")
        self.assertFalse(config.whisper.auto_cpu_threads)
        self.assertEqual(config.whisper.cpu_threads, 2)
        self.assertEqual(config.whisper.num_workers, 1)
        self.assertEqual(config.translation.max_concurrent_requests, 1)
        self.assertIs(config.whisper.experimental_english_fast, False)
        self.assertEqual(config.translation.subtitle_prompt, "v1")
        self.assertIs(config.translation.incremental_subtitles, True)

    def test_packaged_example_config_uses_real_user_cpu_game_profile(self):
        config = load_config(str(PROJECT_ROOT / "config.example.json"), runtime_dir=None)

        self.assertEqual(config.audio.latency_mode, LATENCY_MODE_FAST)
        self.assertEqual(config.whisper.active_model_size, "base")
        self.assertEqual(config.whisper.device, "cpu")
        self.assertEqual(config.whisper.compute_type, "int8")
        self.assertEqual(config.whisper.asr_impact_mode, "low")
        self.assertFalse(config.whisper.auto_cpu_threads)
        self.assertEqual(config.whisper.cpu_threads, 2)
        self.assertEqual(config.whisper.num_workers, 1)
        self.assertEqual(config.translation.max_concurrent_requests, 1)

    def test_fast_parallel_policy_respects_explicit_one_and_is_limited_to_supported_routes(self):
        from voxgo.config.loader import apply_game_performance_policy

        for obj, attr, value in (
            ("translation", "provider", "local"), ("translation", "provider", "google"),
            ("translation", "model", "other"), ("translation", "incremental_subtitles", False),
            ("translation", "max_concurrent_requests", 1), ("translation", "subtitle_prompt", "v3"),
            ("translation", "endpoint", "http://localhost:8200/v1"), ("whisper", "asr_impact_mode", "ultra_low"),
        ):
            with self.subTest(attr=attr, value=value):
                cfg = load_config(str(PROJECT_ROOT / "config.example.json"))
                cfg.translation.max_concurrent_requests = 2
                setattr(getattr(cfg, obj), attr, value)
                apply_game_performance_policy(cfg)
                self.assertEqual(cfg.translation.max_concurrent_requests, 1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            cfg = load_config(str(PROJECT_ROOT / "config.example.json"))
            for limit in (1, 2):
                cfg.translation.max_concurrent_requests = limit
                save_user_settings(cfg, path)
                actual = load_config(str(PROJECT_ROOT / "config.example.json"), runtime_dir=path)
                self.assertEqual(actual.translation.max_concurrent_requests, limit)

    def test_empty_or_invalid_limit_does_not_opt_into_parallel_fast_mode(self):
        for limit in (0, None, "", "invalid", [], float("inf")):
            with self.subTest(limit=limit):
                config = default_app_config()
                config.audio.latency_mode = LATENCY_MODE_FAST
                config.translation.max_concurrent_requests = limit
                migrate_runtime_defaults(config)
                apply_language_runtime_policy(config)
                self.assertEqual(config.translation.max_concurrent_requests, 1)

    def test_legacy_cpu_user_setting_is_preserved_for_game_performance(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime_dir = Path(tmp)
            (runtime_dir / "user_settings.json").write_text(
                json.dumps({"whisper": {"device": "cpu"}}),
                encoding="utf-8",
            )

            config = load_config(runtime_dir=runtime_dir)

            self.assertEqual(config.whisper.device, "cpu")

    def test_current_cpu_user_setting_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime_dir = Path(tmp)
            (runtime_dir / "user_settings.json").write_text(
                json.dumps(
                    {
                        "app": {"recognition_device_policy_version": 2},
                        "whisper": {"device": "cpu"},
                    }
                ),
                encoding="utf-8",
            )

            config = load_config(runtime_dir=runtime_dir)

            self.assertEqual(config.whisper.device, "cpu")

    def test_load_config_migrates_and_applies_user_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime_dir = Path(tmp)
            config_path = runtime_dir / "config.json"
            config_path.write_text(
                json.dumps(
                    {
                        "audio": {"latency_mode": LATENCY_MODE_FAST},
                        "translation": {
                            "source_lang": "zh",
                            "target_lang": "zh",
                            "timeout_seconds": 2,
                            "max_concurrent_requests": 9,
                        },
                        "whisper": {
                            "model_download_endpoint": "https://hf-mirror.com",
                        },
                    }
                ),
                encoding="utf-8",
            )
            (runtime_dir / "user_settings.json").write_text(
                json.dumps(
                    {
                        "translation": {"target_lang": "en"},
                        "whisper": {"device": "gpu"},
                    }
                ),
                encoding="utf-8",
            )

            config = load_config(str(config_path), runtime_dir)

            self.assertEqual(config.audio.latency_mode, LATENCY_MODE_BALANCED)
            self.assertEqual(config.whisper.device, "cuda")
            self.assertEqual(config.translation.source_lang, "zh")
            self.assertEqual(config.translation.target_lang, "en")
            self.assertEqual(config.whisper.language, "zh")
            self.assertEqual(config.translation.timeout_seconds, 12)
            self.assertEqual(config.translation.max_concurrent_requests, 2)
            self.assertEqual(config.whisper.model_download_source, MODEL_DOWNLOAD_SOURCE_CUSTOM_HF_ENDPOINT)

    def test_save_user_settings_normalizes_serialized_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime_dir = Path(tmp)
            config = default_app_config()
            config.app.setup_completed = True
            config.whisper.device = "gpu"
            config.whisper.fast_model_size = "base"
            config.whisper.asr_impact_mode = "ultra-low"
            config.whisper.pure_english_environment = True
            config.translation.provider = "openai"
            config.update.ignored_version = "v0.3.0"

            save_user_settings(config, runtime_dir)

            data = json.loads((runtime_dir / "user_settings.json").read_text(encoding="utf-8"))
            self.assertTrue(data["app"]["setup_completed"])
            self.assertEqual(data["whisper"]["device"], "cuda")
            self.assertEqual(data["whisper"]["model_size"], "small")
            self.assertEqual(data["whisper"]["fast_model_size"], "base")
            self.assertEqual(data["whisper"]["asr_impact_mode"], "ultra_low")
            self.assertTrue(data["whisper"]["pure_english_environment"])
            self.assertTrue(data["whisper"]["enable_english_model"])
            self.assertEqual(data["translation"]["provider"], "openai_compatible")
            self.assertEqual(data["update"]["ignored_version"], "0.3.0")

    def test_fast_model_size_only_activates_for_fast_mode(self):
        config = default_app_config()
        config.whisper.model_size = "small"
        config.whisper.fast_model_size = "base"
        config.whisper.enable_english_model = False
        config.audio.latency_mode = LATENCY_MODE_FAST
        load_like_fast = copy.deepcopy(config)

        migrate_runtime_defaults(load_like_fast, preserve_existing_audio_tuning=False)

        self.assertEqual(load_like_fast.whisper.model_size, "small")
        self.assertEqual(load_like_fast.whisper.active_model_size, "base")
        self.assertEqual(load_like_fast.whisper.device, "cpu")
        self.assertEqual(load_like_fast.whisper.compute_type, "int8")
        self.assertFalse(load_like_fast.whisper.auto_cpu_threads)
        self.assertEqual(load_like_fast.whisper.cpu_threads, 2)
        self.assertEqual(load_like_fast.whisper.num_workers, 1)
        self.assertEqual(load_like_fast.translation.max_concurrent_requests, 1)
        self.assertEqual(load_like_fast.translation.context_messages, 0)

        balanced = copy.deepcopy(config)
        balanced.audio.latency_mode = LATENCY_MODE_BALANCED
        migrate_runtime_defaults(balanced, preserve_existing_audio_tuning=False)

        self.assertEqual(balanced.whisper.model_size, "small")
        self.assertEqual(balanced.whisper.active_model_size, "")

    def test_fast_mode_defaults_to_base_without_forcing_english(self):
        config = default_app_config()
        config.audio.latency_mode = LATENCY_MODE_FAST
        config.translation.source_lang = "en"
        config.translation.target_lang = "zh"

        migrate_runtime_defaults(config, preserve_existing_audio_tuning=False)
        sync_language_flow(config)
        apply_language_runtime_policy(config)

        self.assertEqual(config.whisper.language, "auto")
        self.assertEqual(config.whisper.active_model_size, "base")
        self.assertFalse(config.whisper.pure_english_environment)
        self.assertEqual(config.whisper.device, "cpu")
        self.assertEqual(config.whisper.cpu_threads, 2)

    def test_fast_mode_normal_asr_impact_keeps_two_cpu_threads(self):
        config = default_app_config()
        config.audio.latency_mode = LATENCY_MODE_FAST
        config.whisper.asr_impact_mode = "normal"

        migrate_runtime_defaults(config, preserve_existing_audio_tuning=False)
        sync_language_flow(config)
        apply_language_runtime_policy(config)

        self.assertEqual(config.whisper.asr_impact_mode, "normal")
        self.assertEqual(config.whisper.active_model_size, "base")
        self.assertEqual(config.whisper.cpu_threads, 2)

    def test_fast_mode_ultra_low_asr_impact_uses_tiny_with_user_threads(self):
        config = default_app_config()
        config.audio.latency_mode = LATENCY_MODE_FAST
        config.whisper.asr_impact_mode = "ultra-low"
        config.whisper.cpu_threads = 3

        migrate_runtime_defaults(config, preserve_existing_audio_tuning=False)
        sync_language_flow(config)
        apply_language_runtime_policy(config)

        self.assertEqual(config.whisper.asr_impact_mode, "ultra_low")
        self.assertEqual(config.whisper.active_model_size, "tiny")
        self.assertEqual(config.whisper.cpu_threads, 3)

    def test_fast_pure_english_ultra_low_asr_impact_uses_tiny_en(self):
        config = default_app_config()
        config.audio.latency_mode = LATENCY_MODE_FAST
        config.translation.source_lang = "en"
        config.translation.target_lang = "zh"
        config.whisper.pure_english_environment = True
        config.whisper.asr_impact_mode = "ultra_low"
        config.whisper.cpu_threads = 1

        migrate_runtime_defaults(config, preserve_existing_audio_tuning=False)
        sync_language_flow(config)
        apply_language_runtime_policy(config)

        self.assertEqual(config.whisper.language, "en")
        self.assertEqual(config.whisper.active_model_size, "tiny.en")
        self.assertEqual(config.whisper.cpu_threads, 1)

    def test_english_to_chinese_uses_auto_language_without_specialized_model(self):
        config = default_app_config()
        config.audio.latency_mode = LATENCY_MODE_BALANCED
        config.translation.source_lang = "en"
        config.translation.target_lang = "zh"
        config.whisper.enable_english_model = True

        source, target = sync_language_flow(config)
        migrate_runtime_defaults(config, preserve_existing_audio_tuning=False)
        source, target = sync_language_flow(config)
        apply_language_runtime_policy(config)

        self.assertEqual((source, target), ("en", "zh"))
        self.assertEqual(config.whisper.language, "auto")
        self.assertFalse(config.whisper.pure_english_environment)
        self.assertFalse(config.whisper.enable_english_model)
        self.assertEqual(config.whisper.active_model_size, "")
        self.assertEqual(config.audio.speech_idle_timeout_ms, 400)
        self.assertEqual(config.audio.max_speech_seconds, 4.0)

    def test_pure_english_environment_uses_english_specialized_model(self):
        config = default_app_config()
        config.audio.latency_mode = LATENCY_MODE_BALANCED
        config.translation.source_lang = "en"
        config.translation.target_lang = "zh"
        config.whisper.pure_english_environment = True

        source, target = sync_language_flow(config)
        migrate_runtime_defaults(config, preserve_existing_audio_tuning=False)
        source, target = sync_language_flow(config)
        apply_language_runtime_policy(config)

        self.assertEqual((source, target), ("en", "zh"))
        self.assertEqual(config.whisper.language, "en")
        self.assertEqual(config.whisper.active_model_size, "small.en")
        self.assertEqual(config.audio.speech_idle_timeout_ms, 400)

    def test_fast_english_to_chinese_uses_fast_english_model(self):
        config = default_app_config()
        config.audio.latency_mode = LATENCY_MODE_FAST
        config.translation.source_lang = "en"
        config.translation.target_lang = "zh"
        config.whisper.pure_english_environment = True
        config.whisper.fast_english_model_size = "base.en"

        migrate_runtime_defaults(config, preserve_existing_audio_tuning=False)
        sync_language_flow(config)
        apply_language_runtime_policy(config)

        self.assertEqual(config.whisper.active_model_size, "base.en")
        self.assertEqual(config.audio.max_speech_seconds, 2.5)

    def test_chinese_to_english_keeps_multilingual_model(self):
        config = default_app_config()
        config.audio.latency_mode = LATENCY_MODE_FAST
        config.translation.source_lang = "zh"
        config.translation.target_lang = "en"
        config.whisper.fast_model_size = "base"

        migrate_runtime_defaults(config, preserve_existing_audio_tuning=False)
        sync_language_flow(config)
        apply_language_runtime_policy(config)

        self.assertEqual(config.whisper.language, "zh")
        self.assertEqual(config.whisper.active_model_size, "base")

    def test_language_flow_and_vad_limit_sync(self):
        config = default_app_config()
        config.translation.source_lang = "en"
        config.translation.target_lang = "en"
        config.audio.max_speech_seconds = 4.5

        source, target = sync_language_flow(config)
        sync_whisper_vad_limit(config)

        self.assertEqual((source, target), ("en", "zh"))
        self.assertEqual(config.whisper.language, "auto")
        self.assertEqual(config.whisper.vad_parameters["max_speech_duration_s"], 4.5)

    def test_pure_english_environment_forces_english_language(self):
        config = default_app_config()
        config.translation.source_lang = "en"
        config.translation.target_lang = "zh"
        config.whisper.pure_english_environment = True

        source, target = sync_language_flow(config)

        self.assertEqual((source, target), ("en", "zh"))
        self.assertEqual(config.whisper.language, "en")

    def test_old_fast_profile_threads_migrate_and_manual_values_survive_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            settings = directory / "user_settings.json"
            settings.write_text(json.dumps({
                "audio": {"latency_mode": "fast"},
                "whisper": {"cpu_threads": 1, "auto_cpu_threads": False, "asr_impact_mode": "low"},
            }), encoding="utf-8")
            config = load_config(runtime_dir=directory)
            self.assertEqual(config.whisper.cpu_threads, 2)
            for count in (1, 2, 3, 4):
                config.whisper.cpu_threads = count
                self.assertTrue(save_user_settings(config, directory))
                config = load_config(runtime_dir=directory)
                self.assertEqual(config.whisper.cpu_threads, count)

    def test_legacy_manual_threads_and_out_of_range_values(self):
        for raw, mode, automatic, expected in ((1, "balanced", False, 1), (3, "fast", False, 3),
                (8, "accurate", False, 4), (-3, "balanced", False, 1), ("bad", "fast", False, 2),
                (4, "balanced", True, 2)):
            with self.subTest(raw=raw, mode=mode), tempfile.TemporaryDirectory() as tmp:
                directory = Path(tmp)
                (directory / "user_settings.json").write_text(json.dumps({
                    "audio": {"latency_mode": mode}, "whisper": {"cpu_threads": raw, "auto_cpu_threads": automatic},
                }), encoding="utf-8")
                self.assertEqual(load_config(runtime_dir=directory).whisper.cpu_threads, expected)

    def test_serialize_user_settings_preserves_expected_sections(self):
        data = serialize_user_settings(default_app_config())

        self.assertEqual(
            set(data.keys()),
            {"app", "audio", "overlay", "hotkeys", "whisper", "translation", "debug", "update"},
        )


if __name__ == "__main__":
    unittest.main()

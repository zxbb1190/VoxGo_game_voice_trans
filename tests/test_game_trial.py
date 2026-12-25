"""Game profiles must be explicit, reversible and isolated from other routes."""

from dataclasses import replace
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtWidgets import QApplication

from voxgo.asr.whisper_engine import SpeechRecognizer, TranscriptionResult
from voxgo.audio.capture import SystemAudioCapture
from voxgo.config.loader import load_config, serialize_user_settings
from voxgo.config.manager import RuntimeSettings
from voxgo.game.profiles import selected
from voxgo.game.transcript import adjust
from voxgo.translation.base import TranslationRequest
from voxgo.translation.local import LocalTranslationProvider
from voxgo.ui.config_models import HotkeyConfig, OverlayConfig
from voxgo.ui.settings_dialog import SettingsDialog

ROOT = Path(__file__).resolve().parents[1]


def config():
    c = load_config(str(ROOT / "config.example.json"))
    c.translation.provider = "local"
    c.translation.game_scene = "LoL"
    return c


class GameTrial(unittest.TestCase):
    def test_trial_checks_model_updates_by_default_and_respects_opt_out(self):
        from scripts.build_game_trial import configure_trial

        self.qt = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as td:
            root = Path(td)
            bundled = root / "_internal" / "config.json"
            bundled.parent.mkdir()
            bundled.write_bytes((ROOT / "config.example.json").read_bytes())
            configure_trial(bundled)

            for saved, expected in (
                (None, True),
                ('{"whisper":{"fast_model_size":"base"}}', True),
                ('{"whisper":{"check_asr_updates":false}}', False),
            ):
                with self.subTest(saved=saved):
                    if saved is not None:
                        (root / "user_settings.json").write_text(saved, encoding="utf8")
                    c = load_config(str(bundled), root)
                    self.assertFalse(c.update.enabled)
                    self.assertIs(c.whisper.check_asr_updates, expected)
                    d = SettingsDialog(OverlayConfig(), HotkeyConfig(), whisper_config=c.whisper)
                    self.addCleanup(d.deleteLater)
                    self.assertEqual(d.asr_updates.auto.isChecked(), expected)
                    self.assertEqual(d.asr_updates.idle.isEnabled(), expected)

    def test_frozen_config_falls_back_to_bundle_without_overriding_portable_settings(self):
        from voxgo.app import _default_config_path

        with TemporaryDirectory() as td:
            root = Path(td)
            internal = root / "_internal"
            internal.mkdir()
            default = internal / "config.json"
            default.write_text('{"update":{"enabled":false}}', encoding="utf8")
            with (patch("voxgo.app.PROJECT_ROOT", root),
                  patch("sys.frozen", True, create=True),
                  patch("sys._MEIPASS", str(internal), create=True)):
                self.assertEqual(_default_config_path(), default)
                self.assertFalse(load_config(str(_default_config_path())).update.enabled)
                custom = root / "config.json"
                custom.write_text("{}", encoding="utf8")
                self.assertEqual(_default_config_path(), custom)

    def test_general_and_incompatible_routes(self):
        c = config()
        game = RuntimeSettings.capture(c)
        self.assertEqual(game.speech.audio.game_scene, "LoL")
        self.assertEqual(game.speech.whisper.game_scene, "LoL")
        self.assertEqual(game.speech.whisper.active_model_size, "base")
        self.assertEqual(game.speech.whisper.compute_type, "int8")
        self.assertFalse(hasattr(game.speech.whisper, "use_game_model"))
        self.assertFalse(hasattr(c.translation, "use_game_model"))
        for kwargs in (
            dict(source_lang="zh", target_lang="en"),
            dict(provider="google"),
            dict(provider="openai_compatible"),
            dict(game_scene="general"),
            dict(game_scene="other"),
            dict(local_model="other"),
        ):
            t = replace(c.translation, **kwargs)
            self.assertEqual(selected(t), "general")
            self.assertEqual(
                RuntimeSettings.capture(
                    replace(c, translation=t)
                ).speech.whisper.game_scene,
                "general",
            )
        c.whisper.pure_english_environment = True
        self.assertEqual(
            RuntimeSettings.capture(c).speech.whisper.game_scene, "general"
        )

    def test_ui_roundtrip(self):
        self.qt = qt = QApplication.instance() or QApplication([])
        c = config()
        d = SettingsDialog(
            OverlayConfig(),
            HotkeyConfig(),
            translation_config=c.translation,
            app_config=c.app,
        )
        self.addCleanup(d.deleteLater)
        self.assertEqual(d.game_scene_combo.currentData(), "LoL")
        self.assertFalse(hasattr(d, "game_model_check"))
        self.assertNotIn("下载", d.game_hint.text())
        d.game_scene_combo.setCurrentIndex(d.game_scene_combo.findData("fps"))
        qt.processEvents()
        c.translation = d.translation_config
        settings = serialize_user_settings(c)
        with TemporaryDirectory() as tmp:
            import json

            p = Path(tmp) / "user_settings.json"
            self.assertNotIn("use_game_model", settings["translation"])
            settings["translation"]["use_game_model"] = True
            settings["whisper"]["use_game_model"] = True
            p.write_text(json.dumps(settings), encoding="utf8")
            c2 = load_config(str(ROOT / "config.example.json"), Path(tmp))
            self.assertEqual(c2.translation.game_scene, "fps")
            self.assertEqual(RuntimeSettings.capture(c2).speech.whisper.game_scene, "fps")
            self.assertNotIn("use_game_model", json.dumps(serialize_user_settings(c2)))
        d.game_scene_combo.setCurrentIndex(0)
        self.assertEqual(d.game_scene_combo.currentData(), "general")
        self.assertEqual(d.game_scene_combo.currentText(), "通用")
        d.provider_combo.setCurrentIndex(d.provider_combo.findData("google"))
        self.assertTrue(d.game_scene_combo.isHidden())

    def test_single_pass_and_ordinary_guard(self):
        for game, text, expected in [
            ("LoL", "I'm rotating mid.", "我转去中路"),
            ("Apex", "I need shield cells", "需要小电"),
            ("Valorant", "No footsteps B", "B点没脚步声"),
            ("Dota2", "We can't buy back", "不能买活"),
        ]:
            t = replace(config().translation, game_scene=game)
            provider = LocalTranslationProvider(t)
            with patch.object(provider, "_opus", return_value="ordinary") as opus:
                self.assertIn(
                    expected,
                    provider._translate_sync(TranslationRequest(text, "en", "zh")),
                )
                opus.assert_not_called()
                for request in [
                    TranslationRequest("Push the shopping cart", "en", "zh"),
                    TranslationRequest("我想买东西", "zh", "en"),
                ]:
                    self.assertEqual(provider._translate_sync(request), "ordinary")
                self.assertEqual(opus.call_count, 2)

    def test_scene_change_reuses_native_base_without_update_service(self):
        w = RuntimeSettings.capture(config()).speech.whisper
        with (TemporaryDirectory() as td,
              patch.object(SpeechRecognizer, "_ensure_model_downloaded") as ensure,
              patch("voxgo.asr.whisper_engine.WhisperModel", return_value=SimpleNamespace()) as native):
            w.model_dir = td
            r = SpeechRecognizer(w)
            r.initialize()
            for scene in ("general", "Valorant", "LoL"):
                r.request_config(replace(w, game_scene=scene))
                self.assertTrue(r.prepare_pending_config())
                self.assertEqual(r.config.game_scene, scene)
            ensure.assert_called_once()
            native.assert_called_once()
            self.assertEqual(native.call_args.args[0], "base")

    def test_cut_metadata_and_flush(self):
        for rate in (16000, 44100, 48000):
            c = config()
            c.audio.sample_rate = rate
            a = SystemAudioCapture(
                RuntimeSettings.capture(c).speech.audio, initialize_portaudio=False
            )
            segment = []
            a.set_speech_callback(segment.append)
            wav = (
                (np.sin(np.arange(round(rate * 0.12)) * 2 * np.pi * 330 / rate) * 6000)
                .astype("<i2")
                .tobytes()
            )
            with patch.object(a, "_is_vad_speech", return_value=(True, 1.0)):
                for i in range(26):
                    a._enqueue_audio_block(wav)
                    a.process_audio()
            self.assertTrue(segment)
            self.assertTrue(all(x.game_window and not x.partial for x in segment))
            old = a._game_cut.session
            a.clear_pending_audio()
            self.assertIsNot(a._game_cut.session, old)

    def test_join_requires_adjacent_audio_same_revision(self):
        session = object()

        def step(text, previous, sequence, revision=1):
            item = SimpleNamespace(
                segment=SimpleNamespace(game_window=(session, sequence, 100)),
                whisper_config_snapshot=SimpleNamespace(game_scene="Valorant"),
                language_revision=revision,
            )
            return adjust(
                TranscriptionResult(text, avg_logprob=-0.3), item, previous, sequence
            )

        _, previous = step("We can't move", None, 1)
        self.assertIn(
            "can't", step("move until they leave.", previous, 2)[0].text.lower()
        )
        for index, revision in ((2, 2), (3, 1)):
            self.assertNotIn(
                "can't",
                step("move until they leave.", previous, index, revision)[
                    0
                ].text.lower(),
            )

"""CPU ASR release contract. No network calls, user caches or live signing key."""
import base64
from dataclasses import replace
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtWidgets import QApplication, QWidget
from scripts.asr_catalog import describe, sign, verify_mirrors
from voxgo.app import VoxGoApp
from voxgo.asr import model_catalog as catalog
from voxgo.asr.model_updates import BaseUpdates
from voxgo.asr.whisper_engine import SpeechRecognizer, WhisperConfig
from voxgo.config.loader import load_config, serialize_user_settings
from voxgo.ui.config_models import HotkeyConfig, OverlayConfig
from voxgo.ui.settings_dialog import SettingsDialog
from voxgo.update.patches import encoded


class Updates(unittest.TestCase):
    def test_sign_pinned_asr_does_not_activate_updates(self):
        from scripts.sign_pinned_asr import preflight_index
        envelope = preflight_index(self.key, self.pub)
        release = catalog.verify(envelope, "general", self.pub)
        pin = catalog.pinned_general()
        self.assertEqual((release.files, release.mirrors, release.version, release.rollout),
                         (pin.files, pin.mirrors, pin.version, 0))
        with self.assertRaises(InvalidSignature):
            preflight_index(self.key)

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.cache = self.root / ".models"
        self.cache.mkdir()
        self.key = Ed25519PrivateKey.generate()
        self.pub = base64.b64encode(self.key.public_key().public_bytes_raw()).decode()
        self.wake = threading.Event()
        self.cfg = WhisperConfig(active_model_size="base", game_scene="fps", source_language="en",
                                 model_dir=str(self.cache))
        self.calls = []
        self.files = {}
        self.index = {}
        for role in catalog.FILES:
            self.publish(role)
        self.start_patch("voxgo.asr.model_catalog.fetch", side_effect=self.fetch)
        self.updates = self.service()

    def start_patch(self, *args, **kwargs):
        p = patch(*args, **kwargs)
        self.addCleanup(p.stop)
        return p.start()

    def service(self):
        updates = BaseUpdates(self.cache, self.wake.set, self.pub)
        updates.inventory_known = True
        updates.configure(self.cfg, True)
        self.addCleanup(updates.close)
        return updates

    def publish(self, role, version="1.0.0", **changes):
        path = self.root / role
        path.mkdir(exist_ok=True)
        for name in catalog.FILES[role]:
            data = (role + name + version).encode()
            self.files[f"{role}/{name}"] = data
            (path / name).write_bytes(data)
        mirrors = {s: {"repo": f"owner/{s}", "revision": "v" + version} for s in catalog.SOURCES}
        info = describe(path, role, version, mirrors)
        info.update(changes)
        self.index[role] = sign(info, self.key)
        return info

    def fetch(self, url, timeout):
        self.calls.append(url)
        if url.startswith(catalog.INDEX_ROOT):
            return io.BytesIO(encoded(self.index[Path(url).stem]))
        return io.BytesIO(self.files["/".join(url.split("/")[-2:])])

    def wait(self, updates=None):
        updates = updates or self.updates
        deadline = time.monotonic() + 3
        while updates.jobs and time.monotonic() < deadline:
            time.sleep(.005)
        self.assertFalse(updates.jobs)

    def install(self, role="general"):
        self.assertTrue(self.updates.request(role, manual=True))
        self.wait()
        return next(self.updates.candidates(role), None)

    def test_only_general_can_be_requested_even_with_obsolete_cache(self):
        self.assertEqual(set(catalog.FILES), {"general"})
        for path in (self.root / "game-base", self.cache / "voxgo-asr/game"):
            path.mkdir(parents=True)
            (path / "state.json").write_text("{}", encoding="utf8")
        self.assertFalse(self.updates.request("game", initial=True))
        self.assertFalse(self.updates.request("game", manual=True))
        with self.assertRaises(ValueError):
            catalog.latest("game")
        release = catalog.pinned_general()
        self.assertEqual(release.size, 77769645)
        self.assertEqual(set(release.files), set(catalog.FILES["general"]))
        with self.assertRaises(ValueError):
            catalog.verify(release.envelope, "general")
        self.assertFalse(self.calls)

    def test_fresh_install_and_repair_use_pinned_general_without_a_live_feed(self):
        signed = catalog.verify(self.index["general"], "general", self.pub)
        pinned = replace(signed, envelope=catalog.pinned_general().envelope)
        with patch.object(catalog, "pinned_general", return_value=pinned):
            self.assertTrue(self.updates.request("general", initial=True))
            first = next(self.updates.candidates("general"))
            self.assertEqual(first.identity, pinned.identity)
            self.assertFalse(self.updates.reload.is_set())
            self.assertFalse(self.updates.request("general", initial=True))
            (first.path / "model.bin").write_bytes(b"damaged")
            # A restart rebuilds the service and its in-memory rate limit.
            self.updates.close()
            self.updates = self.service()
            self.assertEqual(list(self.updates.candidates("general")), [])
            self.assertTrue(self.updates.request("general", initial=True))
            repaired = next(self.updates.candidates("general"))
            self.assertEqual(repaired.identity, pinned.identity)
            self.assertFalse(self.updates.reload.is_set())
        self.assertEqual(len(self.calls), 8)
        self.assertTrue(all("/general/" in url for url in self.calls))

    def test_fresh_double_failure_cannot_fetch_other_models(self):
        r = SpeechRecognizer(self.cfg, model_ready_callback=self.wake.set)
        r.model_updates = self.service()
        with (patch.object(r, "_use_local_huggingface_snapshot", return_value=False),
              patch.object(r, "_ensure_model_downloaded") as stock,
              patch.object(catalog, "fetch", side_effect=OSError("offline")) as fetch,
              patch("voxgo.asr.whisper_engine.WhisperModel") as native):
            with self.assertRaisesRegex(RuntimeError, "Base INT8"):
                r.initialize()
            self.assertEqual(fetch.call_count, 2)
            self.assertTrue(all("/general/" in call.args[0] for call in fetch.call_args_list))
            stock.assert_not_called()
            native.assert_not_called()

    def test_managed_control_panel_requests_only_general(self):
        self.qt = QApplication.instance() or QApplication([])
        parent = QWidget()
        parent.asr_updates = lambda: self.updates
        d = SettingsDialog(OverlayConfig(), HotkeyConfig(), parent=parent)
        self.addCleanup(parent.deleteLater)
        self.addCleanup(d.deleteLater)
        panel = d.asr_updates
        self.assertFalse(hasattr(panel, "undo"))
        self.assertEqual(panel.status.text(), "通用")
        with patch.object(self.updates, "request") as request:
            panel.check.click()
            request.assert_called_once_with("general", manual=True)

    def test_fresh_general_first_use_is_independent_of_scene_and_auto_checks(self):
        signed = catalog.verify(self.index["general"], "general", self.pub)
        pinned = replace(signed, envelope=catalog.pinned_general().envelope)
        (self.root / "game-base").mkdir()
        retired = self.cache / "voxgo-asr/game"
        retired.mkdir(parents=True)
        (retired / "state.json").write_text("obsolete", encoding="utf8")
        r = SpeechRecognizer(replace(self.cfg, check_asr_updates=False), model_ready_callback=self.wake.set)
        r.model_updates = self.service()
        with (patch.object(r, "_use_local_huggingface_snapshot", return_value=False),
              patch.object(catalog, "pinned_general", return_value=pinned),
              patch("voxgo.asr.whisper_engine.WhisperModel", return_value=object()) as native):
            r.initialize()
            for scene in ("general", "moba", "fps"):
                r.request_config(replace(r.config, game_scene=scene))
                r.prepare_pending_config()
                r.model_updates.check_due()
            native.assert_called_once()
            self.assertEqual(r._managed.role, "general")
            self.assertEqual(r.runtime_device, "cpu")
            self.assertEqual(native.call_args.kwargs["compute_type"], "int8")
        self.assertEqual(len(self.calls), 4)
        self.assertTrue(all("/general/" in url for url in self.calls))
        self.assertEqual((retired / "state.json").read_text("utf8"), "obsolete")

    def test_pin_signature_scope_size_and_version(self):
        verify = lambda: catalog.verify(self.index["general"], "general", self.pub)
        self.assertEqual(verify().version, "1.0.0")
        with self.assertRaises(InvalidSignature):
            catalog.verify(self.index["general"], "general")
        with self.assertRaises(ValueError):
            catalog.verify(self.index["general"], "game", self.pub)
        for bad in (dict(min_client="99.0.0"), dict(rollout=101), dict(role_id="x", schema=2),
                    dict(files={}), dict(format="ggml")):
            self.publish("general", **bad)
            with self.assertRaises(ValueError):
                verify()
        for invalid in ("main", "../game", "/tmp", "v#1"):
            info = self.publish("general")
            info["mirrors"]["huggingface"]["revision"] = invalid
            self.index["general"] = sign(info, self.key)
            with self.assertRaises(ValueError):
                verify()
        info = self.publish("general")
        info["files"]["model.bin"]["size"] = catalog.MAX_SIZE
        self.index["general"] = sign(info, self.key)
        with self.assertRaises(ValueError):
            verify()

    def test_corrupt_primary_and_secondary_selection(self):
        def bad_first(url, timeout):
            value = self.fetch(url, timeout)
            return io.BytesIO(b"wrong") if "modelscope.cn" in url and url.endswith("model.bin") else value
        with patch.object(catalog, "fetch", side_effect=bad_first):
            candidate = self.install()
        self.assertEqual(candidate.version, "1.0.0")
        self.assertIn("huggingface.co", self.calls[-1])
        self.assertTrue((candidate.path / "vocabulary.txt").is_file())
        self.assertFalse(list(candidate.path.parent.glob(".stage-*")))
        self.assertTrue(self.wake.is_set())
        self.assertTrue(self.updates.reload.is_set())
        self.assertEqual(self.updates.snapshot("general")[1][0], "ready")

    def test_publisher_verifies_each_origin_without_masking_failure(self):
        release = catalog.verify(self.index["general"], "general", self.pub)
        verify_mirrors(release)
        self.assertEqual(len(self.calls), 8)
        with patch.object(catalog, "fetch", side_effect=OSError("offline")) as request:
            with self.assertRaises(OSError):
                verify_mirrors(release)
            self.assertEqual(request.call_count, 1)

    def test_hf_first_custom_https_and_untrusted_paths(self):
        release = catalog.verify(self.index["general"], "general", self.pub)
        urls = list(release.urls("huggingface"))
        self.assertEqual(urls[0][0], "huggingface")
        self.assertEqual(urls[1][0], "modelscope")
        self.assertEqual(list(release.urls("custom_hf_endpoint", "http://insecure.invalid")), urls)
        self.assertTrue(next(release.urls("custom_hf_endpoint", "https://mirror.example/hf"))[1]
                        .startswith("https://mirror.example/hf/owner/huggingface/resolve/v1.0.0/general/"))
        release = self.install("general")
        self.assertTrue((release.path / "vocabulary.txt").exists())
        state = self.updates._state("general")
        state["copies"][0]["dir"] = "../outside"
        self.updates._save("general", state)
        self.assertFalse(list(self.updates.candidates("general")))

    def test_bad_update_both_sources_cannot_damage_installed_copy(self):
        original = self.install()
        self.publish("general", "1.1.0")
        for bad in (b"", b"x" * 1024):
            self.files["general/model.bin"] = bad
            self.assertEqual(self.install(), original)
            self.assertEqual(self.updates.status["general"][0], "error")
        self.index["general"]["signature"] = "AAAA"
        self.assertEqual(self.install(), original)
        self.assertEqual(len(list(original.path.parent.glob("files-*"))), 1)

    def test_previous_persists_after_rollback_and_replay_is_ignored(self):
        first = self.install()
        self.updates.activated(first)
        self.publish("general", "2.0.0")
        second = self.install()
        self.updates.activated(second)
        self.updates.reject(second)
        fresh = self.service()
        self.assertEqual(next(fresh.candidates("general")), first)
        fresh.request("general")
        self.wait(fresh)
        self.assertEqual(fresh.status["general"][0], "fallback")
        self.publish("general", "1.0.1")
        self.assertEqual(self.install(), first)
        self.assertEqual(self.updates.status["general"][0], "error")
        self.assertEqual(self.updates._state("general")["highest"], "2.0.0")

    def test_corrupt_cached_model_offline_uses_previous(self):
        a = self.install()
        self.publish("general", "1.0.1")
        b = self.install()
        (b.path / "model.bin").write_bytes(b"bad")
        self.assertEqual(list(self.updates.candidates("general")), [a])
        self.assertEqual(self.install().version, "1.0.1")

    def test_only_two_verified_releases_retained_and_no_user_cache_touched(self):
        first = self.install()
        custom = first.path.parent / "files-userdata"
        custom.mkdir()
        self.publish("general", "1.1.0")
        second = self.install()
        self.publish("general", "1.2.0")
        third = self.install()
        self.assertEqual(list(self.updates.candidates("general")), [third, second])
        self.assertFalse(first.path.exists())
        self.assertTrue(custom.exists())

    def test_rejected_model_falls_back_to_previous_general(self):
        first = self.install()
        self.publish("general", "1.1.0")
        self.install()
        r = SpeechRecognizer(self.cfg, model_ready_callback=self.wake.set)
        r.model_updates = self.service()
        with (patch.object(r, "_use_local_huggingface_snapshot", return_value=False),
              patch.object(r, "_ensure_model_downloaded") as stock,
              patch("voxgo.asr.whisper_engine.WhisperModel", side_effect=[ValueError(), object()]) as native):
            r.initialize()
            self.wait(r.model_updates)
        stock.assert_not_called()
        self.assertEqual(native.call_args.args[0], str(first.path))
        self.assertEqual(list(r.model_updates.candidates("general")), [first])

    def test_newer_release_can_recover_after_quarantine(self):
        first = self.install()
        self.updates.reject(first)
        self.publish("general", "1.1.0")
        newer = self.install()
        self.assertEqual(newer.version, "1.1.0")
        self.assertFalse(first.path.exists())

    def test_rollout_and_settings_prevent_unwanted_download(self):
        self.publish("general", rollout=0)
        self.assertIsNone(self.install())
        self.assertEqual(self.updates.status["general"][0], "deferred")
        self.publish("general")
        self.updates.configure(replace(self.cfg, check_asr_updates=False), True)
        self.assertFalse(self.updates.request("general"))
        s = self.service()
        s.configure(replace(self.cfg, download_asr_updates=False), True)
        self.assertTrue(s.request("general"))
        self.wait(s)
        self.assertEqual(s.status["general"][0], "available")
        self.assertTrue(all(u.startswith(catalog.INDEX_ROOT) for u in self.calls))
        s.configure(self.cfg, False)
        self.assertFalse(s.request("general", manual=True))
        s.configure(replace(self.cfg, local_files_only=True), True)
        self.assertFalse(s.request("general", initial=True))

    def test_deduplicates_and_cancels_when_cpu_base_disabled(self):
        started = threading.Event()
        release = threading.Event()

        def slow(url, timeout):
            if url.endswith("model.bin"):
                started.set()
                release.wait(2)
            return self.fetch(url, timeout)
        with patch.object(catalog, "fetch", side_effect=slow):
            self.assertTrue(self.updates.request("general", manual=True))
            self.assertTrue(started.wait(1))
            self.assertFalse(self.updates.request("general", manual=True))
            self.updates.configure(self.cfg, False)
            release.set()
            self.wait()
        self.assertFalse(list(self.updates.candidates("general")))
        self.assertFalse(self.wake.is_set())
        self.assertEqual(self.updates.status["general"][0], "paused")

    def test_auto_update_waits_for_idle(self):
        self.updates.last_speech = time.monotonic()
        self.assertTrue(self.updates.request("general"))
        deadline = time.monotonic() + 1
        while self.updates.status.get("general", ("",))[0] != "waiting" and time.monotonic() < deadline:
            time.sleep(.005)
        self.assertEqual(self.updates.status["general"][0], "waiting")
        self.assertEqual(len(self.calls), 1)
        self.updates.last_speech = 0
        self.wait()
        self.assertTrue(self.wake.is_set())

    def test_periodic_checks_are_rate_limited_and_respect_ineligible_route(self):
        current = self.install()
        self.updates.activated(current)
        self.calls.clear()
        self.updates.check_due()
        self.assertFalse(self.calls)
        self.updates.checked.clear()
        self.updates.configure(self.cfg, False)
        self.updates.check_due()
        self.assertFalse(self.calls)
        self.updates.configure(self.cfg, True)
        self.updates.check_due()
        self.wait()
        self.assertEqual(self.calls, [catalog.INDEX_ROOT + "/general.json"])
        self.updates.check_due()
        self.assertFalse(self.updates.jobs)

    def test_old_hf_cache_works_in_game_scenes_without_network(self):
        r = SpeechRecognizer(self.cfg, model_ready_callback=self.wake.set)
        with (patch("huggingface_hub.snapshot_download", return_value=str(self.root / "general")),
              patch("voxgo.asr.whisper_engine.WhisperModel") as model):
            r.initialize()
        self.assertEqual(model.call_args.args[0], str(self.root / "general"))
        self.assertTrue(r.model_updates.legacy)
        self.assertFalse(r.model_updates.request("general", manual=True))
        self.assertFalse(self.calls)

    def test_app_startup_and_settings_transition_enqueue_activation(self):
        app = VoxGoApp.__new__(VoxGoApp)
        app.config = load_config(str(Path(__file__).resolve().parents[1] / "config.example.json"))
        app.config.translation.provider = "local"
        app.config.translation.game_scene = "general"
        app.config.whisper.model_dir = str(self.cache)
        app._translation = Mock()
        app._speech_pipeline = Mock()
        app._startup_signals = Mock()
        app._overlay = None
        app._notify_user = Mock()
        app._write_crash_report = Mock()
        app._session = SimpleNamespace(stopping=False)
        with (patch("huggingface_hub.snapshot_download", return_value=str(self.root / "general")),
              patch("voxgo.asr.whisper_engine.WhisperModel", return_value=object()),
              patch("voxgo.app.apply_game_friendly_thread_priority")):
            app._initialize_backend_services()
            app._startup_signals.backend_ready.emit.assert_called_once()
            self.assertFalse(self.calls)
            r = app._speech_recognizer
            r.model_updates.key = self.pub
            app.config.translation.game_scene = "LoL"
            app._queue_recognizer_config()
            r.prepare_pending_config()
            self.wait(r.model_updates)
            app._speech_pipeline.request_model_preparation.assert_called_once()
            self.assertEqual(r.config.game_scene, "LoL")
            self.assertTrue(r.model_updates.legacy)
            self.assertFalse(self.calls)
            r.model_updates.close()

    def test_legacy_modelscope_precedes_cached_managed_model(self):
        self.install()
        self.calls.clear()
        old = self.cache / "modelscope/Systran/faster-whisper-base"
        old.mkdir(parents=True)
        for name in catalog.FILES["general"]:
            (old / name).write_bytes(b"old")
        r = SpeechRecognizer(self.cfg, model_ready_callback=self.wake.set)
        r.model_updates = self.service()
        with (patch.object(r, "_use_local_huggingface_snapshot", return_value=False),
              patch("voxgo.asr.whisper_engine.WhisperModel", return_value=object()) as native):
            r.initialize()
            self.assertTrue(r.model_updates.legacy)
            self.assertFalse(r.model_updates.request("general", manual=True))
            self.assertEqual(native.call_args.args[0], str(old))
            self.assertFalse(self.calls)

    def test_settings_persist_and_panel_has_no_stock_switch(self):
        self.qt = QApplication.instance() or QApplication([])
        parent = QWidget()
        parent.asr_updates = lambda: self.updates
        self.updates.legacy = True
        self.updates.configure(self.cfg, True)
        d = SettingsDialog(OverlayConfig(), HotkeyConfig(), parent=parent)
        panel = d.asr_updates
        self.assertTrue(panel.check.isHidden())
        self.assertFalse(hasattr(panel, "undo"))
        panel.auto.setChecked(False)
        self.assertFalse(panel.idle.isEnabled())
        c = load_config(str(Path(__file__).resolve().parents[1] / "config.example.json"))
        c.whisper.check_asr_updates = d.whisper_config.check_asr_updates
        (self.root / "user_settings.json").write_text(json.dumps(serialize_user_settings(c)), encoding="utf8")
        loaded = load_config(str(Path(__file__).resolve().parents[1] / "config.example.json"), self.root)
        self.assertFalse(loaded.whisper.check_asr_updates)
        self.assertTrue(loaded.whisper.download_asr_updates)
        d.deleteLater()
        parent.deleteLater()

"""Acceptance contracts for the 0.6.3 polish pass, using no network or OS hotkeys."""
import os
import threading
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QTabWidget

from voxgo.audio.runtime import AudioRuntime
from voxgo.audio.process_loopback import ProcessUnavailable
from voxgo.config.loader import default_app_config, serialize_user_settings, apply_section_data
from voxgo.runtime.work_items import VisibleSubtitleLatency
from voxgo.translation.base import TranslationConfig, local_phrase_cache_lookup
from voxgo.translation.glossary import game_phrase, preprocess
from voxgo.ui.overlay_window import GameOverlay
from voxgo.ui.translation_status import failure_hint


class HistoryAndStatusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def setUp(self):
        self.stats = {}
        self.overlay = GameOverlay(get_last_latency_summary=lambda: self.stats)
        self.overlay.show()
        self.qt.processEvents()

    def tearDown(self):
        w = self.overlay
        if w._settings_dialog:
            w._settings_dialog.close()
        w._allow_close = True
        w.close()
        w.deleteLater()
        self.qt.processEvents()

    def send(self, index, error=''):
        self.overlay.add_translation_with_id(str(index), f'Original {index}', '...')
        self.overlay.update_translation(str(index), error or f'Translation {index}', not error)
        self.qt.processEvents()

    def test_hotkey_roundtrip_and_disable(self):
        cfg = default_app_config()
        for value in ('ctrl+shift+r', ''):
            cfg.hotkeys.hold_history = value
            restored = default_app_config()
            apply_section_data(restored, serialize_user_settings(cfg), ['hotkeys'])
            self.assertEqual(restored.hotkeys.hold_history, value)

    def test_locked_review_snapshots_while_live_results_continue_in_both_modes(self):
        w, history = self.overlay, self.overlay._history
        for mode in ('classic', 'cinema'):
            w.set_display_mode(mode)
            w.config.locked = True
            w.clear_history()
            for i in range(10):
                self.send(i)
            self.assertEqual(len(history._items), 8)
            with patch('voxgo.ui.subtitle_history.keyboard.is_pressed', return_value=True) as pressed:
                w._signals.hold_history.emit('ctrl+alt+h')
                self.assertTrue(history.isVisible())
                self.assertTrue(history.windowFlags() & Qt.WindowDoesNotAcceptFocus)
                self.assertTrue(history.windowFlags() & Qt.WindowTransparentForInput)
                visible = [r[2].text() for r in history._rows if r[0].isVisible()]
                self.assertEqual(visible[-1], 'Translation 9')
                self.send(10)
                w._signals.hold_history.emit('ctrl+alt+h')
                self.assertEqual(visible, [r[2].text() for r in history._rows if r[0].isVisible()])
                pressed.return_value = False
                history._check_key()
                self.assertFalse(history.isVisible())
                self.assertEqual(w._translations[-1].translated, 'Translation 10')
                self.assertEqual(w._cinema_view.timeline.cue.translated, 'Translation 10')
            w.clear_history()
            self.assertFalse(history._items)

    def test_late_translation_is_reviewable_without_replacing_newer_live_cue(self):
        w = self.overlay
        w.add_translation_with_id('slow', 'old', '...')
        for i in range(w.config.max_lines):
            self.send(i)
        w.update_translation('slow', 'delayed', True)
        self.assertEqual(w._history._items[1][2], 'delayed')
        self.assertNotEqual(w._cinema_view.timeline.cue.translated, 'delayed')
        w.add_translation_with_id('removed', 'stale', '...')
        w.remove_translation('removed')
        w.update_translation('removed', 'discard', True)
        self.assertFalse(any(x[2] == 'discard' for x in w._history._items.values()))

    def test_errors_coalesce_without_leaking_to_subtitle_history_or_replacing_good_row(self):
        w = self.overlay
        w.translation_config.api_key = 'secret-value'
        self.send(0)
        for i in range(1, 8):
            self.send(i, '[翻译超时] https://private.example/?token=123 secret-value')
        self.assertEqual(len(w._history._items), 1)
        self.assertEqual(len(w._translations), 2)
        self.assertIn('×7', w._problem_button.text())
        self.assertIn('Original 7', w._format_item(w._translations[-1], 1.0))
        self.assertNotIn('private.example', w._format_item(w._translations[-1], 1.0))
        self.assertNotIn('secret-value', w._error_detail)
        w._problem_button.click()
        self.qt.processEvents()
        self.assertEqual(w._settings_dialog.findChild(QTabWidget).currentIndex(), 1)
        self.assertIn('代理', w._settings_dialog.translation_test_label.text())
        self.assertNotIn('private.example', w._settings_dialog.translation_test_label.text())
        self.send(8)
        self.assertTrue(w._problem_button.isHidden())
        self.assertEqual(w._error_detail, '')

    def test_old_failure_cannot_reopen_status_after_a_new_success(self):
        w = self.overlay
        w.add_translation_with_id('slow', 'older', '...')
        self.send(1)
        w.update_translation('slow', '[翻译错误 403] old', False)
        self.assertTrue(w._problem_button.isHidden())
        self.assertEqual(w._cinema_view.timeline.cue.translated, 'Translation 1')

    def test_performance_panel_only_tracks_visible_results_and_refreshes(self):
        self.overlay.show_settings()
        panel = self.overlay._settings_dialog.performance_panel
        self.assertNotIn('0 ms', panel.summary.text())
        latency = VisibleSubtitleLatency()
        latency.await_paint('slow', 10, {'translation_ms': 1200})
        latency.await_paint('never-painted', 12, {'translation_ms': 80})
        latency.painted('slow', 11.45)
        self.stats.update(latency.summary(), **latency.last_painted_stages)
        panel.refresh()
        self.assertIn('1450 ms', panel.summary.text())
        self.assertIn('P95', panel.summary.text())
        self.assertEqual(panel.stages[-1][2].text(), '1200 ms')
        self.assertIn('翻译服务', panel.note.text())

    def test_fast_two_sentence_option_and_timing_details(self):
        overlay = self.overlay
        overlay.audio_config.latency_mode = "fast"
        overlay.translation_config.max_concurrent_requests = 1
        overlay.show_settings()
        dialog = overlay._settings_dialog
        toggle = dialog.parallel_subtitles
        self.assertFalse(toggle.isHidden())
        self.assertFalse(toggle.isChecked())
        toggle.click()
        self.assertEqual(dialog.translation_config.max_concurrent_requests, 2)
        self.assertEqual(overlay.translation_config.max_concurrent_requests, 2)
        dialog.model_input.setText("private-provider")
        dialog.model_input.editingFinished.emit()
        self.assertTrue(toggle.isHidden())
        dialog.model_input.setText("Qwen/Qwen3-30B-A3B-Instruct-2507")
        dialog.model_input.editingFinished.emit()
        self.assertFalse(toggle.isHidden())
        toggle.click()
        self.assertEqual(dialog.translation_config.max_concurrent_requests, 1)
        self.stats.update(voice_to_paint_count=1, first_content_ms=1600, translation_queue_ms=710)
        dialog.performance_panel.refresh()
        self.assertIn("1600 ms", dialog.performance_panel.note.text())
        self.assertIn("710 ms", dialog.performance_panel.note.text())

    def test_probe_shows_mode_direction_and_discards_stale_result(self):
        self.overlay.show_settings()
        dialog = self.overlay._settings_dialog
        dialog.proxy_panel.mode.setCurrentIndex(dialog.proxy_panel.mode.findData('manual'))
        with patch('voxgo.ui.settings_dialog.TranslationTestRunner') as runner:
            dialog._test_translation()
            runner.return_value.start.assert_called_once()
            self.assertIn('EN → ZH', dialog.translation_test_label.text())
            self.assertIn('HTTP', dialog.translation_test_label.text())
            dialog.proxy_panel.port.setValue(8088)
            dialog._handle_translation_test_result(True, 'old response')
            self.assertNotIn('old response', dialog.translation_test_label.text())
            self.assertIn('重新测试', dialog.translation_test_label.text())

    def test_probe_remediation_and_offline_status(self):
        self.overlay.show_settings()
        dialog = self.overlay._settings_dialog
        dialog._probe.start(TranslationConfig(provider='local'))
        self.assertIn('离线', dialog.translation_test_label.text())
        dialog._probe.finish(False, 'offline model missing')
        self.assertIn('修复', dialog.translation_test_label.text())
        for error, hint in [('401','API'), ('429','额度'), ('max_tokens','上限'), ('timeout','端口')]:
            self.assertIn(hint, failure_hint('zh-CN', error))


class ReconnectTests(unittest.TestCase):
    def setUp(self):
        self.cfg = default_app_config()
        self.cfg.audio.source_mode = 'process'
        self.cfg.audio.process_path = r'C:\Games\demo.exe'
        self.identity = {'path':self.cfg.audio.process_path, 'pid':18, 'started':155}
        self.lost = Mock()
        self.rt = AudioRuntime(lambda:self.cfg, Mock(), Mock(), Mock(), on_source_lost=self.lost)
        self.rt.PROCESS_RETRY_SECONDS = .01
        self.addCleanup(self.rt.stop)
        supported = patch('voxgo.audio.process_loopback.support_error', return_value='')
        supported.start()
        self.addCleanup(supported.stop)

    def test_missing_at_start_then_unique_identity_reconnects_only_to_selected_path(self):
        other = dict(self.identity, path=r'C:\Elsewhere\demo.exe')
        ready = Mock()
        with patch('voxgo.audio.process_loopback.list_applications', side_effect=[[other], [self.identity]]), \
                patch.object(self.rt, '_make_capture', side_effect=[ProcessUnavailable('waiting'),ready]) as capture:
            self.rt.start()
            self.rt._process_thread.join(1)
            self.assertIs(self.rt.capture, ready)
            self.lost.assert_called_once()
            self.assertEqual(capture.call_count, 2)
            config = capture.call_args.args[0]
            self.assertEqual((config.source_mode,config.process_id,config.process_started),('process',18,155))
            self.assertFalse(self.rt.last_error)

    def test_ambiguous_instances_require_manual_choice(self):
        with patch('voxgo.audio.process_loopback.list_applications', return_value=[self.identity, dict(self.identity,pid=19)]), \
                patch.object(self.rt, '_make_capture') as capture:
            self.rt._schedule_recovery('exited')
            self.rt._process_thread.join(1)
            self.assertEqual(self.rt.process_state, 'ambiguous')
            self.assertIsNone(self.rt.capture)
            capture.assert_not_called()

    def test_cancellation_during_activation_discards_candidate(self):
        ready, opened, resume = Mock(), threading.Event(), threading.Event()

        def make(config):
            opened.set()
            resume.wait(1)
            return ready

        with patch('voxgo.audio.process_loopback.list_applications', return_value=[self.identity]), \
                patch.object(self.rt, '_make_capture', side_effect=make):
            self.rt._schedule_recovery('exited')
            self.assertTrue(opened.wait(1))
            self.rt.cancel_recovery()
            resume.set()
            self.rt._process_thread.join(1)
            ready.stop.assert_called_once()
            self.assertIsNone(self.rt.capture)


class GamePhraseTests(unittest.TestCase):
    def test_compound_and_punctuation_variants_use_same_offline_and_fast_translations(self):
        for text in ('I am reloading. Cover me.', 'Reloading, cover me!', "I'm reloading, please cover me."):
            self.assertEqual(preprocess(text,'en','zh').translated_override, '我在换弹，掩护我')
            self.assertEqual(local_phrase_cache_lookup(text,'en','zh'), '我在换弹，掩护我')
        self.assertEqual(game_phrase('Rotate to C site now.', 'en', 'zh'), '现在转C点')
        self.assertEqual(game_phrase('Four players moving west across mid.', 'en','zh'), '四名玩家正穿过中路往西走')
        self.assertEqual(game_phrase('我的 HP 只剩 17 点了。', 'zh','en'), 'I only have 17 HP left.')
        self.assertEqual(game_phrase('差五分，先守住中路。','zh','en'), "We're 5 points short. Hold mid first.")
        self.assertIn('channeling', game_phrase('别开门，我还在读条。','zh','en'))

    def test_cache_opt_out_and_custom_entries_win(self):
        config = TranslationConfig(enable_local_phrase_cache=False)
        self.assertFalse(local_phrase_cache_lookup('Rotate to B now.', 'en','zh', config))
        config.enable_local_phrase_cache = True
        config.local_phrase_cache = {'en:zh':{'rotate to b now':'自定义'}}
        self.assertEqual(local_phrase_cache_lookup('Rotate to B now.', 'en','zh',config), '自定义')

    def test_questions_denials_unknown_context_and_unrelated_languages_do_not_trigger(self):
        for text in ('Rotate to B?', 'Do not rotate to B.', 'I am not reloading, cover me.',
                     'Rotate to be now.', 'Rotate the image.', 'He said “rotate to A”.', '1.5 HP, play safe.'):
            self.assertFalse(game_phrase(text, 'en', 'zh'))
        self.assertFalse(game_phrase('我的 HP 只剩 1.5 点了', 'zh','en'))
        self.assertFalse(game_phrase('Rotate to B.', 'en', 'ko'))

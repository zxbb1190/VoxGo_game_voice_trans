import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt5.QtCore import Qt, QPoint, QEvent, QPointF
from PyQt5.QtGui import QFontDatabase, QMouseEvent
from PyQt5.QtWidgets import QApplication

from voxgo.config.models import OverlayConfig, normalize_overlay_display
from voxgo.config.loader import default_app_config, load_user_settings, save_user_settings
from voxgo.ui.cinema_subtitles import CinemaTimeline
from voxgo.ui.overlay_window import GameOverlay


class CinemaTimelineTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.timeline = CinemaTimeline(lambda: self.now)

    def test_late_translation_never_rewinds_the_current_pair(self):
        self.timeline.offer(2, 'new', 'new original', '新译文')
        self.assertFalse(self.timeline.offer(1, 'old', 'old original', '旧译文'))
        self.assertEqual(self.timeline.cue.original, 'new original')
        self.assertEqual(self.timeline.cue.translated, '新译文')

    def test_expiry_fades_and_repeated_result_does_not_extend_it(self):
        self.timeline.offer(1, 'a', 'Cover me.', '掩护我。')
        deadline = self.timeline.cue.expires_at
        self.now = deadline - .175
        self.assertAlmostEqual(self.timeline.opacity, .5)
        self.assertFalse(self.timeline.offer(1, 'a', 'Cover me.', '掩护我。'))
        self.now = deadline + 1
        self.assertEqual(self.timeline.opacity, 0)

    def test_reading_time_is_bounded_and_monotonic(self):
        self.timeline.offer(1, 'short', '', '短句')
        self.assertEqual(self.timeline.cue.expires_at, 104)
        self.timeline.offer(2, 'long', '', '长句' * 100)
        self.assertEqual(self.timeline.cue.expires_at, 108)

    def test_clear_remove_and_empty_results_cannot_resurrect_an_older_cue(self):
        self.timeline.offer(2, 'b', '', '有效')
        self.timeline.remove('b')
        self.assertIsNone(self.timeline.cue)
        self.assertFalse(self.timeline.offer(1, 'a', '', '迟到'))
        self.assertFalse(self.timeline.offer(3, 'c', '', '  '))
        self.timeline.offer(4, 'd', '', '新句')
        self.timeline.clear()
        self.assertEqual(self.timeline.opacity, 0)
        self.assertFalse(self.timeline.offer(3, 'c', '', '迟到'))


class CinemaPersistenceTests(unittest.TestCase):
    def test_old_settings_keep_classic_mode_and_geometry(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, 'user_settings.json').write_text(json.dumps({
                'overlay': {'font_size': 22, 'window_x': 99, 'window_y': 120}}), encoding='utf-8')
            config = default_app_config()
            load_user_settings(config, Path(directory))
            self.assertEqual(config.overlay.display_mode, 'classic')
            self.assertEqual((config.overlay.font_size, config.overlay.window_x), (22, 99))
            self.assertEqual(config.overlay.cinema_font_size, 32)

    def test_profiles_round_trip_without_persisting_process_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            config = default_app_config()
            config.overlay = OverlayConfig(display_mode='cinema', font_size=23, window_x=71,
                cinema_font_size=48, cinema_original_font_size=26, cinema_show_original=False,
                cinema_x=-1700, cinema_bottom=800, cinema_width=1100, cinema_bg_opacity=.4,
                cinema_text_color='#FFEEAA')
            save_user_settings(config, Path(directory))
            restored = default_app_config()
            load_user_settings(restored, Path(directory))
            self.assertEqual(restored.overlay, config.overlay)

    def test_invalid_presentation_values_are_normalized(self):
        config = OverlayConfig(display_mode='unknown', cinema_font_size='bad', cinema_width=float('inf'),
            cinema_bg_opacity=-3, cinema_original_font_size=500, cinema_x='bad', cinema_bottom=float('nan'),
            cinema_text_color='<unsafe>')
        normalize_overlay_display(config)
        self.assertEqual(config.display_mode, 'classic')
        self.assertEqual(config.cinema_font_size, 32)
        self.assertEqual(config.cinema_width, 900)
        self.assertEqual(config.cinema_original_font_size, 40)
        self.assertEqual(config.cinema_bg_opacity, 0)
        self.assertIsNone(config.cinema_x)
        self.assertIsNone(config.cinema_bottom)
        self.assertEqual(config.cinema_text_color, '#FFFFFF')


class CinemaWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])
        # Qt's Windows offscreen platform starts without system fonts.
        for filename in ('msyh.ttc', 'msyhbd.ttc'):
            font = Path('C:/Windows/Fonts') / filename
            if font.exists():
                QFontDatabase.addApplicationFont(str(font))

    def setUp(self):
        self.pipeline_callback = Mock()
        self.overlay = GameOverlay(config=OverlayConfig(), on_settings_changed=self.pipeline_callback)
        self.now = 100.0
        self.overlay._cinema_view.timeline.clock = lambda: self.now
        self.presented = []
        self.overlay.subtitle_presented.connect(self.presented.append)
        self.used_modes = []
        self.overlay.subtitle_mode_used.connect(self.used_modes.append)
        self.overlay.show()
        self.pump()

    def tearDown(self):
        self.overlay.close()
        self.overlay.deleteLater()
        self.pump()

    def pump(self):
        for _ in range(4):
            self.qt.processEvents()

    def add(self, name='a', text='掩护我，我要穿过这条街。', original='Cover me. I am crossing the street.'):
        self.overlay.add_translation_with_id(name, original, '...translating')
        self.overlay.update_translation(name, text, copyable=True)
        self.pump()

    def test_progress_paints_in_place_and_only_the_final_is_remembered(self):
        drafts, finals = [], []
        self.overlay.subtitle_preview_paint.connect(drafts.append)
        self.overlay.subtitle_first_paint.connect(finals.append)
        self.overlay._history.remember = Mock()
        for name in ("classic", "cinema"):
            with self.subTest(mode=name):
                self.overlay.set_display_mode(name)
                self.overlay.add_translation_with_id(name, "Wait at the station.", "...translating")
                self.pump()
                item = self.overlay._pending_history[name]
                count = len(self.overlay._translations)
                self.overlay.preview_translation(name, "在车站等")
                self.pump()
                self.overlay.preview_translation(name, "在车站等我")
                self.overlay.preview_translation(name, "在车站")
                self.overlay.preview_translation(name, "不匹配的另一句")
                self.pump()
                self.assertEqual(item.preview, "在车站等我")
                self.assertFalse(item.copyable)
                self.assertEqual(drafts.count(name), 1)
                self.assertNotIn(name, self.presented + finals)
                self.overlay._history.remember.assert_not_called()
                self.overlay.update_translation(name, "在车站等我。", copyable=True)
                self.pump()
                self.overlay.preview_translation(name, "在车站等我迟到的片段")
                self.pump()
                self.assertEqual(len(self.overlay._translations), count)
                self.assertEqual(item.preview, "")
                self.assertTrue(item.copyable)
                self.assertEqual(item.translated, "在车站等我。")
                self.assertEqual(finals.count(name), 1)
                self.overlay._history.remember.assert_called_once_with(item)
                self.overlay._history.remember.reset_mock()

    def test_failed_paused_and_late_drafts_never_rewind_cinema(self):
        self.overlay.set_display_mode("cinema")
        timeline = self.overlay._cinema_view.timeline
        for name in ("old", "new"):
            self.overlay.add_translation_with_id(name, "Wait.", "...translating")
            self.overlay.preview_translation(name, "在车站等")
        self.overlay.preview_translation("old", "在车站等我")
        self.assertEqual(timeline.cue.item_id, "new")
        self.assertTrue(timeline.cue.preview)
        self.overlay.update_translation("new", "[翻译失败] test", copyable=False)
        self.assertIsNone(timeline.cue)
        self.overlay.preview_translation("old", "在车站等我回来")
        self.assertIsNone(timeline.cue)
        self.overlay.add_translation_with_id("next", "Wait.", "...translating")
        self.overlay.preview_translation("next", "在车站等")
        self.assertEqual(timeline.cue.item_id, "next")
        self.overlay.set_paused(True)
        self.overlay.set_paused(False)
        self.overlay.preview_translation("next", "在车站等我")
        self.assertIsNone(timeline.cue)
        self.assertNotIn("next", self.overlay._pending_history)
        self.pump()
        self.assertEqual(self.presented, [])

    def test_classic_keeps_the_translation_visible_above_newer_pending_rows(self):
        w = self.overlay
        w.set_display_mode("classic")
        w.resize(460, 184)
        self.pump()
        painted, drafts = [], []
        w.subtitle_first_paint.connect(painted.append)
        w.subtitle_preview_paint.connect(drafts.append)
        for idx in ("ready", "next", "later", "last"):
            w.add_translation_with_id(idx, "Wait by the upper entrance and stay close. " * 2, "...正在翻译")
        self.pump()
        self.assertGreater(w._scroll_area.verticalScrollBar().maximum(), 0)
        w.preview_translation("ready", "在入口等我")
        self.pump()
        self.assertEqual(drafts, ["ready"])
        self.assertFalse(w._labels[0].visibleRegion().isEmpty())
        self.assertEqual(w._labels[0].visibleRegion().boundingRect().top(), 0)
        w.update_translation("ready", "在上面的入口等我，别走远。", True)
        self.pump()
        self.assertEqual(painted, ["ready"])
        self.assertEqual(w._labels[0].visibleRegion().boundingRect().top(), 0)
        w.update_translation("later", "跟紧我。", True)
        self.pump()
        w.update_translation("next", "迟到的结果。", True)
        self.pump()
        self.assertIn("later", painted)
        self.assertFalse(w._labels[2].visibleRegion().isEmpty())
        self.assertEqual(w._labels[2].visibleRegion().boundingRect().top(), 0)
        self.assertEqual([x.item_id for x in w._visible_items], ["ready", "next", "later", "last"])
        self.assertEqual(painted.count("ready"), 1)
        w.clear_history()
        self.pump()
        self.assertFalse(w._visible_items)

    def test_speech_thread_control_is_shared_by_both_subtitle_modes(self):
        self.overlay.show_settings()
        dialog = self.overlay._settings_dialog
        spin = dialog.cpu_threads_spin
        self.assertEqual((spin.minimum(), spin.maximum(), spin.value()), (1, 4, 2))
        for count in (1, 3, 4, 2):
            spin.setValue(count)
            self.assertEqual(self.pipeline_callback.call_args.args[4].cpu_threads, count)
            self.pipeline_callback.reset_mock()
            for mode in ('cinema', 'classic'):
                dialog.display_mode_combo.setCurrentIndex(dialog.display_mode_combo.findData(mode))
                self.assertEqual(self.overlay.config.display_mode, mode)
                self.assertEqual((spin.value(), self.overlay.whisper_config.cpu_threads), (count, count))
            self.pipeline_callback.assert_not_called()

    def test_switching_and_settings_do_not_call_the_pipeline(self):
        self.add()
        self.overlay.set_display_mode('cinema')
        self.overlay.show_settings()
        dialog = self.overlay._settings_dialog
        dialog.cinema_settings.translation_size.setValue(44)
        self.pump()
        self.assertEqual(self.overlay.config.cinema_font_size, 44)
        self.assertEqual(self.overlay.config.font_size, 16)
        dialog.display_mode_combo.setCurrentIndex(0)
        self.pump()
        self.assertFalse(self.overlay.is_cinema())
        self.assertEqual(len(self.overlay._translations), 1)
        self.pipeline_callback.assert_not_called()
        self.assertEqual(self.used_modes, ['classic'])

    def test_first_painted_mode_owns_each_result_across_repaints_and_mode_changes(self):
        painted = []
        self.overlay.subtitle_first_paint.connect(painted.append)
        self.add('first')
        self.overlay.set_display_mode('cinema')
        self.pump()
        self.add('second')
        self.overlay.update_translation('second', '修订译文', copyable=True)
        self.overlay._cinema_view.repaint()
        self.pump()
        self.overlay.set_display_mode('classic')
        self.overlay.hide()
        self.overlay.show()
        self.pump()
        self.assertEqual(self.used_modes, ['classic', 'cinema'])
        self.assertEqual(painted, ['first', 'second'])

    def test_hidden_result_is_counted_only_in_the_mode_that_eventually_paints_it(self):
        self.overlay.hide()
        self.add('hidden')
        self.assertEqual(self.used_modes, [])
        self.overlay.set_display_mode('cinema')
        self.overlay.show()
        self.pump()
        self.assertEqual(self.used_modes, ['cinema'])

    def test_switches_notices_and_failed_or_empty_translations_do_not_count(self):
        self.overlay.add_translation('VoxGo', 'Testing the subtitle overlay')
        self.overlay.add_translation_with_id('test', 'sample', 'pending')
        self.overlay.update_translation('test', '', copyable=True)
        self.overlay.update_translation('test', 'translation failed', copyable=False)
        self.pump()
        self.overlay.show_settings()
        self.overlay._settings_dialog.display_mode_combo.setCurrentIndex(1)
        self.pump()
        self.assertEqual(self.used_modes, [])

    def test_each_mode_keeps_its_own_geometry(self):
        self.overlay.move(70, 90)
        self.overlay.resize(480, 230)
        self.pump()
        classic = self.overlay.geometry()
        self.overlay.set_display_mode('cinema')
        self.overlay.move(35, 180)
        self.overlay.resize(650, self.overlay.height())
        self.pump()
        cinema = (self.overlay.x(), self.overlay.y() + self.overlay.height(), self.overlay.width())
        self.overlay.set_display_mode('classic')
        self.pump()
        self.assertEqual(self.overlay.geometry(), classic)
        self.overlay.set_display_mode('cinema')
        self.pump()
        self.assertEqual((self.overlay.x(), self.overlay.y() + self.overlay.height(), self.overlay.width()), cinema)

    def test_complete_pairs_only_and_no_false_presentation_for_late_results(self):
        self.overlay.set_display_mode('cinema')
        self.overlay.add_translation_with_id('old', 'old original', 'pending')
        self.overlay.add_translation_with_id('new', 'new original', 'pending')
        self.pump()
        self.assertIsNone(self.overlay._cinema_view.timeline.cue)
        self.overlay.update_translation('new', '新译文', True)
        self.pump()
        self.overlay.update_translation('old', '旧译文', True)
        self.pump()
        self.assertEqual(self.overlay._cinema_view.timeline.cue.item_id, 'new')
        self.assertIn('new', self.presented)
        self.assertNotIn('old', self.presented)
        self.assertEqual(self.used_modes, ['cinema'])

    def test_hidden_or_expired_cues_do_not_count_as_presented(self):
        self.overlay.set_display_mode('cinema')
        self.overlay.hide()
        self.add()
        self.assertEqual(self.presented, [])
        self.now += 20
        self.overlay.show()
        self.pump()
        self.assertEqual(self.presented, [])
        self.add('fresh')
        self.assertIn('fresh', self.presented)
        self.assertEqual(self.used_modes, ['cinema'])

    def test_clear_and_remove_do_not_reveal_previous_caption(self):
        self.overlay.set_display_mode('cinema')
        self.add('a')
        self.add('b')
        self.overlay.remove_translation('b')
        self.pump()
        self.assertIsNone(self.overlay._cinema_view.timeline.cue)
        self.overlay.clear_history()
        self.pump()
        self.assertFalse(self.overlay._visible_items)

    def test_long_cue_grows_upward_and_wraps_unicode_without_losing_text(self):
        self.overlay.set_display_mode('cinema')
        self.overlay.move(40, 400)
        self.overlay.resize(480, self.overlay.height())
        self.pump()
        bottom = self.overlay.y() + self.overlay.height()
        original = 'Cover me. Прикрой меня. こちらです。 여기입니다. 🛡️ ' * 3
        self.add(text='掩护我，请从右边绕过去。' * 4, original=original)
        view = self.overlay._cinema_view
        self.assertEqual(view._lines[1][0].text(), ' '.join(original.split()))
        self.assertGreater(view._lines[0][0].lineCount(), 1)
        self.assertEqual(self.overlay.y() + self.overlay.height(), bottom)
        self.assertEqual(view.height(), view.minimumHeight())
        self.assertGreater(view.height(), 100)

    def test_locked_movie_keeps_only_hovered_unlock_and_is_mouse_transparent(self):
        self.overlay.set_display_mode('cinema')
        self.overlay._cinema_hovered = True
        self.overlay._refresh_display_controls()
        self.assertFalse(self.overlay._toolbar.isHidden())
        self.overlay._toggle_lock()
        self.assertTrue(self.overlay.testAttribute(Qt.WA_TransparentForMouseEvents))
        self.assertTrue(self.overlay._toolbar.isHidden())
        self.assertTrue(self.overlay._lock_button.isVisible())
        self.overlay._lock_button.click()
        self.assertFalse(self.overlay.testAttribute(Qt.WA_TransparentForMouseEvents))

    def test_drag_changes_cinema_anchor_without_changing_classic_position(self):
        classic = (self.overlay.config.window_x, self.overlay.config.window_y)
        self.overlay.set_display_mode('cinema')
        self.add()
        self.overlay._cinema_hovered = True
        self.overlay._refresh_display_controls()
        start = self.overlay.pos()
        point = QPoint(30, 50)
        global_point = self.overlay.mapToGlobal(point)
        QApplication.sendEvent(self.overlay, QMouseEvent(QEvent.MouseButtonPress,
            QPointF(point), QPointF(global_point), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
        QApplication.sendEvent(self.overlay, QMouseEvent(QEvent.MouseMove,
            QPointF(point + QPoint(20, -25)), QPointF(global_point + QPoint(20, -25)),
            Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
        QApplication.sendEvent(self.overlay, QMouseEvent(QEvent.MouseButtonRelease,
            QPointF(point), QPointF(global_point + QPoint(20, -25)), Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
        self.assertEqual(self.overlay.pos(), start + QPoint(20, -25))
        self.assertEqual((self.overlay.config.window_x, self.overlay.config.window_y), classic)

    def test_pause_capture_error_and_model_progress_stay_outside_the_cue(self):
        self.overlay.set_display_mode('cinema')
        self.add()
        self.overlay.set_paused(True)
        self.overlay.set_source_status('Target exited', attention=True)
        self.assertFalse(self.overlay._cinema_notice.isHidden())
        self.assertIn('Target exited', self.overlay._source_button.toolTip())
        self.assertEqual(self.overlay._cinema_view.timeline.cue.item_id, 'a')
        self.overlay.update_translation('a', '[Translation failed] offline', False)
        self.pump()
        self.assertIsNone(self.overlay._cinema_view.timeline.cue)
        self.overlay.set_paused(False)
        self.assertIn('offline', self.overlay._cinema_notice.text())

    def test_cinema_ignores_compact_toggle_and_refreshes_open_settings(self):
        self.overlay.show_settings()
        self.overlay.set_display_mode('cinema')
        dialog = self.overlay._settings_dialog
        self.assertEqual(dialog.display_mode_combo.currentData(), 'cinema')
        self.assertFalse(dialog.cinema_settings.isHidden())
        self.overlay.toggle_compact_mode()
        self.assertFalse(self.overlay.config.compact_mode)
        dialog.cinema_settings.show_original.setChecked(False)
        self.add()
        self.assertEqual(len(self.overlay._cinema_view._lines), 1)

    def test_empty_locked_cinema_can_recover_via_mode_shortcut_without_tray(self):
        self.overlay.set_display_mode('cinema')
        self.overlay._tray_available = False
        self.overlay._toggle_lock()
        self.assertTrue(self.overlay._lock_button.isVisible())
        self.overlay._signals.toggle_display_mode.emit()
        self.pump()
        self.assertFalse(self.overlay.is_cinema())
        self.assertTrue(self.overlay._lock_button.isVisible())
        self.overlay._lock_button.click()
        self.assertFalse(self.overlay.config.locked)

    def test_locking_with_settings_open_cannot_be_undone_by_the_dialog_copy(self):
        self.overlay.set_display_mode('cinema')
        self.overlay.show_settings()
        self.pump()
        self.overlay._toggle_lock()
        self.pump()
        self.assertTrue(self.overlay.config.locked)
        self.assertTrue(self.overlay.testAttribute(Qt.WA_TransparentForMouseEvents))
        self.assertFalse(self.overlay._settings_dialog.isVisible())

    def test_narrow_large_text_pages_inside_screen_without_truncation(self):
        self.overlay.config.cinema_font_size = 64
        self.overlay.config.cinema_original_font_size = 40
        self.overlay.set_display_mode('cinema')
        self.overlay.resize(320, self.overlay.height())
        translated = '请绕过前方的仓库，从右侧靠近。' * 7
        original = 'Please move around the warehouse and approach from the right. ' * 5
        self.add(text=translated, original=original)
        view = self.overlay._cinema_view
        self.assertGreater(len(view._pages), 1)
        self.assertLessEqual(self.overlay.height(), self.overlay.screen().availableGeometry().height())
        for layout, main in view._lines:
            expected = {layout.lineAt(i).textStart() for i in range(layout.lineCount())}
            shown = {line.textStart() for page in view._pages for line, is_main, _ in page if is_main == main}
            self.assertEqual(shown, expected)
        self.now += view._seconds_per_page
        view.tick()
        self.pump()
        self.assertGreater(view.timeline.opacity, 0)

    def test_worker_thread_results_are_queued_and_painted_on_gui_thread(self):
        self.overlay.set_display_mode('cinema')
        def deliver():
            self.overlay.add_translation_with_id('old', 'old original', 'pending')
            self.overlay.add_translation_with_id('new', 'new original', 'pending')
            self.overlay.update_translation('new', '新译文', True)
            self.overlay.update_translation('old', '旧译文', True)
        worker = threading.Thread(target=deliver)
        worker.start()
        worker.join(timeout=2)
        self.assertFalse(worker.is_alive())
        self.assertIsNone(self.overlay._cinema_view.timeline.cue)
        self.pump()
        self.assertEqual(self.overlay._cinema_view.timeline.cue.item_id, 'new')
        self.assertEqual(self.presented, ['new'])


if __name__ == '__main__':
    unittest.main()

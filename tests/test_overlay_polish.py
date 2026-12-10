"""Settings, geometry and native-window boundaries for the dark desktop UI."""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt5.QtCore import QEvent, QPoint, Qt
from PyQt5.QtGui import QMouseEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QScrollArea, QTabWidget

from voxgo.config.loader import apply_section_data, default_app_config, serialize_user_settings
from voxgo.config.models import OverlayConfig
from voxgo.ui.overlay_window import GameOverlay


class OverlayPolishTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        cursor = patch('voxgo.ui.overlay_presentation.QCursor')
        self.cursor = cursor.start()
        self.addCleanup(cursor.stop)
        self.cursor.pos.return_value = QPoint(-10000, -10000)
        self.w = GameOverlay()
        self.w.show()
        self.pump()

    def tearDown(self):
        if self.w._settings_dialog:
            self.w._settings_dialog.close()
        self.w.close()
        self.pump()

    def pump(self):
        for _ in range(4):
            self.app.processEvents()

    def drag(self, target, dx, dy):
        local = target.rect().center()
        start = target.mapToGlobal(local)
        end = start + QPoint(dx, dy)
        for kind, pos in ((QEvent.MouseButtonPress, start), (QEvent.MouseMove, end), (QEvent.MouseButtonRelease, end)):
            event = QMouseEvent(kind, target.mapFromGlobal(pos), pos,
                                Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton,
                                Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.LeftButton, Qt.NoModifier)
            self.app.sendEvent(target, event)
        self.pump()

    def test_bounded_drag_and_separate_size_after_mode_changes_and_save(self):
        w = self.w
        self.drag(w._resize_corner, 3000, 3000)
        self.assertEqual((w.width(), w.height()), (980, 520))
        self.drag(w._resize_corner, -3000, -3000)
        self.assertEqual(w.size(), w.minimumSize())
        w.resize(570, 233)
        w.set_compact_mode(True)
        self.drag(w._resize_corner, -3000, -3000)
        self.assertEqual((w.width(), w.height()), (300, 108))
        self.drag(w._resize_corner, 3000, 3000)
        self.assertEqual((w.width(), w.height()), (720, 320))
        w.resize(470, 168)
        w.set_display_mode('cinema')
        w.set_display_mode('classic')
        self.assertEqual((w.width(), w.height()), (470, 168))
        w.set_compact_mode(False)
        self.assertEqual((w.width(), w.height()), (570, 233))
        config = default_app_config()
        config.overlay = w.config
        saved = serialize_user_settings(config)
        self.assertEqual(saved['overlay']['compact_width'], 470)
        self.assertEqual(saved['overlay']['compact_height'], 168)
        self.assertEqual(saved['overlay']['window_width'], 570)
        restored = default_app_config()
        apply_section_data(restored, saved, ['overlay'])
        self.assertEqual(restored.overlay.compact_height, 168)

    def test_wrapped_source_and_invite_do_not_replace_saved_size(self):
        from voxgo.ui.live_check import CommunityInvitation
        w = self.w
        w.resize(641, 275)
        w.set_source_status("Audio source " * 15)
        invitation = CommunityInvitation("zh-CN", lambda: None, w)
        w._layout.addWidget(invitation)
        self.pump()
        self.assertTrue(invitation.isVisible())
        w.set_compact_mode(True)
        self.pump()
        self.assertFalse(invitation.isVisible())
        self.assertEqual((w.width(), w.height(), w.config.compact_height), (420, 144, 144))
        w.resize(444, 162)
        w.set_source_status("Audio source " * 12, attention=True)
        self.pump()
        self.assertEqual((w.width(), w.height()), (444, 162))
        w.set_compact_mode(False)
        self.pump()
        self.assertEqual((w.width(), w.height()), (641, 275))

    def test_size_and_lock_survive_settings_edits_and_toolbar_changes(self):
        w = self.w
        w.show_settings()
        d = w._settings_dialog
        w.set_compact_mode(True)
        self.assertTrue(d.compact_mode_check.isChecked())
        w.resize(423, 172)
        d.font_slider.setValue(22)
        self.assertEqual(w.size().width(), 423)
        d.compact_mode_check.setChecked(False)
        self.assertFalse(w._compact_active)
        d.compact_mode_check.setChecked(True)
        self.assertEqual(w.size().height(), 172)
        w._toggle_lock()
        self.assertFalse(w._resize_corner.isVisible())
        self.assertFalse(w._resize_hit_test(w.rect().bottomRight()))
        self.assertTrue(w._lock_button.isVisible())

    def test_lock_hides_toolbar_in_both_window_sizes_and_keeps_subtitles(self):
        w = self.w
        for compact in (False, True):
            w.set_compact_mode(compact)
            self.pump()
            anchor = w._lock_button.pos()
            locked_anchor = w._quit_button.mapToGlobal(QPoint())
            w._lock_button.click()
            self.pump()
            self.assertFalse(w._toolbar.isVisible())
            self.assertTrue(w._scroll_area.isVisible())
            self.assertTrue(w._lock_button.isVisible())
            self.assertEqual(w._lock_button.pos(), locked_anchor)
            w._lock_button.click()
            self.pump()
            self.assertTrue(w._toolbar.isVisible())
            self.assertEqual(w._lock_button.pos(), anchor)

    def test_cinema_dot_avoids_close_at_right_screen_edge(self):
        w = self.w
        w.set_display_mode('cinema')
        area = w.screen().availableGeometry()
        w.move(area.right() + 1 - w.width(), area.top())
        w._reveal_cinema_controls()
        self.pump()
        dot = w._cinema_handle.frameGeometry()
        close = w._quit_button
        self.assertTrue(area.contains(dot))
        self.assertFalse(dot.intersects(close.rect().translated(close.mapToGlobal(QPoint()))))
        self.assertEqual(w._toolbar.geometry().right(), w.width() - w._layout.contentsMargins().right() - 1)

    def test_empty_cinema_dot_opens_on_hover_and_drag_moves_subtitle_anchor(self):
        w = self.w
        w.set_display_mode('cinema')
        self.pump()
        dot = w._cinema_handle
        self.assertTrue(dot.isWindow() and dot.isVisible())
        self.assertFalse(dot.testAttribute(Qt.WA_TransparentForMouseEvents))
        self.assertFalse(w._toolbar.isVisible())
        self.assertTrue(w.testAttribute(Qt.WA_TransparentForMouseEvents))
        idle_pos = dot.pos()
        self.cursor.pos.return_value = dot.frameGeometry().center()
        w._poll_cinema_hover()
        self.pump()
        self.assertTrue(w._toolbar.isVisible() and w._settings_button.isVisible())
        self.assertTrue(dot.frameGeometry().contains(idle_pos + dot.rect().center()))
        quit_button = w._quit_button
        close_right = quit_button.mapToGlobal(QPoint(quit_button.width(), 0))
        self.assertGreater(dot.x(), close_right.x())
        self.assertEqual(dot.y(), close_right.y())
        bottom = w.config.cinema_bottom
        position = dot.pos()
        self.drag(dot, 0, -35)
        self.assertEqual(w.config.cinema_bottom, bottom - 35)
        self.assertEqual(dot.pos(), position - QPoint(0, 35))
        w.set_display_mode('classic')
        self.assertFalse(dot.isVisible())
        w.set_display_mode('cinema')
        self.assertEqual(w.config.cinema_bottom, bottom - 35)
        w.hide()
        self.assertFalse(dot.isVisible())

    def test_new_invitation_during_cinema_move_keeps_the_bottom_anchor(self):
        from voxgo.ui.live_check import CommunityInvitation
        w = self.w
        w.set_display_mode('cinema')
        w.add_translation_with_id('example', 'Testing subtitles', '...')
        w.update_translation('example', '测试字幕', True)
        self.pump()
        dot = w._cinema_handle
        self.cursor.pos.return_value = dot.frameGeometry().center()
        w._poll_cinema_hover()
        self.pump()
        position = dot.pos()
        bottom = w.config.cinema_bottom
        invitation = CommunityInvitation('zh-CN', lambda: None, w)
        w._layout.addWidget(invitation)
        invitation.show()
        w.move(w.pos() - QPoint(0, 35))
        self.pump()
        self.assertTrue(invitation.isVisible())
        self.assertEqual(dot.x(), position.x())
        self.assertEqual(dot.y(), w._quit_button.mapToGlobal(QPoint()).y())
        self.assertEqual(w.config.cinema_bottom, bottom - 35)

    def test_unlock_remains_accessible_and_pointer_outside_restores_passthrough(self):
        w = self.w
        w.set_display_mode('cinema')
        w._toggle_lock()
        self.assertTrue(w._lock_button.isVisible())
        self.assertFalse(w._toolbar.isVisible())
        self.assertFalse(w._cinema_handle.isVisible())
        w._lock_button.click()
        self.assertTrue(w._toolbar.isVisible())
        self.cursor.pos.return_value = QPoint(-10000, -10000)
        w._poll_cinema_hover()
        w._cinema_hover_left_at -= 2
        w._poll_cinema_hover()
        self.assertTrue(w.testAttribute(Qt.WA_TransparentForMouseEvents))
        self.assertTrue(w._cinema_handle.isVisible())
        self.assertFalse(w._toolbar.isVisible())

    def test_live_source_menu_switches_and_syncs_an_open_settings_page(self):
        from PyQt5.QtWidgets import QLabel
        apps = [{"title": "Game " + str(pid), "path": r"C:\Games\Arena.exe", "pid": pid, "started": 200 + pid}
                for pid in (21, 25)]
        w = self.w
        changes = []
        w._on_settings_changed = lambda *args: changes.append((args[2].source_mode, args[2].process_id))
        w.set_source_status("音源：桌面扬声器")
        with patch('voxgo.ui.audio_source.list_applications', return_value=apps), patch('voxgo.ui.audio_source.support_error', return_value=''):
            w.show_settings()
            d = w._settings_dialog
            button = w._source_button
            w.set_compact_mode(True)
            w.resize(300, 108)
            self.pump()
            self.assertTrue(button.isVisible())
            self.assertFalse(any(label.isVisible() and "桌面扬声器" in label.text() for label in w.findChildren(QLabel)))
            button.click()
            self.pump()
            self.assertTrue(button.popup.isVisible())
            self.assertIn("桌面扬声器", button.detail_label.text())
            action = next(a for a in button.popup.actions() if a.data() == apps[1])
            QTest.mouseClick(button.popup, Qt.LeftButton, pos=button.popup.actionGeometry(action).center())
            self.pump()
            self.assertEqual(changes[-1], ("process", 25))
            self.assertEqual(w.audio_config.process_started, 225)
            self.assertEqual(d.audio_source_selector.apps.currentData()["pid"], 25)
            d.font_slider.setValue(20)
            self.assertEqual(changes[-1], ("process", 25))
            button.click()
            self.pump()
            action = next(a for a in button.popup.actions() if a.data() == "system")
            QTest.mouseClick(button.popup, Qt.LeftButton, pos=button.popup.actionGeometry(action).center())
            self.pump()
            self.assertEqual(changes[-1], ("system", 25))
            self.assertTrue(d.audio_device_combo.isEnabled())
            w._toggle_lock()
            self.assertFalse(button.isEnabled())

    def test_long_device_names_fit_default_and_minimum_windows(self):
        from voxgo.ui.dialogs import FirstRunWizard
        from voxgo.translation import TranslationConfig
        devices = [dict(index=42, name="USB surround audio device " * 20, device_id="test", channels=8,
                        sample_rate=48000, is_loopback=True)]
        self.w.audio_devices = devices
        self.w.show_settings()
        settings = self.w._settings_dialog
        wizard = FirstRunWizard(None, TranslationConfig(), audio_devices=devices)
        self.addCleanup(wizard.close)
        wizard.show()
        settings.navigation.button(2).click()
        wizard.stack.setCurrentIndex(2)
        for window, page, combo, refresh in (
                (settings, settings.findChild(QTabWidget).widget(2), settings.audio_device_combo, settings.refresh_audio_button),
                (wizard, wizard.stack.widget(2), wizard.wizard_audio_device_combo, wizard.wizard_refresh_audio_button)):
            combo.setCurrentIndex(1)
            for size in (window.size(), window.minimumSize()):
                window.resize(size)
                self.pump()
                self.assertEqual(page.widget().width(), page.viewport().width())
                self.assertEqual(page.horizontalScrollBar().maximum(), 0)
                self.assertTrue(page.viewport().rect().contains(refresh.mapTo(page.viewport(), refresh.rect().center())))
                self.assertGreaterEqual(combo.width(), 90)
            self.assertIn(devices[0]["name"], combo.itemData(1, Qt.ToolTipRole))
            self.assertGreater(window.minimumWidth(), 600)

    def test_sidebar_keeps_all_pages_and_proxy_selection(self):
        self.w.show_settings()
        d = self.w._settings_dialog
        tabs = d.findChild(QTabWidget)
        self.assertEqual(tabs.count(), 9)
        for i in range(9):
            button = d.navigation.button(i)
            button.click()
            self.pump()
            self.assertEqual(tabs.currentIndex(), i)
            self.assertTrue(button.isChecked())
            self.assertIsInstance(tabs.widget(i), QScrollArea)
        tabs.setCurrentIndex(1)
        self.pump()
        self.assertTrue(d.navigation.button(1).isChecked())
        mode = d.proxy_panel.mode
        if mode._segments.fits(mode):
            QTest.mouseClick(mode, Qt.LeftButton, pos=mode.rect().center())
        else:
            mode.setCurrentIndex(mode.findData('manual'))
        self.assertEqual(mode.currentData(), 'manual')
        self.assertTrue(d.proxy_panel.host.isVisible() and d.proxy_panel.port.isVisible())
        self.assertFalse(d.translation_test_button.isHidden())

    def test_existing_colors_are_preserved_until_user_requests_the_palette(self):
        w = self.w
        w.config.text_color = '#FF9977'
        w.config.original_text_color = '#DCDBD2'
        w.config.bg_color = '#101719'
        w.show_settings()
        d = w._settings_dialog
        d.font_slider.setValue(21)
        self.assertEqual(w.config.text_color, '#FF9977')
        self.assertEqual(w.config.bg_color, '#101719')
        d.mint_button.click()
        self.assertEqual(w.config.text_color, OverlayConfig().text_color)
        self.assertEqual(w.config.bg_color, OverlayConfig().bg_color)
        self.assertEqual(w.config.font_size, 21)

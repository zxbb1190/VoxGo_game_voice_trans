"""User-visible update flows with real Qt signals and isolated installer handoffs."""
import os
import time
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from voxgo.ui.overlay_window import GameOverlay
from voxgo.update.checker import UpdateCheckResult, UpdateInfo


class UpdatePromptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.shutdown = Mock()
        self.request = Mock()
        self.overlay = GameOverlay(app_version='0.7.0', on_shutdown_requested=self.shutdown,
                                   on_update_check_requested=self.request)
        self.addCleanup(self.overlay.close)
        self.info = UpdateInfo('0.7.1', notes_zh=['更新说明'])
        self.ready = UpdateCheckResult('patch_ready', self.info)
        for name, value in [('auto_update_supported', True), ('detect_edition', 'lite')]:
            mocked = patch('voxgo.update.installer.' + name, return_value=value)
            mocked.start()
            self.addCleanup(mocked.stop)

    def wait_until(self, predicate):
        deadline = time.monotonic() + 3
        while not predicate() and time.monotonic() < deadline:
            QTest.qWait(10)
        self.assertTrue(predicate())

    def test_automatic_prompt_later_and_settings_restart(self):
        self.overlay.handle_update_check_result(self.ready)
        dialog = self.overlay._update_prompt_dialog
        self.assertTrue(dialog.isVisible())
        self.assertTrue(dialog.testAttribute(Qt.WA_ShowWithoutActivating))
        self.assertTrue(dialog.ignore_button.isHidden())
        self.assertIn('更新说明', dialog.message_label.text())
        self.assertEqual(dialog.install_panel.button.text(), '立即更新')
        dialog.later_button.click()
        self.assertFalse(dialog.isVisible())
        self.overlay.handle_update_check_result(self.ready)
        self.assertFalse(self.overlay._update_prompt_dialog.isVisible())
        self.shutdown.assert_not_called()
        self.overlay.show_settings()
        settings = self.overlay._settings_dialog
        self.addCleanup(settings.close)
        self.assertFalse(settings.update_now_button.isHidden())
        self.assertIn('0.7.1', settings.update_status_label.text())
        with patch('voxgo.update.patch_restart.launch_patch_restart') as launch, \
                patch('voxgo.update.installer.prepare_update') as full:
            settings.update_now_button.click()
            settings.update_now_button.click()
            self.wait_until(lambda: self.shutdown.called)
            self.shutdown.assert_called_once()
            launch.assert_called_once_with('0.7.1')
            full.assert_not_called()

    def test_manual_reopens_after_later_and_failure_keeps_running(self):
        self.overlay.handle_update_check_result(self.ready)
        self.overlay._update_prompt_dialog.later_button.click()
        self.overlay.show_settings()
        settings = self.overlay._settings_dialog
        self.addCleanup(settings.close)
        settings.update_check_button.click()
        self.request.assert_called_once_with(True)
        self.assertFalse(settings.update_now_button.isEnabled())
        self.overlay.handle_update_check_result(self.ready, True)
        self.assertTrue(settings.update_now_button.isEnabled())
        dialog = self.overlay._update_prompt_dialog
        self.assertTrue(dialog.isVisible())
        self.assertFalse(dialog.testAttribute(Qt.WA_ShowWithoutActivating))
        panel = dialog.install_panel
        with patch('voxgo.update.patch_restart.launch_patch_restart', side_effect=OSError('failed')):
            panel.button.click()
            self.wait_until(lambda: not panel.busy)
        self.shutdown.assert_not_called()
        self.assertTrue(panel.button.isEnabled())
        self.assertTrue(dialog.later_button.isEnabled())
        self.assertIn('继续运行', panel.status.text())
        dialog.later_button.click()
        self.overlay.handle_update_check_result(UpdateCheckResult('error'), True)
        self.assertFalse(settings.update_now_button.isHidden())
        self.overlay.handle_update_check_result(UpdateCheckResult('current'), True)
        self.assertTrue(settings.update_now_button.isHidden())

    def test_full_package_one_click_verifies_then_hands_off(self):
        self.overlay.handle_update_check_result(UpdateCheckResult('available', self.info), True)
        dialog = self.overlay._update_prompt_dialog
        prepared = Mock()
        with patch('voxgo.update.installer.prepare_update', return_value=prepared) as prepare, \
                patch('voxgo.update.installer.launch_update') as install:
            dialog.install_panel.button.click()
            self.assertFalse(dialog.ignore_button.isEnabled())
            self.wait_until(lambda: self.shutdown.called)
        prepare.assert_called_once()
        install.assert_called_once_with(prepared)
        self.shutdown.assert_called_once()

    def test_disabled_automatic_and_cancelled_full_install(self):
        self.overlay.update_config.enabled = False
        self.overlay.handle_update_check_result(self.ready)
        self.assertIsNone(self.overlay._update_prompt_dialog)
        self.overlay.handle_update_check_result(UpdateCheckResult('available', self.info), True)
        panel = self.overlay._update_prompt_dialog.install_panel
        prepared = Mock()
        with patch('voxgo.update.installer.prepare_update', return_value=prepared), \
                patch('voxgo.update.installer.launch_update') as install:
            panel.button.click()
            panel.cancel_button.click()
            self.wait_until(lambda: not panel.busy)
        prepared.cleanup.assert_called_once()
        install.assert_not_called()
        self.shutdown.assert_not_called()

    def test_turning_off_automatic_updates_with_a_staged_patch_withdraws_restart(self):
        self.overlay.show_settings()
        settings = self.overlay._settings_dialog
        self.addCleanup(settings.close)
        self.overlay.handle_update_check_result(self.ready)
        dialog = self.overlay._update_prompt_dialog
        self.assertTrue(dialog.isVisible())
        settings.update_enabled_check.setChecked(False)
        self.assertFalse(dialog.isVisible())
        self.assertIsNone(self.overlay._pending_update)
        self.assertTrue(settings.update_now_button.isHidden())
        self.shutdown.assert_not_called()

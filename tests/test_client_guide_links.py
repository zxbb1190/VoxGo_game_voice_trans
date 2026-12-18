"""Exercise real client controls without launching a browser or contacting a service."""
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.parse import unquote

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from voxgo.config.loader import default_app_config
from voxgo.i18n import set_qt_ui_language
from voxgo.ui.api_setup import ApiConfigurationRequiredDialog
from voxgo.ui.config_models import HotkeyConfig, OverlayConfig
from voxgo.ui.dialogs import FirstRunWizard
from voxgo.ui.guide import GuideButton
from voxgo.ui.settings_dialog import SettingsDialog


class ClientGuideLinksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def setUp(self):
        self.config = default_app_config()
        self.config.app.language = 'zh-CN'
        self.config.translation.api_key = ''
        self.addCleanup(set_qt_ui_language, 'zh-CN')
        browser = patch('webbrowser.open', return_value=True)
        self.browser = browser.start()
        self.addCleanup(browser.stop)

    def show(self, dialog):
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.hide)
        dialog.show()
        self.qt.processEvents()
        return dialog

    def wizard(self):
        return self.show(FirstRunWizard(self.config.audio, self.config.translation, app_config=self.config.app))

    def settings(self):
        return self.show(SettingsDialog(OverlayConfig(), HotkeyConfig(), app_config=self.config.app,
                                        translation_config=self.config.translation))

    def check_link(self, dialog, path):
        self.browser.assert_not_called()
        button = dialog.guide_button
        self.assertTrue(button.isVisible())
        self.assertFalse(button.autoDefault())
        QTest.mouseClick(button, Qt.LeftButton)
        self.browser.assert_called_once_with('https://voxgo.cn/' + path)
        self.browser.reset_mock()
        self.assertTrue(dialog.isVisible())

    def test_wizard_preserves_focus_input_and_navigation(self):
        wizard = self.wizard()
        self.assertIs(wizard.focusWidget(), wizard.wizard_language_combo)
        self.check_link(wizard, 'guide/#setup')
        wizard.online_start.click()
        wizard.wizard_api_key_input.setText('test-only-value')
        self.check_link(wizard, 'guide/#api')
        self.assertEqual(wizard.stack.currentIndex(), 1)
        self.assertEqual(wizard.wizard_api_key_input.text(), 'test-only-value')
        wizard.next_button.click()
        self.check_link(wizard, 'guide/#audio')
        wizard.next_button.click()
        self.check_link(wizard, 'guide/#keys')
        self.assertFalse(wizard._completed)
        wizard.back_button.click()
        wizard.back_button.click()
        wizard.back_button.click()
        wizard.offline_start.click()
        self.check_link(wizard, 'guide/#offline')

    def test_incomplete_api_prompt_keeps_default_action(self):
        dialog = self.show(ApiConfigurationRequiredDialog('zh-CN'))
        self.check_link(dialog, 'guide/#api')
        self.assertTrue(dialog.configure_button.isDefault())
        self.assertEqual(dialog.result(), 0)
        QTest.keyClick(dialog, Qt.Key_Return)
        self.assertEqual(dialog.result(), dialog.CONFIGURE)

    def test_settings_tracks_provider_endpoint_and_page_without_sending_user_input(self):
        dialog = self.settings()
        self.check_link(dialog, 'guide/')
        dialog.navigation.button(1).click()
        dialog.api_key_input.setText('test-only-value')
        dialog.endpoint_input.setText('https://api.siliconflow.cn/v1/')
        self.check_link(dialog, 'guide/#api')
        dialog.endpoint_input.setText('https://example.invalid/private?token=test-only-value')
        self.check_link(dialog, 'guide/#providers')
        dialog.provider_combo.setCurrentIndex(dialog.provider_combo.findData('local'))
        self.check_link(dialog, 'guide/#offline')
        dialog.provider_combo.setCurrentIndex(dialog.provider_combo.findData('google'))
        self.check_link(dialog, 'guide/#providers:~:text=Google%20Cloud%20Translation%20%C2%B7%20Basic%20v2')
        for index, fragment in [(2, '#audio'), (3, '#performance'), (4, ''), (5, '#keys'),
                                (6, '#updates'), (7, '#help'), (8, '#updates')]:
            dialog.navigation.button(index).click()
            self.check_link(dialog, 'guide/' + fragment)

    def test_language_changes_match_published_guide_pages(self):
        wizard = self.wizard()
        settings = self.settings()
        for language, prefix in [('en-US', 'en/'), ('ja-JP', 'ja/'), ('ko-KR', 'ko/'),
                                 ('ru-RU', 'ru/'), ('zh-CN', '')]:
            with self.subTest(language=language):
                wizard.wizard_language_combo.setCurrentIndex(wizard.wizard_language_combo.findData(language))
                self.check_link(wizard, prefix + 'guide/#setup')
                settings.navigation.button(0).click()
                settings.ui_language_combo.setCurrentIndex(settings.ui_language_combo.findData(language))
                self.check_link(settings, prefix + 'guide/')
                settings.navigation.button(1).click()
                self.check_link(settings, prefix + 'guide/#api')
                page = (Path(__file__).resolve().parents[1] / 'docs' / prefix / 'guide/index.html').read_text('utf-8')
                for topic in ('setup', 'api', 'providers', 'google', 'offline', 'audio',
                              'keys', 'performance', 'updates', 'help'):
                    button = GuideButton(language, topic)
                    anchor, _, text = button.url.split('#')[1].partition(':~:text=')
                    self.assertIn(f'id="{anchor}"', page)
                    if text:
                        self.assertIn(unquote(text), page)
                    if prefix != 'en/':
                        self.assertNotEqual(button.text(), GuideButton('en-US', topic).text())

    def test_failed_browser_launch_shows_the_address(self):
        wizard = self.wizard()
        self.browser.return_value = False
        with patch('voxgo.ui.guide.QMessageBox.information') as message:
            self.check_link(wizard, 'guide/#setup')
        self.assertEqual(message.call_args.args[-1], 'https://voxgo.cn/guide/#setup')

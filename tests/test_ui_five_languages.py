"""UI localization contracts. No downloads, external API, real settings or audio."""
import ast
import copy
import os
from pathlib import Path
from string import Formatter
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt5.QtCore import QCoreApplication
from PyQt5.QtWidgets import QApplication, QFormLayout, QLabel, QMessageBox, QTabWidget
from voxgo.i18n import (
    UI_LANGUAGE_OPTIONS, normalize_ui_language, ui_text, localize_text, set_qt_ui_language,
)
from voxgo.i18n_messages import MESSAGES
from voxgo.config.loader import load_config, save_user_settings
from voxgo.translation import TranslationConfig
from voxgo.ui.config_models import OverlayConfig, HotkeyConfig, RuntimeConfig, WhisperDeviceConfig, _build_feedback_report, DebugConfig
from voxgo.ui.settings_dialog import SettingsDialog
from voxgo.ui.dialogs import FirstRunWizard, FullscreenHelpDialog, UpdatePromptDialog
from voxgo.ui.overlay_window import GameOverlay, TranslationItem
from voxgo.asr.model_download_notice import ModelDownloadNoticeFormatter
from voxgo.asr.whisper_engine import ModelDownloadProgress
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
NEW = ('ja-JP','ko-KR','ru-RU')


class UiFiveLanguageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def tearDown(self):
        set_qt_ui_language('zh-CN')
        self.qt.processEvents()

    def test_gpu_and_auto_profile_apply_on_selection_only(self):
        for language, _ in UI_LANGUAGE_OPTIONS:
            with self.subTest(language=language), patch('voxgo.runtime.cuda_runtime.cuda_device_available', return_value=True):
                d = SettingsDialog(OverlayConfig(), HotkeyConfig(), app_config=RuntimeConfig(language=language))
                fast = d.latency_mode_combo.findData("fast")
                threads = d.cpu_threads_spin
                for choice in ("cuda", "auto"):
                    threads.setValue(4)
                    d.whisper_device_combo.setCurrentIndex(d.whisper_device_combo.findData(choice))
                    self.assertEqual(d.latency_mode_combo.currentData(), "balanced")
                    self.assertFalse(d.latency_mode_combo.model().item(fast).isEnabled())
                    self.assertFalse(threads.isEnabled())
                    self.assertTrue(d.device_hint.text())
                    d.latency_mode_combo.setCurrentIndex(d.latency_mode_combo.findData("accurate"))
                    d._fill_latency_modes()
                    self.assertEqual(d.latency_mode_combo.currentData(), "accurate")
                    self.assertFalse(threads.isEnabled())
                    d.whisper_device_combo.setCurrentIndex(d.whisper_device_combo.findData("cpu"))
                    self.assertTrue(threads.isEnabled())
                    self.assertEqual(threads.value(), 2)
                    self.assertEqual(d.latency_mode_combo.currentData(), "fast")
                    self.assertTrue(d.latency_mode_combo.model().item(fast).isEnabled())
                with patch('voxgo.runtime.cuda_runtime.cuda_device_available', return_value=False):
                    d.whisper_device_combo.setCurrentIndex(d.whisper_device_combo.findData("auto"))
                    threads.setValue(3)
                    d._fill_latency_modes()
                    self.assertTrue(threads.isEnabled())
                    self.assertEqual((d.whisper_config.device, d.whisper_config.cpu_threads), ("auto", 3))
                d.close()

    def test_advanced_response_mode_and_speech_selectors_stay_in_sync(self):
        dialog = SettingsDialog(OverlayConfig(), HotkeyConfig(), whisper_config=WhisperDeviceConfig(device="cpu"))
        try:
            advanced, speech = dialog.tuning_latency_mode_combo, dialog.latency_mode_combo
            advanced.setCurrentIndex(advanced.findData("custom"))
            self.assertEqual(speech.currentData(), "custom")
            self.assertTrue(dialog.chunk_duration_spin.isEnabled())
            dialog.chunk_duration_spin.setValue(160)
            self.assertEqual(dialog._current_audio_config().chunk_duration_ms, 160)
            speech.setCurrentIndex(speech.findData("balanced"))
            self.assertEqual(advanced.currentData(), "balanced")
            self.assertFalse(dialog.chunk_duration_spin.isEnabled())
            with patch('voxgo.runtime.cuda_runtime.cuda_device_available', return_value=True):
                dialog.whisper_device_combo.setCurrentIndex(dialog.whisper_device_combo.findData("cuda"))
                for combo in (speech, advanced):
                    self.assertEqual(combo.currentData(), "balanced")
                    self.assertFalse(combo.model().item(combo.findData("fast")).isEnabled())
        finally:
            dialog.close()

    def test_async_device_list_does_not_clear_saved_source_or_overwrite_edits(self):
        from voxgo.audio.capture import AudioConfig
        selected = AudioConfig(input_device_index=3, input_device_name="Speakers", input_device_id="stable")
        dialog = SettingsDialog(OverlayConfig(), HotkeyConfig(), audio_config=selected)
        try:
            self.assertEqual(dialog.audio_device_combo.currentData()["device_id"], "stable")
            dialog._collect_values()
            self.assertEqual(dialog.audio_config.input_device_id, "stable")
            dialog.chunk_duration_spin.blockSignals(True)
            dialog.chunk_duration_spin.setValue(160)
            dialog.set_audio_devices([{"index": 8, "name": "Speakers", "device_id": "stable"}])
            self.assertEqual(dialog.audio_device_combo.currentData()["index"], 8)
            self.assertEqual(dialog.chunk_duration_spin.value(), 160)
        finally:
            dialog.close()

    def test_mobile_qr_explains_the_action_in_each_language(self):
        for language, _ in UI_LANGUAGE_OPTIONS:
            from voxgo.mobile.pairing import MobileStatus
            status = MobileStatus()
            action = Mock()
            overlay = GameOverlay(app_config=RuntimeConfig(language=language),
                                  mobile_status=lambda: status, mobile_action=action)
            try:
                title = localize_text(language, "View translations on your phone")
                self.assertEqual(overlay._qr_popup.windowTitle(), title)
                self.assertEqual(overlay._qr_button.toolTip(), title)
                popup = overlay._qr_popup
                self.assertEqual(popup.heading.text(), localize_text(language, "Mobile subtitles are off"))
                self.assertTrue(popup.code.isHidden())
                popup.primary.click()
                action.assert_called_with("enable")
                status = MobileStatus(enabled=True, pairing_url="http://127.0.0.1/mobile#secret")
                popup.refresh()
                self.assertEqual(popup.heading.text(), localize_text(language, "Scan to view translations"))
                self.assertFalse(popup.code.toolTip())
                popup.primary.click()
                action.assert_called_with("invite")
                status = MobileStatus(enabled=True, authorized=1)
                popup.refresh()
                self.assertTrue(popup.code.isHidden())
                self.assertFalse(popup.code._text)
                popup.disconnect.click()
                action.assert_called_with("disable")
            finally:
                overlay.close()

    def test_proxy_controls_preserve_manual_address_in_all_five_languages(self):
        for language, _ in UI_LANGUAGE_OPTIONS:
            with self.subTest(language=language):
                config = TranslationConfig(proxy_mode="manual", proxy_host="localhost", proxy_port=8123)
                dialog = SettingsDialog(OverlayConfig(), HotkeyConfig(), translation_config=config,
                                        app_config=RuntimeConfig(language=language))
                panel = dialog.proxy_panel
                self.assertEqual(panel.title(), localize_text(language, "Network proxy"))
                self.assertEqual(panel.port.value(), 8123)
                self.assertFalse(panel.host.isHidden())
                panel.mode.setCurrentIndex(panel.mode.findData("direct"))
                self.assertTrue(panel.host.isHidden())
                panel.mode.setCurrentIndex(panel.mode.findData("manual"))
                self.assertEqual(panel.host.text(), "localhost")
                panel.port.setValue(9001)
                dialog._collect_values()
                self.assertEqual(dialog.translation_config.proxy_port, 9001)
                dialog.close()

    def test_rejected_gpu_is_explained_in_the_speech_tab_and_clears(self):
        from PyQt5.QtTest import QTest
        for language, _ in UI_LANGUAGE_OPTIONS:
            with self.subTest(language=language):
                d = SettingsDialog(OverlayConfig(), HotkeyConfig(), app_config=RuntimeConfig(language=language))
                def reject_cuda(_overlay, _hotkeys, audio, _translation, whisper, *_):
                    if whisper.device == "cuda":
                        whisper.device, audio.latency_mode = "cpu", "fast"
                d.settings_changed.connect(reject_cuda)
                d.gpu_warning_timer.setInterval(15)
                cuda = d.whisper_device_combo.findData("cuda")
                self.assertTrue(d.gpu_warning.isHidden())
                d.whisper_device_combo.setCurrentIndex(cuda)
                self.assertEqual(d.whisper_device_combo.currentData(), "cpu")
                self.assertFalse(d.gpu_warning.isHidden())
                self.assertIn("NVIDIA", d.gpu_warning.text())
                self.assertTrue(d.gpu_warning_timer.isActive())
                for _ in range(50):
                    QTest.qWait(10)
                    if d.gpu_warning.isHidden():
                        break
                self.assertTrue(d.gpu_warning.isHidden())
                d.whisper_device_combo.setCurrentIndex(cuda)
                self.assertFalse(d.gpu_warning.isHidden())
                d.whisper_device_combo.setCurrentIndex(d.whisper_device_combo.findData("auto"))
                self.assertTrue(d.gpu_warning.isHidden())
                d.close()

    def test_language_codes_autonyms_and_legacy_settings_roundtrip(self):
        self.assertEqual([c for c,_ in UI_LANGUAGE_OPTIONS],['zh-CN','en-US',*NEW])
        for alias,code in (('ja_JP','ja-JP'),('日本語','ja-JP'),('한국어','ko-KR'),('ru','ru-RU'),('Русский','ru-RU'),('zh_CN','zh-CN'),('English','en-US')):
            self.assertEqual(normalize_ui_language(alias),code)
        for language in ('zh-CN','en-US',*NEW):
            with tempfile.TemporaryDirectory() as tmp:
                app=load_config(runtime_dir=Path(tmp))
                before=copy.deepcopy(app.translation.__dict__)
                # The existing settings loader canonicalizes an absent cache.
                before['local_phrase_cache'] = before['local_phrase_cache'] or {}
                app.app.language=language
                save_user_settings(app,runtime_dir=Path(tmp))
                loaded=load_config(runtime_dir=Path(tmp))
                self.assertEqual(loaded.app.language,language)
                self.assertEqual(loaded.translation.__dict__,before)

    def test_catalog_preserves_every_format_field_and_translates_all_new_locales(self):
        fields=lambda s: sorted(f for _,f,_,_ in Formatter().parse(s) if f is not None)
        for english,values in MESSAGES.items():
            self.assertEqual(fields(english),fields(values[0]))
            for language,translated in zip(NEW,values[1:]):
                with self.subTest(key=english,locale=language):
                    self.assertTrue(translated.strip())
                    self.assertEqual(fields(english),fields(translated))
                    self.assertNotIn('当前语言质量',translated)

    def test_ui_text_call_sites_have_no_untranslated_catalog_keys(self):
        def texts(node):
            if isinstance(node,ast.Constant) and isinstance(node.value,str):return [node.value]
            if isinstance(node,ast.IfExp):return texts(node.body)+texts(node.orelse)
            if isinstance(node,ast.JoinedStr):
                parts=[];n=0
                for value in node.values:
                    if isinstance(value,ast.Constant):parts.append(value.value.replace('{','{{').replace('}','}}'))
                    else:parts.append('{'+str(n)+'}');n+=1
                return [''.join(parts)]
            return []
        missing=[]
        for path in (ROOT/'voxgo').rglob('*.py'):
            if path.name.startswith('i18n'):continue
            for node in ast.walk(ast.parse(path.read_text('utf-8-sig'))):
                if not isinstance(node,ast.Call):continue
                name=node.func.id if isinstance(node.func,ast.Name) else node.func.attr if isinstance(node.func,ast.Attribute) else ''
                if name not in ('_tr','ui_text','tr_text'):continue
                args=node.args[1:] if name in ('_tr','ui_text') else node.args
                if len(args)!=2:continue
                for english in texts(args[1]):
                    if english.strip() and english not in MESSAGES:missing.append((str(path.relative_to(ROOT)),node.lineno,english))
        self.assertEqual(missing,[])

    def test_dynamic_notices_keep_data_and_real_subtitles_verbatim(self):
        raw='[翻译错误 503] request ID abc {literal}; https://localhost/test'
        for language in NEW:
            notice=localize_text(language,raw)
            self.assertNotIn('翻译错误',notice)
            self.assertIn('503',notice)
            self.assertIn('request ID abc {literal}; https://localhost/test',notice)
            self.assertNotIn('Offline translation model is not ready',localize_text(language,
                '[翻译失败] Offline translation model is not ready; download it in Settings first'))
            self.assertNotEqual(notice,raw)
            overlay=GameOverlay(app_config=RuntimeConfig(language=language))
            self.addCleanup(overlay.close)
            normal=TranslationItem('source','Test failed: player callsign',10,copyable=True)
            html=overlay._format_item(normal,1.)
            self.assertIn('Test failed: player callsign',html)
            self.assertEqual(normal.translated,'Test failed: player callsign')
            error=TranslationItem('original speech','[翻译不完整] 服务商达到输出上限，未显示截断译文。请检查 max_tokens 设置。',10)
            self.assertNotIn('翻译不完整',overlay._format_item(error,1.))
            self.assertFalse(error.copyable)
            self.assertIn('翻译不完整',error.translated)  # presentation only
            overlay.close()

    def test_language_selector_and_translation_choices_are_clear_in_every_locale(self):
        wizard = FirstRunWizard(None, TranslationConfig(source_lang='en', target_lang='zh'))
        self.addCleanup(wizard.close)
        wizard.show()
        languages = {
            'zh-CN': ('中文', '英语', '日语', '韩语', '俄语'),
            'en-US': ('Chinese', 'English', 'Japanese', 'Korean', 'Russian'),
            'ja-JP': ('中国語', '英語', '日本語', '韓国語', 'ロシア語'),
            'ko-KR': ('중국어', '영어', '일본어', '한국어', '러시아어'),
            'ru-RU': ('китайский', 'английский', 'японский', 'корейский', 'русский'),
        }
        for code, names in languages.items():
            with self.subTest(locale=code):
                wizard.wizard_language_combo.setCurrentIndex(wizard.wizard_language_combo.findData(code))
                self.assertEqual(wizard.wizard_language_label.text(), 'Language')
                self.assertTrue(wizard.offline_start.isVisible() and wizard.online_start.isVisible())
                for i, name in enumerate(names):
                    self.assertEqual(name.casefold() in wizard.offline_start.text().casefold(), i < 2)
                    self.assertIn(name.casefold(), wizard.online_start.text().casefold())

                dialog = SettingsDialog(OverlayConfig(), HotkeyConfig(), app_config=RuntimeConfig(language=code))
                labels = [form.labelForField(dialog.ui_language_combo) for form in dialog.findChildren(QFormLayout)]
                self.assertEqual([label.text() for label in labels if label is not None], ['Language'])
                dialog.close()

    def test_settings_and_wizard_show_five_languages_without_consent_or_route_changes(self):
        for language in NEW:
            with self.subTest(language=language):
                runtime=RuntimeConfig(language=language,telemetry_consent='denied')
                translation=TranslationConfig(source_lang='ja',target_lang='ru')
                whisper=WhisperDeviceConfig(multilingual_asr_strategy='legacy')
                dialog=SettingsDialog(OverlayConfig(),HotkeyConfig(),translation_config=translation,app_config=runtime,whisper_config=whisper)
                self.addCleanup(dialog.close)
                self.assertEqual(dialog.ui_language_combo.count(),5)
                self.assertEqual(dialog.windowTitle(),ui_text(language,'浮窗设置','Overlay Settings'))
                self.assertEqual(dialog.provider_combo.currentText(),localize_text(language,'OpenAI-compatible'))
                self.assertEqual(dialog.local_model_panel.models.currentText(),localize_text(language,'OPUS-MT English ↔ Chinese (CPU)'))
                self.assertNotEqual(dialog.findChild(QTabWidget).tabText(0),'Appearance')
                self.assertEqual(dialog.privacy_title.text(),ui_text(language,'愿意帮助 VoxGo 改进体验','Help improve VoxGo'))
                self.assertFalse(dialog.telemetry_consent_check.isChecked())
                self.assertNotIn('Optional Full',dialog.privacy_notice.toolTip())
                self.assertEqual(translation.source_lang,'ja');self.assertEqual(translation.target_lang,'ru')
                self.assertEqual(whisper.multilingual_asr_strategy,'legacy')
                self.assertEqual(runtime.telemetry_consent,'denied')
                dialog.close()
                wizard=FirstRunWizard(None,translation,app_config=runtime,whisper_config=whisper)
                self.addCleanup(wizard.close)
                for code in NEW:
                    wizard.wizard_language_combo.setCurrentIndex(wizard.wizard_language_combo.findData(code))
                    self.assertEqual(wizard.wizard_language_title.text(),ui_text(code,'选择界面语言','Choose Your Interface Language'))
                    self.assertEqual((translation.source_lang,translation.target_lang),('ja','ru'))
                    self.assertEqual(runtime.telemetry_consent,'denied')
                wizard.close()

    def test_qt_buttons_and_unowned_text_never_become_blank(self):
        original_family=self.qt.font().family()
        for language in NEW:
            set_qt_ui_language(language)
            box=QMessageBox(QMessageBox.Question,'VoxGo','fixture',QMessageBox.Yes|QMessageBox.No|QMessageBox.Cancel)
            for flag,key in ((QMessageBox.Yes,'&Yes'),(QMessageBox.No,'&No'),(QMessageBox.Cancel,'Cancel')):
                self.assertEqual(box.button(flag).text(),localize_text(language,key))
            self.assertEqual(QCoreApplication.translate('unowned','do not blank me'),'do not blank me')
            box.close()
        set_qt_ui_language('en-US')
        self.assertEqual(self.qt.font().family(),original_family)

    def test_settings_picker_reopens_in_new_language_preserving_tab_fields_and_direction(self):
        current=['zh-CN']
        def changed(*configs):
            app_config=configs[5]
            if app_config.language != current[0]:
                current[0]=app_config.language
                overlay.app_config=app_config
                overlay.refresh_language()
        translation=TranslationConfig(source_lang='ja',target_lang='ru',model='ui-fixture-only',api_key='')
        overlay=GameOverlay(translation_config=translation,on_settings_changed=changed)
        self.addCleanup(overlay.close)
        overlay.show_settings();self.qt.processEvents()
        for language in (*NEW,'en-US','zh-CN'):
            dialog=overlay._settings_dialog
            dialog.findChild(QTabWidget).setCurrentIndex(1)
            dialog.ui_language_combo.setCurrentIndex(dialog.ui_language_combo.findData(language))
            self.qt.processEvents();self.qt.processEvents()
            fresh=overlay._settings_dialog
            self.assertIsNot(fresh,dialog)
            self.assertEqual(fresh.windowTitle(),ui_text(language,'浮窗设置','Overlay Settings'))
            self.assertEqual(fresh.findChild(QTabWidget).currentIndex(),1)
            self.assertEqual(fresh.model_input.text(),'ui-fixture-only')
            self.assertEqual((translation.source_lang,translation.target_lang),('ja','ru'))
            self.assertEqual(fresh.api_key_input.text(),'')
        overlay._settings_dialog.close()
        overlay.close()

    def test_open_update_dialog_relocalizes_without_restarting_installation_or_rewriting_notes(self):
        from voxgo.update.checker import UpdateInfo
        update=UpdateInfo(latest='9.0.0',notes_en=['External release note: keep exactly.'])
        dialog=UpdatePromptDialog(update,'0.5.3',lambda version:None,ui_language='en-US')
        self.addCleanup(dialog.close)
        dialog.install_panel.busy=True
        dialog.install_panel.status.setText('Downloading: 50% · 1 MB/s · elapsed 2s · about 2s left')
        for language in NEW:
            dialog.refresh_language(language)
            self.assertEqual(dialog.windowTitle(),ui_text(language,'发现新版本','Update Available'))
            self.assertIn('External release note: keep exactly.',dialog.message_label.text())
            self.assertTrue(dialog.install_panel.busy)
            self.assertNotIn('Downloading:',dialog.install_panel.status.text())
        dialog.install_panel.busy=False
        dialog.close()

    def test_model_progress_feedback_and_help_are_localized_with_metadata_kept(self):
        for language in NEW:
            cfg=SimpleNamespace(app=SimpleNamespace(language=language),whisper=SimpleNamespace(model_size='base',model_download_source='modelscope'))
            formatter=ModelDownloadNoticeFormatter(lambda:cfg)
            progress=ModelDownloadProgress(status='checking',model_name='base',repo_id='repo/base',source='ModelScope 国内源')
            message=formatter.format(progress)
            self.assertIn('repo/base',message);self.assertNotIn('正在检查',message);self.assertNotIn('Checking the local cache',message)
            self.assertNotIn('Model:',message);self.assertNotIn('Repository:',message)
            feedback=_build_feedback_report(TranslationConfig(),WhisperDeviceConfig(),DebugConfig(),'0.5.3','unused',{},'',language)
            self.assertNotIn('### Basic Info',feedback)
            help=FullscreenHelpDialog(HotkeyConfig(),language)
            self.addCleanup(help.close)
            self.assertNotIn('If the overlay does not appear',' '.join(x.text() for x in help.findChildren(QLabel)))
            help.close()

"""Dialog windows used by the VoxGo overlay UI."""

import webbrowser
from typing import Callable, List, Optional

from PyQt5.QtCore import Qt, pyqtSignal
from voxgo.ui.theme import style_dialog, scroll_page, divider, Segments, AudioDeviceCombo, size_dialog
from voxgo.ui.settings_shell import brand_row
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from voxgo.ui.proxy_settings import ProxyPanel
from voxgo.ui.translation_status import ProbeStatus
from voxgo.app_info import APP_VERSION
from voxgo.audio.capture import AudioConfig
from voxgo.i18n import UI_LANGUAGE_OPTIONS, UI_LANGUAGE_ZH, uses_english_source, normalize_ui_language, localized_output, localize_text, set_qt_ui_language
from voxgo.translation import TRANSLATION_PROVIDERS, TranslationConfig, normalize_translation_provider
from voxgo.update.checker import UpdateInfo
from voxgo.ui.download_panels import LocalModelPanel, UpdateInstallPanel
from voxgo.ui.api_setup import ApiConfigurationRequiredDialog, missing_api_field
from voxgo.ui.guide import GuideButton, translation_topic
from voxgo.ui.config_models import (
    AudioDeviceConfig,
    DebugConfig,
    HotkeyConfig,
    RuntimeConfig,
    WhisperDeviceConfig,
    _build_feedback_report,
    _copy_audio_config,
    _hotkey_label,
    _hotkey_label_for_ui,
    _start_button_cooldown,
    _tr,
)
from voxgo.ui.widgets import AudioTestPanel, TranslationTestRunner
from voxgo.languages import LOCAL_DIRECTIONS, normalize_language_flow


class FeedbackDialog(QDialog):
    def __init__(self, report_text: str, ui_language: str = UI_LANGUAGE_ZH, parent=None):
        super().__init__(parent)
        style_dialog(self)
        self._ui_language = normalize_ui_language(ui_language)
        self.setWindowTitle(_tr(self._ui_language, "提交反馈", "Submit Feedback"))
        self.setWindowFlags(self.windowFlags() | Qt.Tool)
        layout = QVBoxLayout()
        label = QLabel(_tr(
            self._ui_language,
            "复制下面的诊断模板，到 GitHub Issue 里补充问题描述。",
            "Copy the diagnostic template below into a GitHub Issue and add your own description.",
        ))
        label.setWordWrap(True)
        self.text = QPlainTextEdit(report_text)
        self.text.setMinimumSize(640, 360)
        button_row = QHBoxLayout()
        copy_button = QPushButton(_tr(self._ui_language, "复制诊断信息", "Copy Diagnostics"))
        open_button = QPushButton(_tr(self._ui_language, "打开 Issue", "Open Issue"))
        close_button = QPushButton(_tr(self._ui_language, "关闭", "Close"))
        copy_button.clicked.connect(self._copy)
        open_button.clicked.connect(self._open_issue)
        close_button.clicked.connect(self.close)
        button_row.addWidget(copy_button)
        button_row.addWidget(open_button)
        button_row.addStretch()
        button_row.addWidget(close_button)
        layout.addWidget(label)
        layout.addWidget(self.text)
        layout.addLayout(button_row)
        self.setLayout(layout)

    def _copy(self):
        QApplication.clipboard().setText(self.text.toPlainText())

    def _open_issue(self):
        from voxgo.app_info import GITHUB_ISSUES_URL
        webbrowser.open(GITHUB_ISSUES_URL)


class UpdatePromptDialog(QDialog):
    def __init__(
        self,
        update: UpdateInfo,
        current_version: str,
        on_ignore: Callable[[str], None],
        ui_language: str = UI_LANGUAGE_ZH,
        parent=None,
        *,
        patch_ready=False,
    ):
        super().__init__(parent)
        style_dialog(self)
        self._ui_language = normalize_ui_language(ui_language)
        self.setWindowTitle(_tr(self._ui_language, "发现新版本", "Update Available"))
        self.setWindowFlags(self.windowFlags() | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.patch_ready = patch_ready
        self._update = update
        self._current_version = current_version or APP_VERSION
        self._on_ignore = on_ignore
        self._on_shutdown = getattr(parent, "_request_shutdown", None)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(14)
        title = QLabel(f"VoxGo  v{self._current_version}  →  v{self._update.latest}")
        title.setTextFormat(Qt.PlainText)
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        message = QLabel(self._build_message())
        self.message_label = message
        message.setTextFormat(Qt.PlainText)
        message.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        message.setWordWrap(True)
        message.setTextInteractionFlags(Qt.TextSelectableByMouse)
        notes = scroll_page(message)
        notes.setVisible(bool(message.text()))
        layout.addWidget(notes, 1)
        layout.addWidget(divider())
        self.install_panel = UpdateInstallPanel(
            self._update, self._ui_language, self._on_shutdown, self, patch_ready=self.patch_ready, immediate=True,
        )
        layout.addWidget(self.install_panel)

        button_row = QHBoxLayout()
        open_button = QPushButton(_tr(self._ui_language, "打开下载页", "Open Downloads"))
        later_button = QPushButton(_tr(self._ui_language, "稍后更新", "Update later"))
        ignore_button = QPushButton(_tr(self._ui_language, "忽略此版本", "Ignore This Version"))
        self.open_button, self.later_button, self.ignore_button = open_button, later_button, ignore_button
        open_button.clicked.connect(self._open_download_page)
        later_button.clicked.connect(self.close)
        ignore_button.clicked.connect(self._ignore_version)
        open_button.setVisible(not self.patch_ready)
        ignore_button.setVisible(not self.patch_ready and not self._update.mandatory)
        for button in (open_button, later_button, ignore_button):
            button.setAutoDefault(False)
            self.install_panel.busy_changed.connect(button.setDisabled)
        button_row.addWidget(open_button)
        button_row.addWidget(ignore_button)
        button_row.addStretch()
        button_row.addWidget(later_button)
        button_row.addWidget(self.install_panel.button)
        layout.addLayout(button_row)
        self.setLayout(layout)
        self.resize(540, 374 if message.text() else 190)

    def refresh_language(self, language):
        self._ui_language = normalize_ui_language(language)
        self.setWindowTitle(_tr(language, "发现新版本", "Update Available"))
        self.message_label.setText(self._build_message())
        for button, zh, en in ((self.open_button, "打开下载页", "Open Downloads"),
                               (self.later_button, "稍后更新", "Update later"),
                               (self.ignore_button, "忽略此版本", "Ignore This Version")):
            button.setText(_tr(language, zh, en))
        self.install_panel.language = self._ui_language
        self.install_panel.refresh_source_labels()
        for widget in (self.install_panel.button, self.install_panel.status):
            widget.setText(localize_text(language, widget.text()))

    def reject(self):
        if not self.install_panel.busy:
            self.install_panel.discard()
            super().reject()

    def closeEvent(self, event):
        if self.install_panel.busy:
            event.ignore()
        else:
            self.install_panel.discard()
            super().closeEvent(event)

    def _build_message(self) -> str:
        localized = self._update.notes_en if uses_english_source(self._ui_language) else self._update.notes_zh
        return "\n\n".join(f"•  {note}" for note in (localized or self._update.notes))

    def _open_download_page(self):
        url = (
            self._update.release_url
            or self._update.download_lite_url
            or self._update.download_full_url
            or getattr(self._update, "download_full_cuda_url", "")
        )
        if url:
            webbrowser.open(url)
        self.close()

    def _ignore_version(self):
        if self._on_ignore:
            self._on_ignore(self._update.latest)
        self.close()


class FullscreenHelpDialog(QDialog):
    def __init__(self, hotkeys: HotkeyConfig, ui_language: str = UI_LANGUAGE_ZH, parent=None):
        super().__init__(parent)
        style_dialog(self)
        self._ui_language = normalize_ui_language(ui_language)
        self.setWindowTitle(_tr(self._ui_language, "全屏兼容说明", "Fullscreen Compatibility"))
        self.setWindowFlags(self.windowFlags() | Qt.Tool)
        hotkeys = hotkeys or HotkeyConfig()

        layout = QVBoxLayout()
        if uses_english_source(self._ui_language):
            message_text = (
                "If the overlay does not appear in exclusive fullscreen games, switch the game to borderless windowed or windowed fullscreen first.\n\n"
                "Place the overlay on the desktop before locking it. Locked mode reduces mouse interference.\n\n"
                f"Hotkeys available in-game: {_hotkey_label_for_ui(hotkeys.toggle_overlay, self._ui_language)} show/hide, "
                f"{_hotkey_label_for_ui(hotkeys.toggle_translation, self._ui_language)} pause/resume, "
                f"{_hotkey_label_for_ui(hotkeys.clear_history, self._ui_language)} clear subtitles.\n\n"
                "If the game runs as administrator, run VoxGo as administrator as well for more reliable hotkeys and always-on-top behavior."
            )
        else:
            message_text = (
                "如果独占全屏游戏里看不到浮窗，请优先把游戏显示模式改成无边框窗口或窗口化全屏。\n\n"
                "建议先在桌面把浮窗拖到合适位置，再点击锁定。锁定后浮窗会减少鼠标干扰。\n\n"
                f"全屏中可用热键控制：{_hotkey_label(hotkeys.toggle_overlay)} 显示/隐藏，"
                f"{_hotkey_label(hotkeys.toggle_translation)} 暂停/恢复，"
                f"{_hotkey_label(hotkeys.clear_history)} 清空字幕。\n\n"
                "如果游戏以管理员身份运行，VoxGo 也需要用管理员身份启动，热键和置顶才更稳定。"
            )
        message = QLabel(localize_text(self._ui_language, message_text))
        message.setWordWrap(True)
        message.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(message)

        button_row = QHBoxLayout()
        close_button = QPushButton(_tr(self._ui_language, "知道了", "Got It"))
        close_button.clicked.connect(self.close)
        button_row.addStretch()
        button_row.addWidget(close_button)
        layout.addLayout(button_row)
        self.setLayout(layout)
        self.resize(520, 300)


@localized_output("ui_language")
def _build_help_text(hotkeys: HotkeyConfig, ui_language: str = UI_LANGUAGE_ZH) -> str:
    hotkeys = hotkeys or HotkeyConfig()
    ui_language = normalize_ui_language(ui_language)
    if uses_english_source(ui_language):
        return (
            "Fullscreen compatibility\n"
            "If the overlay does not appear in exclusive fullscreen games, switch the game to borderless windowed or windowed fullscreen first.\n"
            "Place the overlay on the desktop before locking it to reduce mouse interference.\n"
            "If the game runs as administrator, run VoxGo as administrator as well for more reliable hotkeys and always-on-top behavior.\n\n"
            "Current hotkeys\n"
            f"{_hotkey_label_for_ui(hotkeys.toggle_overlay, ui_language)}: Show/hide overlay\n"
            f"{_hotkey_label_for_ui(hotkeys.toggle_translation, ui_language)}: Pause/resume translation\n"
            f"{_hotkey_label_for_ui(hotkeys.clear_history, ui_language)}: Clear subtitles\n"
            f"{_hotkey_label_for_ui(getattr(hotkeys, 'toggle_lock', ''), ui_language)}: Lock/unlock overlay\n"
            f"{_hotkey_label_for_ui(getattr(hotkeys, 'toggle_compact', ''), ui_language)}: Toggle compact mode\n"
            f"{_hotkey_label_for_ui(hotkeys.toggle_display_mode, ui_language)}: " + _tr(ui_language, "切换字幕模式", "Switch subtitle mode") + "\n"
            f"{_hotkey_label_for_ui(hotkeys.hold_history, ui_language)}: " + _tr(ui_language, "按住回看字幕", "Hold for subtitle history") + "\n\n"
            "System tray\n"
            "The tray icon can show/hide the overlay, pause/resume, clear subtitles, toggle compact mode, open settings, and quit.\n"
            "If a game covers the overlay or the overlay is hidden, use the tray icon or hotkeys."
        )

    return (
        "全屏兼容\n"
        "如果独占全屏游戏里看不到浮窗，请优先把游戏显示模式改成无边框窗口或窗口化全屏。\n"
        "建议先在桌面把浮窗拖到合适位置，再点击锁定，减少鼠标干扰。\n"
        "如果游戏以管理员身份运行，VoxGo 也需要用管理员身份启动，热键和置顶才更稳定。\n\n"
        "当前快捷键\n"
        f"{_hotkey_label(hotkeys.toggle_overlay)}：显示/隐藏浮窗\n"
        f"{_hotkey_label(hotkeys.toggle_translation)}：暂停/恢复翻译\n"
        f"{_hotkey_label(hotkeys.clear_history)}：清空字幕\n"
        f"{_hotkey_label(getattr(hotkeys, 'toggle_lock', ''))}：锁定/解锁浮窗\n"
        f"{_hotkey_label(getattr(hotkeys, 'toggle_compact', ''))}：切换紧凑模式\n"
        f"{_hotkey_label(hotkeys.toggle_display_mode)}：切换字幕模式\n"
        f"{_hotkey_label(hotkeys.hold_history)}：按住回看字幕\n\n"
        "系统托盘\n"
        "任务栏托盘图标可以显示/隐藏浮窗、暂停/恢复、清空字幕、切换紧凑模式、打开设置和退出。\n"
        "如果游戏遮住浮窗或浮窗被隐藏，优先从托盘或快捷键控制。"
    )


class FirstRunWizard(QDialog):
    """First-run setup flow before the backend starts loading models."""

    setup_completed = pyqtSignal()

    def __init__(
        self,
        audio_config: AudioDeviceConfig,
        translation_config: TranslationConfig,
        audio_devices: Optional[List[dict]] = None,
        whisper_config=None,
        app_config: RuntimeConfig = None,
        debug_config: DebugConfig = None,
        app_version: str = "",
        runtime_dir: str = "",
        get_last_latency_summary: Optional[Callable[[], dict]] = None,
        on_audio_devices_refresh: Optional[Callable[[], List[dict]]] = None,
        parent=None,
    ):
        super().__init__(parent)
        style_dialog(self)
        self.setWindowFlags(self.windowFlags() | Qt.Tool)
        self.audio_config = audio_config or AudioDeviceConfig()
        self.translation_config = translation_config or TranslationConfig()
        self.audio_devices = audio_devices or []
        self.whisper_config = whisper_config or WhisperDeviceConfig()
        self.app_config = app_config or RuntimeConfig()
        self.app_config.language = normalize_ui_language(getattr(self.app_config, "language", UI_LANGUAGE_ZH))
        self._ui_language = self.app_config.language
        self.debug_config = debug_config or DebugConfig()
        self.app_version = app_version or APP_VERSION
        self.runtime_dir = runtime_dir
        self._get_last_latency_summary = get_last_latency_summary
        self._on_audio_devices_refresh = on_audio_devices_refresh
        self._translation_test_runner = None
        self._feedback_dialog = None
        self._completed = False
        self._init_ui()

    def _init_ui(self):
        root = QVBoxLayout()
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(13)
        header = QHBoxLayout()
        header.addWidget(brand_row(), 1)
        self.guide_button = GuideButton(self._ui_language, "setup")
        header.addWidget(self.guide_button)
        header.addSpacing(10)
        self._step_number = QLabel()
        self._step_number.setStyleSheet("color:#73e3be; font-size:15px; font-weight:600;")
        header.addWidget(self._step_number)
        root.addLayout(header)
        root.addWidget(divider())
        self.stack = QStackedWidget()
        self.stack.addWidget(scroll_page(self._build_language_page()))
        self.stack.addWidget(scroll_page(self._build_translation_page()))
        self.stack.addWidget(scroll_page(self._build_audio_page()))
        self.stack.addWidget(scroll_page(self._build_finish_page()))
        self.stack.currentChanged.connect(self._refresh_buttons)
        self.stack.currentChanged.connect(self._show_step)
        self.wizard_provider_combo.currentIndexChanged.connect(self._refresh_guide)
        self.wizard_endpoint_input.textChanged.connect(self._refresh_guide)
        self._show_step(0)
        Segments(self.audio_source_selector.mode)

        nav_row = QHBoxLayout()
        self.skip_button = QPushButton()
        self.back_button = QPushButton()
        self.next_button = QPushButton()
        self.finish_button = QPushButton()
        self.skip_button.clicked.connect(self._complete_setup)
        self.back_button.clicked.connect(self._go_back)
        self.next_button.clicked.connect(self._go_next)
        self.finish_button.clicked.connect(self._complete_setup)
        nav_row.addWidget(self.skip_button)
        nav_row.addStretch()
        nav_row.addWidget(self.back_button)
        nav_row.addWidget(self.next_button)
        nav_row.addWidget(self.finish_button)

        self.next_button.setObjectName("primary")
        self.finish_button.setObjectName("primary")
        root.addWidget(self.stack, 1)
        root.addWidget(divider())
        root.addLayout(nav_row)
        self.setLayout(root)
        size_dialog(self, 820, 620, 720, 490)
        self._refresh_ui_language()
        self._refresh_buttons()
        self._wizard_source_changed()
        self.wizard_language_combo.setFocus()

    def _show_step(self, index):
        self._step_number.setText(f"{index + 1}  /  {self.stack.count()}")
        self._refresh_guide()

    def _refresh_guide(self):
        index = self.stack.currentIndex()
        topic = ("setup", "api", "audio", "keys")[index]
        if index == 1:
            topic = translation_topic(self.wizard_provider_combo.currentData(), self.wizard_endpoint_input.text())
        self.guide_button.set_topic(self._ui_language, topic)

    def _build_language_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout()
        self.wizard_language_title = QLabel()
        self.wizard_language_title.setObjectName("wizardTitle")
        self.wizard_language_title.setStyleSheet("font-size: 18px; font-weight: 600;")
        self.wizard_language_note = QLabel()
        self.wizard_language_note.setWordWrap(True)
        self.wizard_language_label = QLabel("Language")
        self.wizard_language_combo = QComboBox()
        selected_row = 0
        for row, (code, label) in enumerate(UI_LANGUAGE_OPTIONS):
            self.wizard_language_combo.addItem(label, code)
            if code == self._ui_language:
                selected_row = row
        self.wizard_language_combo.setCurrentIndex(selected_row)
        self.wizard_language_combo.currentIndexChanged.connect(self._wizard_language_changed)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.addRow(self.wizard_language_label, self.wizard_language_combo)
        layout.addWidget(self.wizard_language_title)
        layout.addWidget(self.wizard_language_note)
        layout.addSpacing(10)
        layout.addLayout(form)
        self.offline_start = QPushButton()
        self.online_start = QPushButton()
        self.offline_start.clicked.connect(lambda: self._choose_translation_path(True))
        self.online_start.clicked.connect(lambda: self._choose_translation_path(False))
        layout.addWidget(self.offline_start)
        layout.addWidget(self.online_start)
        layout.addStretch()
        page.setLayout(layout)
        return page

    def _choose_translation_path(self, offline):
        provider = self.wizard_provider_combo.currentData()
        if offline or provider == "local":
            provider = "local" if offline else "openai_compatible"
        self.wizard_provider_combo.setCurrentIndex(self.wizard_provider_combo.findData(provider))
        self.stack.setCurrentIndex(1)

    def _build_translation_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout()
        self.wizard_translation_title = QLabel()
        self.wizard_translation_title.setObjectName("wizardTitle")
        self.wizard_translation_title.setStyleSheet("font-size: 18px; font-weight: 600;")
        self.wizard_translation_note = QLabel()
        self.wizard_translation_note.setWordWrap(True)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.wizard_provider_combo = QComboBox()
        self._fill_wizard_translation_providers()
        self.wizard_provider_combo.currentIndexChanged.connect(self._wizard_provider_changed)
        self.wizard_provider_label = QLabel()
        form.addRow(self.wizard_provider_label, self.wizard_provider_combo)
        self.wizard_provider_hint = QLabel()
        self.wizard_provider_hint.setWordWrap(True)
        form.addRow(self.wizard_provider_hint)

        self.wizard_api_key_input = QLineEdit(self.translation_config.api_key)
        self.wizard_api_key_input.setEchoMode(QLineEdit.Password)
        self.wizard_api_key_label = QLabel("API Key")
        form.addRow(self.wizard_api_key_label, self.wizard_api_key_input)

        self.wizard_model_input = QLineEdit(self.translation_config.model)
        self.wizard_model_input.setPlaceholderText("tencent/Hunyuan-MT-7B")
        self.wizard_model_label = QLabel()
        form.addRow(self.wizard_model_label, self.wizard_model_input)

        self.wizard_endpoint_input = QLineEdit(self.translation_config.endpoint)
        self.wizard_endpoint_input.setPlaceholderText("https://api.siliconflow.cn/v1/chat/completions")
        self.wizard_local_model_panel = LocalModelPanel(self.translation_config, self._ui_language, self)
        form.addRow(self.wizard_local_model_panel)
        self.wizard_endpoint_label = QLabel()
        form.addRow(self.wizard_endpoint_label, self.wizard_endpoint_input)

        self.proxy_panel = ProxyPanel(self.translation_config, self._ui_language)
        form.addRow(self.proxy_panel)

        test_row = QHBoxLayout()
        self.wizard_translation_test_button = QPushButton()
        self.wizard_translation_test_label = QLabel()
        self.wizard_translation_test_label.setWordWrap(True)
        self._probe = ProbeStatus(self.wizard_translation_test_label, self, (
            self.wizard_provider_combo.currentIndexChanged, self.wizard_api_key_input.textChanged,
            self.wizard_model_input.textChanged, self.wizard_endpoint_input.textChanged,
            self.proxy_panel.mode.currentIndexChanged, self.proxy_panel.host.textChanged,
            self.proxy_panel.port.valueChanged))
        self.wizard_translation_test_button.setObjectName("primary")
        self.wizard_translation_test_button.clicked.connect(self._test_translation)
        test_row.addWidget(self.wizard_translation_test_button)
        test_row.addWidget(self.wizard_translation_test_label, 1)
        self.wizard_translation_test_form_label = QLabel()
        form.addRow(self.wizard_translation_test_form_label, test_row)

        layout.addWidget(self.wizard_translation_title)
        layout.addWidget(self.wizard_translation_note)
        layout.addSpacing(10)
        layout.addLayout(form)
        layout.addStretch()
        page.setLayout(layout)
        self._refresh_wizard_translation_provider_ui()
        return page

    def _build_audio_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout()
        self.wizard_audio_title = QLabel()
        self.wizard_audio_title.setStyleSheet("font-size: 18px; font-weight: 600;")
        self.wizard_audio_note = QLabel()
        self.wizard_audio_note.setWordWrap(True)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        audio_row = QHBoxLayout()
        self.wizard_audio_device_combo = AudioDeviceCombo()
        self.wizard_audio_device_combo.activated.connect(self._collect_audio_values)
        self.wizard_refresh_audio_button = QPushButton()
        self._fill_wizard_audio_devices()
        self.wizard_refresh_audio_button.clicked.connect(self._refresh_wizard_audio_devices)
        audio_row.addWidget(self.wizard_audio_device_combo, 1)
        audio_row.addWidget(self.wizard_refresh_audio_button)
        self.wizard_audio_device_label = QLabel()
        form.addRow(self.wizard_audio_device_label, audio_row)
        from voxgo.ui.audio_source import AudioSourceSelector
        self.audio_source_selector = AudioSourceSelector(self.audio_config, self._ui_language, self)
        form.addRow(self.audio_source_selector)
        self.audio_source_selector.changed.connect(self._wizard_source_changed)

        self.wizard_audio_test_panel = AudioTestPanel(self._current_audio_config, self, self._ui_language)
        self.wizard_audio_test_label = QLabel()
        form.addRow(self.wizard_audio_test_label, self.wizard_audio_test_panel)

        layout.addWidget(self.wizard_audio_title)
        layout.addWidget(self.wizard_audio_note)
        layout.addSpacing(10)
        layout.addLayout(form)
        layout.addStretch()
        page.setLayout(layout)
        return page

    def _build_finish_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout()
        self.wizard_finish_title = QLabel()
        self.wizard_finish_title.setStyleSheet("font-size: 18px; font-weight: 600;")
        self.wizard_finish_note = QLabel()
        self.wizard_finish_note.setWordWrap(True)
        self.wizard_telemetry_check = QCheckBox()
        self.wizard_telemetry_check.setChecked(
            self.app_config.telemetry_install_origin == 'new_install'
            or (self.app_config.telemetry_consent == 'allowed' and self.app_config.telemetry_consent_version == 3))
        self._telemetry_confirmed = False
        self._telemetry_user_changed = False
        self.wizard_telemetry_check.clicked.connect(lambda _: setattr(self, '_telemetry_user_changed', True))
        self.wizard_debug_check = QCheckBox()
        self.wizard_debug_check.setChecked(bool(getattr(self.debug_config, "enabled", False)))
        self.wizard_summary_label = QLabel()
        self.wizard_summary_label.setWordWrap(True)
        self.wizard_feedback_button = QPushButton()
        self.wizard_feedback_button.clicked.connect(self._open_feedback_dialog)

        layout.addWidget(self.wizard_finish_title)
        layout.addWidget(self.wizard_finish_note)
        layout.addSpacing(10)
        telemetry_row = QHBoxLayout()
        telemetry_row.addWidget(self.wizard_telemetry_check)
        self.wizard_telemetry_notice = QLabel('?')
        self.wizard_telemetry_notice.setFixedSize(16, 16)
        self.wizard_telemetry_notice.setAlignment(Qt.AlignCenter)
        self.wizard_telemetry_notice.setStyleSheet('color: #aec4d7; border: 1px solid #788a9e; border-radius: 8px;')
        telemetry_row.addWidget(self.wizard_telemetry_notice)
        telemetry_row.addStretch()
        layout.addLayout(telemetry_row)
        layout.addWidget(self.wizard_debug_check)
        layout.addWidget(self.wizard_summary_label)
        layout.addWidget(self.wizard_feedback_button, 0, Qt.AlignLeft)
        layout.addStretch()
        page.setLayout(layout)
        return page

    def _fill_wizard_translation_providers(self):
        current_provider = self.wizard_provider_combo.currentData()
        self.wizard_provider_combo.blockSignals(True)
        self.wizard_provider_combo.clear()
        selected_provider = normalize_translation_provider(
            current_provider or getattr(self.translation_config, "provider", "openai_compatible")
        )
        selected_row = 0
        for row, (provider, label) in enumerate(TRANSLATION_PROVIDERS.items()):
            if provider == "openai_compatible" and uses_english_source(self._ui_language):
                label = "OpenAI-compatible"
            self.wizard_provider_combo.addItem(localize_text(self._ui_language, label), provider)
            if provider == selected_provider:
                selected_row = row
        self.wizard_provider_combo.setCurrentIndex(selected_row)
        self.wizard_provider_combo.blockSignals(False)

    def _wizard_provider_changed(self, *args):
        self._refresh_wizard_translation_provider_ui()

    def _wizard_language_changed(self, *args):
        self._ui_language = normalize_ui_language(self.wizard_language_combo.currentData())
        self.app_config.language = self._ui_language
        self._refresh_ui_language()

    def _refresh_ui_language(self):
        language = self._ui_language
        set_qt_ui_language(language)
        self.app_config.language = language
        if hasattr(self, "audio_source_selector"):
            self.audio_source_selector.set_language(language)
        self.proxy_panel.set_language(language)
        self.setWindowTitle(_tr(language, "VoxGo 首次启动向导", "VoxGo First-Run Setup"))
        self.offline_start.setText(_tr(language, "使用离线翻译（无需 API Key）\n仅支持中文与英语互译",
                                       "Use offline translation (no API key)\nChinese ↔ English only"))
        self.online_start.setText(_tr(language, "使用我的翻译 API\n支持中文、英语、日语、韩语和俄语",
                                      "Use my translation API\nChinese, English, Japanese, Korean and Russian"))
        self.offline_start.setVisible(normalize_language_flow(self.translation_config.source_lang,
            self.translation_config.target_lang) in LOCAL_DIRECTIONS)

        self.wizard_language_title.setText(_tr(language, "选择界面语言", "Choose Your Interface Language"))
        self.wizard_language_note.setText(_tr(
            language,
            "此选择会立即应用到首次启动向导，并保存为 VoxGo 的界面语言。",
            "This choice applies to the setup wizard immediately and becomes the VoxGo interface language.",
        ))

        self.wizard_translation_title.setText(_tr(language, "先确认翻译接口", "Check Your Translation Provider"))
        self.wizard_translation_note.setText(_tr(
            language,
            "填写你准备用来翻译游戏语音的服务。测试成功后再进入游戏，少走一圈弯路。",
            "Configure the service that will translate game voice, then test it before entering a game.",
        ))
        self.wizard_provider_label.setText(_tr(language, "翻译服务", "Translation Provider"))
        self.wizard_model_label.setText(_tr(language, "模型名", "Model"))
        self.wizard_endpoint_label.setText(_tr(language, "兼容地址", "Compatible Endpoint"))
        self.wizard_translation_test_form_label.setText(_tr(language, "接口测试", "API Test"))
        self.wizard_translation_test_button.setText(_tr(language, "测试 API Key", "Test API Key"))
        self.wizard_translation_test_label.setText(_tr(
            language,
            "仅测试一句文本。实际收音与出字幕请在帮助与反馈中检测。",
            "Tests one sentence. Check live audio and subtitles in Help & Feedback.",
        ))

        self.wizard_audio_title.setText(_tr(language, "再确认能听到游戏声音", "Check Your Game Audio"))
        self.wizard_audio_note.setText(_tr(
            language,
            "优先选择和你正在用的耳机、扬声器、HDMI 或 USB 声卡同名的 [系统声音] / Loopback 设备。普通麦克风通常录不到游戏声音。",
            "Choose the [System Audio] / Loopback device matching your headphones, speakers, HDMI, or USB audio output. A normal microphone usually cannot capture game audio.",
        ))
        self.wizard_refresh_audio_button.setText(_tr(language, "刷新", "Refresh"))
        self.wizard_audio_device_label.setText(_tr(language, "音频设备", "Audio Device"))
        self.wizard_audio_test_label.setText(_tr(language, "音频测试", "Audio Test"))
        self.wizard_audio_test_panel.set_ui_language(language)

        self.wizard_telemetry_check.setText(_tr(language, "愿意帮助 VoxGo 改进体验", "Help improve VoxGo"))
        from voxgo.analytics.consent import telemetry_summary
        self.wizard_telemetry_notice.setToolTip('<qt>' + _tr(language, telemetry_summary(False), telemetry_summary(True)) + '</qt>')
        self.wizard_telemetry_notice.setAccessibleName(_tr(language, '隐私说明', 'Privacy information'))
        self.wizard_finish_title.setText(_tr(language, "准备启动实时翻译", "Ready to Start Live Translation"))
        self.wizard_finish_note.setText(_tr(
            language,
            "完成后会保存首次设置状态，并开始加载 Whisper。Lite 包首次加载模型可能需要等待。",
            "Finishing saves your setup and starts loading Whisper. The Lite package may need time to download its first model.",
        ))
        self.wizard_debug_check.setText(_tr(
            language,
            "开启调试模式，记录最近一次识别、翻译和浮窗更新延迟",
            "Enable debug mode to record recognition, translation, and overlay latency",
        ))
        self.wizard_feedback_button.setText(_tr(language, "生成反馈模板", "Generate Feedback Template"))

        self.skip_button.setText(_tr(language, "稍后设置并启动", "Set Up Later and Start"))
        self.back_button.setText(_tr(language, "上一步", "Back"))
        self.next_button.setText(_tr(language, "下一步", "Next"))
        self.finish_button.setText(_tr(language, "完成并启动", "Finish and Start"))

        self._fill_wizard_translation_providers()
        self._refresh_wizard_translation_provider_ui()
        self._refresh_guide()
        self._fill_wizard_audio_devices()
        if self.stack.currentIndex() == self.stack.count() - 1:
            self._refresh_summary()

    def _refresh_wizard_translation_provider_ui(self):
        provider = normalize_translation_provider(self.wizard_provider_combo.currentData())
        is_google = provider == "google"
        is_local = provider == "local"
        self.wizard_provider_hint.setText(_tr(self._ui_language,
            "支持本地离线翻译；选择后可下载模型。",
            "Offline translation is supported; select it to download the model."))
        if is_local:
            self.wizard_provider_hint.setText(_tr(self._ui_language,
                "本地离线模式：无需网络或 API Key；首次下载约 317 MB，占用更多内存，游戏术语和复杂句质量可能弱于在线 API。",
                "Offline mode: no network or API key; first download is about 317 MB, uses more memory, and may be weaker than online APIs on gaming slang and complex sentences."))
        self.wizard_local_model_panel.setVisible(is_local)
        self.wizard_local_model_panel.refresh_language(self._ui_language)
        self.wizard_api_key_input.setEnabled(not is_local)
        for widget in (self.wizard_api_key_label, self.wizard_api_key_input):
            widget.setVisible(not is_local)
        for widget in (self.wizard_model_label, self.wizard_model_input,
                       self.wizard_endpoint_label, self.wizard_endpoint_input):
            widget.setVisible(not is_local and not is_google)
        self.wizard_api_key_input.setPlaceholderText(
            "Google Cloud Translation API Key"
            if is_google
            else _tr(self._ui_language, "OpenAI 兼容 API Key", "OpenAI-compatible API Key")
        )
        self.wizard_model_input.setEnabled(not is_google and not is_local)
        self.wizard_endpoint_input.setEnabled(not is_google and not is_local)
        self.wizard_translation_test_button.setText(_tr(self._ui_language, "测试翻译" if is_local else "测试 API Key", "Test Translation" if is_local else "Test API Key"))
        self.wizard_translation_note.setText(_tr(
            self._ui_language,
            "下载本地模型后测试翻译，无需填写 API Key。" if is_local else "填写翻译服务信息并测试，确认可用后再进入游戏。",
            "Download the local model, then test translation. No API key is needed." if is_local else "Configure and test your translation service before entering the game.",
        ))

    def _fill_wizard_audio_devices(self):
        self.wizard_audio_device_combo.blockSignals(True)
        self.wizard_audio_device_combo.clear()
        self.wizard_audio_device_combo.addItem(_tr(self._ui_language, "自动选择", "Auto select"), None)
        selected_row = 0
        selected_index = getattr(self.audio_config, "input_device_index", None)
        selected_name = (getattr(self.audio_config, "input_device_name", "") or "").strip()
        selected_device_id = (getattr(self.audio_config, "input_device_id", "") or "").strip()
        for row, device in enumerate(self.audio_devices, start=1):
            label = self._wizard_device_label(device)
            self.wizard_audio_device_combo.addItem(label, device)
            self.wizard_audio_device_combo.setItemData(row, label, Qt.ToolTipRole)
            index = device.get("index")
            name = device.get("name", "")
            device_id = (device.get("device_id") or "").strip()
            if selected_device_id and selected_device_id == device_id:
                selected_row = row
            elif selected_row == 0 and selected_name and selected_name == name:
                selected_row = row
            elif selected_row == 0 and not selected_name and selected_index is not None and int(selected_index) == int(index):
                selected_row = row
        self.wizard_audio_device_combo.restore_selection(selected_row, self.audio_config)
        self.wizard_audio_device_combo.blockSignals(False)

    def _wizard_device_label(self, device: Optional[dict]) -> str:
        if not device:
            return _tr(self._ui_language, "自动选择", "Auto select")
        kind = _tr(self._ui_language, "系统声音", "System audio") if device.get('is_loopback') else _tr(self._ui_language, "输入设备", "Input")
        return (f"[{kind}] [{device.get('index')}] {device.get('name', '')} "
                f"({device.get('sample_rate') or 0}Hz/{device.get('channels') or 0}ch)")

    def _refresh_wizard_audio_devices(self):
        if self._on_audio_devices_refresh:
            self.audio_devices = self._on_audio_devices_refresh() or []
        self._fill_wizard_audio_devices()

    def _current_audio_config(self) -> AudioConfig:
        self._collect_audio_values()
        return _copy_audio_config(self.audio_config)

    def _collect_translation_values(self):
        self.proxy_panel.collect(self.translation_config)
        self.translation_config.provider = normalize_translation_provider(self.wizard_provider_combo.currentData())
        self.translation_config.api_key = self.wizard_api_key_input.text().strip()
        if self.translation_config.provider == "openai_compatible":
            self.translation_config.model = self.wizard_model_input.text().strip()
            self.translation_config.endpoint = self.wizard_endpoint_input.text().strip()

    def _collect_audio_values(self):
        self.audio_source_selector.collect()
        device = self.wizard_audio_device_combo.currentData()
        if device:
            self.audio_config.input_device_index = device.get("index")
            self.audio_config.input_device_name = device.get("name", "")
            self.audio_config.input_device_id = device.get("device_id", "")
        else:
            self.audio_config.input_device_index = None
            self.audio_config.input_device_name = ""
            self.audio_config.input_device_id = ""

    def _collect_values(self):
        self.app_config.language = normalize_ui_language(self._ui_language)
        self._collect_translation_values()
        self._collect_audio_values()
        self.debug_config.enabled = self.wizard_debug_check.isChecked()

    def sync_audio_source(self, config):
        self.audio_source_selector.sync_config(config)
        self._wizard_source_changed()

    def _wizard_source_changed(self):
        self.wizard_audio_test_panel.stop_test()
        selected = self.audio_source_selector.mode.currentData() == "process"
        self.wizard_audio_device_combo.setEnabled(not selected)
        self.wizard_refresh_audio_button.setEnabled(not selected)

    def _test_translation(self):
        self._collect_translation_values()
        self.wizard_translation_test_button.setEnabled(False)
        self.wizard_translation_test_button.setText(_tr(self._ui_language, "测试中...", "Testing..."))
        self.wizard_translation_test_label.setText(_tr(
            self._ui_language,
            "正在测试翻译接口...",
            "Testing the translation endpoint...",
        ))
        self._probe.start(self.translation_config)
        self._translation_test_runner = TranslationTestRunner(
            self.translation_config,
            self._handle_translation_test_result,
            self._ui_language,
        )
        self._translation_test_runner.start()

    def _handle_translation_test_result(self, ok: bool, message: str):
        self._probe.finish(ok, message)
        self._translation_test_runner = None
        _start_button_cooldown(
            self.wizard_translation_test_button,
            _tr(self._ui_language, "测试翻译", "Test Translation") if self.translation_config.provider == "local" else _tr(self._ui_language, "测试 API Key", "Test API Key"),
        )

    def _go_back(self):
        self.stack.setCurrentIndex(max(0, self.stack.currentIndex() - 1))

    def _go_next(self):
        if self.stack.currentIndex() == 1:
            self._collect_translation_values()
            if (self.translation_config.provider == "local"
                    and not self.wizard_local_model_panel.confirm_before_continue()):
                return
            missing_field = missing_api_field(self.translation_config)
            if missing_field:
                dialog = ApiConfigurationRequiredDialog(self._ui_language, self, topic=self.guide_button.topic)
                result = dialog.exec_()
                dialog.deleteLater()
                if result != dialog.SKIP:
                    field = getattr(self, "wizard_" + missing_field + "_input")
                    field.setFocus()
                    field.selectAll()
                    return
        elif self.stack.currentIndex() == 2:
            self._collect_audio_values()
            self.wizard_audio_test_panel.stop_test()
        self.stack.setCurrentIndex(min(self.stack.count() - 1, self.stack.currentIndex() + 1))
        if self.stack.currentIndex() == self.stack.count() - 1:
            self._refresh_summary()

    def _refresh_buttons(self):
        index = self.stack.currentIndex()
        last_index = self.stack.count() - 1
        self.back_button.setEnabled(index > 0)
        self.next_button.setVisible(index < last_index)
        self.finish_button.setVisible(index == last_index)
        if index == last_index:
            self._refresh_summary()

    def _refresh_summary(self):
        self._collect_values()
        provider = normalize_translation_provider(getattr(self.translation_config, "provider", "openai_compatible"))
        provider_label = TRANSLATION_PROVIDERS.get(provider, provider)
        if provider == "openai_compatible" and uses_english_source(self._ui_language):
            provider_label = "OpenAI-compatible"
        provider_label = localize_text(self._ui_language, provider_label)
        audio_label = self.wizard_audio_device_combo.currentText() or _tr(
            self._ui_language,
            "自动选择",
            "Auto select",
        )
        self.wizard_summary_label.setText(
            _tr(
                self._ui_language,
                f"翻译服务：{provider_label}\n"
                f"音频设备：{audio_label}\n"
                f"调试模式：{'开启' if self.debug_config.enabled else '关闭'}",
                f"Translation provider: {provider_label}\n"
                f"Audio device: {audio_label}\n"
                f"Debug mode: {_tr(self._ui_language, '开启', 'On') if self.debug_config.enabled else _tr(self._ui_language, '关闭', 'Off')}",
            )
        )

    def _complete_setup(self):
        self._mark_completed()
        self.accept()

    def _mark_completed(self):
        if self._completed:
            return
        self._collect_values()
        if hasattr(self, "wizard_audio_test_panel"):
            self.wizard_audio_test_panel.stop_test()
        from voxgo.analytics.consent import CONSENT_VERSION
        import uuid
        allowed = self.wizard_telemetry_check.isChecked()
        is_new = self.app_config.telemetry_install_origin == 'new_install'
        if is_new or self._telemetry_user_changed:
            was_allowed = self.app_config.telemetry_consent == 'allowed' and self.app_config.telemetry_consent_version == CONSENT_VERSION
            self.app_config.telemetry_consent = "allowed" if allowed else "denied"
            self.app_config.telemetry_consent_version = CONSENT_VERSION
            if allowed and (not was_allowed or not self.app_config.telemetry_epoch):
                self.app_config.telemetry_epoch = str(uuid.uuid4())
            elif not allowed:
                self.app_config.telemetry_epoch = ""
            self.app_config.full_telemetry_source = ('new_install_default' if is_new and not self._telemetry_user_changed else 'user_enabled') if allowed else 'user_disabled'
            self.app_config._telemetry_consent_changed = True
        self.app_config.setup_completed = True
        self._completed = True
        self.setup_completed.emit()

    def _open_feedback_dialog(self):
        self._collect_values()
        selected_device = self.wizard_audio_device_combo.currentText() if hasattr(self, "wizard_audio_device_combo") else ""
        latency = self._get_last_latency_summary() if self._get_last_latency_summary else {}
        self._feedback_dialog = FeedbackDialog(
            _build_feedback_report(
                self.translation_config,
                self.whisper_config,
                self.debug_config,
                self.app_version,
                self.runtime_dir,
                latency,
                selected_device,
                self._ui_language,
            ),
            self._ui_language,
            self,
        )
        self._feedback_dialog.show()

    def done(self, result):
        # QDialog's Escape/reject path does not call closeEvent.
        if hasattr(self, "wizard_audio_test_panel"):
            self.wizard_audio_test_panel.stop_test()
        if self._translation_test_runner:
            self._translation_test_runner.cancel()
            self._probe.timer.stop()
        super().done(result)

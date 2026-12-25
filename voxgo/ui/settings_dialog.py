"""Settings dialog for overlay, audio, translation, and update preferences."""

from typing import List, Optional
from dataclasses import replace

from PyQt5.QtCore import QSignalBlocker, Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QTabWidget,
    QWidget,
)

from voxgo.ui.proxy_settings import ProxyPanel
from voxgo.ui.asr_updates import UpdatePanel
from voxgo.ui import settings_shell
from voxgo.ui.theme import AudioDeviceCombo, Segments
from voxgo.ui.line_icons import line_icon
from voxgo.ui.translation_status import ProbeStatus, PerformancePanel
from voxgo.app_info import APP_NAME, APP_VERSION, APP_WEBSITE, GITHUB_URL
from voxgo.audio.capture import (
    AudioConfig,
    AUDIO_LATENCY_PRESETS,
    LATENCY_MODE_BALANCED,
    LATENCY_MODE_CUSTOM,
    LATENCY_MODE_FAST,
    normalize_latency_mode,
)
from voxgo.i18n import UI_LANGUAGE_OPTIONS, UI_LANGUAGE_ZH, uses_english_source, normalize_ui_language, localize_text, set_qt_ui_language
from voxgo.languages import translation_direction_error
from voxgo.translation import TRANSLATION_PROVIDERS, TranslationConfig, normalize_translation_provider
from voxgo.ui.download_panels import LocalModelPanel
from voxgo.update.checker import UpdateCheckResult, UpdateSettings, normalize_update_channel
from voxgo.ui.config_models import (
    AudioDeviceConfig,
    DebugConfig,
    HotkeyConfig,
    OverlayConfig,
    RuntimeConfig,
    WhisperDeviceConfig,
    _audio_latency_mode_options,
    _build_feedback_report,
    _copy_audio_config,
    _copy_runtime_config,
    _model_download_source_options,
    _normalize_model_download_endpoint,
    _normalize_model_download_source,
    _normalize_whisper_device,
    _start_button_cooldown,
    _tr,
    _translation_language_notice,
    _update_channel_options,
    _whisper_device_options,
)
from voxgo.ui.dialogs import FeedbackDialog, _build_help_text
from voxgo.ui.widgets import AudioTestPanel, ColorButton, HotkeyCaptureEdit, TranslationTestRunner
from voxgo.ui.cinema_settings import CinemaSettings
from voxgo.config.hotkeys import HOTKEY_ACTIONS, hotkey_conflicts
from voxgo.config.models import DEFAULT_CPU_THREADS, MAX_CPU_THREADS, normalize_cpu_threads
from voxgo.runtime.cuda_runtime import uses_gpu_profile


class SettingsDialog(QDialog):
    """Graphical settings for overlay and hotkeys."""

    settings_changed = pyqtSignal(object, object, object, object, object, object, object)
    model_recovery_requested = pyqtSignal(bool)
    live_check_requested = pyqtSignal()
    update_now_requested = pyqtSignal()
    presentation_changed = pyqtSignal(object)

    def __init__(
        self,
        overlay_config: OverlayConfig,
        hotkey_config: HotkeyConfig,
        audio_config: AudioDeviceConfig = None,
        translation_config: TranslationConfig = None,
        audio_devices: Optional[List[dict]] = None,
        whisper_config=None,
        app_config: RuntimeConfig = None,
        debug_config: DebugConfig = None,
        update_config: UpdateSettings = None,
        app_version: str = "",
        runtime_dir: str = "",
        last_latency_summary: Optional[dict] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowFlags(self.windowFlags() | Qt.Tool)
        self.overlay_config = replace(overlay_config)
        self.hotkey_config = hotkey_config
        self.audio_config = audio_config or AudioDeviceConfig()
        self.translation_config = translation_config or TranslationConfig()
        self.audio_devices = audio_devices or []
        self.whisper_config = whisper_config or WhisperDeviceConfig()
        self.app_config = _copy_runtime_config(app_config or RuntimeConfig())
        self.app_config.language = normalize_ui_language(getattr(self.app_config, "language", UI_LANGUAGE_ZH))
        self._ui_language = self.app_config.language
        set_qt_ui_language(self._ui_language)
        self.setWindowTitle(_tr(self._ui_language, "浮窗设置", "Overlay Settings"))
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.debug_config = debug_config or DebugConfig()
        self.update_config = update_config or UpdateSettings()
        self.app_version = app_version
        self.runtime_dir = runtime_dir
        self.last_latency_summary = last_latency_summary or {}
        self._translation_test_runner = None
        self._feedback_dialog = None
        self._init_ui()

    def _init_ui(self):
        tabs = QTabWidget()
        appearance_form = self._make_settings_tab(tabs, _tr(self._ui_language, "外观", "Appearance"))
        translation_form = self._make_settings_tab(tabs, _tr(self._ui_language, "翻译", "Translation"))
        audio_form = self._make_settings_tab(tabs, _tr(self._ui_language, "语音", "Speech"))
        advanced_form = self._make_settings_tab(tabs, _tr(self._ui_language, "高级", "Advanced"))
        help_form = self._make_settings_tab(tabs, _tr(self._ui_language, "说明", "Guide"))
        hotkey_form = self._make_settings_tab(tabs, _tr(self._ui_language, "快捷键", "Hotkeys"))
        about_form = self._make_settings_tab(tabs, _tr(self._ui_language, "关于", "About"))
        about_form.setRowWrapPolicy(QFormLayout.WrapLongRows)

        self._init_appearance_controls(appearance_form)

        self._init_translation_controls(translation_form)

        self._init_speech_controls(audio_form, advanced_form)

        self._init_tuning_controls(advanced_form)

        self._init_hotkey_controls(hotkey_form)

        self._init_guide_controls(help_form)

        self._init_about_controls(about_form)
        self._init_feedback_controls(tabs)
        self._init_privacy_controls(tabs)

        feedback_button = QPushButton(_tr(self._ui_language, "提交反馈", "Submit Feedback"))
        close_button = QPushButton(_tr(self._ui_language, "关闭", "Close"))
        feedback_button.clicked.connect(self._open_feedback_dialog)
        close_button.clicked.connect(self.close)
        settings_shell.assemble(self, tabs, feedback_button, close_button)
        Segments(self.display_mode_combo)
        Segments(self.audio_source_selector.mode)
        self._subtitle_sample = settings_shell.SubtitleSample(self)
        tabs.widget(0).widget().layout().insertWidget(0, self._subtitle_sample)
        self._subtitle_sample.refresh()
        selected = self.audio_source_selector.mode.currentData() == "process"
        self.audio_device_combo.setEnabled(not selected)
        self.refresh_audio_button.setEnabled(not selected)

    def _init_appearance_controls(self, appearance_form):
        self.ui_language_combo = QComboBox()
        self._fill_ui_languages()
        self.ui_language_combo.currentIndexChanged.connect(self._ui_language_changed)
        appearance_form.addRow("Language", self.ui_language_combo)
        self.close_action_combo = QComboBox()
        for label, value in [
            (_tr(self._ui_language, "每次询问", "Ask every time"), "ask"),
            (_tr(self._ui_language, "最小化到托盘", "Minimize to tray"), "minimize"),
            (_tr(self._ui_language, "退出程序", "Quit VoxGo"), "quit"),
        ]:
            self.close_action_combo.addItem(label, value)
        selected_close_action = self.app_config.close_action if self.app_config.close_action_remember else "ask"
        self.close_action_combo.setCurrentIndex(max(0, self.close_action_combo.findData(selected_close_action)))
        self.close_action_combo.currentIndexChanged.connect(self._close_action_changed)
        self.close_action_label = QLabel(_tr(self._ui_language, "点击关闭按钮", "Close button"))
        appearance_form.addRow(self.close_action_label, self.close_action_combo)

        self.display_mode_combo = QComboBox()
        self.display_mode_combo.addItem(_tr(self._ui_language, '经典浮窗', 'Classic overlay'), 'classic')
        self.display_mode_combo.addItem(_tr(self._ui_language, '电影字幕', 'Cinema subtitles'), 'cinema')
        self.display_mode_combo.setCurrentIndex(1 if self.overlay_config.display_mode == 'cinema' else 0)
        appearance_form.addRow(_tr(self._ui_language, '字幕展示方式', 'Subtitle display mode'), self.display_mode_combo)
        self.cinema_settings = CinemaSettings(self.overlay_config, self._ui_language)
        appearance_form.addRow(self.cinema_settings)
        self.classic_appearance = QWidget()
        appearance_form.addRow(self.classic_appearance)
        appearance_form = QFormLayout(self.classic_appearance)
        appearance_form.setContentsMargins(0, 0, 0, 0)
        settings_shell.form_style(appearance_form)

        self.opacity_slider = QSlider(Qt.Horizontal)
        self.opacity_slider.setRange(30, 100)
        self.opacity_slider.setValue(int(self.overlay_config.opacity * 100))
        self.opacity_label = QLabel(f"{self.opacity_slider.value()}%")
        opacity_row = QHBoxLayout()
        opacity_row.addWidget(self.opacity_slider)
        opacity_row.setSpacing(12)
        self.opacity_label.setMinimumWidth(44)
        opacity_row.addWidget(self.opacity_label)
        self.opacity_slider.valueChanged.connect(lambda value: self.opacity_label.setText(f"{value}%"))
        self.opacity_slider.valueChanged.connect(self._preview_appearance)
        appearance_form.addRow(_tr(self._ui_language, "整体透明度", "Window Opacity"), opacity_row)

        self.bg_opacity_slider = QSlider(Qt.Horizontal)
        self.bg_opacity_slider.setRange(20, 100)
        self.bg_opacity_slider.setValue(int(float(getattr(self.overlay_config, "bg_opacity", 0.82)) * 100))
        self.bg_opacity_label = QLabel(f"{self.bg_opacity_slider.value()}%")
        bg_opacity_row = QHBoxLayout()
        bg_opacity_row.addWidget(self.bg_opacity_slider)
        bg_opacity_row.setSpacing(12)
        self.bg_opacity_label.setMinimumWidth(44)
        bg_opacity_row.addWidget(self.bg_opacity_label)
        self.bg_opacity_slider.valueChanged.connect(lambda value: self.bg_opacity_label.setText(f"{value}%"))
        self.bg_opacity_slider.valueChanged.connect(self._preview_appearance)
        appearance_form.addRow(_tr(self._ui_language, "背景透明度", "Background Opacity"), bg_opacity_row)

        self.font_slider = QSlider(Qt.Horizontal)
        self.font_slider.setRange(12, 30)
        self.font_slider.setValue(self.overlay_config.font_size)
        self.font_label = QLabel(f"{self.font_slider.value()}px")
        font_row = QHBoxLayout()
        font_row.addWidget(self.font_slider)
        font_row.setSpacing(12)
        self.font_label.setMinimumWidth(44)
        font_row.addWidget(self.font_label)
        self.font_slider.valueChanged.connect(lambda value: self.font_label.setText(f"{value}px"))
        self.font_slider.valueChanged.connect(self._preview_appearance)
        appearance_form.addRow(_tr(self._ui_language, "字号", "Font Size"), font_row)

        self.text_color_btn = ColorButton(self.overlay_config.text_color, ui_language=self._ui_language)
        self.text_color_btn.color_changed.connect(self._preview_appearance)
        colors = QHBoxLayout()
        colors.setSpacing(10)
        colors.addWidget(self.text_color_btn)
        self.mint_button = QPushButton(_tr(self._ui_language, "使用薄荷配色", "Use mint colors"))
        self.mint_button.clicked.connect(self._use_mint_colors)
        colors.addWidget(self.mint_button)
        colors.addStretch()
        appearance_form.addRow(_tr(self._ui_language, "译文颜色", "Translation Color"), colors)

        self.original_color_btn = ColorButton(self.overlay_config.original_text_color, ui_language=self._ui_language)
        self.original_color_btn.color_changed.connect(self._preview_appearance)
        appearance_form.addRow(_tr(self._ui_language, "原文颜色", "Original Color"), self.original_color_btn)

        self.show_original_check = QCheckBox(_tr(self._ui_language, "显示语音原文", "Show original speech text"))
        self.show_original_check.setChecked(self.overlay_config.show_original)
        self.show_original_check.stateChanged.connect(self._preview_appearance)
        appearance_form.addRow(_tr(self._ui_language, "双语对照", "Bilingual Display"), self.show_original_check)

        self.compact_mode_check = QCheckBox(_tr(self._ui_language, "启用紧凑浮窗", "Enable compact overlay"))
        self.compact_mode_check.setChecked(bool(getattr(self.overlay_config, "compact_mode", False)))
        self.compact_mode_check.stateChanged.connect(self._preview_appearance)
        appearance_form.addRow(_tr(self._ui_language, "紧凑模式", "Compact Mode"), self.compact_mode_check)
        self.display_mode_combo.currentIndexChanged.connect(self._preview_appearance)
        self.cinema_settings.changed.connect(self._preview_appearance)
        self._refresh_appearance_groups()

    def _use_mint_colors(self):
        defaults = OverlayConfig()
        self.text_color_btn.set_color(defaults.text_color)
        self.original_color_btn.set_color(defaults.original_text_color)
        self.overlay_config.bg_color = defaults.bg_color
        self._preview_appearance()

    def _refresh_appearance_groups(self):
        cinema = self.display_mode_combo.currentData() == 'cinema'
        self.classic_appearance.setVisible(not cinema)
        self.cinema_settings.setVisible(cinema)

    def sync_overlay_presentation(self, config):
        self.overlay_config = replace(config)
        self.display_mode_combo.blockSignals(True)
        self.display_mode_combo.setCurrentIndex(1 if config.display_mode == 'cinema' else 0)
        self.display_mode_combo.blockSignals(False)
        self.cinema_settings.sync(config)
        self.compact_mode_check.blockSignals(True)
        self.compact_mode_check.setChecked(config.compact_mode)
        self.compact_mode_check.blockSignals(False)
        self._refresh_appearance_groups()
        self._subtitle_sample.refresh()

    def _preview_appearance(self, *args):
        self._collect_appearance_values()
        self._refresh_appearance_groups()
        self._subtitle_sample.refresh()
        self.presentation_changed.emit(replace(self.overlay_config))

    def _collect_appearance_values(self):
        self.overlay_config.display_mode = self.display_mode_combo.currentData()
        self.overlay_config.opacity = self.opacity_slider.value() / 100
        self.overlay_config.bg_opacity = self.bg_opacity_slider.value() / 100
        self.overlay_config.font_size = self.font_slider.value()
        self.overlay_config.text_color = self.text_color_btn.color()
        self.overlay_config.original_text_color = self.original_color_btn.color()
        self.overlay_config.show_original = self.show_original_check.isChecked()
        self.overlay_config.compact_mode = self.compact_mode_check.isChecked()
        self.cinema_settings.collect(self.overlay_config)

    def _init_translation_controls(self, translation_form):
        self.provider_combo = QComboBox()
        self.provider_combo.setToolTip(_tr(self._ui_language, "OpenAI 兼容适合硅基流动、DeepSeek、Qwen、GLM 和本地模型；Google 使用 Cloud Translation Basic v2", "OpenAI-compatible supports SiliconFlow, DeepSeek, Qwen, GLM and local models; Google uses Cloud Translation Basic v2"))
        self._fill_translation_providers()
        self.provider_combo.currentIndexChanged.connect(self._provider_changed)
        translation_form.addRow(_tr(self._ui_language, "翻译服务", "Translation Provider"), self.provider_combo)
        self.provider_hint = QLabel()
        self.provider_hint.setWordWrap(True)
        translation_form.addRow(self.provider_hint)

        self.api_key_input = QLineEdit(self.translation_config.api_key)
        self.api_key_input.setEchoMode(QLineEdit.Password)
        self.api_key_input.setPlaceholderText(_tr(self._ui_language, "OpenAI 兼容 API Key", "OpenAI-compatible API Key"))
        self.api_key_input.setToolTip(_tr(self._ui_language, "硅基流动、DeepSeek、Qwen、GLM 或本地兼容服务的 API Key；本地服务不需要时可留空", "API Key for SiliconFlow, DeepSeek, Qwen, GLM, or a local compatible service; leave blank when your local service does not need it"))
        self.api_key_input.editingFinished.connect(self._preview)
        translation_form.addRow(_tr(self._ui_language, "API Key", "API Key"), self.api_key_input)

        translation_test_row = QHBoxLayout()
        self.translation_test_button = QPushButton(_tr(self._ui_language, "测试翻译", "Test Translation"))
        self.translation_test_label = QLabel(_tr(
            self._ui_language,
            "仅测试一句文本。实际收音与出字幕请在帮助与反馈中检测。",
            "Tests one sentence. Check live audio and subtitles in Help & Feedback.",
        ))
        self.translation_test_label.setWordWrap(True)
        self.translation_test_button.clicked.connect(self._test_translation)
        translation_test_row.addWidget(self.translation_test_button)
        translation_test_row.addWidget(self.translation_test_label, 1)
        self.translation_test_button.setObjectName("primary")
        self.translation_test_button.setAccessibleDescription(_tr(self._ui_language, "接口测试", "API Test"))

        self.model_input = QLineEdit(self.translation_config.model)
        self.model_input.setPlaceholderText("tencent/Hunyuan-MT-7B")
        self.model_input.setToolTip(_tr(self._ui_language, "填写服务商要求的模型名，例如 tencent/Hunyuan-MT-7B、deepseek-chat、qwen-plus、glm-4-flash", "Enter the model name required by your provider, such as tencent/Hunyuan-MT-7B, deepseek-chat, qwen-plus, or glm-4-flash"))
        self.model_input.editingFinished.connect(self._preview)
        translation_form.addRow(_tr(self._ui_language, "模型名", "Model"), self.model_input)

        self.endpoint_input = QLineEdit(self.translation_config.endpoint)
        self.endpoint_input.setPlaceholderText("https://api.siliconflow.cn/v1/chat/completions")
        self.endpoint_input.setToolTip(_tr(self._ui_language, "填写 OpenAI 兼容地址；可填完整 /chat/completions URL，也可填以 /v1 结尾的 base_url", "Enter an OpenAI-compatible endpoint; a full /chat/completions URL or a /v1 base URL both work"))
        self.endpoint_input.editingFinished.connect(self._preview)
        translation_form.addRow(_tr(self._ui_language, "兼容地址", "Compatible Endpoint"), self.endpoint_input)
        self.parallel_subtitles = QCheckBox()
        self.parallel_subtitles.setChecked(self.translation_config.max_concurrent_requests >= 2)
        self.parallel_subtitles.clicked.connect(self._parallel_subtitles_changed)
        translation_form.addRow(self.parallel_subtitles)
        self.local_model_panel = LocalModelPanel(self.translation_config, self._ui_language, self)
        translation_form.addRow(self.local_model_panel)
        self.game_scene_combo = QComboBox()
        self.game_scene_label = QLabel(_tr(self._ui_language, "游戏场景", "Game scene"))
        for value, label in (
            ("general", _tr(self._ui_language, "通用", "General")),
            ("moba", "MOBA"), ("LoL", "MOBA · League of Legends"), ("Dota2", "MOBA · Dota 2"),
            ("Smite", "MOBA · SMITE"), ("HotS", "MOBA · Heroes of the Storm"),
            ("MobileLegends", "MOBA · Mobile Legends"), ("Strife", "MOBA · Strife"),
            ("fps", _tr(self._ui_language, "射击", "Shooter")),
            ("CS2", "CS2 / CS:GO"), ("Valorant", "VALORANT"), ("Apex", "Apex Legends"),
            ("Fortnite", "Fortnite"), ("Overwatch", "Overwatch"), ("Warzone", "Warzone"), ("PUBG", "PUBG"),
        ):
            self.game_scene_combo.addItem(label, value)
        scene = getattr(self.translation_config, "game_scene", "general")
        self.game_scene_combo.setCurrentIndex(max(0, self.game_scene_combo.findData(scene)))
        self.game_hint = QLabel()
        self.game_hint.setWordWrap(True)
        translation_form.addRow(self.game_scene_label, self.game_scene_combo)
        translation_form.addRow(self.game_hint)
        self.game_scene_combo.currentIndexChanged.connect(self._game_change)
        self._refresh_translation_provider_ui()
        self._refresh_parallel_subtitles()

        self.proxy_panel = ProxyPanel(self.translation_config, self._ui_language)
        page = translation_form.parentWidget().parentWidget().layout()
        page.insertWidget(1, self.proxy_panel)
        page.insertLayout(2, translation_test_row)
        action = self.api_key_input.addAction(line_icon("eye"), QLineEdit.TrailingPosition)
        action.setToolTip("API Key")
        action.setCheckable(True)
        action.toggled.connect(lambda visible: self.api_key_input.setEchoMode(
            QLineEdit.Normal if visible else QLineEdit.Password))
        self.proxy_panel.changed.connect(self._preview)
        self.translation_test_button.setMinimumWidth(106)
        self._probe = ProbeStatus(self.translation_test_label, self, (
            self.provider_combo.currentIndexChanged, self.api_key_input.textChanged,
            self.model_input.textChanged, self.endpoint_input.textChanged,
            self.proxy_panel.mode.currentIndexChanged, self.proxy_panel.host.textChanged,
            self.proxy_panel.port.valueChanged))

    def _init_speech_controls(self, audio_form, advanced_form):
        self.model_download_source_combo = QComboBox()
        self.model_download_source_combo.setToolTip(_tr(self._ui_language, "lite 包首次运行会下载 Whisper 模型；大陆网络推荐 ModelScope 国内源", "The Lite package downloads Whisper on first use; ModelScope is recommended in mainland China"))
        self.model_download_endpoint_input = QLineEdit(
            _normalize_model_download_endpoint(getattr(self.whisper_config, "model_download_endpoint", ""))
        )
        self.model_download_endpoint_input.setPlaceholderText("https://your-hf-endpoint.example.com")
        self.model_download_endpoint_input.setToolTip(_tr(self._ui_language, "仅自定义 Hugging Face Endpoint 使用；ModelScope 不是 Hugging Face endpoint", "Only used for a custom Hugging Face endpoint; ModelScope is not a Hugging Face endpoint"))
        self.model_download_endpoint_input.editingFinished.connect(self._preview)
        self._fill_model_download_sources()
        self.model_download_source_combo.currentIndexChanged.connect(self._download_source_changed)
        download_source_row = QHBoxLayout()
        download_source_row.setSpacing(9)
        download_source_row.addWidget(self.model_download_source_combo)
        download_source_row.addWidget(self.model_download_endpoint_input)
        advanced_form.addRow(_tr(self._ui_language, "模型下载源", "Model Download Source"), download_source_row)
        self.asr_updates = UpdatePanel(self)
        advanced_form.addRow(_tr(self._ui_language, "识别模型更新", "Speech model updates"), self.asr_updates)

        self.debug_enabled_check = QCheckBox(_tr(self._ui_language, "显示并记录延迟指标", "Show and log latency metrics"))
        self.debug_enabled_check.setChecked(bool(getattr(self.debug_config, "enabled", False)))
        self.debug_enabled_check.stateChanged.connect(self._preview)
        advanced_form.addRow(_tr(self._ui_language, "调试模式", "Debug Mode"), self.debug_enabled_check)

        self.audio_device_combo = AudioDeviceCombo()
        self.audio_device_combo.setToolTip(_tr(self._ui_language, "优先选择 [系统声音] 或 Loopback；普通麦克风通常录不到游戏声音", "Choose System audio or Loopback; a regular microphone usually cannot capture game audio"))
        self.refresh_audio_button = QPushButton(_tr(self._ui_language, "刷新", "Refresh"))
        self._fill_audio_devices()
        audio_row = QHBoxLayout()
        audio_row.setSpacing(9)
        audio_row.addWidget(self.audio_device_combo, 1)
        audio_row.addWidget(self.refresh_audio_button)
        self.audio_device_combo.currentIndexChanged.connect(self._preview)
        self.refresh_audio_button.clicked.connect(self._request_audio_refresh)
        audio_form.addRow(_tr(self._ui_language, "音频设备", "Audio Device"), audio_row)
        from voxgo.ui.audio_source import AudioSourceSelector
        self.audio_source_selector = AudioSourceSelector(self.audio_config, self._ui_language, self)
        audio_form.addRow(_tr(self._ui_language, "收音范围", "Capture source"), self.audio_source_selector)
        self.audio_source_selector.changed.connect(self._audio_source_changed)

        self.audio_test_panel = AudioTestPanel(self._current_audio_config, self, self._ui_language)
        audio_form.addRow(_tr(self._ui_language, "测试音频", "Test Audio"), self.audio_test_panel)

        self.latency_mode_combo = QComboBox()
        self.latency_mode_combo.setToolTip(_tr(
            self._ui_language,
            "极速模式使用 CPU int8 和 base 级模型。准确模式适合会议、较慢的语速和口音较重的语音。",
            "Fast uses CPU int8 and a base-level model. Accurate is suited to meetings, slower speech and heavier accents.",
        ))
        self._fill_latency_modes()
        self.latency_mode_combo.currentIndexChanged.connect(
            lambda: self._latency_mode_changed(self.latency_mode_combo))
        audio_form.addRow(_tr(self._ui_language, "响应模式", "Response Mode"), self.latency_mode_combo)

        self.whisper_device_combo = QComboBox()
        self._fill_whisper_devices()
        self.whisper_device_combo.currentIndexChanged.connect(self._recognition_device_changed)
        audio_form.addRow(_tr(self._ui_language, "识别设备", "Recognition Device"), self.whisper_device_combo)
        self.gpu_warning = QLabel()
        self.gpu_warning.setWordWrap(True)
        self.gpu_warning.setStyleSheet("color: #ff958e; font-weight: 600;")
        self.gpu_warning.hide()
        audio_form.addRow(self.gpu_warning)
        self.gpu_warning_timer = QTimer(self)
        self.gpu_warning_timer.setSingleShot(True)
        self.gpu_warning_timer.setInterval(6000)
        self.gpu_warning_timer.timeout.connect(self.gpu_warning.hide)

        self.cpu_threads_spin = QSpinBox()
        self.cpu_threads_spin.setRange(1, MAX_CPU_THREADS)
        self.cpu_threads_spin.setKeyboardTracking(False)
        self.cpu_threads_spin.setValue(normalize_cpu_threads(getattr(self.whisper_config, "cpu_threads", None)))
        self.cpu_threads_spin.setToolTip(_tr(self._ui_language,
            "默认 2 线程。游戏卡顿时可试 1 线程，字幕延迟较高时可试 3 或 4 线程。仅用于 CPU 识别。",
            "Defaults to 2. Try 1 if your game stutters, or 3 or 4 if captions lag. Applies to CPU recognition."))
        self.cpu_threads_spin.valueChanged.connect(self._preview)
        audio_form.addRow(_tr(self._ui_language, "CPU 识别线程数", "CPU recognition threads"), self.cpu_threads_spin)
        self.device_hint = QLabel()
        self.device_hint.setWordWrap(True)
        audio_form.addRow(self.device_hint)
        self.refresh_recognition_controls()

        self.model_retry_button = QPushButton()
        self.model_reset_button = QPushButton()
        self.model_recovery_hint = QLabel()
        self.model_recovery_hint.setWordWrap(True)
        self.model_retry_button.clicked.connect(lambda: self._request_model_recovery(False))
        self.model_reset_button.clicked.connect(lambda: self._request_model_recovery(True))
        recovery_row = QHBoxLayout()
        recovery_row.setSpacing(9)
        recovery_row.addWidget(self.model_retry_button)
        recovery_row.addWidget(self.model_reset_button)
        audio_form.addRow(recovery_row)
        audio_form.addRow(self.model_recovery_hint)
        self._refresh_model_recovery_text()

        self.pure_english_environment_check = QCheckBox(_tr(
            self._ui_language,
            "纯英文环境，使用英文专用模型加速",
            "Pure English environment, use English-only model for speed",
        ))
        self.pure_english_environment_check.setChecked(
            bool(getattr(self.whisper_config, "pure_english_environment", False))
        )
        self.pure_english_environment_check.setToolTip(_tr(
            self._ui_language,
            "默认关闭：使用多语言模型检测输入语言，中文声音会被跳过。\n只有音频几乎全是英文时才建议开启。",
            "Off by default: the multilingual model detects the input language, so Chinese audio can be skipped.\nEnable only when the audio is almost entirely English.",
        ))
        self.pure_english_environment_check.stateChanged.connect(self._preview)
        self._refresh_english_fast_path_ui()
        audio_form.addRow(_tr(self._ui_language, "英文快路径", "English Fast Path"), self.pure_english_environment_check)

    def _init_tuning_controls(self, advanced_form):
        self.tuning_latency_mode_combo = QComboBox()
        self.tuning_latency_mode_combo.setToolTip(self.latency_mode_combo.toolTip())
        advanced_form.addRow(_tr(self._ui_language, "响应模式", "Response Mode"), self.tuning_latency_mode_combo)
        self.tuning_latency_mode_combo.currentIndexChanged.connect(
            lambda: self._latency_mode_changed(self.tuning_latency_mode_combo))
        self._fill_latency_modes()
        self.latency_hint_label = QLabel()
        self.latency_hint_label.setWordWrap(True)
        self.latency_hint_label.setMinimumHeight(22)
        self.latency_hint_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.MinimumExpanding)
        advanced_form.addRow(_tr(self._ui_language, "识别调校", "Recognition Tuning"), self.latency_hint_label)

        self.max_speech_seconds_spin = QDoubleSpinBox()
        self.max_speech_seconds_spin.setRange(3.0, 30.0)
        self.max_speech_seconds_spin.setSingleStep(0.5)
        self.max_speech_seconds_spin.setDecimals(1)
        self.max_speech_seconds_spin.setSuffix(" 秒")
        self.max_speech_seconds_spin.setValue(
            float(getattr(self.audio_config, "max_speech_seconds", 4.5) or 4.5)
        )
        self.max_speech_seconds_spin.setToolTip(_tr(self._ui_language, "连续有声超过这个时长会强制切成一段，推荐 4-8 秒", "Continuous speech exceeding this duration is cut into a segment; 4\u20138 seconds is recommended"))
        self.max_speech_seconds_spin.valueChanged.connect(self._preview)
        advanced_form.addRow(_tr(self._ui_language, "最长捕获", "Max Capture"), self.max_speech_seconds_spin)

        self.chunk_duration_spin = QSpinBox()
        self.chunk_duration_spin.setRange(60, 1000)
        self.chunk_duration_spin.setSingleStep(10)
        self.chunk_duration_spin.setSuffix(" ms")
        self.chunk_duration_spin.setValue(int(getattr(self.audio_config, "chunk_duration_ms", 200) or 200))
        self.chunk_duration_spin.setToolTip(_tr(self._ui_language, "单个音频块长度；越小响应越快，CPU/切段压力越高", "Audio block length; smaller blocks respond faster but increase CPU and segmentation work"))
        self.chunk_duration_spin.valueChanged.connect(self._preview)
        advanced_form.addRow(_tr(self._ui_language, "音频块", "Audio Chunk"), self.chunk_duration_spin)

        self.speech_threshold_blocks_spin = QSpinBox()
        self.speech_threshold_blocks_spin.setRange(1, 20)
        self.speech_threshold_blocks_spin.setValue(
            int(getattr(self.audio_config, "speech_threshold_blocks", 2) or 2)
        )
        self.speech_threshold_blocks_spin.setToolTip(_tr(self._ui_language, "连续多少个有声块后判定开始说话", "Number of consecutive voiced blocks needed to detect speech"))
        self.speech_threshold_blocks_spin.valueChanged.connect(self._preview)
        advanced_form.addRow(_tr(self._ui_language, "触发块数", "Trigger Blocks"), self.speech_threshold_blocks_spin)

        self.silence_limit_blocks_spin = QSpinBox()
        self.silence_limit_blocks_spin.setRange(1, 50)
        self.silence_limit_blocks_spin.setValue(int(getattr(self.audio_config, "silence_limit_blocks", 3) or 3))
        self.silence_limit_blocks_spin.setToolTip(_tr(self._ui_language, "连续多少个静音块后切出一段", "Number of consecutive silent blocks needed to end a segment"))
        self.silence_limit_blocks_spin.valueChanged.connect(self._preview)
        advanced_form.addRow(_tr(self._ui_language, "静音块数", "Silence Blocks"), self.silence_limit_blocks_spin)

        self.pre_roll_ms_spin = QSpinBox()
        self.pre_roll_ms_spin.setRange(0, 2000)
        self.pre_roll_ms_spin.setSingleStep(50)
        self.pre_roll_ms_spin.setSuffix(" ms")
        self.pre_roll_ms_spin.setValue(int(getattr(self.audio_config, "pre_roll_ms", 450) or 0))
        self.pre_roll_ms_spin.setToolTip(_tr(self._ui_language, "开始说话前保留的缓冲，太小可能丢句首", "Audio buffered before speech starts; too little may lose the beginning"))
        self.pre_roll_ms_spin.valueChanged.connect(self._preview)
        advanced_form.addRow(_tr(self._ui_language, "句首缓冲", "Pre-roll"), self.pre_roll_ms_spin)

        self.speech_idle_timeout_ms_spin = QSpinBox()
        self.speech_idle_timeout_ms_spin.setRange(100, 3000)
        self.speech_idle_timeout_ms_spin.setSingleStep(50)
        self.speech_idle_timeout_ms_spin.setSuffix(" ms")
        self.speech_idle_timeout_ms_spin.setValue(
            int(getattr(self.audio_config, "speech_idle_timeout_ms", 450) or 450)
        )
        self.speech_idle_timeout_ms_spin.setToolTip(_tr(self._ui_language, "有语音缓冲但没有新音频块时，等待多久主动切段", "How long to wait before ending buffered speech when no new blocks arrive"))
        self.speech_idle_timeout_ms_spin.valueChanged.connect(self._preview)
        advanced_form.addRow(_tr(self._ui_language, "空闲切段", "Idle Cut"), self.speech_idle_timeout_ms_spin)

        self.min_segment_seconds_spin = QDoubleSpinBox()
        self.min_segment_seconds_spin.setRange(0.0, 3.0)
        self.min_segment_seconds_spin.setSingleStep(0.05)
        self.min_segment_seconds_spin.setDecimals(2)
        self.min_segment_seconds_spin.setSuffix(" 秒")
        self.min_segment_seconds_spin.setValue(
            float(getattr(self.audio_config, "min_segment_seconds", 0.35) or 0.0)
        )
        self.min_segment_seconds_spin.setToolTip(_tr(self._ui_language, "低于这个语音活跃时长的片段会在识别前丢弃；设为 0 可关闭", "Segments with less voiced audio are discarded before recognition; set 0 to disable"))
        self.min_segment_seconds_spin.valueChanged.connect(self._preview)
        advanced_form.addRow(_tr(self._ui_language, "最短语音", "Minimum Speech"), self.min_segment_seconds_spin)

        self.min_segment_peak_margin_spin = QDoubleSpinBox()
        self.min_segment_peak_margin_spin.setRange(0.0, 12.0)
        self.min_segment_peak_margin_spin.setSingleStep(0.5)
        self.min_segment_peak_margin_spin.setDecimals(1)
        self.min_segment_peak_margin_spin.setSuffix(" dB")
        self.min_segment_peak_margin_spin.setValue(
            float(getattr(self.audio_config, "min_segment_peak_margin_db", 1.5) or 0.0)
        )
        self.min_segment_peak_margin_spin.setToolTip(_tr(self._ui_language, "片段峰值至少要高过当前语音门限的 dB；设为 0 可关闭", "Minimum peak level above the speech threshold in dB; set 0 to disable"))
        self.min_segment_peak_margin_spin.valueChanged.connect(self._preview)
        advanced_form.addRow(_tr(self._ui_language, "触发余量", "Trigger Margin"), self.min_segment_peak_margin_spin)
        self._refresh_latency_preset_controls()

    def _init_hotkey_controls(self, hotkey_form):
        self.toggle_overlay_input = HotkeyCaptureEdit(self.hotkey_config.toggle_overlay, ui_language=self._ui_language)
        self.toggle_translation_input = HotkeyCaptureEdit(self.hotkey_config.toggle_translation, ui_language=self._ui_language)
        self.clear_history_input = HotkeyCaptureEdit(self.hotkey_config.clear_history, ui_language=self._ui_language)
        self.toggle_lock_input = HotkeyCaptureEdit(getattr(self.hotkey_config, "toggle_lock", ""), ui_language=self._ui_language)
        self.toggle_compact_input = HotkeyCaptureEdit(getattr(self.hotkey_config, "toggle_compact", ""), ui_language=self._ui_language)
        self.toggle_display_mode_input = HotkeyCaptureEdit(self.hotkey_config.toggle_display_mode, ui_language=self._ui_language)
        self.hold_history_input = HotkeyCaptureEdit(self.hotkey_config.hold_history, ui_language=self._ui_language)
        self.hold_history_input.hotkey_changed.connect(self._hotkeys_changed)
        self.toggle_overlay_input.hotkey_changed.connect(self._hotkeys_changed)
        self.toggle_translation_input.hotkey_changed.connect(self._hotkeys_changed)
        self.clear_history_input.hotkey_changed.connect(self._hotkeys_changed)
        self.toggle_lock_input.hotkey_changed.connect(self._hotkeys_changed)
        self.toggle_compact_input.hotkey_changed.connect(self._hotkeys_changed)
        self.toggle_display_mode_input.hotkey_changed.connect(self._hotkeys_changed)
        hotkey_form.addRow(_tr(self._ui_language, "显示/隐藏", "Show / Hide"), self.toggle_overlay_input)
        hotkey_form.addRow(_tr(self._ui_language, "暂停/恢复", "Pause / Resume"), self.toggle_translation_input)
        hotkey_form.addRow(_tr(self._ui_language, "清空历史", "Clear Subtitles"), self.clear_history_input)
        hotkey_form.addRow(_tr(self._ui_language, "锁定/解锁", "Lock / Unlock"), self.toggle_lock_input)
        hotkey_form.addRow(_tr(self._ui_language, "紧凑模式", "Compact Mode"), self.toggle_compact_input)
        hotkey_form.addRow(_tr(self._ui_language, "切换字幕模式", "Switch subtitle mode"), self.toggle_display_mode_input)
        hotkey_form.addRow(_tr(self._ui_language, "按住回看字幕", "Hold for subtitle history"), self.hold_history_input)
        self.hotkey_conflict_label = QLabel()
        self.hotkey_conflict_label.setWordWrap(True)
        self.hotkey_conflict_label.setStyleSheet('color: #EAB86A;')
        hotkey_form.addRow(self.hotkey_conflict_label)
        self._collect_hotkey_values()

    def _init_guide_controls(self, help_form):
        self.help_text_label = QLabel()
        self.help_text_label.setWordWrap(True)
        self.help_text_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        help_form.addRow(_tr(self._ui_language, "使用说明", "Guide"), self.help_text_label)
        self._refresh_help_text()

    def _init_about_controls(self, about_form):
        self.update_enabled_check = QCheckBox(_tr(
            self._ui_language, "每 30 分钟自动检查更新并在后台下载补丁",
            "Check every 30 minutes and download patches in the background",
        ))
        self.update_enabled_check.setChecked(bool(getattr(self.update_config, "enabled", True)))
        self.update_enabled_check.stateChanged.connect(self._preview)
        self.update_channel_combo = QComboBox()
        self._fill_update_channels()
        self.update_channel_combo.currentIndexChanged.connect(self._preview)
        self.update_check_button = QPushButton(_tr(self._ui_language, "检查更新", "Check for Updates"))
        self.update_check_button.clicked.connect(self._request_update_check)
        self.update_now_button = QPushButton(_tr(self._ui_language, "立即更新", "Update now"))
        self.update_now_button.setObjectName("primary")
        self.update_now_button.setAutoDefault(False)
        self.update_now_button.clicked.connect(self.update_now_requested.emit)
        self.update_now_button.hide()
        self.update_status_label = QLabel(_tr(
            self._ui_language,
            f"当前版本：v{self.app_version or APP_VERSION}",
            f"Current version: v{self.app_version or APP_VERSION}",
        ))
        self.update_status_label.setWordWrap(True)
        update_row = QHBoxLayout()
        update_row.setSpacing(9)
        update_row.addWidget(self.update_channel_combo)
        update_row.addWidget(self.update_check_button)
        update_row.addWidget(self.update_now_button)
        update_row.addStretch()
        about_name_label = QLabel(_tr(
            self._ui_language,
            f"{APP_NAME} 游戏语音实时翻译浮窗",
            f"{APP_NAME} real-time game voice translation overlay",
        ))
        about_name_label.setWordWrap(True)
        about_name_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        about_name_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.MinimumExpanding)
        about_name_label.setMinimumWidth(0)
        about_name_label.setMinimumHeight(36)
        about_form.addRow(_tr(self._ui_language, "软件", "App"), about_name_label)

        about_version_label = QLabel(f"v{self.app_version or APP_VERSION}")
        about_version_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        about_form.addRow(_tr(self._ui_language, "版本", "Version"), about_version_label)

        about_desc_label = QLabel(
            _tr(
                self._ui_language,
                "面向 PC 游戏、Discord 语音和直播字幕的开源工具，支持系统声音捕获、Whisper 识别、翻译浮窗和手机端同步。",
                "An open-source tool for PC games, Discord voice, and live captions, with system audio capture, Whisper ASR, overlay subtitles, and mobile mirroring.",
            )
        )
        about_desc_label.setWordWrap(True)
        about_desc_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        about_desc_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.MinimumExpanding)
        about_desc_label.setMinimumWidth(0)
        about_desc_label.setMinimumHeight(64)
        about_form.addRow(_tr(self._ui_language, "说明", "Description"), about_desc_label)

        about_links_label = QLabel(
            f'<a style="color:#73e3be" href="{APP_WEBSITE}">Website</a> · <a style="color:#73e3be" href="{GITHUB_URL}">GitHub</a> · '
            f'<a style="color:#73e3be" href="{GITHUB_URL}/releases/latest">Release</a>'
        )
        about_links_label.setOpenExternalLinks(True)
        about_links_label.setTextInteractionFlags(Qt.TextBrowserInteraction)
        about_form.addRow(_tr(self._ui_language, "链接", "Links"), about_links_label)

        about_form.addRow(self.update_enabled_check)
        about_form.addRow(_tr(self._ui_language, "检查更新", "Updates"), update_row)
        about_form.addRow(self.update_status_label)

    def _init_feedback_controls(self, tabs):
        from voxgo.app_info import GITHUB_ISSUES_URL, KOOK_URL, DISCORD_URL
        from urllib.parse import urlsplit
        import webbrowser
        feedback_form = self._make_settings_tab(tabs, _tr(self._ui_language, "帮助与反馈", "Help & Feedback"))
        self.live_check_button = QPushButton(_tr(self._ui_language, "自动检测", "Automatic diagnostics"))
        self.live_check_button.clicked.connect(self.live_check_requested.emit)
        feedback_form.addRow(self.live_check_button)
        detection_hint = QLabel(_tr(self._ui_language,
            "没有字幕或翻译异常时，可检测模型、收音、识别、翻译和显示环节。需要你播放一段语音；不会自动更改设置。",
            "If subtitles are missing or translation fails, check models, audio, recognition, translation and display. Play speech during the check; settings will not change automatically."))
        detection_hint.setWordWrap(True)
        feedback_form.addRow(detection_hint)
        self.performance_panel = PerformancePanel(self)
        feedback_form.addRow(self.performance_panel)
        diagnostics_button = QPushButton(_tr(self._ui_language, "预览并复制诊断信息", "Preview and Copy Diagnostics"))
        diagnostics_button.clicked.connect(self._open_feedback_dialog)
        feedback_form.addRow(diagnostics_button)
        self.feedback_link_buttons = {}
        community_links = [
            ('KOOK', KOOK_URL, {'kook.vip', 'www.kookapp.cn', 'kook.top'}),
            ('Discord', DISCORD_URL, {'discord.gg', 'discord.com'}),
            ('GitHub Issues', GITHUB_ISSUES_URL, {'github.com'}),
        ]
        preferred_community = 'Discord' if uses_english_source(self._ui_language) else 'KOOK'
        community_links.sort(key=lambda item: (item[0] != preferred_community, item[0] != 'GitHub Issues'))
        for name, url, domains in community_links:
            parsed = urlsplit(url)
            if parsed.scheme != 'https' or parsed.hostname not in domains or parsed.username or parsed.password:
                continue
            button = QPushButton(name)
            button.clicked.connect(lambda checked=False, target=url: webbrowser.open(target))
            feedback_form.addRow(button)
            self.feedback_link_buttons[name] = button

    def _init_privacy_controls(self, tabs):
        from voxgo.analytics.consent import CONSENT_VERSION, telemetry_title, telemetry_summary
        privacy_form = self._make_settings_tab(tabs, _tr(self._ui_language, '隐私', 'Privacy'))
        self.privacy_title = QLabel(_tr(self._ui_language, telemetry_title(False), telemetry_title(True)))
        title_font = self.privacy_title.font()
        title_font.setBold(True)
        self.privacy_title.setFont(title_font)
        privacy_form.addRow(self.privacy_title)
        privacy_notice = QLabel('?')
        privacy_notice.setFixedSize(16, 16)
        privacy_notice.setAlignment(Qt.AlignCenter)
        privacy_notice.setStyleSheet('color: #aec4d7; border: 1px solid #788a9e; border-radius: 8px;')
        privacy_notice.setToolTip('<qt>' + _tr(self._ui_language, telemetry_summary(False), telemetry_summary(True)) + '</qt>')
        privacy_notice.setAccessibleName(_tr(self._ui_language, '隐私说明', 'Privacy information'))
        self.telemetry_consent_check = QCheckBox(_tr(self._ui_language,
            '愿意帮助 VoxGo 改进体验', 'Help improve VoxGo'))
        self.telemetry_consent_check.setChecked(
            self.app_config.telemetry_consent == 'allowed'
            and self.app_config.telemetry_consent_version == CONSENT_VERSION)
        self.telemetry_consent_check.clicked.connect(self._change_telemetry_consent)
        telemetry_row = QHBoxLayout()
        telemetry_row.addWidget(self.telemetry_consent_check)
        telemetry_row.addWidget(privacy_notice)
        telemetry_row.addStretch()
        privacy_form.addRow(telemetry_row)
        self.privacy_notice = privacy_notice

    def _make_settings_tab(self, tabs: QTabWidget, title: str) -> QFormLayout:
        return settings_shell.add_page(tabs, title)

    def _close_action_changed(self):
        self.app_config.close_action = self.close_action_combo.currentData()
        self.app_config.close_action_remember = self.app_config.close_action != "ask"

    def _change_telemetry_consent(self, allowed):
        from voxgo.analytics.consent import CONSENT_VERSION
        import uuid
        if allowed and (self.app_config.telemetry_consent != 'allowed'
                        or self.app_config.telemetry_consent_version != CONSENT_VERSION
                        or not self.app_config.telemetry_epoch):
            self.app_config.telemetry_epoch = str(uuid.uuid4())
        elif not allowed:
            self.app_config.telemetry_epoch = ''
        self.app_config.telemetry_consent = 'allowed' if allowed else 'denied'
        self.app_config.telemetry_consent_version = CONSENT_VERSION
        self.app_config.full_telemetry_source = 'user_enabled' if allowed else 'user_disabled'
        self.app_config._telemetry_consent_changed = True
        self._preview()

    def _fill_ui_languages(self):
        self.ui_language_combo.blockSignals(True)
        self.ui_language_combo.clear()
        selected = normalize_ui_language(getattr(self.app_config, "language", UI_LANGUAGE_ZH))
        selected_row = 0
        for row, (code, label) in enumerate(UI_LANGUAGE_OPTIONS):
            self.ui_language_combo.addItem(label, code)
            if code == selected:
                selected_row = row
        self.ui_language_combo.setCurrentIndex(selected_row)
        self.ui_language_combo.blockSignals(False)

    def _ui_language_changed(self, *args):
        self.app_config.language = normalize_ui_language(self.ui_language_combo.currentData())
        self._ui_language = self.app_config.language
        set_qt_ui_language(self._ui_language)
        self.proxy_panel.set_language(self._ui_language)
        if hasattr(self, 'privacy_notice'):
            from voxgo.analytics.consent import telemetry_title, telemetry_summary
            self.privacy_title.setText(_tr(self._ui_language, telemetry_title(False), telemetry_title(True)))
            self.privacy_notice.setToolTip('<qt>' + _tr(self._ui_language, telemetry_summary(False), telemetry_summary(True)) + '</qt>')
            self.privacy_notice.setAccessibleName(_tr(self._ui_language, '隐私说明', 'Privacy information'))
            self.telemetry_consent_check.setText(_tr(self._ui_language,
                '愿意帮助 VoxGo 改进体验', 'Help improve VoxGo'))
        if hasattr(self, "close_action_combo"):
            self.close_action_label.setText(_tr(self._ui_language, "点击关闭按钮", "Close button"))
            for index, (zh, en) in enumerate([("每次询问", "Ask every time"), ("最小化到托盘", "Minimize to tray"), ("退出程序", "Quit VoxGo")]):
                self.close_action_combo.setItemText(index, _tr(self._ui_language, zh, en))
        if hasattr(self, "audio_test_panel"):
            self.audio_test_panel.set_ui_language(self._ui_language)
        self.audio_source_selector.set_language(self._ui_language)
        self._refresh_model_recovery_text()
        self._fill_whisper_devices()
        self._fill_model_download_sources()
        self._fill_latency_modes()
        self._fill_update_channels()
        self._refresh_translation_provider_ui()
        self._refresh_latency_preset_controls()
        self._refresh_help_text()
        self._preview()

    def closeEvent(self, event):
        if hasattr(self, "audio_test_panel"):
            self.audio_test_panel.stop_test()
        self._preview()
        super().closeEvent(event)

    def done(self, result):
        if hasattr(self, "audio_test_panel"):
            self.audio_test_panel.stop_test()
        if self._translation_test_runner:
            self._translation_test_runner.cancel()
            self._probe.timer.stop()
        super().done(result)

    def _fill_audio_devices(self):
        self.audio_device_combo.blockSignals(True)
        self.audio_device_combo.clear()
        self.audio_device_combo.addItem(_tr(self._ui_language, "自动选择", "Auto select"), None)
        selected_row = 0
        selected_index = self.audio_config.input_device_index
        selected_name = (self.audio_config.input_device_name or "").strip()
        selected_device_id = (getattr(self.audio_config, "input_device_id", "") or "").strip()
        for row, device in enumerate(self.audio_devices, start=1):
            index = device.get("index")
            name = device.get("name", "")
            device_id = (device.get("device_id") or "").strip()
            sample_rate = device.get("sample_rate") or 0
            channels = device.get("channels") or 0
            device_type = _tr(self._ui_language, "系统声音", "System audio") if device.get("is_loopback") else _tr(self._ui_language, "输入设备", "Input")
            label = f"[{device_type}] [{index}] {name} ({sample_rate}Hz/{channels}ch)"
            self.audio_device_combo.addItem(label, device)
            self.audio_device_combo.setItemData(row, label, Qt.ToolTipRole)
            if selected_device_id and selected_device_id == device_id:
                selected_row = row
            elif selected_row == 0 and selected_name and selected_name == name:
                selected_row = row
            elif selected_row == 0 and not selected_name and selected_index is not None and int(selected_index) == int(index):
                selected_row = row
        self.audio_device_combo.restore_selection(selected_row, self.audio_config)
        self.audio_device_combo.blockSignals(False)

    def _fill_whisper_devices(self):
        self.whisper_device_combo.blockSignals(True)
        self.whisper_device_combo.clear()
        selected_device = _normalize_whisper_device(getattr(self.whisper_config, "device", "cpu"))
        selected_row = 0
        for row, (device, label) in enumerate(_whisper_device_options(self._ui_language)):
            self.whisper_device_combo.addItem(label, device)
            if device == selected_device:
                selected_row = row
        self.whisper_device_combo.setCurrentIndex(selected_row)
        self.whisper_device_combo.blockSignals(False)

    def _fill_model_download_sources(self):
        self.model_download_source_combo.blockSignals(True)
        self.model_download_source_combo.clear()
        selected_source = _normalize_model_download_source(
            getattr(self.whisper_config, "model_download_source", "modelscope"),
            getattr(self.whisper_config, "model_download_endpoint", ""),
        )
        selected_row = 0
        for row, (source, label) in enumerate(_model_download_source_options(self._ui_language)):
            self.model_download_source_combo.addItem(label, source)
            if source == selected_source:
                selected_row = row
        self.model_download_source_combo.setCurrentIndex(selected_row)
        self.model_download_source_combo.blockSignals(False)
        self._refresh_model_download_source_ui()

    def _fill_latency_modes(self):
        mode = normalize_latency_mode(getattr(self.audio_config, "latency_mode", LATENCY_MODE_BALANCED))
        options = _audio_latency_mode_options(self._ui_language)
        for combo in self._latency_mode_selectors():
            with QSignalBlocker(combo):
                combo.clear()
                for value, label in options:
                    combo.addItem(label, value)
                combo.setCurrentIndex(combo.findData(mode))
        if hasattr(self, "device_hint"):
            self.refresh_recognition_controls()

    def _latency_mode_selectors(self):
        tuning = getattr(self, "tuning_latency_mode_combo", None)
        return (self.latency_mode_combo,) if tuning is None else (self.latency_mode_combo, tuning)

    def _set_latency_mode_selection(self, mode):
        self.audio_config.latency_mode = mode
        for combo in self._latency_mode_selectors():
            with QSignalBlocker(combo):
                combo.setCurrentIndex(combo.findData(mode))
        self._refresh_latency_preset_controls()

    def refresh_recognition_controls(self, device_changed=False):
        device = self.whisper_device_combo.currentData()
        gpu = uses_gpu_profile(device, getattr(self.whisper_config, "auto_cpu_fallback", False))
        for combo in self._latency_mode_selectors():
            combo.model().item(combo.findData(LATENCY_MODE_FAST)).setEnabled(not gpu)
        mode = self.latency_mode_combo.currentData()
        if device_changed or (gpu and mode == LATENCY_MODE_FAST):
            mode = LATENCY_MODE_BALANCED if gpu else LATENCY_MODE_FAST
            self._set_latency_mode_selection(mode)
        self.cpu_threads_spin.setEnabled(not gpu)
        if device_changed and not gpu:
            self.cpu_threads_spin.blockSignals(True)
            self.cpu_threads_spin.setValue(DEFAULT_CPU_THREADS)
            self.cpu_threads_spin.blockSignals(False)
        if gpu:
            hint = _tr(self._ui_language,
                "GPU 识别默认使用均衡模式。极速模式和线程数仅适用于 CPU；切换到 CPU 后可调整。",
                "GPU recognition defaults to Balanced. Fast mode and thread count are available when you select CPU.")
        elif device == "auto":
            hint = _tr(self._ui_language, "自动检测使用 CPU，可调整极速模式和线程数。",
                       "Auto detection uses CPU. Fast mode and CPU threads are available.")
        else:
            hint = ""
        self.device_hint.setText(hint)
        self.device_hint.setVisible(bool(hint))

    def _recognition_device_changed(self):
        requested = self.whisper_device_combo.currentData()
        self.gpu_warning_timer.stop()
        self.gpu_warning.hide()
        self.refresh_recognition_controls(device_changed=True)
        applied = self._preview()
        # CUDA can be rejected by the application, e.g. on an AMD adapter.
        if self.whisper_device_combo.currentData() != self.whisper_config.device:
            self._fill_whisper_devices()
            self._fill_latency_modes()
            if applied and requested == "cuda":
                self.gpu_warning.setText(_tr(self._ui_language,
                    "GPU 识别不可用：未检测到支持 CUDA 的 NVIDIA 显卡。已保留原识别设备。",
                    "GPU recognition is unavailable. No CUDA-capable NVIDIA GPU was detected. Your previous device is still selected."))
                self.gpu_warning.show()
                self.gpu_warning_timer.start()

    def _latency_mode_changed(self, combo):
        self._set_latency_mode_selection(normalize_latency_mode(combo.currentData()))
        self._preview()

    def _refresh_latency_preset_controls(self):
        mode = normalize_latency_mode(getattr(self.audio_config, "latency_mode", LATENCY_MODE_BALANCED))
        preset = AUDIO_LATENCY_PRESETS.get(mode)
        is_custom = mode == LATENCY_MODE_CUSTOM
        if hasattr(self, "latency_hint_label"):
            if is_custom:
                self.latency_hint_label.setText(_tr(
                    self._ui_language,
                    "可以调整下面的识别切段参数。",
                    "Adjust the recognition segmentation parameters below.",
                ))
            else:
                self.latency_hint_label.setText(_tr(
                    self._ui_language,
                    "选择「自定义」即可调整下面的识别切段参数。",
                    "Select Custom to edit the recognition segmentation parameters below.",
                ))
        controls = (
            ("chunk_duration_ms", "chunk_duration_spin", int),
            ("speech_threshold_blocks", "speech_threshold_blocks_spin", int),
            ("silence_limit_blocks", "silence_limit_blocks_spin", int),
            ("max_speech_seconds", "max_speech_seconds_spin", float),
            ("pre_roll_ms", "pre_roll_ms_spin", int),
            ("speech_idle_timeout_ms", "speech_idle_timeout_ms_spin", int),
            ("min_segment_seconds", "min_segment_seconds_spin", float),
            ("min_segment_peak_margin_db", "min_segment_peak_margin_spin", float),
        )
        for key, attr, coerce in controls:
            widget = getattr(self, attr, None)
            if not widget:
                continue
            widget.setEnabled(is_custom)
            if preset and key in preset:
                widget.blockSignals(True)
                widget.setValue(coerce(preset[key]))
                widget.blockSignals(False)

    def _download_source_changed(self, *args):
        self._refresh_model_download_source_ui()
        self._preview()

    def _refresh_model_download_source_ui(self):
        selected = self.model_download_source_combo.currentData()
        is_custom = selected == "custom_hf_endpoint"
        self.model_download_endpoint_input.setEnabled(is_custom)
        if not is_custom:
            self.model_download_endpoint_input.setText("")

    def _fill_translation_providers(self):
        self.provider_combo.blockSignals(True)
        self.provider_combo.clear()
        selected_provider = normalize_translation_provider(
            getattr(self.translation_config, "provider", "openai_compatible")
        )
        selected_row = 0
        for row, (provider, label) in enumerate(TRANSLATION_PROVIDERS.items()):
            self.provider_combo.addItem(localize_text(self._ui_language, label), provider)
            if provider == selected_provider:
                selected_row = row
        self.provider_combo.setCurrentIndex(selected_row)
        self.provider_combo.blockSignals(False)

    def _fill_update_channels(self):
        self.update_channel_combo.blockSignals(True)
        self.update_channel_combo.clear()
        selected_channel = normalize_update_channel(getattr(self.update_config, "channel", "stable"))
        selected_row = 0
        for row, (channel, label) in enumerate(_update_channel_options(self._ui_language)):
            self.update_channel_combo.addItem(label, channel)
            if channel == selected_channel:
                selected_row = row
        self.update_channel_combo.setCurrentIndex(selected_row)
        self.update_channel_combo.blockSignals(False)

    def _parallel_subtitles_changed(self, checked):
        self.translation_config.max_concurrent_requests = 2 if checked else 1
        self._preview()

    def _refresh_parallel_subtitles(self):
        from voxgo.translation.incremental import supports_parallel_subtitles
        option = self.parallel_subtitles
        option.setText(_tr(self._ui_language, "允许同时翻译两句", "Translate up to two subtitles at once"))
        option.setToolTip(_tr(self._ui_language,
            "前一句响应慢时，下一句可以先显示。每句仅提交一次。",
            "A newer subtitle can appear while the previous one is pending. No duplicate requests."))
        fast = normalize_latency_mode(self.audio_config.latency_mode) == LATENCY_MODE_FAST
        option.setVisible(fast and supports_parallel_subtitles(
            self.translation_config, getattr(self.whisper_config, "asr_impact_mode", "low")))
        option.setChecked(self.translation_config.max_concurrent_requests >= 2)

    def _provider_changed(self, *args):
        self._refresh_translation_provider_ui()
        self._preview()

    def _refresh_translation_provider_ui(self):
        if not hasattr(self, "provider_combo"):
            return
        provider = normalize_translation_provider(self.provider_combo.currentData())
        is_google = provider == "google"
        is_local = provider == "local"
        if hasattr(self, "provider_hint"):
            self.provider_hint.clear()
            self.provider_hint.setVisible(is_local)
        if hasattr(self, "local_model_panel"):
            self.local_model_panel.setVisible(is_local)
            self.local_model_panel.refresh_language(self._ui_language)
            if is_local:
                self.provider_hint.setText(_tr(self._ui_language,
                    "本地离线模式：无需网络或 API Key；首次下载约 317 MB，占用更多内存，游戏术语和复杂句质量可能弱于在线 API。",
                    "Offline mode: no network or API key; first download is about 317 MB, uses more memory, and may be weaker than online APIs on gaming slang and complex sentences."))
        if hasattr(self, "api_key_input"):
            self.api_key_input.setEnabled(not is_local)
        if hasattr(self, "api_key_input"):
            self.api_key_input.setPlaceholderText(
                "Google Cloud Translation API Key"
                if is_google
                else _tr(self._ui_language, "OpenAI 兼容 API Key", "OpenAI-compatible API Key")
            )
            self.api_key_input.setToolTip(
                _tr(
                    self._ui_language,
                    "Google Cloud 项目中启用 Cloud Translation API 后创建的 API Key",
                    "API Key created after enabling Cloud Translation API in a Google Cloud project",
                )
                if is_google
                else _tr(
                    self._ui_language,
                    "硅基流动、DeepSeek、Qwen、GLM 或本地兼容服务的 API Key；本地服务不需要时可留空",
                    "API Key for SiliconFlow, DeepSeek, Qwen, GLM, or a local compatible service; leave blank when your local service does not need it",
                )
            )
        for widget in (getattr(self, "model_input", None), getattr(self, "endpoint_input", None)):
            if widget:
                widget.setEnabled(not is_google and not is_local)
        if hasattr(self, "model_input"):
            self.model_input.setToolTip(
                _tr(
                    self._ui_language,
                    "Google Cloud Translation Basic v2 不需要模型名",
                    "Google Cloud Translation Basic v2 does not need a model name",
                )
                if is_google
                else _tr(
                    self._ui_language,
                    "填写服务商要求的模型名，例如 tencent/Hunyuan-MT-7B、deepseek-chat、qwen-plus、glm-4-flash",
                    "Enter the model name required by your provider, such as tencent/Hunyuan-MT-7B, deepseek-chat, qwen-plus, or glm-4-flash",
                )
            )
        if hasattr(self, "endpoint_input"):
            self.endpoint_input.setToolTip(
                _tr(
                    self._ui_language,
                    "Google Cloud Translation Basic v2 使用固定官方接口，不需要填写兼容地址",
                    "Google Cloud Translation Basic v2 uses the official endpoint; no compatible endpoint is needed",
                )
                if is_google
                else _tr(
                    self._ui_language,
                    "填写 OpenAI 兼容地址；可填完整 /chat/completions URL，也可填以 /v1 结尾的 base_url",
                    "Enter an OpenAI-compatible endpoint; a full /chat/completions URL or a /v1 base URL both work",
                )
            )
        # Evaluate the selected provider without mutating it or choosing an online fallback.
        notice_config = replace(self.translation_config, provider=provider)
        notice = _translation_language_notice(notice_config, self._ui_language)
        if hasattr(self, "provider_hint"):
            if notice:
                self.provider_hint.setText(notice)
            elif provider != "local":
                self.provider_hint.clear()
            self.provider_hint.setVisible(bool(notice) or provider == "local")
        if hasattr(self, "translation_test_button"):
            error = translation_direction_error(provider, notice_config.source_lang, notice_config.target_lang)
            self.translation_test_button.setEnabled(not error and self._translation_test_runner is None)
            self.translation_test_button.setToolTip(notice if error else "")
        self._refresh_english_fast_path_ui()

    def _game_change(self, *_):
        self._refresh_game_controls()
        self._preview()

    def _refresh_game_controls(self):
        if not hasattr(self, "game_scene_combo"):
            return
        local = self.provider_combo.currentData() == "local"
        english = (self.translation_config.source_lang == "en"
                   and self.translation_config.target_lang == "zh")
        enabled = local and english and self.game_scene_combo.currentData() != "general"
        self.game_scene_label.setVisible(local)
        self.game_scene_combo.setVisible(local)
        self.game_scene_combo.setEnabled(english)
        self.game_hint.setVisible(local)
        if not english:
            hint = _tr(self._ui_language, "游戏场景仅适用于离线英语转简体中文。", "Game scenes require offline English to Simplified Chinese.")
        elif not enabled:
            hint = _tr(self._ui_language, "通用适合日常对话。选择游戏场景可启用战术术语。", "Use General for everyday conversations. Select a game to enable tactical terms.")
        else:
            hint = _tr(self._ui_language,
                       "已启用游戏术语。使用 CPU 快速模式并关闭“纯英文环境”后，还会优化短报点切句。",
                       "Game terms are active. For short callout segmentation, use CPU Fast mode with the English-only fast path off.")
        self.game_hint.setText(hint)

    def _refresh_english_fast_path_ui(self):
        if not hasattr(self, "pure_english_environment_check"):
            return
        self._refresh_game_controls()
        is_english = self.translation_config.source_lang == "en"
        self.pure_english_environment_check.setEnabled(is_english)
        if is_english:
            self.pure_english_environment_check.setToolTip(_tr(self._ui_language,
                "默认关闭：使用多语言模型检测输入语言，中文声音会被跳过。\n只有音频几乎全是英文时才建议开启。",
                "Off by default: the multilingual model detects the input language, so Chinese audio can be skipped.\nEnable only when the audio is almost entirely English."))
        else:
            self.pure_english_environment_check.setToolTip(_tr(self._ui_language,
                "仅适用于英语输入。当前语言使用多语言 Whisper 模型；已保存的英文设置会保留，但不生效。",
                "English input only. This language uses multilingual Whisper; the saved English-only preference is preserved and ignored."))

    def set_audio_devices(self, audio_devices: List[dict]):
        # Refresh only the list. A late enumeration must preserve edits.
        self.audio_devices = audio_devices or []
        self._fill_audio_devices()

    def _request_audio_refresh(self):
        parent = self.parent()
        if parent and hasattr(parent, "request_audio_device_refresh"):
            parent.request_audio_device_refresh()

    def _request_update_check(self):
        self._collect_values()
        self.settings_changed.emit(
            self.overlay_config,
            self.hotkey_config,
            self.audio_config,
            self.translation_config,
            self.whisper_config,
            self.app_config,
            self.update_config,
        )
        parent = self.parent()
        if parent and hasattr(parent, "request_update_check"):
            parent.request_update_check(manual=True)

    def set_update_checking(self, checking: bool):
        if not hasattr(self, "update_check_button"):
            return
        self.update_check_button.setEnabled(not checking)
        self.update_now_button.setEnabled(not checking)
        self.update_check_button.setText(_tr(
            self._ui_language,
            "检查中..." if checking else "检查更新",
            "Checking..." if checking else "Check for Updates",
        ))
        if checking:
            self.update_status_label.setText(_tr(self._ui_language, "正在检查更新...", "Checking for updates..."))

    def set_update_check_result(self, result: UpdateCheckResult):
        if not hasattr(self, "update_check_button"):
            return
        self.set_update_checking(False)
        self.update_now_button.setVisible(result.status in ("available", "patch_ready") and bool(result.update))
        self.update_status_label.setText(self._format_update_status(result))

    def _format_update_status(self, result: UpdateCheckResult) -> str:
        status = getattr(result, "status", "")
        update = getattr(result, "update", None)
        if status == "available" and update:
            available = _tr(
                self._ui_language,
                f"发现新版本：{update.display_title()}",
                f"New version available: {update.display_title()}",
            )
            return available + "\n" + _tr(
                self._ui_language, "下载并校验后，VoxGo 将自动重启。设置和模型会保留。",
                "VoxGo will restart after download and verification. Settings and models will be kept.",
            )
        if status == "patch_available":
            return _tr(self._ui_language, "有新补丁，开启自动更新即可后台下载。",
                       "A patch is available. Enable automatic updates to download it.")
        if status == "patch_ready":
            text = _tr(self._ui_language, "补丁已就绪。立即更新会重启 VoxGo。",
                       "Patch ready. Updating now will restart VoxGo.")
            return f"v{update.latest} · {text}" if update else text
        if status == "patch_repair":
            return _tr(self._ui_language, "已保留当前版本，可从下方官网链接下载完整包修复。",
                       "Current version retained. Use the website link below for a full package.")
        if status == "patch_error":
            return _tr(self._ui_language, "补丁检查失败，可重试或从官网下载完整包。",
                       "Patch check failed. Retry or download the full package from the website.")
        if status == "current":
            return _tr(self._ui_language, "当前已是最新版本", "You are on the latest version")
        if status == "ignored" and update:
            return _tr(self._ui_language, f"已忽略 v{update.latest}", f"Ignored v{update.latest}")
        if status == "channel_mismatch":
            return result.message or _tr(self._ui_language, "当前通道没有新版本", "No update on the current channel")
        if status == "disabled":
            return _tr(self._ui_language, "已关闭自动检查更新", "Automatic update checks are disabled")
        if status == "error":
            return _tr(
                self._ui_language,
                f"检查失败：{(result.message or '')[:160]}",
                f"Check failed: {(result.message or '')[:160]}",
            )
        return result.message or _tr(
            self._ui_language,
            f"当前版本：v{self.app_version or APP_VERSION}",
            f"Current version: v{self.app_version or APP_VERSION}",
        )

    def _current_audio_config(self) -> AudioConfig:
        self._collect_values()
        return _copy_audio_config(self.audio_config)

    def sync_audio_source(self, config):
        self.audio_source_selector.sync_config(config)
        self.audio_test_panel.stop_test()
        system = config.source_mode == "system"
        self.audio_device_combo.setEnabled(system)
        self.refresh_audio_button.setEnabled(system)

    def _audio_source_changed(self):
        if hasattr(self, "audio_test_panel"):
            self.audio_test_panel.stop_test()
        selected = self.audio_source_selector.mode.currentData() == "process"
        self.audio_device_combo.setEnabled(not selected)
        self.refresh_audio_button.setEnabled(not selected)
        self._preview()

    def _test_translation(self):
        self._collect_values()
        if translation_direction_error(self.translation_config.provider,
                self.translation_config.source_lang, self.translation_config.target_lang):
            self.translation_test_label.setText(_translation_language_notice(self.translation_config, self._ui_language))
            return
        self.translation_test_button.setEnabled(False)
        self.translation_test_button.setText(_tr(self._ui_language, "测试中...", "Testing..."))
        self.translation_test_label.setText(_tr(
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
            self.translation_test_button,
            _tr(self._ui_language, "测试翻译", "Test Translation"),
        )

    def _hotkeys_changed(self, *args):
        if not self._collect_hotkey_values():
            return
        self._refresh_help_text()
        self._preview()

    def _collect_hotkey_values(self):
        candidate = replace(self.hotkey_config, **{
            name: getattr(self, name + '_input').text().strip() for name, _, _ in HOTKEY_ACTIONS})
        conflicts = hotkey_conflicts(candidate)
        self.hotkey_conflict_label.setVisible(bool(conflicts))
        if conflicts:
            labels = {name: _tr(self._ui_language, zh, en) for name, zh, en in HOTKEY_ACTIONS}
            pairs = '; '.join(f'{labels[first]} / {labels[second]}' for first, second in conflicts)
            self.hotkey_conflict_label.setText(_tr(self._ui_language,
                '重复快捷键未应用，请修改：', 'Duplicate shortcuts were not applied. Change: ') + pairs)
            return False
        for name, _, _ in HOTKEY_ACTIONS:
            setattr(self.hotkey_config, name, getattr(candidate, name))
        return True

    def _refresh_help_text(self):
        if hasattr(self, "help_text_label"):
            self.help_text_label.setText(_build_help_text(self.hotkey_config, self._ui_language))

    def _open_feedback_dialog(self):
        self._collect_values()
        self._feedback_dialog = FeedbackDialog(self._build_feedback_report(), self._ui_language, self)
        self._feedback_dialog.show()

    def _build_feedback_report(self) -> str:
        selected_device = self.audio_device_combo.currentText() if hasattr(self, "audio_device_combo") else ""
        return _build_feedback_report(
            self.translation_config,
            self.whisper_config,
            self.debug_config,
            self.app_version,
            self.runtime_dir,
            self.last_latency_summary,
            selected_device,
            self._ui_language,
        )

    def _refresh_model_recovery_text(self):
        self.model_retry_button.setText(_tr(self._ui_language, "重试加载识别模型", "Retry Model Load"))
        self.model_reset_button.setText(_tr(self._ui_language, "重置识别模型并重新下载", "Reset Model and Download Again"))
        self.model_recovery_hint.setText(_tr(
            self._ui_language,
            "模型下载或加载失败时，可先调整下载源或识别设备，再重试。若缓存损坏，可重置模型并重新下载。此操作用于加载失败后的恢复；加载中或正在使用的模型不会被重置。",
            "If model download or loading fails, adjust the download source or recognition device and retry. Reset a damaged model cache to download again. Recovery is available after loading fails; models loading or in use cannot be reset.",
        ))

    def _request_model_recovery(self, reset: bool):
        if reset:
            answer = QMessageBox.question(
                self,
                _tr(self._ui_language, "重置识别模型", "Reset Recognition Model"),
                _tr(
                    self._ui_language,
                    "将仅删除当前选用的 Whisper 官方模型缓存，并重新下载模型。不会删除 API 配置、其他设置或自定义模型。\n\n下载需要网络连接，可能耗时较长。是否继续？",
                    "Only the selected official Whisper model cache will be deleted and downloaded again. API configuration, other settings, and custom models will not be deleted.\n\nDownloading requires an internet connection and may take a while. Continue?",
                ),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
        self._preview()
        self.model_recovery_requested.emit(bool(reset))

    def _preview(self, *args):
        if not self._collect_hotkey_values():
            return False
        self._collect_values()
        self.settings_changed.emit(
            self.overlay_config,
            self.hotkey_config,
            self.audio_config,
            self.translation_config,
            self.whisper_config,
            self.app_config,
            self.update_config,
        )
        self._refresh_parallel_subtitles()
        return True

    def _collect_values(self):
        self.audio_source_selector.collect()
        self.whisper_config.multilingual_asr_strategy = "legacy"
        self._collect_appearance_values()
        self.app_config.language = normalize_ui_language(self.ui_language_combo.currentData())
        self._ui_language = self.app_config.language

        self._collect_hotkey_values()
        self.debug_config.enabled = self.debug_enabled_check.isChecked()
        self.update_config.enabled = self.update_enabled_check.isChecked()
        self.update_config.channel = normalize_update_channel(self.update_channel_combo.currentData())

        self.translation_config.provider = normalize_translation_provider(self.provider_combo.currentData())
        self.translation_config.game_scene = self.game_scene_combo.currentData() or "general"
        self.translation_config.api_key = self.api_key_input.text().strip()
        self.translation_config.model = self.model_input.text().strip() or self.translation_config.model
        self.proxy_panel.collect(self.translation_config)
        self.translation_config.endpoint = self.endpoint_input.text().strip() or self.translation_config.endpoint
        self.whisper_config.device = _normalize_whisper_device(self.whisper_device_combo.currentData())
        self.whisper_config.check_asr_updates = self.asr_updates.auto.isChecked()
        self.whisper_config.download_asr_updates = self.asr_updates.idle.isChecked()
        self.whisper_config.cpu_threads = self.cpu_threads_spin.value()
        self.whisper_config.pure_english_environment = bool(self.pure_english_environment_check.isChecked())
        self.whisper_config.enable_english_model = self.whisper_config.pure_english_environment
        selected_download_source = self.model_download_source_combo.currentData()
        self.whisper_config.model_download_source = _normalize_model_download_source(
            selected_download_source,
            self.model_download_endpoint_input.text(),
        )
        if self.whisper_config.model_download_source == "custom_hf_endpoint":
            self.whisper_config.model_download_endpoint = _normalize_model_download_endpoint(
                self.model_download_endpoint_input.text()
            )
        else:
            self.whisper_config.model_download_endpoint = ""

        device = self.audio_device_combo.currentData()
        if device:
            self.audio_config.input_device_index = device.get("index")
            self.audio_config.input_device_name = device.get("name", "")
            self.audio_config.input_device_id = device.get("device_id", "")
        else:
            self.audio_config.input_device_index = None
            self.audio_config.input_device_name = ""
            self.audio_config.input_device_id = ""
        self.audio_config.latency_mode = normalize_latency_mode(self.latency_mode_combo.currentData())
        self.audio_config.chunk_duration_ms = int(self.chunk_duration_spin.value())
        self.audio_config.speech_threshold_blocks = int(self.speech_threshold_blocks_spin.value())
        self.audio_config.silence_limit_blocks = int(self.silence_limit_blocks_spin.value())
        self.audio_config.max_buffer_blocks = int(getattr(self.audio_config, "max_buffer_blocks", 120) or 120)
        self.audio_config.max_speech_seconds = float(self.max_speech_seconds_spin.value())
        self.audio_config.pre_roll_ms = int(self.pre_roll_ms_spin.value())
        self.audio_config.speech_idle_timeout_ms = int(self.speech_idle_timeout_ms_spin.value())
        self.audio_config.min_segment_seconds = float(self.min_segment_seconds_spin.value())
        self.audio_config.min_segment_peak_margin_db = float(self.min_segment_peak_margin_spin.value())
        preset = AUDIO_LATENCY_PRESETS.get(self.audio_config.latency_mode)
        if preset:
            for key, value in preset.items():
                if hasattr(self.audio_config, key):
                    setattr(self.audio_config, key, value)

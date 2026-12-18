"""
游戏浮窗叠加层
使用 PyQt5 创建透明置顶窗口，显示翻译结果
"""

import ctypes
import sys
import time
from collections import deque
from types import SimpleNamespace
from typing import Callable, List, Optional

from loguru import logger
from PyQt5.QtCore import QSize, Qt, QEvent, QPoint, QRect, QTimer, QObject, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen, QBrush, QTextDocument, QCursor
from PyQt5.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QStyleOptionComboBox,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from voxgo.app_info import APP_NAME, APP_VERSION
from voxgo.i18n import UI_LANGUAGE_ZH, normalize_ui_language, localize_text, set_qt_ui_language
from voxgo.languages import DEFAULT_TARGET_LANGUAGE, ONLINE_DIRECTIONS, normalize_language_flow
from voxgo.translation import TranslationConfig
from voxgo.update.checker import UpdateCheckResult, UpdateSettings
from voxgo.ui.config_models import (
    AudioDeviceConfig,
    DebugConfig,
    HotkeyConfig,
    OverlayConfig,
    OPPOSITE_LANGUAGE,
    RuntimeConfig,
    WhisperDeviceConfig,
    _speech_language_options,
    _translation_language_notice,
    _hotkey_label,
    _tr,
)
from voxgo.ui.dialogs import (
    FirstRunWizard,
    FullscreenHelpDialog,
    UpdatePromptDialog,
)
from voxgo.ui.line_icons import line_icon as _make_icon
from voxgo.ui.theme import MINT, MUTED, add_chevrons
from voxgo.ui.audio_source import AudioSourceButton
from voxgo.ui.overlay_handles import CinemaHandle, ResizeCorner
from voxgo.ui.model_preparation_status import ModelPreparationStatus
from voxgo.ui.mobile_popup import MobilePopup
from voxgo.ui.settings_dialog import SettingsDialog
from voxgo.config.models import normalize_overlay_display
from voxgo.ui.cinema_subtitles import CinemaSubtitles
from voxgo.ui.subtitle_history import SubtitleHistory
from voxgo.ui.translation_status import failure_hint, safe_detail
from voxgo.ui.overlay_presentation import OverlayPresentation
from voxgo.ui.widgets import (
    OverlayLockButton,
)


class TranslationItem:
    """单条翻译记录"""

    def __init__(
        self,
        original: str,
        translated: str,
        fade_duration: int,
        timestamp: float = None,
        item_id: str = "",
        copyable: bool = False,
    ):
        self.item_id = item_id
        self.copyable = copyable
        self.presentation_counted = False
        self.preview = ''
        self.preview_counted = False
        self.original = original
        self.translated = translated
        self.fade_duration = max(1, fade_duration)
        self.timestamp = timestamp or time.time()
        self.fade_start = None

    def start_fade(self):
        self.fade_start = time.time()

    @property
    def opacity(self) -> float:
        if self.fade_start is None:
            return 1.0
        elapsed = time.time() - self.fade_start
        return max(0.0, 1.0 - elapsed / self.fade_duration)

class ClassicSubtitleLabel(QLabel):
    subtitle_painted = pyqtSignal(object)
    preview_painted = pyqtSignal(str)
    item = None

    def paintEvent(self, event):
        super().paintEvent(event)
        item = self.item
        if item and getattr(self, 'accent', ''):
            painter = QPainter(self)
            painter.setPen(Qt.NoPen)
            painter.setOpacity(item.opacity)
            painter.setBrush(QColor(self.accent))
            painter.setRenderHint(QPainter.Antialiasing)
            painter.drawRoundedRect(0, 3, 3, min(18, self.height() - 6), 1.5, 1.5)
            painter.end()
        if (item and item.preview and not item.preview_counted and item.opacity > 0
                and self.isVisible() and not self.window().isMinimized()):
            item.preview_counted = True
            self.preview_painted.emit(item.item_id)
        if item and not item.presentation_counted and item.copyable and item.opacity > 0 and self.isVisible():
            self.subtitle_painted.emit(item)


class OverlaySignals(QObject):
    """信号类，用于线程安全更新"""
    new_translation = pyqtSignal(str, str)
    new_translation_with_id = pyqtSignal(str, str, str)
    update_translation = pyqtSignal(str, str, bool)
    remove_translation = pyqtSignal(str)
    model_preparation_progress = pyqtSignal(object)
    clear_history = pyqtSignal()
    toggle_visibility = pyqtSignal()
    toggle_lock = pyqtSignal()
    toggle_compact = pyqtSignal()
    toggle_display_mode = pyqtSignal()
    hold_history = pyqtSignal(str)
    settings_changed = pyqtSignal(object, object, object, object, object, object, object)
    refresh_audio_devices = pyqtSignal()
    update_checking = pyqtSignal(bool)
    update_check_result = pyqtSignal(object, bool)

class _OverlayLayout(QVBoxLayout):
    def hasHeightForWidth(self):
        # On Windows Qt can otherwise resize the entire tool window when a
        # wrapped status changes, overwriting the user's chosen overlay size.
        # Cinema computes its own height around a stable bottom anchor.
        return False


class GameOverlay(OverlayPresentation, QWidget):
    """游戏浮窗叠加层"""

    model_recovery_requested = pyqtSignal(bool)
    live_check_requested = pyqtSignal()
    subtitle_presented = pyqtSignal(str)
    subtitle_mode_used = pyqtSignal(str)
    subtitle_first_paint = pyqtSignal(str)
    subtitle_preview_paint = pyqtSignal(str)
    presentation_changed = pyqtSignal()

    def __init__(
        self,
        config: OverlayConfig = None,
        hotkeys: HotkeyConfig = None,
        audio_config: AudioDeviceConfig = None,
        translation_config: TranslationConfig = None,
        audio_devices: Optional[List[dict]] = None,
        whisper_config=None,
        app_config: RuntimeConfig = None,
        debug_config: DebugConfig = None,
        update_config: UpdateSettings = None,
        app_version: str = "",
        runtime_dir: str = "",
        get_last_latency_summary: Optional[Callable[[], dict]] = None,
        on_settings_changed: Optional[
            Callable[
                [OverlayConfig, HotkeyConfig, AudioDeviceConfig, TranslationConfig, object, RuntimeConfig, UpdateSettings],
                None,
            ]
        ] = None,
        on_audio_devices_refresh: Optional[Callable[[], List[dict]]] = None,
        on_update_check_requested: Optional[Callable[[bool], None]] = None,
        on_update_version_ignored: Optional[Callable[[str], None]] = None,
        on_pause_toggle_requested: Optional[Callable[[], None]] = None,
        on_shutdown_requested: Optional[Callable[[], None]] = None,
        on_overlay_updated: Optional[Callable[[str], None]] = None,
        mobile_status=None,
        mobile_action=None,
    ):
        super().__init__()
        self.config = config or OverlayConfig()
        normalize_overlay_display(self.config)
        self._active_display_mode = 'classic'
        self._compact_active = bool(self.config.compact_mode)
        self._subtitle_sequence = 0
        self._cinema_translation = None
        self._cinema_hovered = False
        self._cinema_fit_pending = False
        self._source_attention = False
        self._source_detail = ""
        self._cinema_problem = ''
        self._tray_available = True
        self.hotkeys = hotkeys or HotkeyConfig()
        self.audio_config = audio_config or AudioDeviceConfig()
        self.translation_config = translation_config or TranslationConfig()
        self.audio_devices = audio_devices or []
        self.whisper_config = whisper_config or WhisperDeviceConfig()
        self.app_config = app_config or RuntimeConfig()
        self.app_config.language = normalize_ui_language(getattr(self.app_config, "language", UI_LANGUAGE_ZH))
        self.debug_config = debug_config or DebugConfig()
        self.update_config = update_config or UpdateSettings()
        self.app_version = app_version or APP_VERSION
        self.runtime_dir = runtime_dir
        self._get_last_latency_summary = get_last_latency_summary
        self._on_settings_changed = on_settings_changed
        self._on_audio_devices_refresh = on_audio_devices_refresh
        self._mobile_status = mobile_status
        self._mobile_action = mobile_action
        self._on_update_check_requested = on_update_check_requested
        self._on_update_version_ignored = on_update_version_ignored
        self._on_pause_toggle_requested = on_pause_toggle_requested
        self._on_shutdown_requested = on_shutdown_requested
        self._on_overlay_updated = on_overlay_updated
        self._translations: deque = deque(maxlen=self.config.max_lines)
        self._signals = OverlaySignals()
        self._history = SubtitleHistory(self)
        self._pending_history = {}
        self._result_sequence = -1
        self._error_detail = ''
        self._error_count = 0
        self._dragging = False
        self._drag_pos = None
        self._resizing = False
        self._resize_start_pos = None
        self._resize_start_size = None
        self._initializing_geometry = True
        self._screen_connections = []
        self._syncing_language_controls = False
        self._settings_dialog = None
        self._first_run_wizard = None
        self._fullscreen_help_dialog = None
        self._paused = False
        self._pending_update: Optional[UpdateCheckResult] = None
        self._update_prompt_dialog = None
        self._update_notice_shown_version = ""
        self._fade_timer = QTimer()
        self._fade_timer.timeout.connect(self._update_fade)
        self._fade_timer.start(100)
        self._init_cinema_hover()

        self._init_ui()
        self._connect_signals()
        self._connect_screen_changes()

    def _ui_language(self) -> str:
        return normalize_ui_language(getattr(self.app_config or RuntimeConfig(), "language", UI_LANGUAGE_ZH))

    def _init_ui(self):
        """初始化界面"""
        # 窗口属性
        self.setWindowTitle(APP_NAME)
        self.setWindowFlags(
            Qt.WindowStaysOnTopHint |
            Qt.FramelessWindowHint |
            Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        compact = bool(getattr(self.config, "compact_mode", False))
        self.setMinimumSize(300 if compact else 420, 108 if compact else 160)
        self.setMaximumSize(980, 520)

        self._restore_window_geometry()

        # 主布局
        self._layout = _OverlayLayout()
        self._layout.setContentsMargins(10, 8, 10, 10)
        self._layout.setSpacing(6)
        self.setLayout(self._layout)

        # 顶部工具条
        self._toolbar = QFrame()
        self._toolbar.setObjectName("toolbar")
        toolbar_policy = self._toolbar.sizePolicy()
        toolbar_policy.setRetainSizeWhenHidden(True)
        self._toolbar.setSizePolicy(toolbar_policy)
        toolbar_layout = QHBoxLayout()
        toolbar_layout.setContentsMargins(2, 0, 2, 0)
        toolbar_layout.setSpacing(3)
        self._toolbar.setLayout(toolbar_layout)
        self._source_button = AudioSourceButton(self)
        self._source_button.source_selected.connect(self._select_audio_source)
        toolbar_layout.addWidget(self._source_button)

        ui_language = self._ui_language()
        self._source_lang_combo = self._create_language_combo(_tr(ui_language, "识别语言", "Recognition Language"))
        self._source_lang_combo.setObjectName("languageCombo")
        toolbar_layout.addWidget(self._source_lang_combo)

        self._swap_lang_button = QToolButton()
        self._swap_lang_button.setObjectName("languageSwapButton")
        self._swap_lang_button.setIcon(_make_icon("swap", MUTED))
        self._swap_lang_button.setToolTip(_tr(ui_language, "交换识别语言和翻译目标语言", "Swap recognition and target languages"))
        self._swap_lang_button.setFixedSize(28, 24)
        self._swap_lang_button.setCursor(Qt.PointingHandCursor)
        self._swap_lang_button.clicked.connect(self._swap_language_flow)
        toolbar_layout.addWidget(self._swap_lang_button)

        self._target_lang_combo = self._create_language_combo(_tr(ui_language, "翻译目标语言", "Target Language"))
        self._target_lang_combo.setObjectName("languageCombo")
        toolbar_layout.addWidget(self._target_lang_combo)
        self._sync_language_controls()
        self._source_lang_combo.currentIndexChanged.connect(self._language_combo_changed)
        self._target_lang_combo.currentIndexChanged.connect(self._language_combo_changed)

        toolbar_layout.addStretch()

        self._provider_label = QLabel()
        self._provider_label.setObjectName("providerStatus")
        self._provider_label.setAlignment(Qt.AlignCenter)
        toolbar_layout.addWidget(self._provider_label)

        self._paused_status_label = QLabel()
        self._paused_status_label.setObjectName("pausedStatus")
        self._paused_status_label.setAlignment(Qt.AlignCenter)
        self._paused_status_label.setFixedHeight(24)
        toolbar_layout.addWidget(self._paused_status_label)

        self._pause_button = QToolButton()
        self._pause_button.setObjectName("pauseButton")
        self._pause_button.setFixedSize(28, 24)
        self._pause_button.setCursor(Qt.PointingHandCursor)
        self._pause_button.clicked.connect(self._request_pause_toggle)
        toolbar_layout.addWidget(self._pause_button)

        self._compact_button = QToolButton()
        self._compact_button.setObjectName("compactButton")
        self._compact_button.setFixedSize(28, 24)
        self._compact_button.setCursor(Qt.PointingHandCursor)
        self._compact_button.clicked.connect(self.toggle_compact_mode)
        toolbar_layout.addWidget(self._compact_button)

        self._display_mode_button = QToolButton()
        self._display_mode_button.setObjectName("displayModeButton")
        self._display_mode_button.setFixedSize(28, 24)
        self._display_mode_button.setCursor(Qt.PointingHandCursor)
        self._display_mode_button.clicked.connect(self.toggle_display_mode)
        toolbar_layout.addWidget(self._display_mode_button)

        self._qr_button = QToolButton()
        self._qr_button.setObjectName("qrButton")
        self._qr_button.setIcon(_make_icon("qr", MUTED))
        self._qr_button.setToolTip(_tr(ui_language, "用手机查看翻译", "View translations on your phone"))
        self._qr_button.setFixedSize(28, 24)
        self._qr_button.setCursor(Qt.PointingHandCursor)
        self._qr_button.installEventFilter(self)
        toolbar_layout.addWidget(self._qr_button)

        self._settings_button = QToolButton()
        self._settings_button.setObjectName("settingsButton")
        self._settings_button.setIcon(_make_icon("settings", MUTED))
        self._settings_button.setToolTip(_tr(ui_language, "浮窗设置", "Overlay Settings"))
        self._settings_button.setFixedSize(28, 24)
        self._settings_button.setCursor(Qt.PointingHandCursor)
        self._settings_button.clicked.connect(self._open_settings)
        toolbar_layout.addWidget(self._settings_button)
        self._settings_badge = QLabel(self._settings_button)
        self._settings_badge.setObjectName("settingsBadge")
        self._settings_badge.setFixedSize(9, 9)
        self._settings_badge.setStyleSheet(
            "background: #F04438; border: 1px solid #FFFFFF; border-radius: 4px;"
        )
        self._settings_badge.hide()
        self._settings_button.installEventFilter(self)

        self._quit_button = QToolButton()
        self._quit_button.setObjectName("quitButton")
        self._quit_button.setIcon(_make_icon("close", MUTED))
        self._quit_button.setToolTip(_tr(ui_language, "关闭", "Close"))
        self._quit_button.setFixedSize(28, 24)
        self._quit_button.setCursor(Qt.PointingHandCursor)
        self._quit_button.clicked.connect(self.close)
        toolbar_layout.addWidget(self._quit_button)

        self._lock_slot = QWidget()
        self._lock_slot.setFixedSize(28, 24)
        toolbar_layout.addWidget(self._lock_slot)
        toolbar_layout.removeWidget(self._lock_slot)
        toolbar_layout.insertWidget(toolbar_layout.indexOf(self._settings_button), self._lock_slot)
        for button in self._toolbar.findChildren(QToolButton):
            button.setIconSize(QSize(18, 18))
        self._layout.addWidget(self._toolbar)
        add_chevrons(self._toolbar)

        self._language_notice = QLabel()
        self._language_notice.setWordWrap(True)
        self._language_notice.setStyleSheet("color: #EAB86A; font-size: 11px;")
        self._layout.addWidget(self._language_notice)
        self._refresh_language_notice()

        self._model_preparation_status = ModelPreparationStatus(
            lambda: SimpleNamespace(app=self.app_config, whisper=self.whisper_config), self)
        self._layout.addWidget(self._model_preparation_status)

        self._lock_button = OverlayLockButton(self)
        self._lock_button.setIconSize(QSize(18, 18))
        self._cinema_handle = CinemaHandle(self)
        self._resize_corner = ResizeCorner(self)

        self._qr_popup = MobilePopup(self._mobile_status, self._mobile_action)
        self._qr_popup.installEventFilter(self)
        self._qr_popup.resized.connect(self._position_qr_popup)
        self._qr_button.clicked.connect(self._show_qr_popup)
        self._refresh_qr_title(self._ui_language())

        # 翻译内容容器
        self._scroll_area = QScrollArea()
        self._scroll_area.setObjectName("translationScrollArea")
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setFrameShape(QFrame.NoFrame)
        self._scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._scroll_area.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        self._content_widget = QWidget()
        self._content_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._content_layout = QVBoxLayout()
        self._content_layout.setContentsMargins(0, 0, 0, 0)
        self._content_layout.setSpacing(4)
        self._content_widget.setLayout(self._content_layout)
        self._scroll_area.setWidget(self._content_widget)
        self._layout.addWidget(self._scroll_area, 1)
        self._content_layout.addStretch(1)

        # 翻译标签池
        self._labels: List[QLabel] = []
        self._subtitle_rows: List[QWidget] = []
        self._copy_buttons: List[QToolButton] = []
        self._visible_items: List[TranslationItem] = []
        for i in range(self.config.max_lines):
            row = QWidget()
            row.setObjectName("subtitleRow")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(2)
            label = ClassicSubtitleLabel()
            label.preview_painted.connect(self.subtitle_preview_paint)
            label.subtitle_painted.connect(lambda item: self._record_subtitle_presentation(item, 'classic'))
            label.setWordWrap(True)
            label.setTextFormat(Qt.RichText)
            label.setTextInteractionFlags(Qt.NoTextInteraction)
            label.setAlignment(Qt.AlignLeft | Qt.AlignBottom)
            label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
            label.setContentsMargins(0, 0, 0, 0)
            label.setMinimumWidth(0)
            row_layout.addWidget(label, 1)
            copy_button = QToolButton(row)
            copy_button.setObjectName("copyTranslationButton")
            copy_button.setFixedSize(22, 22)
            copy_button.setCursor(Qt.PointingHandCursor)
            copy_button.setIcon(_make_icon("copy", MUTED))
            copy_button.clicked.connect(lambda checked=False, index=i: self._copy_translation_at(index))
            copy_button.hide()
            row.installEventFilter(self)
            label.installEventFilter(self)
            copy_button.installEventFilter(self)
            row.hide()
            self._content_layout.addWidget(row)
            self._labels.append(label)
            self._subtitle_rows.append(row)
            self._copy_buttons.append(copy_button)

        self._problem_button = QToolButton()
        self._problem_button.setCursor(Qt.PointingHandCursor)
        self._problem_button.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self._problem_button.setStyleSheet(
            'QToolButton {color:#ffe0a0; background:rgba(51,43,29,235); border-radius:5px; padding:5px;}'
            'QToolButton:hover {background:#58482d;}')
        self._problem_button.clicked.connect(self._show_translation_problem)
        self._layout.addWidget(self._problem_button)
        self._problem_button.hide()
        self._cinema_notice = QLabel()
        self._cinema_notice.setWordWrap(True)
        self._cinema_notice.setTextFormat(Qt.PlainText)
        self._cinema_notice.setAlignment(Qt.AlignCenter)
        self._cinema_notice.setStyleSheet('color: #FFE0A0; background: rgba(16, 22, 18, 210); padding: 4px;')
        self._layout.addWidget(self._cinema_notice)
        self._cinema_notice.hide()
        self._cinema_view = CinemaSubtitles(self.config, self)
        self._cinema_view.preview_painted.connect(self.subtitle_preview_paint)
        self._cinema_view.frame_presented.connect(self.subtitle_presented)
        self._cinema_view.subtitle_painted.connect(
            lambda: self._record_subtitle_presentation(self._cinema_translation, 'cinema'))
        self._layout.addWidget(self._cinema_view)
        self._cinema_view.hide()

        # 设置窗口透明度
        self.setWindowOpacity(self.config.opacity)
        self._apply_styles()
        self._refresh_control_state()
        self._refresh_compact_mode()
        self._refresh_lock_state()
        self._initializing_geometry = False
        self._activate_display_mode()
        QTimer.singleShot(0, self._position_lock_button)

    def _restore_window_geometry(self):
        if self.is_cinema():
            self._restore_cinema_geometry()
            return
        primary = QApplication.primaryScreen().availableGeometry()
        width, height = self._preferred_overlay_size()
        self.resize(width, height)
        x = getattr(self.config, "window_x", None)
        y = getattr(self.config, "window_y", None)
        if x is None or y is None:
            x, y = self._default_position_for_size(primary, width, height)
        if not self._geometry_reasonably_visible(QRect(int(x), int(y), width, height)):
            x, y = self._default_position_for_size(primary, width, height)
        self.move(x, y)
        self._remember_window_geometry()

    def _default_position_for_size(self, screen: QRect, width: int, height: int):
        if self.config.position == "top":
            x, y = (screen.width() - width) // 2, 50
        elif self.config.position == "right":
            x, y = screen.width() - width - 20, (screen.height() - height) // 2
        elif self.config.position == "left":
            x, y = 20, (screen.height() - height) // 2
        else:
            x, y = (screen.width() - width) // 2, screen.height() - height - 50
        return (
            max(screen.left(), min(screen.left() + x, screen.right() - width + 1)),
            max(screen.top(), min(screen.top() + y, screen.bottom() - height + 1)),
        )

    @staticmethod
    def _geometry_reasonably_visible(rect: QRect) -> bool:
        for screen in QApplication.screens():
            intersection = rect.intersected(screen.availableGeometry())
            if (intersection.width() >= min(80, max(32, rect.width() // 4)) and
                    intersection.height() >= min(40, max(24, rect.height() // 4))):
                return True
        return False

    def _connect_screen_changes(self):
        application = QApplication.instance()
        if not application:
            return
        application.screenAdded.connect(self._screens_changed)
        application.screenRemoved.connect(self._screens_changed)
        self._screen_connections.extend((application.screenAdded, application.screenRemoved))
        self._screens_changed()

    def _screens_changed(self, *args):
        for signal in self._screen_connections[2:]:
            try:
                signal.disconnect(self._schedule_geometry_recovery)
            except (TypeError, RuntimeError):
                pass
        del self._screen_connections[2:]
        for screen in QApplication.screens():
            for signal in (screen.availableGeometryChanged, screen.geometryChanged):
                signal.connect(self._schedule_geometry_recovery)
                self._screen_connections.append(signal)
        self._schedule_geometry_recovery()

    def _schedule_geometry_recovery(self, *args):
        QTimer.singleShot(0, self._ensure_visible_geometry)

    def _ensure_visible_geometry(self):
        if not self._geometry_reasonably_visible(self.geometry()):
            self.reset_overlay_position(show=False)

    def reset_overlay_position(self, show: bool = True):
        primary = QApplication.primaryScreen()
        if not primary:
            return
        if self.is_cinema():
            self.config.cinema_x = self.config.cinema_bottom = None
            self._restore_cinema_geometry()
        else:
            self.move(*self._default_position_for_size(primary.availableGeometry(), self.width(), self.height()))
        self._remember_window_geometry()
        self.presentation_changed.emit()
        if show:
            self.show()

    def _remember_window_geometry(self):
        if not hasattr(self, "config") or self._initializing_geometry:
            return
        if self.is_cinema():
            self.config.cinema_width = int(self.width())
            self.config.cinema_x = int(self.x())
            self.config.cinema_bottom = int(self.y() + self.height())
            return
        if self._compact_active:
            self.config.compact_width = self.width()
            self.config.compact_height = self.height()
        else:
            self.config.window_width = self.width()
            self.config.window_height = self.height()
        self.config.window_x = int(self.x())
        self.config.window_y = int(self.y())

    def _apply_styles(self):
        self.setStyleSheet(f"""
            QLabel {{
                font-family: "{self.config.font_family}";
            }}
            QFrame#toolbar {{
                background: transparent;
                border: none;
                border-bottom: 1px solid rgba(107, 137, 164, 65);
            }}
            QFrame#toolbar[cinema="true"] {{
                background: rgba(19, 28, 37, 245);
                border: 1px solid #405363;
                border-radius: 9px;
            }}
            QComboBox#languageCombo {{
                color:#e6edf5; background:transparent; border:0; border-radius:5px;
                padding:1px 13px 1px 3px; font-size:13px; font-weight:600;
            }}
            QComboBox#languageCombo::drop-down {{ border:0; width:14px; }}
            QComboBox#languageCombo QAbstractItemView {{
                background:#192532; color:#e4eef7; selection-background-color:#254641;
                selection-color:#83ecc7; padding:5px; border:1px solid #384a5e;
            }}
            QFrame#toolbar QToolButton, QToolButton#copyTranslationButton {{
                background:transparent; border:none; border-radius:6px;
            }}
            QFrame#toolbar QToolButton:hover, QToolButton#copyTranslationButton:hover,
            QComboBox#languageCombo:hover {{ background:#293a4b; }}
            QToolButton#quitButton:hover {{ background:#703844; }}
            QLabel#pausedStatus {{
                color:#ffdc9f; background:#473826; border-radius:5px; padding:3px 6px; font-size:12px;
            }}
            QLabel#providerStatus {{
                color:#78e6c2; background:#1b3938; border-radius:6px;
                padding:3px 7px; font-size:12px; font-weight:600;
            }}
            QScrollArea#translationScrollArea {{
                background: transparent;
                border: 0;
            }}
            QScrollArea#translationScrollArea > QWidget > QWidget {{
                background: transparent;
            }}
            QScrollArea#translationScrollArea QScrollBar:vertical {{
                background: transparent;
                width: 6px;
                margin: 0;
            }}
            QScrollArea#translationScrollArea QScrollBar::handle:vertical {{
                background: rgba(255, 255, 255, 75);
                border-radius: 3px;
                min-height: 18px;
            }}
            QScrollArea#translationScrollArea QScrollBar::add-page:vertical,
            QScrollArea#translationScrollArea QScrollBar::sub-page:vertical {{ background: transparent; }}
            QScrollArea#translationScrollArea QScrollBar::add-line:vertical,
            QScrollArea#translationScrollArea QScrollBar::sub-line:vertical {{
                height: 0;
                border: 0;
            }}
        """)
        if hasattr(self, "_source_lang_combo"):
            self._fit_language_combo_width(self._source_lang_combo)
        if hasattr(self, "_target_lang_combo"):
            self._fit_language_combo_width(self._target_lang_combo)
        if hasattr(self, "_lock_button"):
            self._style_lock_button()
        if hasattr(self, "_settings_badge"):
            self._position_settings_badge()

    def _create_language_combo(self, tooltip: str) -> QComboBox:
        combo = QComboBox()
        combo.setToolTip(tooltip)
        combo.setCursor(Qt.PointingHandCursor)
        for code, label in _speech_language_options(self._ui_language()):
            combo.addItem(label, code)
        self._fit_language_combo_width(combo)
        return combo

    def _refresh_language_combo_items(self, combo: QComboBox, current: str, allowed=None):
        combo.blockSignals(True)
        combo.clear()
        for code, label in _speech_language_options(self._ui_language()):
            if allowed is None or code in allowed:
                combo.addItem(label, code)
        if combo.findData(current) < 0:
            combo.addItem(_tr(self._ui_language(), f"{current}（不支持）", f"{current} (unsupported)"), current)
            combo.model().item(combo.count() - 1).setEnabled(False)
        self._set_combo_language(combo, current)
        self._fit_language_combo_width(combo)
        combo.blockSignals(False)

    def _fit_language_combo_width(self, combo: QComboBox):
        combo.ensurePolished()
        metrics = combo.fontMetrics()
        popup_width = max(
            metrics.horizontalAdvance(combo.itemText(index))
            for index in range(combo.count())
        )
        combo.view().setMinimumWidth(popup_width + 40)
        text_width = metrics.horizontalAdvance(combo.currentText())
        combo.setFixedWidth(text_width + 18)
        option = QStyleOptionComboBox()
        combo.initStyleOption(option)
        edit_rect = combo.style().subControlRect(
            QStyle.CC_ComboBox, option, QStyle.SC_ComboBoxEditField, combo)
        combo.setFixedWidth(combo.width() + max(0, text_width - edit_rect.width()) + 2)

    def _sync_language_controls(self):
        source, target = normalize_language_flow(self.translation_config.source_lang, self.translation_config.target_lang)

        self.translation_config.source_lang = source
        self.translation_config.target_lang = target
        self._syncing_language_controls = True
        try:
            self._refresh_language_combo_items(self._source_lang_combo, source)
            self._refresh_language_combo_items(self._target_lang_combo, target,
                {dest for origin, dest in ONLINE_DIRECTIONS if origin == source})
            self._set_combo_language(self._source_lang_combo, source)
            self._set_combo_language(self._target_lang_combo, target)
            self._fit_language_combo_width(self._source_lang_combo)
            self._fit_language_combo_width(self._target_lang_combo)
        finally:
            self._syncing_language_controls = False
        self._fit_toolbar()
        self._refresh_language_notice()

    def _refresh_language_notice(self):
        source, target = self.translation_config.source_lang, self.translation_config.target_lang
        can_swap = ((target, source) in ONLINE_DIRECTIONS and
                    (self.translation_config.provider != "local" or (target, source) in OPPOSITE_LANGUAGE.items()))
        self._swap_lang_button.setEnabled(can_swap and not self._is_locked())
        self._swap_lang_button.setToolTip(_tr(self._ui_language(),
            "交换识别语言和翻译目标语言" if can_swap else "此方向不支持互换，请选择可用的语言方向",
            "Swap recognition and target languages" if can_swap else "The reverse direction is unavailable for this selection"))
        if hasattr(self, "_language_notice"):
            notice = _translation_language_notice(self.translation_config, self._ui_language())
            self._language_notice.setText(notice)
            self._language_notice.setVisible(bool(notice))

    def _set_combo_language(self, combo: QComboBox, language: str):
        for index in range(combo.count()):
            if combo.itemData(index) == language:
                combo.setCurrentIndex(index)
                return

    def _language_combo_changed(self, *args):
        if self._syncing_language_controls:
            return
        source = self._source_lang_combo.currentData()
        target = self._target_lang_combo.currentData()
        if self.sender() is self._source_lang_combo:
            target = DEFAULT_TARGET_LANGUAGE[source]
        self._apply_language_flow(source, target)

    def _swap_language_flow(self):
        source, target = self.translation_config.source_lang, self.translation_config.target_lang
        if ((target, source) in ONLINE_DIRECTIONS and
                (self.translation_config.provider != "local" or (target, source) in OPPOSITE_LANGUAGE.items())):
            self._apply_language_flow(target, source)

    def _apply_language_flow(self, source: str, target: str):
        self.translation_config.source_lang, self.translation_config.target_lang = normalize_language_flow(source, target)
        self._sync_language_controls()
        if self._on_settings_changed:
            self._on_settings_changed(
                self.config,
                self.hotkeys,
                self.audio_config,
                self.translation_config,
                self.whisper_config,
                self.app_config,
                self.update_config,
            )

    def _refresh_qr_title(self, ui_language):
        title = _tr(ui_language, "用手机查看翻译", "View translations on your phone")
        self._qr_button.setToolTip(title)
        self._qr_button.setAccessibleName(title)
        self._qr_popup.setWindowTitle(title)
        self._qr_popup.set_language(ui_language)

    def _fit_toolbar(self):
        if not hasattr(self, '_quit_button'):
            return
        toolbar = self._toolbar
        layout = toolbar.layout()
        cinema = self.is_cinema()
        if toolbar.property('cinema') != cinema:
            toolbar.setProperty('cinema', cinema)
            toolbar.style().unpolish(toolbar)
            toolbar.style().polish(toolbar)
            toolbar.update()
        compact = self._compact_active and not cinema
        spacing = 2 if compact else (1 if self.width() < 490 else 4)
        layout.setSpacing(spacing)
        layout.setContentsMargins(6 if cinema else 1, 5 if cinema else 0,
                                  6 if cinema else 1, 5 if cinema else 7)
        available = self.width() - (20 if compact or cinema else 30)
        fixed = (7 if cinema else 8) * (28 + spacing) + (15 if cinema else 4)
        if not compact:
            fixed += self._source_lang_combo.width() + self._target_lang_combo.width() + 28 + 3 * spacing
        room = available - fixed
        pause_width = self._paused_status_label.sizeHint().width() + 8
        pause = self._paused and (room >= pause_width or self.width() >= 500)
        self._paused_status_label.setVisible(pause)
        if pause:
            room -= self._paused_status_label.sizeHint().width() + spacing
        show_provider = room >= self._provider_label.sizeHint().width() + spacing
        self._provider_label.setVisible(show_provider)
        if not compact:
            # Base the minimum on the narrow layout even when dragging from a wide window.
            button_gaps = (7 if cinema else 8) + 3
            min_width = fixed - button_gaps * (spacing - 1) + (20 if cinema else 30)
            if pause:
                min_width += pause_width
            self.setMinimumWidth(max(320 if cinema else 420, min_width))

    def _refresh_control_state(self):
        ui_language = self._ui_language()
        if hasattr(self, "_cinema_handle"):
            self._cinema_handle.setAccessibleName(_tr(ui_language, "拖动圆点移动字幕，悬停展开工具栏。",
                                                     "Drag to move subtitles. Hover for controls."))
        self._refresh_source_button()
        self._refresh_display_mode_button()
        self.refresh_translation_mode()
        if hasattr(self, "_pause_button"):
            self._pause_button.setIcon(_make_icon("play" if self._paused else "pause", "#edbf7d" if self._paused else MUTED))
            self._pause_button.setToolTip(_tr(
                ui_language,
                "恢复翻译" if self._paused else "暂停翻译",
                "Resume translation" if self._paused else "Pause translation",
            ))
        if hasattr(self, "_paused_status_label"):
            self._paused_status_label.setText(_tr(ui_language, "已暂停", "PAUSED"))
        self._fit_toolbar()
        if hasattr(self, "_compact_button"):
            compact = bool(getattr(self.config, "compact_mode", False))
            self._compact_button.setIcon(_make_icon("expand" if compact else "compact", MINT if compact else MUTED))
            self._compact_button.setToolTip(_tr(
                ui_language,
                "退出紧凑浮窗" if compact else "紧凑浮窗",
                "Exit compact overlay" if compact else "Compact overlay",
            ))
        if hasattr(self, "_qr_button"):
            self._refresh_qr_title(ui_language)
        if hasattr(self, "_settings_button"):
            self._settings_button.setToolTip(_tr(ui_language, "浮窗设置", "Overlay Settings"))
        self._refresh_language_notice()
        if hasattr(self, "_source_lang_combo"):
            self._source_lang_combo.setToolTip(_tr(ui_language, "识别语言", "Recognition Language"))
        if hasattr(self, "_target_lang_combo"):
            self._target_lang_combo.setToolTip(_tr(ui_language, "翻译目标语言", "Target Language"))
        if hasattr(self, "_quit_button"):
            self._quit_button.setToolTip(_tr(ui_language, "关闭", "Close"))
        for button in getattr(self, "_copy_buttons", ()):
            button.setToolTip(_tr(ui_language, "复制译文", "Copy translation"))

    def _refresh_display_mode_button(self):
        if not hasattr(self, '_display_mode_button'):
            return
        self._display_mode_button.setIcon(_make_icon('subtitles', MUTED))
        label = _tr(self._ui_language(), '切换为经典浮窗' if self.is_cinema() else '切换为电影字幕',
                    'Switch to classic overlay' if self.is_cinema() else 'Switch to cinema subtitles')
        hotkey = str(getattr(self.hotkeys, 'toggle_display_mode', '') or '').strip()
        self._display_mode_button.setToolTip(label + (f' ({_hotkey_label(hotkey)})' if hotkey else ''))

    def refresh_translation_mode(self):
        """Refresh the short provider label after settings or language changes."""
        if not hasattr(self, "_provider_label"):
            return
        provider = getattr(self.translation_config, "provider", "openai_compatible")
        labels = {
            "openai_compatible": "API",
            "google": "Google",
            "local": _tr(self._ui_language(), "本地", "Local"),
        }
        label = labels.get(provider, "API")
        self._provider_label.setText(label)
        self._provider_label.setToolTip(_tr(self._ui_language(), "当前翻译方式", "Current translation provider") + ": " + label)
        self._refresh_language_notice()

    def set_paused(self, paused: bool):
        self._paused = bool(paused)
        if self._paused:
            self.clear_previews()
        self._refresh_control_state()
        self._refresh_display_controls()
        self.update()

    def _select_audio_source(self, app):
        if self._is_locked():
            return
        config = self.audio_config
        config.source_mode = "process" if app else "system"
        if app:
            config.process_path = app["path"]
            config.process_id = app["pid"]
            config.process_started = app["started"]
        for dialog in (self._settings_dialog, self._first_run_wizard):
            if dialog and dialog.isVisible():
                dialog.sync_audio_source(config)
        self.set_source_status("", attention=False)
        self._notify_settings_changed()

    def _request_pause_toggle(self):
        if self._on_pause_toggle_requested:
            self._on_pause_toggle_requested()

    def is_paused(self) -> bool:
        return bool(self._paused)

    def clear_history(self):
        self._clear_history()

    def show_settings(self):
        self._open_settings()

    def toggle_compact_mode(self, *args):
        self.set_compact_mode(not bool(getattr(self.config, "compact_mode", False)))

    def set_compact_mode(self, compact: bool):
        if self.is_cinema():
            return
        compact = bool(compact)
        if bool(getattr(self.config, "compact_mode", False)) == compact:
            self._refresh_compact_mode()
            return
        self._remember_window_geometry()
        self.config.compact_mode = compact
        self._refresh_compact_mode()
        self._sync_presentation_dialog()
        self.presentation_changed.emit()
        self._notify_settings_changed()

    def _refresh_compact_mode(self):
        if not hasattr(self, "_toolbar"):
            return
        compact = bool(getattr(self.config, "compact_mode", False)) and not self.is_cinema()
        for widget in (
            getattr(self, "_source_lang_combo", None),
            getattr(self, "_swap_lang_button", None),
            getattr(self, "_target_lang_combo", None),
        ):
            if widget:
                widget.setVisible(not compact)
        if compact or self.is_cinema():
            # Avoid a frame of overlapping controls before LiveCheck's next poll.
            invitation = self.findChild(QWidget, "communityInvitation")
            if invitation:
                invitation.hide()
        switching = self._compact_active != compact
        self._compact_active = compact
        was_initializing = self._initializing_geometry
        self._initializing_geometry = True
        if self.is_cinema():
            self._layout.setContentsMargins(10, 8, 10, 10)
            self.setMinimumSize(240, 80)
            self.setMaximumSize(2400, 2160)
        else:
            self._layout.setContentsMargins(9 if compact else 14, 6 if compact else 9, 10 if compact else 14, 10)
            self.setMinimumSize(300 if compact else 420, 108 if compact else 160)
            self.setMaximumSize(720 if compact else 980, 320 if compact else 520)
            if switching:
                self.resize(*self._preferred_overlay_size())
        self._initializing_geometry = was_initializing
        self._layout.setSpacing(4 if compact else 6)
        self._content_layout.setSpacing(4 if compact else 7)
        self._remember_window_geometry()
        self._refresh_control_state()
        self._refresh_labels()
        self._refresh_display_controls()
        self.update()

    def show_fullscreen_help(self):
        if self._fullscreen_help_dialog and self._fullscreen_help_dialog.isVisible():
            self._fullscreen_help_dialog.raise_()
            self._fullscreen_help_dialog.activateWindow()
            return
        self._fullscreen_help_dialog = FullscreenHelpDialog(self.hotkeys, self._ui_language(), self)
        self._fullscreen_help_dialog.show()
        self._fullscreen_help_dialog.raise_()
        self._fullscreen_help_dialog.activateWindow()

    def eventFilter(self, watched, event):
        for index, row in enumerate(getattr(self, "_subtitle_rows", ())):
            if watched in (row, self._labels[index], self._copy_buttons[index]):
                if watched is row and event.type() == QEvent.Resize:
                    button = self._copy_buttons[index]
                    button.move(max(0, row.width() - button.width() - 2), 2)
                elif event.type() == QEvent.Enter:
                    self._set_copy_button_hover(index, True)
                elif event.type() == QEvent.Leave:
                    QTimer.singleShot(0, lambda row_index=index: self._hide_copy_button_if_unhovered(row_index))
                break
        qr_button = getattr(self, "_qr_button", None)
        qr_popup = getattr(self, "_qr_popup", None)
        if qr_button is not None and watched is qr_button:
            if self._is_locked():
                if qr_popup is not None:
                    qr_popup.hide()
                return True
            if event.type() == QEvent.Enter:
                self._show_qr_popup()
            elif event.type() == QEvent.Leave:
                QTimer.singleShot(140, self._hide_qr_popup_if_unhovered)
        elif qr_popup is not None and watched is qr_popup:
            if event.type() == QEvent.Leave:
                QTimer.singleShot(140, self._hide_qr_popup_if_unhovered)
        return super().eventFilter(watched, event)

    def _set_copy_button_hover(self, index: int, hovered: bool):
        if index >= len(self._visible_items):
            return
        item = self._visible_items[index]
        button = self._copy_buttons[index]
        button.setVisible(hovered and item.copyable and self._can_interact())
        if button.isVisible():
            button.raise_()

    def _hide_copy_button_if_unhovered(self, index: int):
        if index >= len(self._subtitle_rows):
            return
        row = self._subtitle_rows[index]
        if not row.rect().contains(row.mapFromGlobal(QCursor.pos())):
            self._copy_buttons[index].hide()

    def _show_qr_popup(self):
        if self._is_locked():
            self._qr_popup.hide()
            return
        self._qr_popup.refresh()
        self._position_qr_popup()
        self._qr_popup.show()
        self._qr_popup.raise_()

    def _position_qr_popup(self):
        self._qr_popup.adjustSize()
        button_rect = self._qr_button.rect()
        button_top_left = self._qr_button.mapToGlobal(button_rect.topLeft())
        screen = QApplication.screenAt(button_top_left) or QApplication.primaryScreen()
        available = screen.availableGeometry()
        x = button_top_left.x() + self._qr_button.width() - self._qr_popup.width()
        y = button_top_left.y() + self._qr_button.height() + 6
        if y + self._qr_popup.height() > available.bottom():
            y = button_top_left.y() - self._qr_popup.height() - 6
        x = max(available.left() + 8, min(x, available.right() - self._qr_popup.width() - 8))
        y = max(available.top() + 8, min(y, available.bottom() - self._qr_popup.height() - 8))
        self._qr_popup.move(x, y)

    def _hide_qr_popup_if_unhovered(self):
        if not hasattr(self, "_qr_popup") or not self._qr_popup.isVisible():
            return
        cursor_pos = QCursor.pos()
        if self._qr_button.rect().contains(self._qr_button.mapFromGlobal(cursor_pos)):
            return
        if self._qr_popup.rect().contains(self._qr_popup.mapFromGlobal(cursor_pos)):
            return
        self._qr_popup.hide()

    def _open_settings(self):
        if self._is_locked():
            return
        if self._settings_dialog and self._settings_dialog.isVisible():
            self._settings_dialog.raise_()
            self._settings_dialog.activateWindow()
            return
        try:
            self._settings_dialog = SettingsDialog(
                self.config,
                self.hotkeys,
                self.audio_config,
                self.translation_config,
                self.audio_devices,
                self.whisper_config,
                self.app_config,
                self.debug_config,
                self.update_config,
                self.app_version,
                self.runtime_dir,
                self._current_latency_summary(),
                self,
            )
            self._settings_dialog.settings_changed.connect(self._apply_settings)
            self._settings_dialog.presentation_changed.connect(self._apply_presentation_settings)
            self._settings_dialog.model_recovery_requested.connect(self.model_recovery_requested.emit)
            self._settings_dialog.live_check_requested.connect(self.live_check_requested.emit)
            self._settings_dialog.update_now_requested.connect(self._install_pending_update)
            if self._pending_update:
                self._settings_dialog.set_update_check_result(self._pending_update)
            self._set_update_badge_visible(False)
            self._settings_dialog.show()
            self._settings_dialog.raise_()
            self._settings_dialog.activateWindow()
        except Exception:
            logger.exception("打开设置窗口失败")

    def show_first_run_wizard(self, on_completed: Optional[Callable[[], None]] = None):
        if self._first_run_wizard and self._first_run_wizard.isVisible():
            self._first_run_wizard.raise_()
            self._first_run_wizard.activateWindow()
            return True
        self._first_run_wizard = FirstRunWizard(
            self.audio_config,
            self.translation_config,
            self.audio_devices,
            self.whisper_config,
            self.app_config,
            self.debug_config,
            self.app_version,
            self.runtime_dir,
            self._current_latency_summary,
            self._on_audio_devices_refresh,
            self,
        )
        self._first_run_wizard.setup_completed.connect(
            lambda: self._handle_first_run_completed(on_completed)
        )
        self._first_run_wizard.show()
        self._first_run_wizard.raise_()
        self._first_run_wizard.activateWindow()
        return self._first_run_wizard.isVisible()

    def _handle_first_run_completed(self, on_completed: Optional[Callable[[], None]] = None):
        self.refresh_language()
        if on_completed:
            on_completed()

    def refresh_language(self):
        set_qt_ui_language(self._ui_language())
        if self._update_prompt_dialog:
            self._update_prompt_dialog.refresh_language(self._ui_language())
        self._sync_language_controls()
        self._refresh_control_state()
        self._refresh_lock_state()
        self._refresh_labels()
        self._model_preparation_status.refresh()
        if self._fullscreen_help_dialog and self._fullscreen_help_dialog.isVisible():
            self._fullscreen_help_dialog.close()
            self._fullscreen_help_dialog = None
        if self._settings_dialog and self._settings_dialog.isVisible():
            old_dialog = self._settings_dialog
            tab_index = 0
            tabs = old_dialog.findChild(QTabWidget)
            if tabs:
                tab_index = tabs.currentIndex()
            old_dialog.close()
            self._settings_dialog = None
            QTimer.singleShot(0, lambda index=tab_index: self._reopen_settings_at(index))

    def _reopen_settings_at(self, tab_index: int):
        self._open_settings()
        if self._settings_dialog:
            tabs = self._settings_dialog.findChild(QTabWidget)
            if tabs:
                tabs.setCurrentIndex(max(0, min(int(tab_index or 0), tabs.count() - 1)))

    def _current_latency_summary(self) -> dict:
        if self._get_last_latency_summary:
            try:
                return self._get_last_latency_summary() or {}
            except Exception:
                return {}
        return {}

    def _is_locked(self) -> bool:
        return bool(getattr(self.config, "locked", False))

    def _can_interact(self) -> bool:
        return (not self._is_locked() and bool(getattr(self.config, "draggable", True))
                and (not self.is_cinema() or self._cinema_hovered))

    def _toggle_lock(self, checked=None):
        self.config.locked = not self._is_locked()
        self._refresh_lock_state()
        if self.is_cinema() and not self._is_locked():
            self._reveal_cinema_controls()
        self.presentation_changed.emit()

    def _refresh_lock_state(self):
        locked = self._is_locked()
        if locked:
            self._cinema_hovered = False
            self._cinema_hover_left_at = None
        self.config.locked = locked
        self._dragging = False
        self._resizing = False
        self.setCursor(Qt.ArrowCursor)
        self._qr_popup.hide()
        if locked:
            self._source_button.popup.close()
        if locked and self._settings_dialog and self._settings_dialog.isVisible():
            self._settings_dialog.close()

        for widget in (
            self._source_lang_combo,
            self._target_lang_combo,
            self._swap_lang_button,
            self._source_button,
            self._pause_button,
            self._compact_button,
            self._display_mode_button,
            self._qr_button,
            self._settings_button,
            self._quit_button,
        ):
            widget.setEnabled(not locked)
        self._refresh_language_notice()

        if locked:
            self._cinema_handle.drag_offset = None
        self._lock_button.setChecked(locked)
        self._lock_button.setIcon(_make_icon("unlock" if locked else "lock", MINT if locked else MUTED))
        self._lock_button.setToolTip(_tr(
            self._ui_language(),
            "解锁浮窗" if locked else "锁定浮窗",
            "Unlock overlay" if locked else "Lock overlay",
        ))
        self._style_lock_button()
        self._set_overlay_mouse_passthrough(locked)
        self._refresh_display_controls()
        self._position_lock_button()
        self._set_update_badge_visible(bool(self._pending_update))
        self.update()

    def _style_lock_button(self):
        # Windows skips fully transparent pixels when hit-testing layered windows.
        self._lock_button.setAttribute(Qt.WA_TranslucentBackground)
        self._lock_button.setStyleSheet("""
            QToolButton {background:rgba(0, 0, 0, 1%); border:0; border-radius:6px;}
            QToolButton:hover {background:#293a4b;}
            QToolButton:checked {background:#21433e;}
        """)

    def _set_overlay_mouse_passthrough(self, enabled: bool):
        self.setAttribute(Qt.WA_TransparentForMouseEvents, enabled)
        if not sys.platform.startswith("win"):
            return
        try:
            hwnd = int(self.winId())
            user32 = ctypes.windll.user32
            gwl_exstyle = -20
            ws_ex_transparent = 0x00000020
            ws_ex_layered = 0x00080000
            ws_ex_noactivate = 0x08000000
            if ctypes.sizeof(ctypes.c_void_p) == 8:
                get_window_long = user32.GetWindowLongPtrW
                set_window_long = user32.SetWindowLongPtrW
                get_window_long.restype = ctypes.c_longlong
                set_window_long.restype = ctypes.c_longlong
            else:
                get_window_long = user32.GetWindowLongW
                set_window_long = user32.SetWindowLongW
                get_window_long.restype = ctypes.c_long
                set_window_long.restype = ctypes.c_long
            get_window_long.argtypes = [ctypes.c_void_p, ctypes.c_int]
            set_window_long.argtypes = [ctypes.c_void_p, ctypes.c_int, get_window_long.restype]
            style = int(get_window_long(hwnd, gwl_exstyle))
            style |= ws_ex_layered | ws_ex_noactivate
            if enabled:
                style |= ws_ex_transparent
            else:
                style &= ~ws_ex_transparent
            set_window_long(hwnd, gwl_exstyle, style)
        except Exception:
            pass

    def _position_lock_button(self):
        if not hasattr(self, "_lock_button") or not hasattr(self, "_lock_slot"):
            return
        if (not self.isVisible() or self.isMinimized()
                or (self.is_cinema() and not (self._is_locked() or self.cinema_controls_visible()))):
            self._lock_button.hide()
            return
        self._layout_toolbar()
        slot = self._quit_button if self._is_locked() else self._lock_slot
        anchor = slot.mapToGlobal(QPoint())
        if not self._lock_button.isDown() and self._lock_button.pos() != anchor:
            self._lock_button.move(anchor)
        if self.isVisible():
            self._lock_button.show()
            self._lock_button.raise_()

    def _position_settings_badge(self):
        if not hasattr(self, "_settings_badge") or not hasattr(self, "_settings_button"):
            return
        self._settings_badge.move(
            max(0, self._settings_button.width() - self._settings_badge.width() - 1),
            1,
        )
        self._settings_badge.raise_()

    def _set_update_badge_visible(self, visible: bool):
        if hasattr(self, "_settings_badge"):
            self._settings_badge.setVisible(bool(visible) and not self._is_locked())
            self._settings_button.setToolTip(
                _tr(self._ui_language(), "有可用更新，点击打开设置", "Update available; click to open Settings")
                if visible else _tr(self._ui_language(), "浮窗设置", "Overlay Settings")
            )
            self._position_settings_badge()

    def request_update_check(self, manual: bool = False):
        if self._on_update_check_requested:
            self.set_update_checking(True)
            self._on_update_check_requested(bool(manual))
            return
        self.set_update_checking(False)

    def set_update_checking(self, checking: bool):
        self._signals.update_checking.emit(bool(checking))

    def handle_update_check_result(self, result: UpdateCheckResult, manual: bool = False):
        self._signals.update_check_result.emit(result, bool(manual))

    def _handle_update_checking(self, checking: bool):
        if self._settings_dialog and self._settings_dialog.isVisible():
            self._settings_dialog.set_update_checking(checking)

    def _handle_update_check_result(self, result: UpdateCheckResult, manual: bool = False):
        self._handle_update_checking(False)
        if not manual and not self.update_config.enabled:
            return
        dialog = self._update_prompt_dialog
        if dialog and dialog.install_panel.busy:
            return
        if result.status == "patch_ready" and not self.update_config.enabled:
            result = UpdateCheckResult("patch_available")
        actionable = result.status in ("available", "patch_ready") and result.update is not None
        if actionable:
            self._pending_update = result
        elif result.status not in ("error", "patch_error"):
            self._pending_update = None
            if dialog and dialog.isVisible():
                dialog.close()
        if self._settings_dialog:
            self._settings_dialog.set_update_check_result(self._pending_update or result)
        self._set_update_badge_visible(bool(self._pending_update))
        if actionable:
            self._show_update_prompt(result, manual)

    def _install_pending_update(self):
        if self._pending_update:
            self._show_update_prompt(self._pending_update, manual=True, start_now=True)

    def _show_update_prompt(self, result: UpdateCheckResult, manual=False, start_now=False):
        version = result.update.latest
        patch_ready = result.status == "patch_ready"
        dialog = self._update_prompt_dialog
        if dialog and dialog.isVisible() and (
            dialog._update.latest != version or dialog.patch_ready != patch_ready
        ):
            if dialog.install_panel.busy:
                return
            dialog.close()
        if not manual and version == self._update_notice_shown_version:
            return
        self._update_notice_shown_version = version
        if not dialog or not dialog.isVisible():
            if dialog:
                dialog.deleteLater()
            dialog = UpdatePromptDialog(
                result.update, self.app_version, self._ignore_update_version, self._ui_language(), self,
                patch_ready=patch_ready,
            )
            self._update_prompt_dialog = dialog
            dialog.setAttribute(Qt.WA_ShowWithoutActivating, not manual)
            dialog.show()
        if manual:
            dialog.raise_()
            dialog.activateWindow()
        if start_now:
            dialog.install_panel.button.click()

    def _ignore_update_version(self, version: str):
        self.update_config.ignored_version = str(version or "").strip().lstrip("v")
        self._pending_update = None
        self._set_update_badge_visible(False)
        if self._settings_dialog and self._settings_dialog.isVisible():
            self._settings_dialog.set_update_check_result(
                UpdateCheckResult("ignored", message=f"已忽略 v{self.update_config.ignored_version}")
            )
        if self._on_update_version_ignored:
            self._on_update_version_ignored(self.update_config.ignored_version)

    def _notify_settings_changed(self):
        if self._on_settings_changed:
            self._on_settings_changed(
                self.config,
                self.hotkeys,
                self.audio_config,
                self.translation_config,
                self.whisper_config,
                self.app_config,
                self.update_config,
            )

    def _apply_settings(
        self,
        overlay_config: OverlayConfig,
        hotkey_config: HotkeyConfig,
        audio_config: AudioDeviceConfig,
        translation_config: TranslationConfig,
        whisper_config,
        app_config: RuntimeConfig,
        update_config,
    ):
        self._remember_window_geometry()
        overlay_config.window_x = self.config.window_x
        overlay_config.window_y = self.config.window_y
        overlay_config.window_width = self.config.window_width
        overlay_config.window_height = self.config.window_height
        overlay_config.compact_width = self.config.compact_width
        overlay_config.compact_height = self.config.compact_height
        overlay_config.cinema_x = self.config.cinema_x
        overlay_config.cinema_bottom = self.config.cinema_bottom
        overlay_config.cinema_width = self.config.cinema_width
        overlay_config.locked = self.config.locked
        overlay_config.draggable = self.config.draggable
        self.config = overlay_config
        normalize_overlay_display(self.config)
        self._cinema_view.config = self.config
        self.hotkeys = hotkey_config
        self.audio_config = audio_config
        self.translation_config = translation_config
        self.whisper_config = whisper_config
        self.app_config = app_config or self.app_config or RuntimeConfig()
        self.app_config.language = normalize_ui_language(getattr(self.app_config, "language", UI_LANGUAGE_ZH))
        self.update_config = update_config or self.update_config
        if not self.update_config.enabled and self._pending_update and self._pending_update.status == "patch_ready":
            # The installed launcher skips staged patches when automatic updates are off.
            self._handle_update_check_result(UpdateCheckResult("patch_available"), manual=True)
        self.setWindowOpacity(1.0 if self.is_cinema() else self.config.opacity)
        self._apply_styles()
        self._refresh_appearance_icons()
        self._sync_language_controls()
        self._refresh_control_state()
        self._refresh_compact_mode()
        self._refresh_labels()
        self._refresh_lock_state()
        if self.config.display_mode != self._active_display_mode:
            self._activate_display_mode()
        self.update()
        if self._on_settings_changed:
            self._on_settings_changed(
                self.config,
                self.hotkeys,
                self.audio_config,
                self.translation_config,
                self.whisper_config,
                self.app_config,
                self.update_config,
            )

    def _refresh_appearance_icons(self):
        self._qr_button.setIcon(_make_icon('qr', MUTED))
        self._swap_lang_button.setIcon(_make_icon('swap', MUTED))
        self._settings_button.setIcon(_make_icon('settings', MUTED))
        self._quit_button.setIcon(_make_icon('close', MUTED))
        for button in self._copy_buttons:
            button.setIcon(_make_icon('copy', MUTED))

    def request_audio_device_refresh(self):
        if self._on_audio_devices_refresh:
            self.apply_audio_devices(self._on_audio_devices_refresh() or [])

    def apply_audio_devices(self, devices):
        self.audio_devices = devices
        if self._settings_dialog:
            self._settings_dialog.set_audio_devices(devices)
        if self._first_run_wizard and self._first_run_wizard.isVisible():
            self._first_run_wizard.audio_devices = self.audio_devices
            self._first_run_wizard._fill_wizard_audio_devices()

    def _request_shutdown(self):
        if self._on_shutdown_requested:
            self._on_shutdown_requested()
        else:
            app = QApplication.instance()
            if app:
                app.quit()

    def _connect_signals(self):
        """连接信号"""
        self._signals.new_translation.connect(self._add_translation)
        self._signals.new_translation_with_id.connect(self._add_translation_with_id)
        self._signals.update_translation.connect(self._update_translation)
        self._signals.remove_translation.connect(self._remove_translation)
        self._signals.model_preparation_progress.connect(self._model_preparation_status.set_progress)
        self._signals.hold_history.connect(self._history.hold)
        self._signals.clear_history.connect(self._clear_history)
        self._signals.toggle_visibility.connect(self._toggle_visibility)
        self._signals.toggle_lock.connect(self._toggle_lock)
        self._signals.toggle_compact.connect(self.toggle_compact_mode)
        self._signals.toggle_display_mode.connect(self.toggle_display_mode)
        self._signals.update_checking.connect(self._handle_update_checking)
        self._signals.update_check_result.connect(self._handle_update_check_result)

    def add_translation(self, original: str, translated: str):
        """线程安全地添加翻译"""
        self._signals.new_translation.emit(original, translated)

    def set_model_preparation_progress(self, progress):
        """Thread-safe status delivery; never resurrect a missing subtitle item."""
        self._signals.model_preparation_progress.emit(progress)

    def add_translation_with_id(self, item_id: str, original: str, translated: str):
        """线程安全地添加可更新的翻译记录。"""
        self._signals.new_translation_with_id.emit(item_id, original, translated)

    def update_translation(self, item_id: str, translated: str, copyable: bool = False):
        """线程安全地更新已有翻译记录。"""
        self._signals.update_translation.emit(item_id, translated, bool(copyable))

    def remove_translation(self, item_id: str):
        self._signals.remove_translation.emit(item_id)

    def _add_translation(self, original: str, translated: str):
        """添加翻译到浮窗"""
        item = TranslationItem(original, translated, self.config.fade_duration)
        self._append_translation_item(item)

    def _add_translation_with_id(self, item_id: str, original: str, translated: str):
        """添加一条之后可用 item_id 更新的翻译。"""
        item = TranslationItem(original, translated, self.config.fade_duration, item_id=item_id)
        self._append_translation_item(item)

    def _append_translation_item(self, item: TranslationItem):
        self._subtitle_sequence += 1
        item.sequence = self._subtitle_sequence
        if item.item_id:
            self._pending_history[item.item_id] = item
            if len(self._pending_history) > 32:
                evicted = self._pending_history.pop(next(iter(self._pending_history)))
                if evicted.preview:
                    self._cinema_view.timeline.remove(evicted.item_id)
            for old in list(self._translations):
                if getattr(old, 'failed', False):
                    self._translations.remove(old)
        self._translations.append(item)

        # 更新标签显示
        items = list(self._translations)
        self._render_items(items)

        # 启动淡出计时器
        if len(self._translations) >= self.config.max_lines:
            oldest = self._translations[0]
            if oldest.fade_start is None:
                oldest.start_fade()

    def _show_translation_problem(self):
        if not self._error_detail or self._is_locked():
            return
        self._reopen_settings_at(1)
        if self._settings_dialog and not self._settings_dialog._probe.timer.isActive():
            label = self._settings_dialog.translation_test_label
            label.setTextFormat(Qt.PlainText)
            label.setText(self._problem_button.toolTip() + '\n' + self._error_detail)

    def _reset_problem(self):
        self._problem_button.hide()
        self._problem_button.setToolTip('')
        self._error_count = 0
        self._error_detail = ''

    def _record_result(self, item):
        if item.copyable:
            self._history.remember(item)
        if item.sequence < self._result_sequence:
            return
        self._result_sequence = item.sequence
        if not getattr(item, 'failed', False):
            self._reset_problem()
            return
        self._error_count += 1
        language = self._ui_language()
        detail = localize_text(language, item.translated)
        key = self.translation_config.api_key
        self._error_detail = safe_detail(detail.replace(key, '***') if key else detail)
        title = _tr(language, '翻译异常', 'Translation issue')
        link = _tr(language, '查看详情', 'Details')
        count = f' ×{self._error_count}' if self._error_count > 1 else ''
        self._problem_button.setText(f'⚠  {title}{count}   ·   {link}  ›')
        self._problem_button.setToolTip(failure_hint(language, item.translated))
        self._problem_button.show()

    def preview_translation(self, item_id: str, text: str):
        """Qt thread only. A draft cannot create, complete or revive a cue."""
        item = self._pending_history.get(item_id)
        if (self._paused or not item or item not in self._translations or item.copyable
                or not text.strip() or len(text) <= len(item.preview) or not text.startswith(item.preview)):
            return
        if self.is_cinema():
            if not self._cinema_view.timeline.offer(item.sequence, item_id, item.original, text + " …", preview=True):
                return
            self._cinema_problem = ""
        item.preview = text
        self._refresh_labels()

    def clear_previews(self):
        for item in tuple(self._pending_history.values()):
            if item.preview:
                self._remove_translation(item.item_id)

    def _update_translation(self, item_id: str, translated: str, copyable: bool = False):
        """更新已有翻译内容，避免慢翻译显示到下一条上。"""
        pending = self._pending_history.pop(item_id, None)
        if pending and pending.preview:
            pending.preview = ""
            self._cinema_view.timeline.remove(item_id)
        if pending and pending not in self._translations and copyable and translated.strip():
            # A slow result can still be reviewed without rewinding the live cue.
            pending.translated = translated
            self._history.remember(pending)
        for item in self._translations:
            if item.item_id == item_id:
                item.translated = translated
                item.copyable = bool(copyable) and bool(translated.strip())
                item.fade_start = None
                item.timestamp = time.time()
                item.failed = not item.copyable and translated.startswith(('[翻译', '[未翻译]'))
                self._record_result(item)
                if item.copyable:
                    accepted = self._cinema_view.timeline.offer(item.sequence, item.item_id, item.original, item.translated)
                    if accepted:
                        # A painted cue can outlive the bounded classic history.
                        self._cinema_translation = item
                        self._cinema_problem = ''
                elif item.sequence >= self._cinema_view.timeline.latest_sequence:
                    self._cinema_problem = '' if item.failed else localize_text(self._ui_language(), translated)[:500]
                    self._cinema_view.timeline.remove(item_id)
                if item.failed:
                    # Keep the most recent failed source line only, even for reordered replies.
                    failed = [x for x in self._translations if getattr(x, 'failed', False)]
                    for older in failed[:-1]:
                        self._translations.remove(older)
                self._refresh_labels()
                if item.copyable and self.isVisible() and not self.is_cinema():
                    self.subtitle_presented.emit(item_id)
                self._refresh_display_controls()
                if self._on_overlay_updated:
                    self._on_overlay_updated(item_id)
                return

    def _record_subtitle_presentation(self, item, mode):
        if item and item.item_id and item.copyable and not item.presentation_counted and not self.isMinimized():
            item.presentation_counted = True
            self.subtitle_first_paint.emit(item.item_id)
            self.subtitle_mode_used.emit(mode)

    def _remove_translation(self, item_id: str):
        self._pending_history.pop(item_id, None)
        self._cinema_view.timeline.remove(item_id)
        if self._cinema_translation and self._cinema_translation.item_id == item_id:
            self._cinema_translation = None
        for item in list(self._translations):
            if item.item_id == item_id:
                self._translations.remove(item)
                self._refresh_labels()
                if self._on_overlay_updated:
                    self._on_overlay_updated(item_id)
                return

    def _update_fade(self):
        """更新淡出效果"""
        self._cinema_view.tick()
        needs_update = False
        to_remove = []

        for item in self._translations:
            if item.fade_start is not None and item.opacity <= 0:
                to_remove.append(item)
                needs_update = True

        for item in to_remove:
            self._translations.remove(item)

        if needs_update:
            self._refresh_labels()

    def _refresh_labels(self):
        if not hasattr(self, "_labels") or not hasattr(self, "_content_widget"):
            return
        self._render_items(list(self._translations))

    def _render_items(self, items: List[TranslationItem]):
        if self.is_cinema():
            cue = self._cinema_view.timeline.cue
            self._visible_items = [item for item in items if cue and item.item_id == cue.item_id
                                   and self._cinema_view.timeline.opacity > 0]
            self._cinema_view.rebuild(max(80, self.width() - 20), self._cinema_height_limit())
            self._cinema_view.update()
            self._fit_cinema_height()
            return
        text_width = self._label_text_width()
        visible_items = []

        latest = next((item for item in reversed(items) if item.copyable), None)
        for item in items[-self.config.max_lines:]:
            html = self._format_item(item, item.opacity, text_width, latest=item is latest)
            height = self._measure_html_height(html, text_width)
            visible_items.append((item, html, height))

        self._visible_items = [item for item, _, _ in visible_items]

        for i, label in enumerate(self._labels):
            row = self._subtitle_rows[i]
            button = self._copy_buttons[i]
            if i < len(visible_items):
                item, html, height = visible_items[i]
                label.item = item
                label.accent = self.config.text_color if item is latest else ''
                label.setToolTip(self._escape(item.original) if self._compact_active and self.config.show_original
                                 and self.height() < 184 else '')
                label.setContentsMargins(10, 0, 0, 0)
                label.setText(html)
                label.setFixedHeight(max(1, height))
                row.show()
                button.setVisible(bool(item.copyable) and row.underMouse() and self._can_interact())
                label.updateGeometry()
            else:
                label.item = None
                label.clear()
                label.setFixedHeight(0)
                button.hide()
                row.hide()
        self._content_layout.activate()
        self._content_widget.updateGeometry()
        if hasattr(self, "_scroll_area"):
            QTimer.singleShot(0, self._scroll_to_latest)

    def _label_text_width(self) -> int:
        if hasattr(self, "_scroll_area"):
            width = self._scroll_area.viewport().contentsRect().width()
        else:
            width = self._content_widget.contentsRect().width()
        if width <= 0:
            margins = self._layout.contentsMargins()
            width = self.width() - margins.left() - margins.right()
        return max(40, int(width) - 12)

    def _measure_html_height(self, html: str, width: int) -> int:
        doc = QTextDocument()
        doc.setDocumentMargin(0)
        doc.setDefaultFont(self.font())
        doc.setHtml(html)
        doc.setTextWidth(max(80, width))
        return max(1, int(doc.size().height()) + 1)

    def _format_item(self, item: TranslationItem, opacity: float, width: int = None, latest=True) -> str:
        # Only app notices/placeholders are localized; real subtitles and copied
        # text stay exactly as returned by the translation provider.
        if item.preview:
            displayed = item.preview + " …"
        else:
            displayed = item.translated if item.copyable else localize_text(self._ui_language(), item.translated)
        translated = self._escape(self._normalize_display_text(displayed))
        original = self._escape(self._normalize_display_text(item.original))
        color = self.config.text_color
        if item.copyable and not latest and color.upper() == MINT.upper():
            color = "#d6e1ed"
        main_color = self._rgba_css(color, opacity)
        original_color = self._rgba_css(self.config.original_text_color, opacity * 0.92)
        family = self._escape(self.config.font_family).replace('"', "&quot;")
        if getattr(item, 'failed', False):
            return (f'<div style="font-size:{max(11, self.config.font_size - 2)}px; '
                    f'color:{original_color};">{original}</div>')
        if self.config.show_original and not (self._compact_active and self.height() < 184):
            return (
                f'<div style="font-family:&quot;{family}&quot;; font-size:{self.config.font_size}px; '
                f'line-height:1.15; margin:0; color:{main_color}; white-space:normal; '
                f'word-wrap:break-word;">'
                f'{translated}</div>'
                f'<div style="font-family:&quot;{family}&quot;; font-size:{max(10, self.config.font_size - 4)}px; '
                f'line-height:1.1; margin:1px 0 0 0; color:{original_color}; '
                f'white-space:normal; word-wrap:break-word;">{original}</div>'
            )
        return (
            f'<div style="font-family:&quot;{family}&quot;; font-size:{self.config.font_size}px; '
            f'line-height:1.15; margin:0; color:{main_color}; white-space:normal; '
            f'word-wrap:break-word;">{translated}</div>'
        )

    def _normalize_display_text(self, text: str) -> str:
        return " ".join((text or "").split())

    def _copy_translation_at(self, index: int):
        if 0 <= index < len(self._visible_items):
            item = self._visible_items[index]
            if item.copyable and item.translated.strip():
                QApplication.clipboard().setText(item.translated)

    def _scroll_to_latest(self):
        if not hasattr(self, "_scroll_area") or self.is_cinema():
            return
        bar = self._scroll_area.verticalScrollBar()
        # Three pending bilingual rows can push the only translated line
        # completely above the viewport. Keep the newest readable cue in
        # view without reordering the source lines or reviving evicted ones.
        position = bar.maximum()
        for index in range(len(self._visible_items) - 1, -1, -1):
            item = self._visible_items[index]
            if item.copyable or item.preview:
                position = min(position, self._subtitle_rows[index].y())
                break
        bar.setValue(position)

    def _escape(self, text: str) -> str:
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )

    def _rgba_css(self, color: str, opacity: float) -> str:
        qcolor = QColor(color)
        alpha = max(0, min(255, int(opacity * 255)))
        return f"rgba({qcolor.red()}, {qcolor.green()}, {qcolor.blue()}, {alpha})"

    def _clear_history(self):
        """清除翻译历史"""
        self._translations.clear()
        self._history.clear()
        self._pending_history.clear()
        self._reset_problem()
        self._cinema_view.timeline.clear()
        self._cinema_translation = None
        self._cinema_problem = ''
        self._refresh_labels()
        self._refresh_display_controls()

    def _toggle_visibility(self):
        """切换可见性"""
        if self.isVisible():
            self.hide()
        else:
            self.show()

    def paintEvent(self, event):
        """绘制半透明背景"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self.is_cinema():
            return

        # 背景
        bg_color = QColor(self.config.bg_color)
        if not bg_color.isValid():
            bg_color = QColor("#20242A")
        bg_opacity = max(0.0, min(1.0, float(getattr(self.config, "bg_opacity", 0.82))))
        bg_color.setAlpha(int(bg_opacity * 255))
        painter.setBrush(QBrush(bg_color))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(self.rect(), 10, 10)

        # 边框
        border_color = QColor("#e7b86f" if self._paused else "#405364")
        pen = QPen(border_color)
        pen.setWidth(2 if self._paused else 1)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(
            self.rect().adjusted(1, 1, -1, -1), 10, 10
        )

        # 右下角尺寸拖拽手柄
        if not self._can_interact():
            return
        handle_color = QColor(MUTED)
        handle_color.setAlpha(150)
        painter.setPen(QPen(handle_color, 1))
        for offset in (7, 12, 17):
            painter.drawLine(
                self.width() - offset,
                self.height() - 4,
                self.width() - 4,
                self.height() - offset,
            )

    def _preferred_overlay_size(self):
        if self._compact_active:
            return self.config.compact_width, self.config.compact_height
        return self.config.window_width, self.config.window_height

    def _layout_toolbar(self):
        # The retained toolbar rectangle still anchors the native buttons while hidden.
        self._layout.activate()
        self._toolbar.layout().setGeometry(self._toolbar.contentsRect())

    def _position_handles(self):
        if not hasattr(self, '_resize_corner'):
            return
        self._layout_toolbar()
        self._cinema_handle.sync()
        self._resize_corner.move(self.width() - 20, self.height() - 20)
        self._resize_corner.setVisible(not self.is_cinema() and self._can_interact())
        self._resize_corner.raise_()

    def begin_resize(self, pos):
        if not self._can_interact() or self.is_cinema():
            return
        self._resizing = True
        self._resize_start_pos = pos
        self._resize_start_size = self.size()

    def _resize_hit_test(self, pos) -> bool:
        return not self.is_cinema() and self._can_interact() and pos.x() >= self.width() - 24 and pos.y() >= self.height() - 24

    def mousePressEvent(self, event):
        """鼠标按下 - 开始拖拽"""
        if not self._can_interact():
            event.ignore()
            return
        if event.button() == Qt.LeftButton and self._resize_hit_test(event.pos()):
            self.begin_resize(event.globalPos())
            event.accept()
        elif event.button() == Qt.LeftButton:
            self._dragging = True
            self._drag_pos = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        """鼠标移动 - 拖拽窗口"""
        if not self._can_interact():
            self.setCursor(Qt.ArrowCursor)
            event.ignore()
            return
        if self._resizing and event.buttons() == Qt.LeftButton:
            delta = event.globalPos() - self._resize_start_pos
            width = max(self.minimumWidth(), min(self.maximumWidth(), self._resize_start_size.width() + delta.x()))
            height = max(self.minimumHeight(), min(self.maximumHeight(), self._resize_start_size.height() + delta.y()))
            self.resize(width, height)
            self._remember_window_geometry()
            self._refresh_labels()
            event.accept()
        elif self._dragging and event.buttons() == Qt.LeftButton:
            self.move(event.globalPos() - self._drag_pos)
            event.accept()
        else:
            self.setCursor(Qt.SizeFDiagCursor if self._resize_hit_test(event.pos()) else Qt.ArrowCursor)

    def mouseReleaseEvent(self, event):
        """鼠标释放 - 结束拖拽"""
        was_resizing = self._resizing
        self._dragging = False
        self._resizing = False
        self.setCursor(Qt.ArrowCursor)
        self._refresh_labels()
        if was_resizing or event.button() == Qt.LeftButton:
            self._remember_window_geometry()
            self.presentation_changed.emit()
        event.accept()

    def enable_drag(self):
        """启用拖拽（临时关闭鼠标穿透）"""
        self.config.draggable = True
        if not self._is_locked():
            self._set_overlay_mouse_passthrough(False)
        self.update()

    def disable_drag(self):
        """禁用拖拽（恢复鼠标穿透）"""
        self.config.draggable = False
        self._set_overlay_mouse_passthrough(True)
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_handles()
        self._remember_window_geometry()
        self._refresh_control_state()
        self._refresh_labels()
        self._position_lock_button()

    def moveEvent(self, event):
        super().moveEvent(event)
        self._position_handles()
        self._remember_window_geometry()
        self._position_lock_button()
        if hasattr(self, "_qr_popup") and self._qr_popup.isVisible():
            self._show_qr_popup()

    def showEvent(self, event):
        super().showEvent(event)
        self._schedule_geometry_recovery()
        self._refresh_lock_state()
        self._refresh_labels()
        self._position_lock_button()
        if self.is_cinema():
            self._cinema_hover_timer.start()
        for item in getattr(self, "_visible_items", []):
            if item.copyable and item.item_id and not self.is_cinema():
                self.subtitle_presented.emit(item.item_id)

    def hideEvent(self, event):
        self._history.hide()
        self._stop_cinema_hover()
        if hasattr(self, "_lock_button"):
            self._lock_button.hide()
        if hasattr(self, "_qr_popup"):
            self._qr_popup.hide()
        super().hideEvent(event)

    def set_position(self, position: str):
        """设置浮窗位置"""
        if position in {"top", "bottom", "left", "right"}:
            self.config.position = position
            self.reset_overlay_position(show=False)

    def prepare_shutdown(self):
        """Prevent auxiliary dialogs from starting more work while quitting."""
        self._model_preparation_status.stop()
        self._stop_cinema_hover()
        if self._update_prompt_dialog:
            self._update_prompt_dialog.hide()
        monitors = []
        for dialog in (self._settings_dialog, self._first_run_wizard):
            if dialog:
                runner = getattr(dialog, "_translation_test_runner", None)
                if runner:
                    runner.cancel()
                for name in ("audio_test_panel", "wizard_audio_test_panel"):
                    panel = getattr(dialog, name, None)
                    if panel:
                        monitor = getattr(panel, "_monitor", None)
                        panel._monitor = None
                        if monitor:
                            monitors.append(monitor)
                dialog.setEnabled(False)
                dialog.hide()
        for widget in (self._pause_button, self._settings_button):
            widget.setEnabled(False)
        for widget in self.findChildren(QComboBox):
            widget.setEnabled(False)
        return monitors

    def closeEvent(self, event):
        """关闭事件"""
        callback = getattr(self, "_on_close_requested", None)
        if callback and not getattr(self, "_allow_close", False):
            event.ignore()
            callback()
            return
        self._fade_timer.stop()
        self._stop_cinema_hover()
        self._model_preparation_status.stop()
        for index, signal in enumerate(self._screen_connections):
            try:
                signal.disconnect(self._screens_changed if index < 2 else self._schedule_geometry_recovery)
            except (TypeError, RuntimeError):
                pass
        self._screen_connections.clear()
        if hasattr(self, "_lock_button"):
            self._lock_button.close()
        if hasattr(self, "_qr_popup"):
            self._qr_popup.close()
        super().closeEvent(event)

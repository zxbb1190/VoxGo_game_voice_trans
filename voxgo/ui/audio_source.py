"""Shared source selector for setup and settings."""
import ntpath

from PyQt5.QtCore import QPoint, Qt, pyqtSignal
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QPushButton, QLabel, QMenu, QToolButton, QWidgetAction

from voxgo.audio.process_loopback import list_applications, support_error
from voxgo.ui.line_icons import line_icon
from voxgo.ui.theme import MINT
from voxgo.i18n import ui_text, localize_text


class AudioSourceSelector(QWidget):
    changed = pyqtSignal()

    def __init__(self, config, language, parent=None):
        super().__init__(parent)
        self.config = config
        self.language = language
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.mode = QComboBox()
        self.mode.addItem(self.tr_text("系统声音 / 输入设备", "System audio / input device"), "system")
        self.mode.addItem(self.tr_text("只翻译指定应用", "Translate only one application"), "process")
        self.mode.setCurrentIndex(1 if getattr(config, "source_mode", "system") == "process" else 0)
        layout.addWidget(self.mode)
        row = QHBoxLayout()
        self.apps = QComboBox()
        self.apps.setMinimumContentsLength(18)
        self.apps.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.refresh_button = QPushButton(self.tr_text("刷新应用", "Refresh apps"))
        row.addWidget(self.apps, 1)
        row.addWidget(self.refresh_button)
        layout.addLayout(row)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.refresh()
        self.mode.currentIndexChanged.connect(self._changed)
        self.apps.currentIndexChanged.connect(self._changed)
        self.refresh_button.clicked.connect(self._refresh_clicked)
        self._refresh_visibility()

    def tr_text(self, zh, en):
        return ui_text(self.language, zh, en)

    def set_language(self, language):
        self.language = language
        self.mode.setItemText(0, self.tr_text("系统声音 / 输入设备", "System audio / input device"))
        self.mode.setItemText(1, self.tr_text("只翻译指定应用", "Translate only one application"))
        self.refresh_button.setText(self.tr_text("刷新应用", "Refresh apps"))
        self.apps.setItemText(0, self.tr_text("请选择正在运行的应用", "Select a running application"))
        self._refresh_visibility()

    def sync_config(self, config):
        self.config = config
        self.mode.blockSignals(True)
        self.mode.setCurrentIndex(self.mode.findData(config.source_mode))
        self.mode.blockSignals(False)
        self.refresh(use_config=True)
        self._refresh_visibility()

    def refresh(self, use_config=False):
        previous = None if use_config else self.apps.currentData()
        path = previous.get("path", "") if previous else getattr(self.config, "process_path", "")
        pid = previous.get("pid", 0) if previous else getattr(self.config, "process_id", 0)
        self.apps.blockSignals(True)
        self.apps.clear()
        self.apps.addItem(self.tr_text("请选择正在运行的应用", "Select a running application"), None)
        try:
            choices = list_applications()
        except OSError:
            choices = []
        matches = []
        for item in choices:
            self.apps.addItem(f"{ntpath.basename(item['path'])} · {item['title'][:45]} (PID {item['pid']})", item)
            if item["path"].casefold() == path.casefold() and (not pid or item["pid"] == pid):
                matches.append(self.apps.count() - 1)
        if len(matches) == 1:
            self.apps.setCurrentIndex(matches[0])
        elif path:
            self.apps.addItem(self.tr_text("待启动或重新选择：", "Start or reselect: ") + ntpath.basename(path),
                              {"path": path, "pid": pid, "started": getattr(self.config, "process_started", 0)})
            self.apps.setCurrentIndex(self.apps.count() - 1)
        self.apps.blockSignals(False)

    def _refresh_clicked(self):
        self.refresh()
        self._changed()

    def _refresh_visibility(self):
        selected = self.mode.currentData() == "process"
        self.apps.setVisible(selected)
        self.refresh_button.setVisible(selected)
        self.hint.setVisible(selected)
        self.hint.setText(localize_text(self.language, support_error()) or self.tr_text(
            "包含子进程。应用重启后自动重连，同一路径有多个实例时请手动选择。",
            "Includes child processes. Reconnects after restart. Select manually if multiple instances match."))
        self.apps.setEnabled(not support_error())

    def _changed(self):
        self._refresh_visibility()
        self.changed.emit()

    def collect(self):
        self.config.source_mode = self.mode.currentData()
        selected = self.apps.currentData() or {}
        self.config.process_path = selected.get("path", "")
        self.config.process_id = selected.get("pid", 0)
        self.config.process_started = selected.get("started", 0)


class AudioSourceButton(QToolButton):
    """Show the active capture and switch using the same process identity as Settings."""
    source_selected = pyqtSignal(object)

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("audioSourceButton")
        self.setFixedSize(28, 24)
        self.setCursor(Qt.PointingHandCursor)
        self.detail = ""
        self.attention = False
        self.popup = QMenu(self)
        self.popup.setToolTipsVisible(True)
        self.popup.setStyleSheet("""
            QMenu { background:#192430; color:#e6eff8; border:1px solid #405263; padding:5px; }
            QMenu::item { padding:7px 15px 7px 24px; border-radius:4px; }
            QMenu::item:selected { background:#234440; color:#89edcc; }
            QMenu::item:disabled { color:#a4b6ca; }
            QMenu::separator { height:1px; background:#38495a; margin:4px 6px; }
            QLabel { color:#e6eff8; background:transparent; padding:5px 9px; }
        """)
        self.clicked.connect(self.open_menu)
        self.popup.triggered.connect(self._selected)
        self.detail_label = None

    def sync(self, config, language, detail, attention):
        self.config = config
        self.language = language
        app_only = config.source_mode == "process"
        fallback = (ntpath.basename(config.process_path) if app_only else config.input_device_name)
        self.detail = detail or fallback or self.tr_text("等待连接", "Waiting for connection")
        self.attention = attention
        name = self.tr_text("收音范围", "Capture source")
        self.setAccessibleName(name)
        self.setToolTip(name + "\n" + self.detail)
        self.setIcon(line_icon("app_audio" if app_only else "voice", "#edbf7d" if attention else MINT))
        if self.detail_label is not None:
            self.detail_label.setText(self.detail)

    def tr_text(self, zh, en):
        return ui_text(self.language, zh, en)

    def open_menu(self):
        self.detail_label = None
        self.popup.clear()
        header = QWidgetAction(self.popup)
        self.detail_label = QLabel(self.detail)
        self.detail_label.setTextFormat(Qt.PlainText)
        self.detail_label.setWordWrap(True)
        self.detail_label.setFixedWidth(min(330, self.screen().availableGeometry().width() - 30))
        header.setDefaultWidget(self.detail_label)
        self.popup.addAction(header)
        self.popup.addSeparator()
        system = self.popup.addAction(self.tr_text("系统声音 / 输入设备", "System audio / input device"))
        system.setData("system")
        system.setCheckable(True)
        system.setChecked(self.config.source_mode != "process")
        self.popup.addSeparator()
        self.popup.addAction(self.tr_text("只翻译指定应用", "Translate only one application")).setEnabled(False)
        error = support_error()
        try:
            apps = [] if error else list_applications()
        except OSError:
            apps = []
        if not apps:
            message = localize_text(self.language, error) or self.tr_text("没有可选的运行中应用", "No running applications available")
            self.popup.addAction(message).setEnabled(False)
        for item in apps:
            title = f"{ntpath.basename(item['path'])} · {item['title']}"
            label = self.fontMetrics().elidedText(title, Qt.ElideRight, self.detail_label.width() - 110)
            action = self.popup.addAction(f"{label.replace('&', '&&')}  ({item['pid']})")
            action.setToolTip(title)
            action.setData(item)
            action.setCheckable(True)
            action.setChecked(self.config.source_mode == "process" and
                              item["pid"] == self.config.process_id and item["started"] == self.config.process_started and
                              item["path"].casefold() == self.config.process_path.casefold())
        self.popup.popup(self.mapToGlobal(QPoint(0, self.height() + 3)))

    def _selected(self, action):
        choice = action.data()
        if self.isEnabled() and (choice == "system" or isinstance(choice, dict)):
            self.source_selected.emit(None if choice == "system" else choice)

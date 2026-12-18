"""The shared VoxGo dialog palette. Keep native widgets, keyboard and accessibility."""
from string import Template
import sys

from PyQt5.QtCore import QEvent, QObject, QRect, Qt
from PyQt5.QtGui import QColor, QPainter, QPalette
from PyQt5.QtWidgets import QComboBox, QFrame, QLabel, QScrollArea, QSizePolicy

from voxgo.ui.colors import BORDER, DARK, MINT, MUTED, TEXT, TINT, TRACK

DIALOG_STYLE = Template("""
QDialog, QMessageBox { background: $dark; color: $text; }
QWidget { color:#dfebf6; font-family:"Microsoft YaHei UI", "Segoe UI", sans-serif; font-size:14px; }
QLabel, QCheckBox, QRadioButton { background:transparent; }
QLineEdit QToolButton { min-height:0; padding:0; background:transparent; border:none; }
QLabel { color:#c7d4e3; }
QLabel#muted { color:$muted; font-size:13px; }
QLabel#sectionTitle { color:#edf4fc; font-weight:600; font-size:15px; }
QLabel#pageTitle, QLabel#brand { font-size:21px; font-weight:600; color:#f2f7fb; }
QLabel#brand { font-family:"Segoe UI"; font-size:22px; }
QFrame#rail { background:#101720; border-right:1px solid #293746; }
QFrame#surface, QGroupBox { background:#192430; border:1px solid #2e3d4d; border-radius:10px; }
QGroupBox { margin-top:11px; padding:14px 7px 5px; font-weight:600; }
QGroupBox::title { subcontrol-origin:margin; subcontrol-position:top left; left:13px; padding:0 5px; color:#e6eff8; }
QFrame#divider { background:#2d3b4b; border:none; max-height:1px; min-height:1px; }
QScrollArea, QScrollArea>QWidget>QWidget, QScrollArea>QWidget, QTabWidget::pane, QStackedWidget {background:transparent;border:0;}
QScrollBar:vertical { border:none; background:transparent; width:9px; margin:0; }
QScrollBar::handle:vertical { background:#425569; border-radius:4px; min-height:28px; }
QScrollBar::handle:vertical:hover { background:#678196; }
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical { background:transparent; }
QPushButton, QToolButton { border:1px solid $border; border-radius:7px; background:#223141;
  min-height:22px; padding:5px 12px; color:#e1ebf6; }
QPushButton:hover, QToolButton:hover { background:#304356; border-color:#506882; }
QPushButton:pressed, QToolButton:pressed { background:#1c2935; }
QPushButton:focus, QToolButton:focus { border-color:#71c9b0; }
QPushButton#primary { background:$mint; color:#10332d; font-weight:600; border:1px solid $mint; }
QPushButton#primary:hover { background:#93f2d3; }
QPushButton#primary:pressed { background:#53c8a3; }
QPushButton#primary:focus { border-color:#e2fff5; }
QPushButton#guideLink { background:transparent; border-color:transparent; padding:3px 8px; color:$mint; }
QPushButton#guideLink:hover { background:$tint; }
QPushButton#guideLink:focus { border-color:$mint; }
QPushButton#nav { border:1px solid transparent; text-align:left; padding:7px 12px; font-size:14px; background:transparent; color:#c2d0df; }
QPushButton#nav:hover { background:#1c2b38; }
QPushButton#nav:checked { color:$mint; background:$tint; font-weight:600; }
QPushButton#nav:focus { border:1px solid #456457; }
QPushButton#closeWindow { background:transparent; padding:3px; border-color:transparent; }
QPushButton#closeWindow:hover { background:#683844; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {
  border:1px solid $border; border-radius:7px; color:$text; background:#101822; padding:5px 9px;
  min-height:22px; selection-color:#102a27; selection-background-color:$mint; }
QComboBox, QSpinBox, QDoubleSpinBox { padding-right:17px; }
QComboBox:hover, QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover { border-color:#536a80; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTextEdit:focus { border-color:#67ccb0; }
QComboBox QAbstractItemView, QMenu, QListView { color:#e4eef7; background:#192532; border:1px solid #394c61;
  selection-background-color:#224540; selection-color:#88f3ce; outline:0; padding:4px; }
QComboBox QAbstractItemView::item { min-height:26px; }
QComboBox::drop-down { width:24px; border:none; }
QCheckBox { spacing:9px; min-height:25px; }
QCheckBox::indicator { width:16px;height:16px; border-radius:5px; background:#101a23; border:1px solid #53677e; }
QCheckBox::indicator:checked { background:$mint; border:4px solid #244d47; width:10px; height:10px; }
QCheckBox::indicator:hover, QCheckBox::indicator:focus { border-color:#67ccb0; }
QSlider:horizontal { min-height:23px; }
QSlider::groove:horizontal { height:4px; border-radius:2px; background:#394b5c; }
QSlider::sub-page:horizontal { background:$mint; border-radius:2px; }
QSlider::handle:horizontal { width:14px; border-radius:7px; margin:-5px 0; background:$mint; }
QSlider::handle:horizontal:focus { background:white; }
QProgressBar { border:none; border-radius:4px; color:#eff7fa; background:$track; text-align:center; }
QProgressBar::chunk { background:#38967e; border-radius:4px; }
QPushButton:disabled, QPushButton#primary:disabled, QComboBox:disabled, QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {
  color:#8195a9; background:#1a2530; border-color:#2a3949; }
QLabel:disabled, QCheckBox:disabled, QRadioButton:disabled { color:#8596aa; }
QToolTip { background:#22313e; color:#eef5fb; border:1px solid #476074; padding:5px; }
""").substitute(dark=DARK, text=TEXT, muted=MUTED, mint=MINT, tint=TINT, border=BORDER, track=TRACK)


def style_dialog(widget):
    palette = widget.palette()
    for role, color in ((QPalette.Window, DARK), (QPalette.Base, '#101822'), (QPalette.Button, '#223141'),
                        (QPalette.WindowText, TEXT), (QPalette.ButtonText, TEXT), (QPalette.Text, TEXT),
                        (QPalette.Highlight, '#26514b'), (QPalette.HighlightedText, MINT),
                        (QPalette.Link, MINT), (QPalette.LinkVisited, '#b6d2ef'), (QPalette.PlaceholderText, '#8296ac')):
        palette.setColor(role, QColor(color))
    widget.setPalette(palette)
    widget.setStyleSheet(DIALOG_STYLE)
    widget._combo_style = _StyleCombos(widget)
    widget.installEventFilter(widget._combo_style)
    if sys.platform == 'win32':
        widget._title_color = _DarkTitle(widget)
        widget.installEventFilter(widget._title_color)


class MessageStyle(QObject):
    """Also cover app-owned QMessageBox instances without styling the transparent overlay."""
    def eventFilter(self, widget, event):
        if event.type() == QEvent.Polish and widget.inherits('QMessageBox'):
            style_dialog(widget)
        return False


class _DarkTitle(QObject):
    def eventFilter(self, window, event):
        if event.type() == QEvent.Show and not window.windowFlags() & Qt.FramelessWindowHint:
            import ctypes
            try:
                enable = ctypes.c_int(1)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    ctypes.c_void_p(int(window.winId())), 20, ctypes.byref(enable), ctypes.sizeof(enable))
            except (OSError, AttributeError):
                pass  # Windows versions without dark non-client chrome.
        return False


class AudioDeviceCombo(QComboBox):
    """Size to the form while preserving complete device names in the list."""
    def __init__(self):
        super().__init__()
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(12)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def restore_selection(self, row, config):
        # The first enumeration can finish after Settings opens. Previewing
        # another field must never silently select a different audio source.
        if self.count() == 1:
            index = getattr(config, "input_device_index", None)
            name = getattr(config, "input_device_name", "")
            device_id = getattr(config, "input_device_id", "")
            if index is not None or name or device_id:
                self.addItem(name or device_id or f"[{index}]", {
                    "index": index, "name": name, "device_id": device_id,
                })
                row = 1
        self.setCurrentIndex(row)


def size_dialog(dialog, default_width, default_height, min_width, min_height):
    area = dialog.screen().availableGeometry()
    width = area.width() - 20
    height = area.height() - 55
    dialog.setMinimumSize(min(min_width, width), min(min_height, height))
    dialog.resize(min(default_width, width), min(default_height, height))


def scroll_page(page):
    scroll = QScrollArea()
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll.setWidgetResizable(True)
    scroll.setWidget(page)
    scroll.setMinimumSize(0, 0)
    return scroll


def divider():
    line = QFrame()
    line.setObjectName('divider')
    line.setFixedHeight(1)
    return line


class _StyleCombos(QObject):
    def eventFilter(self, dialog, event):
        if event.type() == QEvent.Show:
            add_chevrons(dialog)
        return False


def add_chevrons(parent):
    for combo in parent.findChildren(QComboBox):
        if not hasattr(combo, '_chevron'):
            combo._chevron = _Chevron(combo)


class _Chevron(QLabel):
    def __init__(self, combo):
        super().__init__(combo)
        from voxgo.ui.line_icons import line_icon
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFixedSize(14, 14)
        self.setPixmap(line_icon('down').pixmap(14, 14))
        combo.installEventFilter(self)
        self.sync(combo)

    def sync(self, combo):
        self.move(combo.width() - (15 if combo.objectName() == 'languageCombo' else 21),
                  (combo.height() - 14) // 2)
        self.setVisible(not hasattr(combo, '_segments') or not combo._segments.fits(combo))

    def eventFilter(self, combo, event):
        if event.type() in (QEvent.Resize, QEvent.Show, QEvent.FontChange, QEvent.LayoutRequest):
            self.sync(combo)
        return False


class Segments(QObject):
    """Paint short choices inline. Keep the original combobox for long translations and keyboard access."""
    def __init__(self, combo):
        super().__init__(combo)
        combo._segments = self
        combo.installEventFilter(self)
        combo.setCursor(Qt.PointingHandCursor)

    def fits(self, combo):
        count = combo.count()
        return count and all(combo.fontMetrics().horizontalAdvance(combo.itemText(i)) + 24 <= combo.width() / count
                             for i in range(count))

    def eventFilter(self, combo, event):
        if event.type() not in (QEvent.Paint, QEvent.MouseButtonPress) or not self.fits(combo):
            return False
        count = combo.count()
        if event.type() == QEvent.MouseButtonPress:
            if event.button() != Qt.LeftButton:
                return False
            index = max(0, min(count - 1, event.x() * count // combo.width()))
            if combo.model().index(index, 0).flags() & Qt.ItemIsEnabled:
                combo.setFocus(Qt.MouseFocusReason)
                combo.setCurrentIndex(index)
            return True
        p = QPainter(combo)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor(MINT if combo.hasFocus() else '#354658'))
        p.setBrush(QColor('#101822'))
        p.drawRoundedRect(combo.rect().adjusted(0, 0, -1, -1), 7, 7)
        for i in range(count):
            rect = QRect(3 + i * (combo.width() - 6) // count, 3,
                         (combo.width() - 6) // count, combo.height() - 6)
            active = combo.currentIndex() == i
            if active:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor('#234440'))
                p.drawRoundedRect(rect, 5, 5)
            p.setPen(QColor((MINT if active else '#bfcede') if combo.isEnabled() else MUTED))
            p.drawText(rect, Qt.AlignCenter, combo.itemText(i))
        p.end()
        return True

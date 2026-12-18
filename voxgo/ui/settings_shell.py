"""Navigation, scrollable pages and a local sample for the existing settings controls."""
from PyQt5.QtCore import QSize, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QPainter
from PyQt5.QtWidgets import (
    QApplication, QButtonGroup, QFormLayout, QFrame, QHBoxLayout, QLabel,
    QPushButton, QSizeGrip, QSizePolicy, QVBoxLayout, QWidget,
)
from voxgo.app_info import APP_VERSION
from voxgo.ui.guide import GuideButton, translation_topic
from voxgo.ui.line_icons import line_icon
from voxgo.ui.theme import MINT, divider, scroll_page, size_dialog, style_dialog


class TitleBar(QFrame):
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            handle = self.window().windowHandle()
            if handle and handle.startSystemMove():
                event.accept()
                return
        super().mousePressEvent(event)


def form_style(form):
    form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    form.setHorizontalSpacing(22)
    form.setVerticalSpacing(10)
    form.setRowWrapPolicy(QFormLayout.WrapLongRows)


def add_page(tabs, title):
    page = QWidget()
    body = QVBoxLayout(page)
    body.setSpacing(14)
    body.setContentsMargins(1, 2, 8, 4)
    card = QFrame()
    card.setObjectName('surface')
    form = QFormLayout(card)
    form.setContentsMargins(18, 16, 18, 16)
    form_style(form)
    body.addWidget(card)
    body.addStretch()
    tabs.addTab(scroll_page(page), title)
    return form


def brand_row():
    brand = TitleBar()
    head = QHBoxLayout(brand)
    head.setContentsMargins(8, 0, 0, 0)
    head.setSpacing(10)
    logo = QLabel()
    logo.setPixmap(QApplication.windowIcon().pixmap(34, 34))
    head.addWidget(logo)
    name = QLabel('VoxGo')
    name.setObjectName('brand')
    head.addWidget(name)
    head.addStretch()
    return brand


def assemble(dialog, tabs, feedback, close):
    style_dialog(dialog)
    dialog.setWindowFlag(Qt.FramelessWindowHint, True)
    dialog.setAttribute(Qt.WA_TranslucentBackground)
    outer = QVBoxLayout(dialog)
    outer.setContentsMargins(0, 0, 0, 0)
    panel = QFrame()
    panel.setObjectName('shell')
    panel.setStyleSheet('QFrame#shell {background:#131c25; border:1px solid #405263; border-radius:13px;}')
    outer.addWidget(panel)
    main = QHBoxLayout(panel)
    main.setContentsMargins(1, 1, 1, 1)
    main.setSpacing(0)
    sidebar = QFrame()
    sidebar.setObjectName('rail')
    sidebar.setStyleSheet('QFrame#rail {border-top-left-radius:12px; border-bottom-left-radius:12px;}')
    rail = QVBoxLayout(sidebar)
    rail.setContentsMargins(12, 18, 12, 16)
    rail.setSpacing(4)
    rail.addWidget(brand_row())
    rail.addSpacing(13)
    group = QButtonGroup(dialog)
    dialog.navigation = group
    keys = ('look', 'tr', 'voice', 'advanced', 'book', 'keys', 'info', 'help', 'privacy')
    for i in (0, 1, 2, 3, 5, 8, 4, 7, 6):
        if i == 4:
            rail.addSpacing(5)
            rail.addWidget(divider())
            rail.addSpacing(5)
        button = QPushButton(tabs.tabText(i).replace('&', '&&'))
        button.setObjectName('nav')
        button.setToolTip(tabs.tabText(i))
        button.setAutoDefault(False)
        button.setIconSize(QSize(19, 19))
        button.setCheckable(True)
        button.setCursor(Qt.PointingHandCursor)
        group.addButton(button, i)
        rail.addWidget(button)
    rail.addStretch()
    version = QLabel('  v' + (dialog.app_version or APP_VERSION))
    version.setObjectName('muted')
    rail.addWidget(feedback)
    rail.addWidget(version)
    sidebar.setMinimumWidth(max(182, max(b.sizeHint().width() for b in group.buttons()) + 34))
    main.addWidget(sidebar)
    right = QVBoxLayout()
    right.setContentsMargins(26, 13, 17, 10)
    right.setSpacing(9)
    header = TitleBar()
    bar = QHBoxLayout(header)
    bar.setContentsMargins(0, 0, 2, 0)
    title = QLabel()
    title.setObjectName('pageTitle')
    bar.addWidget(title, 1)
    dialog.guide_button = GuideButton(dialog._ui_language)
    bar.addWidget(dialog.guide_button)
    close.setToolTip(close.text())
    close.setAccessibleName(close.text())
    close.setText('')
    close.setObjectName('closeWindow')
    close.setIcon(line_icon('close'))
    close.setIconSize(QSize(18, 18))
    close.setFixedSize(32, 32)
    close.setAutoDefault(False)
    bar.addWidget(close)
    right.addWidget(header)
    right.addWidget(divider())
    tabs.tabBar().hide()
    tabs.setDocumentMode(True)
    tabs.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
    right.addWidget(tabs, 1)
    grip = QSizeGrip(dialog)
    right.addWidget(grip, 0, Qt.AlignRight)
    main.addLayout(right, 1)

    def refresh_guide():
        key = keys[tabs.currentIndex()]
        topic = {'voice': 'audio', 'advanced': 'performance', 'keys': 'keys',
                 'info': 'updates', 'privacy': 'updates', 'help': 'help'}.get(key, '')
        if key == 'tr':
            topic = translation_topic(dialog.provider_combo.currentData(), dialog.endpoint_input.text())
        dialog.guide_button.set_topic(dialog._ui_language, topic)

    def select(index):
        if index < 0:
            return
        title.setText(tabs.tabText(index))
        refresh_guide()
        group.button(index).setChecked(True)
        for j, key in enumerate(keys):
            group.button(j).setIcon(line_icon(key, MINT if j == index else '#a8b9cd'))

    group.buttonClicked[int].connect(tabs.setCurrentIndex)
    dialog.provider_combo.currentIndexChanged.connect(refresh_guide)
    dialog.endpoint_input.textChanged.connect(refresh_guide)
    dialog.ui_language_combo.currentIndexChanged.connect(refresh_guide)
    tabs.currentChanged.connect(select)
    select(tabs.currentIndex())
    size_dialog(dialog, 920, 656, 840, 540)
    QTimer.singleShot(0, dialog.update)


class SubtitleSample(QWidget):
    """Reflect the active appearance group without entering the real subtitle pipeline."""
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.setFixedHeight(104)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, event):
        cfg = self.settings.overlay_config
        cinema = cfg.display_mode == 'cinema'
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        background = QColor('#000000' if cinema else cfg.bg_color)
        background.setAlphaF(max(0, min(1, cfg.cinema_bg_opacity if cinema else cfg.bg_opacity)))
        p.setPen(QColor('#394d61'))
        p.setBrush(background)
        p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 10, 10)
        p.setOpacity(1 if cinema else cfg.opacity)
        zh = self.settings._ui_language.startswith('zh')
        lines = ['看到了，我在桥头等你。', 'I see them. I’ll wait for you by the bridge.']
        if not zh:
            lines.reverse()
        sizes = (cfg.cinema_font_size, cfg.cinema_original_font_size) if cinema else (cfg.font_size, max(10, cfg.font_size - 4))
        colors = (cfg.cinema_text_color, cfg.cinema_original_text_color) if cinema else (cfg.text_color, cfg.original_text_color)
        count = 2 if (cfg.cinema_show_original if cinema else cfg.show_original) else 1
        offset = 12
        font = QFont(cfg.font_family)
        for i in range(count):
            font.setPixelSize(sizes[i])
            font.setBold(not i)
            p.setFont(font)
            p.setPen(QColor(colors[i]))
            rect = self.rect().adjusted(20, offset, -20, 0)
            rect.setHeight(max(32, p.fontMetrics().height() + 4))
            if count == 1:
                rect.moveCenter(self.rect().center())
            p.drawText(rect, (Qt.AlignHCenter if cinema else Qt.AlignLeft) | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(lines[i], Qt.ElideRight, rect.width()))
            offset += rect.height()
        p.end()

    def refresh(self):
        cfg = self.settings.overlay_config
        self.setFixedHeight(max(114, 40 + int(1.6 * (cfg.cinema_font_size + cfg.cinema_original_font_size)))
                            if cfg.display_mode == 'cinema' else 110)
        self.update()

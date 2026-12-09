"""Read-only, session-only history. Never grab keyboard focus from the game."""
import time

import keyboard
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from voxgo.i18n import ui_text


class SubtitleHistory(QWidget):
    LIMIT = 8

    def __init__(self, owner):
        super().__init__(owner, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._owner = owner
        self._items = {}
        self._key = ''
        self._release = QTimer(self)
        self._release.setInterval(50)
        self._release.timeout.connect(self._check_key)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setObjectName('historyCard')
        card.setStyleSheet("""
            QFrame#historyCard {background:rgba(18,25,32,245);border:1px solid #526575;border-radius:12px;}
            QLabel {background:transparent;border:0;color:#eef4fa;font-size:15px;}
            QLabel[role="meta"] {font-size:12px;color:#9faebd;}
            QLabel[role="accent"] {font-size:13px;color:#76e1bf;font-weight:600;}
        """)
        outer.addWidget(card)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 13, 16, 14)
        layout.setSpacing(9)
        header = QHBoxLayout()
        self._title = self._label('accent')
        self._hint = self._label('meta')
        header.addWidget(self._title)
        header.addStretch()
        header.addWidget(self._hint)
        layout.addLayout(header)
        self._rows = []
        for _ in range(self.LIMIT):
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            timestamp = self._label('meta')
            timestamp.setFixedWidth(62)
            line.addWidget(timestamp)
            texts = QVBoxLayout()
            texts.setSpacing(1)
            main, sub = self._label('text'), self._label('meta')
            texts.addWidget(main)
            texts.addWidget(sub)
            line.addLayout(texts, 1)
            self._rows.append((row, timestamp, main, sub))
            layout.addWidget(row)
        self._empty = self._label('meta')
        layout.addWidget(self._empty)

    @staticmethod
    def _label(role):
        label = QLabel()
        label.setProperty('role', role)
        label.setTextFormat(Qt.PlainText)
        return label

    def remember(self, item):
        self._items[item.sequence] = (item.timestamp, item.original, item.translated)
        if len(self._items) > self.LIMIT:
            del self._items[min(self._items)]

    def clear(self):
        self.hide()
        self._items.clear()
        for _, stamp, main, sub in self._rows:
            for label in (stamp, main, sub):
                label.clear()

    def hold(self, key):
        if not key or self.isVisible() or not self._owner.isVisible() or self._owner.isMinimized():
            return
        self._key = key
        lang = self._owner._ui_language()
        self._title.setText(ui_text(lang, '最近字幕', 'Recent subtitles'))
        self._hint.setText(ui_text(lang, '松开返回实时字幕', 'Release to go live'))
        self._empty.setText(ui_text(lang, '还没有可回看的字幕', 'No subtitles yet'))
        self._empty.setVisible(not self._items)
        center = self._owner.frameGeometry().center()
        area = (QApplication.screenAt(center) or QApplication.primaryScreen()).availableGeometry()
        width = min(max(520, self._owner.width()), 760, area.width() - 24)
        self.setFixedWidth(width)
        # Snapshot until release. New arrivals update the buffer, never these labels.
        count = max(1, (area.height() - 84) // 58)
        entries = [self._items[n] for n in sorted(self._items)[-count:]]
        for index, (row, timestamp, main, sub) in enumerate(self._rows):
            row.setVisible(index < len(entries))
            if index >= len(entries):
                continue
            when, original, translated = entries[index]
            timestamp.setText(time.strftime('%H:%M:%S', time.localtime(when)))
            for label, text in ((main, translated), (sub, original)):
                label.setText(label.fontMetrics().elidedText(' '.join(text.split()), Qt.ElideRight, width - 116))
            sub.setVisible(self._owner.config.show_original)
        self.adjustSize()
        x = max(area.left()+8, min(center.x()-width//2, area.right()-width-8))
        y = max(area.top()+8, min(center.y()-self.height()//2, area.bottom()-self.height()-8))
        self.move(x, y)
        self.show()
        self._release.start()

    def _check_key(self):
        try:
            if self._owner.isVisible() and keyboard.is_pressed(self._key):
                return
        except (ValueError, OSError, KeyError):
            pass
        self.hide()

    def hideEvent(self, event):
        self._release.stop()
        super().hideEvent(event)

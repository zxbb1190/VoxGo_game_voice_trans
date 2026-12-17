"""Desktop-owned controls for temporary LAN subtitle access."""
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout

from voxgo.i18n import localize_text
from voxgo.mobile.pairing import MobileStatus
from voxgo.ui.qr_widget import QrCodeWidget


class MobilePopup(QFrame):
    resized = pyqtSignal()

    def __init__(self, status, action):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._status = status or MobileStatus
        self._action = action
        self._last = None
        self._language = ""
        self.setObjectName("qrPopup")
        self.setFixedWidth(300)
        self.setStyleSheet("""
            QFrame#qrPopup { background:#17222e; border:1px solid #405365; border-radius:10px; }
            QLabel { color:#c6d5e3; font-size:12px; }
            QLabel#heading { color:#eaf1f8; font-size:14px; font-weight:600; }
            QPushButton { background:#73e3be; color:#11262d; border-radius:6px;
                          font-size:13px; padding:7px; font-weight:600; }
            QPushButton:hover { background:#95efd2; }
            QPushButton:disabled { background:#314352; color:#c6d5e3; }
            QPushButton#disconnect { background:#273746; color:#ffc5bb; }
            QPushButton#disconnect:hover { background:#403540; }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        self.heading = QLabel()
        self.heading.setObjectName("heading")
        self.code = QrCodeWidget()
        self.detail = QLabel()
        self.primary = QPushButton()
        self.disconnect = QPushButton()
        self.disconnect.setObjectName("disconnect")
        for label in (self.heading, self.detail):
            label.setWordWrap(True)
            label.setAlignment(Qt.AlignCenter)
            label.setTextFormat(Qt.PlainText)
            label.setFixedWidth(270)
        layout.addWidget(self.heading)
        layout.addWidget(self.code, 0, Qt.AlignCenter)
        layout.addWidget(self.detail)
        layout.addWidget(self.primary)
        layout.addWidget(self.disconnect)
        self.primary.clicked.connect(self._start_or_invite)
        self.disconnect.clicked.connect(lambda: self._request("disable"))
        self._poll = QTimer(self)
        self._poll.setInterval(400)
        self._poll.timeout.connect(self.refresh)

    def _start_or_invite(self):
        self._request("invite" if self._status().enabled else "enable")

    def _request(self, action):
        if self._action:
            self._action(action)
            self.refresh()

    def set_language(self, language):
        self._language = language
        self._last = None
        self.refresh()

    def refresh(self):
        state = self._status()
        if state == self._last:
            return
        self._last = state

        def tr(key):
            return localize_text(self._language, key)

        if state.busy:
            heading = tr("Updating mobile access…")
        elif state.pairing_url:
            heading = tr("Scan to view translations")
        elif state.enabled:
            heading = tr("Authorized browsers · {0}").format(state.authorized)
        else:
            heading = tr("Mobile subtitles are off")
        self.heading.setText(heading)
        if state.pairing_url:
            detail = tr("One scan grants access. Valid for 2 minutes. Use a trusted Wi-Fi network.")
        elif state.enabled:
            detail = tr("Add another phone or disconnect all browsers to revoke access.")
        else:
            detail = tr("Only enable on trusted Wi-Fi. Local subtitles are sent without encryption.")
        self.detail.setText(detail)
        self.code.setVisible(bool(state.pairing_url))
        self.code.set_text(state.pairing_url)
        if state.pairing_url:
            action = "New QR code"
        elif state.enabled:
            action = "Add phone"
        else:
            action = "Enable and show QR code"
        self.primary.setText(tr(action))
        self.primary.setEnabled(bool(self._action) and not state.busy)
        self.disconnect.setText(tr("Turn off and disconnect all"))
        self.disconnect.setVisible(state.enabled)
        self.adjustSize()
        if self.isVisible():
            self.resized.emit()

    def showEvent(self, event):
        super().showEvent(event)
        self._poll.start()

    def hideEvent(self, event):
        self._poll.stop()
        super().hideEvent(event)

"""Read-only worker snapshots. Buttons enqueue requests, never load native models."""
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QCheckBox, QLabel, QPushButton, QHBoxLayout, QVBoxLayout, QWidget

from voxgo.i18n import ui_text


MESSAGES = {
    "checking": ("正在检查", "Checking"),
    "current": ("已是最新", "Up to date"),
    "available": ("有可用更新", "Update available"),
    "ready": ("已校验，等待切换", "Verified, awaiting activation"),
    "waiting": ("等待空闲", "Waiting for idle"),
    "downloading": ("正在下载", "Downloading"),
    "paused": ("已暂停", "Paused"),
    "error": ("更新失败，继续使用可用模型", "Update failed, keeping available model"),
    "fallback": ("已回退", "Rolled back"),
    "deferred": ("暂未推送", "Not yet offered"),
}


class UpdatePanel(QWidget):
    def __init__(self, dialog):
        super().__init__(dialog)
        self.dialog = dialog
        self.service = getattr(dialog.parent(), "asr_updates", lambda: None)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.auto = QCheckBox(self.tr_label("自动检查识别模型更新", "Check for speech model updates automatically"))
        self.idle = QCheckBox(self.tr_label("空闲时自动下载更新", "Download updates when idle"))
        self.auto.setChecked(getattr(dialog.whisper_config, "check_asr_updates", True))
        self.idle.setChecked(getattr(dialog.whisper_config, "download_asr_updates", True))
        self.idle.setEnabled(self.auto.isChecked())
        self.auto.toggled.connect(self.idle.setEnabled)
        for check in (self.auto, self.idle):
            layout.addWidget(check)
            check.toggled.connect(dialog._preview)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        self.check = QPushButton(self.tr_label("检查并更新", "Check and update"))
        self.check.clicked.connect(self.request)
        buttons.addWidget(self.check)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.refresh()

    def tr_label(self, zh, en):
        return ui_text(self.dialog._ui_language, zh, en)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()
        self.timer.start(500)

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def request(self):
        updates = self.service()
        if updates and not updates.legacy:
            updates.request("general", manual=True)
            self.refresh()

    def refresh(self):
        updates = self.service()
        text = []
        allowed = False
        if updates and not updates.legacy:
            active, (status, detail), allowed = updates.snapshot("general")
            if allowed or active or status:
                text.append(self.tr_label("通用", "General"))
                if active:
                    text.append("v" + active.version)
                if status in MESSAGES:
                    text.append(self.tr_label(*MESSAGES[status]))
                    if detail and (not active or detail != active.version):
                        text.append(detail)
        self.status.setText(" · ".join(text))
        self.status.setVisible(bool(text))
        self.check.setVisible(bool(text))
        self.check.setEnabled(allowed)

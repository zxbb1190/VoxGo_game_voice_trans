"""Contextual links to the published VoxGo guide."""

import webbrowser

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QMessageBox, QPushButton

from voxgo.app_info import APP_WEBSITE
from voxgo.i18n import UI_LANGUAGE_ZH, localize_text, normalize_ui_language
from voxgo.translation.base import TranslationConfig, normalized_chat_endpoint
from voxgo.ui.colors import MINT
from voxgo.ui.line_icons import line_icon


_TITLES = {
    "": "User guide",
    "setup": "Getting started",
    "api": "API setup guide",
    "providers": "Provider setup guide",
    "google": "Google API setup",
    "offline": "Offline translation guide",
    "audio": "Audio setup guide",
    "keys": "Overlay and hotkeys",
    "performance": "Performance guide",
    "updates": "Updates and privacy",
    "help": "Troubleshooting",
}


def translation_topic(provider, endpoint):
    if provider == "local":
        return "offline"
    if provider == "google":
        return "google"
    if normalized_chat_endpoint(endpoint) != TranslationConfig.endpoint:
        return "providers"
    return "api"


class GuideButton(QPushButton):
    def __init__(self, language, topic=""):
        super().__init__()
        self.setObjectName("guideLink")
        self.setIcon(line_icon("out", MINT))
        self.setCursor(Qt.PointingHandCursor)
        self.setAutoDefault(False)
        self.set_topic(language, topic)
        self.clicked.connect(self._open)

    def set_topic(self, language, topic):
        language = normalize_ui_language(language)
        self.setText(localize_text(language, _TITLES[topic]))
        self.topic = topic
        prefix = "" if language == UI_LANGUAGE_ZH else language.split("-")[0] + "/"
        # Google shares the providers section. Browsers without text fragments
        # still land on that section.
        anchor = "providers" if topic == "google" else topic
        self.url = f"{APP_WEBSITE}{prefix}guide/" + (f"#{anchor}" if anchor else "")
        self.setToolTip(self.url)
        if topic == "google":
            self.url += ":~:text=Google%20Cloud%20Translation%20%C2%B7%20Basic%20v2"

    def _open(self):
        try:
            if webbrowser.open(self.url):
                return
        except (OSError, webbrowser.Error):
            pass
        QMessageBox.information(self, self.text(), self.url)

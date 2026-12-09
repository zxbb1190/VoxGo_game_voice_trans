"""Shared network controls for the settings dialog and initial setup."""
from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import QComboBox, QFormLayout, QGroupBox, QLineEdit, QSpinBox

from voxgo.i18n import localize_text
from voxgo.ui.theme import Segments


class ProxyPanel(QGroupBox):
    changed = pyqtSignal()

    def __init__(self, config, language):
        super().__init__()
        form = QFormLayout(self)
        self.mode = QComboBox()
        Segments(self.mode)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        form.setHorizontalSpacing(22)
        form.setVerticalSpacing(9)
        for code in ('system', 'manual', 'direct'):
            self.mode.addItem('', code)
        self.mode.setCurrentIndex(max(0, self.mode.findData(getattr(config, 'proxy_mode', 'system'))))
        self.host = QLineEdit(str(getattr(config, 'proxy_host', '127.0.0.1')))
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        try:
            self.port.setValue(int(getattr(config, 'proxy_port', 7890)))
        except (TypeError, ValueError):
            self.port.setValue(7890)
        for widget in (self.mode, self.host, self.port):
            form.addRow(' ', widget)
        self.set_language(language)
        self._toggle()
        self.mode.currentIndexChanged.connect(self._toggle)
        self.mode.currentIndexChanged.connect(self.changed)
        self.host.editingFinished.connect(self.changed)
        self.port.editingFinished.connect(self.changed)

    def _toggle(self):
        manual = self.mode.currentData() == 'manual'
        for widget in (self.host, self.port):
            widget.setVisible(manual)
            self.layout().labelForField(widget).setVisible(manual)

    def set_language(self, language):
        def tr(text):
            return localize_text(language, text)
        self.setTitle(tr('Network proxy'))
        for i, name in enumerate(('Use system proxy', 'Manual HTTP proxy', 'Direct connection')):
            self.mode.setItemText(i, tr(name))
        for widget, name in ((self.mode, 'Connection mode'), (self.host, 'Proxy host'), (self.port, 'Proxy port')):
            self.layout().labelForField(widget).setText(tr(name))

    def collect(self, config):
        config.proxy_mode = self.mode.currentData()
        config.proxy_host = self.host.text().strip()
        config.proxy_port = self.port.value()

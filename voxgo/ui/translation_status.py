"""Short local status messages shared by setup, settings and the overlay."""
import re
import time

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QFrame, QGridLayout, QLabel, QProgressBar

from voxgo.i18n import localize_text


def failure_hint(language, message):
    value = message.lower()
    if any(x in value for x in ('401', '403', 'api key', 'api_key', '密钥')):
        key = 'Check the API key and model access.'
    elif any(x in value for x in ('offline', 'source.spm', '离线', '本地模型')):
        key = 'Verify or repair the offline model.'
    elif any(x in value for x in ('429', 'quota', '限流')):
        key = 'Check your quota and retry later.'
    elif any(x in value for x in ('timeout', 'timed out', 'proxy', '代理', '超时', '连接', 'connect')):
        key = 'Check the proxy, port and network connection.'
    elif any(x in value for x in ('max_tokens', 'max_completion_tokens', '输出上限')):
        key = 'Check the output limit or try a faster model.'
    else:
        key = 'Check the translation settings and run a test.'
    return localize_text(language, key)


def safe_detail(value):
    # Never turn a provider response into rich text or expose bearer/query secrets.
    value = re.sub(r'(?i)https?://[^\s]+', '[URL]', value)
    return re.sub(r'(?i)(?:bearer\s+|sk-|api[_ -]?key\s*[:=]\s*)[^\s,]+', '***', value)[:500]


class ProbeStatus:
    def __init__(self, label, owner, inputs):
        self.label, self.owner = label, owner
        label.setTextFormat(Qt.PlainText)
        self.timer = QTimer(label)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.tick)
        self.active = self.changed = False
        for signal in inputs:
            signal.connect(self.invalidate)

    def invalidate(self, *_):
        if self.active:
            self.changed = True
            self.timer.stop()
            self.label.setText(localize_text(self.owner._ui_language, 'Settings changed. Test again.'))
            self.label.setStyleSheet('')

    def start(self, config):
        lang = self.owner._ui_language
        mode = {'manual':'Manual HTTP proxy', 'direct':'Direct connection'}.get(config.proxy_mode, 'Use system proxy')
        provider = {'local':'Offline', 'google':'Google Cloud'}.get(config.provider, 'OpenAI')
        route = localize_text(lang, provider) if config.provider == 'local' else provider + ' · ' + localize_text(lang, mode)
        self.heading = f'{(config.source_lang or "auto").upper()} → {(config.target_lang or "auto").upper()}   ·   {route}'
        self.active, self.changed = True, False
        self.started = time.monotonic()
        self.label.setStyleSheet('')
        self.tick()
        self.timer.start()

    def tick(self):
        elapsed = time.monotonic() - self.started
        self.label.setText(f'{self.heading}\n{localize_text(self.owner._ui_language, "Testing...")}  {elapsed:.1f} s')

    def finish(self, ok, message):
        self.timer.stop()
        if self.changed or not self.active:
            return
        lang = self.owner._ui_language
        detail = localize_text(lang, message)
        if not ok:
            secret = getattr(self.owner.translation_config, 'api_key', '')
            if secret:
                detail = detail.replace(secret, '***')
            detail = safe_detail(detail) + '\n' + failure_hint(lang, message)
            detail += f'  ·  {time.monotonic() - self.started:.1f} s'
        dark = self.label.palette().window().color().lightness() < 128
        color = ('#73d9b2' if dark else '#086447') if ok else ('#f2bd73' if dark else '#943b08')
        self.label.setStyleSheet(f'color: {color};')
        self.label.setText(self.heading + '\n' + detail)


class PerformancePanel(QFrame):
    def __init__(self, dialog):
        super().__init__(dialog)
        self.dialog = dialog
        self.setObjectName('subtitlePerformance')
        self.setStyleSheet("""
          QFrame#subtitlePerformance { background:#1b242e; border:1px solid #344451; border-radius:9px; }
          QLabel { color:#d6e2ee; background:transparent; }
          QProgressBar { background:#354454; border:0; border-radius:3px; }
          QProgressBar::chunk { background:#66d5af; border-radius:3px; }
        """)
        grid = QGridLayout(self)
        grid.setContentsMargins(14, 12, 14, 12)
        grid.setColumnStretch(1, 1)
        self.title, self.summary, self.note = QLabel(), QLabel(), QLabel()
        self.title.setStyleSheet('font-weight:600;color:#80e6bf;')
        for row, label in ((0, self.title), (1, self.summary), (5, self.note)):
            label.setWordWrap(True)
            label.setTextFormat(Qt.PlainText)
            grid.addWidget(label, row, 0, 1, 3)
        self.stages = []
        for row in range(2, 5):
            name, bar, value = QLabel(), QProgressBar(), QLabel()
            bar.setTextVisible(False)
            bar.setFixedHeight(6)
            for col, widget in enumerate((name, bar, value)):
                grid.addWidget(widget, row, col)
            self.stages.append((name, bar, value))
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.refresh)
        self.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def refresh(self):
        owner = self.dialog
        getter = getattr(owner.parent(), '_current_latency_summary', None)
        if callable(getter):
            owner.last_latency_summary = getter()
        stats = owner.last_latency_summary
        lang = owner._ui_language

        def tr(key):
            return localize_text(lang, key)

        self.title.setText(tr('Voice end to visible subtitle'))
        count = stats.get('voice_to_paint_count', 0)
        if count:
            latest, p50, p95 = (stats.get(k, 0) for k in (
                'voice_to_paint_ms', 'voice_to_paint_p50_ms', 'voice_to_paint_p95_ms'))
            self.summary.setText(f'{tr("Latest")}  {latest} ms    ·    P50  {p50} ms    ·    P95  {p95} ms    (n={count})')
        else:
            self.summary.setText(tr('Waiting for the first visible translation.'))
        values = [stats.get(k, 0) for k in ('wait_ms', 'recognition_ms', 'translation_ms')]
        for (label, bar, number), key, value in zip(self.stages, ('Queue', 'Speech recognition', 'Translation'), values):
            label.setText(tr(key))
            bar.setRange(0, max(1, sum(values)))
            bar.setValue(value)
            number.setText(f'{value} ms' if count else '—')
        if not count:
            self.note.clear()
            return
        device = str(stats.get('whisper_device') or '').upper()
        model = str(stats.get('whisper_model_size') or '')
        details = ' · '.join(filter(None, (tr('Latest processing stages'), model, device)))
        if stats.get('first_content_ms'):
            details += (f'\n{tr("Translation queue")}  {stats.get("translation_queue_ms", 0)} ms'
                        f'  ·  {tr("First text")}  {stats["first_content_ms"]} ms')
        if count and max(values) >= 1000:
            key = ('Try a lighter recognition model.', 'Try a lighter recognition model.',
                   'Check the translation service and connection.')[values.index(max(values))]
            details += '\n' + tr(key)
        self.note.setText(details)

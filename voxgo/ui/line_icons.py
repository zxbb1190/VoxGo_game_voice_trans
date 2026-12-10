"""Scale-independent line icons shared by the sidebar and subtitle controls."""
from functools import lru_cache

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon, QPainter, QPixmap
from PyQt5.QtSvg import QSvgRenderer

_PATHS = {
 'down':'<path d="m6.5 9 5.5 5.5L17.5 9"/>',
 'swap':'<path d="M3 8h17l-4-4M21 16H4l4 4"/>',
 'pause':'<rect x="5.6" y="4" width="4.1" height="16" rx="1.7" fill="currentColor" stroke="none"/><rect x="14.3" y="4" width="4.1" height="16" rx="1.7" fill="currentColor" stroke="none"/>',
 'play':'<path fill="currentColor" stroke="none" d="M6 5Q6 3 8 4l12 7q1.6 1 0 2L8 20q-2 1-2-1z"/>',
 'compact':'<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M7 15h10"/>',
 'cinema':'<rect x="2.2" y="4" width="19.6" height="16" rx="3"/><path d="M6 12h5m3 0h4M6 15.7h12"/>',
 'qr':'<rect x="3" y="3" width="6.5" height="6.5" rx="1"/><rect x="14.5" y="3" width="6.5" height="6.5" rx="1"/><rect x="3" y="14.5" width="6.5" height="6.5" rx="1"/><path d="M14 14h3v3h4m0-3v1m-7 3v3h1m4-1v1h2"/>',
 'gear':'<path d="m9.4 4 .45-1.7h4.3L14.6 4l2.1 1.2 1.8-.46 2.2 3.78-1.35 1.3v4.1l1.35 1.5-2.2 3.8-1.8-.52-2.1 1.25-.45 1.8h-4.3l-.45-1.8-2.1-1.25-1.8.52-2.2-3.8 1.35-1.5v-4.1L3.3 8.52l2.2-3.78 1.8.46z"/><circle cx="12" cy="12" r="3.4"/>',
 'x':'<path d="m5.5 5.5 13 13m0-13-13 13"/>',
 'lock':'<rect x="4.5" y="10" width="15" height="11" rx="2.3"/><path d="M7.5 10V7a4.5 4.5 0 0 1 9 0v3M12 14v3"/>',
 'unlock':'<rect x="4.5" y="10" width="15" height="11" rx="2.3"/><path d="M7.5 10V7a4.5 4.5 0 0 1 8.8-1.4M12 14v3"/>',
 'copy':'<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M15 5V4a1 1 0 0 0-1-1H5a2 2 0 0 0-2 2v9a1 1 0 0 0 1 1h1"/>',
 'look':'<rect x="2" y="3.4" width="20" height="14.5" rx="2.8"/><path d="M8 21h8m-4-3v3M5.5 14h5"/>',
 'tr':'<path d="M2 6h12M8 3v3m3 0q-1 7-8 11m2-8q2 4 6 6m1 6 5-13 5 13m-8-4h6"/>',
 'app_audio':'<rect x="2.5" y="3.5" width="19" height="16" rx="2.6"/><path d="M3 8h18M7 13v2m3-4v6m3-5v4m3-3v2"/>',
 'voice':'<path d="M2 10v4m4-8v12m4-15v18m4-14v10m4-12v14m4-9v4"/>',
 'advanced':'<path d="M3 6h3m4 0h11M3 12h11m4 0h3M3 18h3m4 0h11"/><circle cx="8" cy="6" r="2"/><circle cx="16" cy="12" r="2"/><circle cx="8" cy="18" r="2"/>',
 'keys':'<rect x="1.7" y="5" width="20.6" height="14" rx="2.2"/><path d="M5 9h.2m3.3 0h.2m3.3 0h.2m3.3 0h.2m3.3 0h.2M5 12h.2m3.3 0h.2m3.3 0h.2m3.3 0h.2m3.3 0h.2M8.5 15.3h7"/>',
 'privacy':'<path d="M12 2 4 5v6q0 7 8 11 8-4 8-11V5z"/><path d="m8.7 11.6 2.4 2.4 4.5-5"/>',
 'book':'<path d="M3 4q5-1.5 9 1.5Q16 2.5 21 4v15q-5-1.5-9 1-4-2.5-9-1zM12 5.5V20"/>',
 'help':'<path d="M6 4h12a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3h-8l-5.3 3v-3.4A3 3 0 0 1 3 15V7a3 3 0 0 1 3-3zM7 9h10M7 13h6"/>',
 'info':'<circle cx="12" cy="12" r="9.2"/><path d="M12 10.6v5.8M12 7.5v.1"/>',
 'eye':'<path d="M2 12s3.5-6.5 10-6.5S22 12 22 12s-3.5 6.5-10 6.5S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
 'ok':'<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
 'ok2':'<path d="m5 12 4.5 4.5L19 7"/>',
 'earth':'<circle cx="12" cy="12" r="9.2"/><ellipse cx="12" cy="12" rx="4.2" ry="9.2"/><path d="M3 12h18"/>',
 'offline':'<path d="M5 3h14l3 12v4a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-4zM2 15h20m-5 3h1"/>',
 'alert':'<path d="M9.9 4.6a2.45 2.45 0 0 1 4.2 0L22 18.4A1.8 1.8 0 0 1 20.4 21H3.6A1.8 1.8 0 0 1 2 18.4zM12 9v5m0 3v.1"/>',
 'arrow':'<path d="m9 6 6 6-6 6"/>',
 'clock':'<path d="M3 4v5h5m-5 0a9 9 0 1 1 0 6M12 7v5l3.3 2"/>',
 'out':'<path d="M14 4h6v6m0-6-9 9M10 5H5a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1h13a1 1 0 0 0 1-1v-5"/>',
}
_PATHS.update(settings=_PATHS['gear'], close=_PATHS['x'], subtitles=_PATHS['cinema'],
              expand='<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M7 9h10M7 14h10"/>')


@lru_cache(maxsize=96)
def line_icon(name, color='#b3c3d5'):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
           f'stroke="{color}" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.7">'
           + _PATHS[name].replace('currentColor', color) + '</svg>')
    canvas = QPixmap(64, 64)
    canvas.fill(Qt.transparent)
    painter = QPainter(canvas)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    return QIcon(canvas)

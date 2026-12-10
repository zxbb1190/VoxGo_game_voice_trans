"""Small input surfaces independent of subtitle hit testing."""
from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import QApplication, QWidget

from voxgo.ui.theme import MINT


class ResizeCorner(QWidget):
    """Keep the grip above the scroll viewport, even with a full transcript."""
    def __init__(self, owner):
        super().__init__(owner)
        self.setFixedSize(19, 19)
        self.setCursor(Qt.SizeFDiagCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.parentWidget().begin_resize(event.globalPos())
            event.accept()

    def mouseMoveEvent(self, event):
        self.parentWidget().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self.parentWidget().mouseReleaseEvent(event)


class CinemaHandle(QWidget):
    """A non-activating tool window stays reachable when the caption HWND is click-through."""
    def __init__(self, owner):
        super().__init__(owner, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                         Qt.WindowDoesNotAcceptFocus)
        self.owner = owner
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(24, 24)
        self.drag_offset = None
        self.setCursor(Qt.OpenHandCursor)

    def sync(self):
        owner = self.owner
        if not owner.isVisible() or owner.isMinimized() or not owner.is_cinema() or owner._is_locked():
            self.drag_offset = None
            self.hide()
            return
        close = owner._quit_button
        right = close.mapToGlobal(QPoint(close.width(), 0))
        screen = QApplication.screenAt(right - QPoint(1, 0)) or owner.screen()
        area = screen.availableGeometry()
        x, y = min(right.x() + 10, area.right() + 1 - self.width()), right.y()
        # Use the space above (or below) the close button at the screen edge.
        if x < right.x() + 4:
            x = right.x() - self.width()
            y -= self.height() + 5
            if y < area.top():
                y = right.y() + close.height() + 5
        self.move(max(area.left(), min(x, area.right() + 1 - self.width())),
                  max(area.top(), min(y, area.bottom() + 1 - self.height())))
        if self.drag_offset is None:
            self.setCursor(Qt.OpenHandCursor)
        if not self.isVisible():
            self.show()
            self.raise_()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(16, 27, 35, 225))
        painter.setPen(QPen(QColor('#577989'), 1))
        painter.drawEllipse(2, 2, 20, 20)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor('#f3c27d' if self.owner.is_paused() else MINT))
        radius = 6 if self.underMouse() or self.drag_offset is not None else 4
        painter.drawEllipse(QPoint(12, 12), radius, radius)

    def enterEvent(self, event):
        self.owner._reveal_cinema_controls()
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        self.owner._reveal_cinema_controls()
        if self.owner._can_interact():
            self.drag_offset = event.globalPos() - self.owner.pos()
            self.setCursor(Qt.ClosedHandCursor)
        event.accept()

    def mouseMoveEvent(self, event):
        owner = self.owner
        if self.drag_offset is None or not event.buttons() & Qt.LeftButton or not owner._can_interact():
            return
        screen = QApplication.screenAt(event.globalPos()) or owner.screen() or QApplication.primaryScreen()
        area = screen.availableGeometry()
        pos = event.globalPos() - self.drag_offset
        x = max(area.left(), min(pos.x(), area.right() + 1 - owner.width()))
        y = max(area.top(), min(pos.y(), area.bottom() + 1 - owner.height()))
        owner.move(x, y)
        event.accept()

    def mouseReleaseEvent(self, event):
        if self.drag_offset is not None:
            self.drag_offset = None
            self.sync()
            self.owner._remember_window_geometry()
            self.owner.presentation_changed.emit()
        event.accept()

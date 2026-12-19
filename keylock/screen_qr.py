"""One explicit, in-memory region capture. No full desktop snapshot or clipboard."""
from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QRegion
from PySide6.QtWidgets import QApplication, QDialog, QWidget

from .i18n import tr
from .theme import TOKENS
from .typography import font

MAX_PIXELS = 25_000_000


class ScreenShade(QWidget):
    """One local coordinate system per monitor, including mixed DPI setups."""
    def __init__(self, picker, screen):
        super().__init__(picker, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.NoDropShadowWindowHint)
        self.picker = picker
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        self.start = None
        self.selection = QRect()
        self.prompt = tr('Выделите QR-код мышью   ·   Esc — отмена')
        self.setAccessibleName(self.prompt)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setClipRegion(QRegion(self.rect()).subtracted(QRegion(self.selection)))
        p.fillRect(self.rect(), QColor(5, 12, 26, 108))
        p.setClipping(False)
        if self.start is not None:
            p.setPen(QPen(QColor(TOKENS['focus']), 2))
            p.drawRect(self.selection.adjusted(-1, -1, 0, 0))
        else:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setFont(font('button'))
            box = QRect(0, 0, p.fontMetrics().horizontalAdvance(self.prompt) + 36, 44)
            box.moveCenter(QPoint(self.width() // 2, 54))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(TOKENS['list']))
            p.drawRoundedRect(box, 14, 14)
            p.setPen(QColor(TOKENS['text']))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, self.prompt)
        p.end()

    def closeEvent(self, event):
        self.picker.reject()
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.picker.reject()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            self.picker.reject()
        elif event.button() == Qt.MouseButton.LeftButton:
            self.start = event.position().toPoint()
            self.selection = QRect()
            self.update()

    def mouseMoveEvent(self, event):
        if self.start is not None:
            end = event.position().toPoint()
            x1, x2 = sorted((self.start.x(), end.x()))
            y1, y2 = sorted((self.start.y(), end.y()))
            self.selection = QRect(QPoint(x1, y1), QPoint(x2, y2)).intersected(self.rect())
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self.start is None:
            return
        self.mouseMoveEvent(event)
        self.start = None
        if min(self.selection.width(), self.selection.height()) < 12:
            self.selection = QRect()
            self.update()
            return
        self.picker.finish(self.screen(), self.selection)


class RegionPicker(QDialog):
    def __init__(self, parent):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        # Keep a visible modal owner so session lock and Ctrl+L cancel the operation.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(1, 1)
        self.shades = [ScreenShade(self, screen) for screen in QApplication.screens()]
        self.region = None
        self.release_timer = QTimer(self)
        self.release_timer.setSingleShot(True)
        self.release_timer.timeout.connect(self.accept)
        QApplication.instance().screenRemoved.connect(self.reject)

    def showEvent(self, event):
        super().showEvent(event)
        for shade in self.shades:
            shade.show()
        if self.shades:
            self.shades[0].activateWindow()

    def finish(self, screen, rect):
        if self.region is not None:
            return
        self.region = (screen, rect)
        for shade in self.shades:
            shade.hide()
        # Let the compositor remove the selection border before reading the region.
        self.release_timer.start(80)

    def done(self, result):
        self.release_timer.stop()
        for shade in self.shades:
            shade.hide()
        super().done(result)


def grab_region(screen, area):
    if screen not in QApplication.screens() or not QRect(QPoint(), screen.size()).contains(area):
        raise RuntimeError
    if area.width() * area.height() * screen.devicePixelRatio() ** 2 > MAX_PIXELS:
        raise ValueError
    return screen.grabWindow(0, area.x(), area.y(), area.width(), area.height()).toImage()


def pick_region(dialog):
    host = dialog.parentWidget()
    picker = RegionPicker(dialog)
    windows = [(w, w.windowOpacity()) for w in (host, dialog) if w is not None]
    try:
        # Hiding a modal via hide() would end its event loop. Minimizing locks the vault.
        for w, _ in windows:
            w.setWindowOpacity(0)
        if (picker.shades and picker.exec() == QDialog.DialogCode.Accepted
                and picker.region and dialog.isVisible()):
            return grab_region(*picker.region)
    finally:
        picker.deleteLater()
        for w, opacity in windows:
            w.setWindowOpacity(opacity)
        if dialog.isVisible():
            dialog.raise_()
            dialog.activateWindow()


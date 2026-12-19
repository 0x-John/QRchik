"""Compact plain-text help painted inside the owning Qt window."""
from PySide6.QtCore import QEvent, QPoint, QTimer, Qt
from PySide6.QtGui import QFontMetrics, QPainter, QTextOption
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid
from .glass import surface, color
from .typography import font


class Hint(QWidget):
    """No native tooltip window, animated shadow, HTML or inherited code font."""
    def __init__(self, host):
        super().__init__(host)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.text = ""
        self.owner = None
        self.face = font("secondary")
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.dismiss)
        self.hide()

    def present(self, owner, text, global_pos):
        self.dismiss()
        host = self.parentWidget()
        metrics = QFontMetrics(self.face)
        limit = min(320, host.width() - 36)
        if limit < 40:
            return
        flags = Qt.TextFlag.TextWrapAnywhere
        bounds = metrics.boundingRect(0, 0, limit, 4096, flags, text)
        width = min(limit, max(bounds.width(), metrics.horizontalAdvance(text) + 1)) + 20
        height = bounds.height() + 12
        if height > host.height() - 16:
            return
        self.text = text
        self.owner = owner
        local = host.mapFromGlobal(global_pos)
        x = max(8, min(local.x() - width // 2, host.width() - width - 8))
        y = local.y() + 20
        if owner.objectName() == "code":
            # The label expands beyond its digits. Prefer the gap between
            # the code and countdown, keeping both and the progress bar clear.
            origin = owner.mapTo(host, QPoint())
            gap = origin.x() + owner.fontMetrics().horizontalAdvance(owner.text()) + 12
            if gap + width <= origin.x() + owner.width():
                x = gap
                y = origin.y() + (owner.height() - height) // 2
            else:
                y = origin.y() - height - 4
                if y < 8:
                    y = origin.y() + owner.height() + 18
        elif owner.objectName() in ("copyButton", "favoriteButton", "iconButton"):
            center = owner.mapTo(host, owner.rect().center())
            x = max(8, min(center.x() - width // 2, host.width() - width - 8))
            y = center.y() + owner.height() // 2 + 5
        row = owner.parentWidget()
        while row is not None and row is not host and row.objectName() != "accountRow":
            row = row.parentWidget()
        if row is not None and row.objectName() == "accountRow":
            bar = row.progress
            edge = bar.mapTo(host, bar.rect().topRight())
            if x <= edge.x() and y <= edge.y() + bar.height() and y + height >= edge.y():
                if edge.x() + 6 + width <= host.width() - 8:
                    x = edge.x() + 6
                else:
                    y = edge.y() + bar.height() + 5
        if y + height > host.height() - 8:
            y = max(8, local.y() - height - 12)
        self.setGeometry(x, y, width, height)
        self.raise_()
        self.show()
        self.update()
        self.timer.start(3500)

    def dismiss(self):
        self.timer.stop()
        if self.owner is None:
            return
        self.owner = None
        self.hide()
        self.text = ""

    def paintEvent(self, event):
        p = QPainter(self)
        surface(p, self.rect(), 8, "popup")
        p.setFont(self.face)
        p.setPen(color("text"))
        option = QTextOption(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        option.setWrapMode(QTextOption.WrapMode.WrapAnywhere)
        p.drawText(self.rect().adjusted(10, 0, -10, 0).toRectF(), self.text, option)
        p.end()


def handle_hint(window, obj, event):
    kind = event.type()
    hint = window.active_hint
    if hint is not None and (not isValid(hint) or hint.owner is None):
        hint = window.active_hint = None
    if hint is not None:
        if (kind in (QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress, QEvent.Type.Wheel,
                     QEvent.Type.WindowDeactivate, QEvent.Type.ApplicationDeactivate)
            or (obj is hint.owner and kind in (QEvent.Type.Leave, QEvent.Type.Hide,
                                               QEvent.Type.Destroy, QEvent.Type.ToolTipChange))
            or (obj is hint.parentWidget() and kind in (QEvent.Type.Hide, QEvent.Type.Resize))):
            window.active_hint = None
            hint.dismiss()
    if kind != QEvent.Type.ToolTip or not isinstance(obj, QWidget):
        return False
    host = obj.window()
    root = host
    while root is not None and root is not window:
        root = root.parentWidget()
    if root is None:
        return False
    if hint is not None:
        hint.dismiss()
        window.active_hint = None
    if window.sidebar is obj or window.sidebar.isAncestorOf(obj):
        return True
    text = obj.toolTip()
    if not text and host.objectName() == "selectPopup":
        view = host.findChild(QWidget, "selectView")
        if view is None:
            return True
        index = view.indexAt(view.viewport().mapFromGlobal(event.globalPos()))
        title = index.data(Qt.ItemDataRole.ToolTipRole)
        if title and view.fontMetrics().horizontalAdvance(title) > view.viewport().width() - 48:
            text = title
    if text and obj.isVisible():
        if not hasattr(host, "_hint"):
            host._hint = Hint(host)
        host._hint.present(obj, text, event.globalPos())
        window.active_hint = host._hint
    return True


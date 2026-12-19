"""Qt per-pixel window transparency with Windows-style window controls."""
from __future__ import annotations
from .i18n import tr, get_language
import sys
from PySide6.QtCore import Qt, QPointF,QRectF
from .theme import TOKENS
from .typography import css
from .glass import color
from PySide6.QtGui import QPainter, QColor, QPen
from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QPushButton


class CaptionButton(QPushButton):
    def __init__(self,kind,title,callback):
        super().__init__();self.kind=kind;self.setObjectName("captionClose" if kind=="close" else "captionButton")
        self.setFixedSize(44,32);self.setAccessibleName(title);self.setToolTip("");self.clicked.connect(callback)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.underMouse():
            # Keep the whole hover shape inside the curved window, including
            # the top-right corner. The hit target stays 44 x 32.
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(180,56,74,175 if self.isDown() else 128) if self.kind=="close" else QColor(175,195,225,34 if self.isDown() else 22))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(5,4,-5,-4),8,8)
        painter.setPen(QPen(color("text"),1.1));x=self.width()/2;y=self.height()/2
        if self.kind=="minimize":painter.drawLine(QPointF(x-5,y+3),QPointF(x+5,y+3))
        elif self.kind=="close":
            painter.drawLine(QPointF(x-4,y-4),QPointF(x+4,y+4));painter.drawLine(QPointF(x-4,y+4),QPointF(x+4,y-4))
        elif self.window().isMaximized():
            painter.drawPolyline([QPointF(x-2,y-5),QPointF(x+5,y-5),QPointF(x+5,y+2),QPointF(x+3,y+2)]);painter.drawRect(int(x-5),int(y-3),8,8)
        else:painter.drawRect(int(x-4),int(y-4),8,8)
        painter.end()


class TitleBar(QWidget):
    def __init__(self,window):
        super().__init__();self.host=window;self.setFixedHeight(32)
        row=QHBoxLayout(self);row.setContentsMargins(14,0,10,0);row.setSpacing(0)
        self.title=QLabel(tr('КуАрчик'));self.title.setStyleSheet(css("small")+f'color:{TOKENS["dim"]};');self.title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.title.hide();row.addWidget(self.title);row.addStretch()
        self.minimize=CaptionButton("minimize",tr('Свернуть'),window.showMinimized)
        self.maximize=CaptionButton("maximize",tr('Развернуть'),self.toggle_maximized)
        self.close_button=CaptionButton("close",tr('Закрыть'),window.close)
        for button in (self.minimize,self.maximize,self.close_button):row.addWidget(button)

    def paintEvent(self,event):
        pass  # The decorative scene is continuous underneath the title bar.

    def toggle_maximized(self):
        self.host.showNormal() if self.host.isMaximized() else self.host.showMaximized()
        self.maximize.update()

    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self.host.windowHandle():
            self.host.windowHandle().startSystemMove();event.accept()
        else:super().mousePressEvent(event)

    def mouseDoubleClickEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:self.toggle_maximized();event.accept()
        else:super().mouseDoubleClickEvent(event)


def resize_hit(window,message):
    """Return native edge hit codes, keeping resize controlled by Windows."""
    if sys.platform!="win32" or message.message!=0x84 or int(message.hWnd or 0)!=int(window.winId()) or window.isMaximized():return None
    import ctypes
    from ctypes import wintypes
    rectangle=wintypes.RECT();cursor=wintypes.POINT();user=ctypes.windll.user32
    user.GetWindowRect(wintypes.HWND(int(window.winId())),ctypes.byref(rectangle));user.GetCursorPos(ctypes.byref(cursor))
    edge=round(6*window.devicePixelRatioF())
    left=cursor.x<rectangle.left+edge;right=cursor.x>=rectangle.right-edge
    top=cursor.y<rectangle.top+edge;bottom=cursor.y>=rectangle.bottom-edge
    if top:return 13 if left else 14 if right else 12
    if bottom:return 16 if left else 17 if right else 15
    if left:return 10
    if right:return 11
    return None

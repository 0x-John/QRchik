"""Presentation-only Qt components; never persist, log, or transmit secrets."""
from __future__ import annotations
from .i18n import tr, get_language
import hashlib
import math
from PySide6.QtCore import Qt, QSize, QPointF, QPoint,QRectF, Signal, QTimer, QEvent
from PySide6.QtGui import QAction, QPainter, QPen, QColor, QIcon, QPixmap, QFont,QFontMetrics, QPainterPath, QCursor
from PySide6.QtWidgets import (QWidget, QFrame, QLabel, QPushButton, QToolButton, QLineEdit, QVBoxLayout,
    QHBoxLayout, QDialog, QScrollArea, QSizePolicy, QProgressBar, QStyledItemDelegate, QStyle,
    QComboBox, QListView, QSpinBox, QCheckBox, QGridLayout, QStyleOptionSpinBox, QAbstractSpinBox,
    QApplication, QMessageBox as NativeMessageBox, QMenu, QStyleOptionMenuItem,QGraphicsDropShadowEffect)
from .theme import TOKENS
from .typography import font,css
from .glass import GlassPanel, GlassButton, GlassRow, surface, color, keyboard_focus
from PySide6.QtWidgets import QLayout


def outline_icon(name, color=TOKENS["muted"], size=18):
    pix = QPixmap(size * 2, size * 2)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size * 2 / 24, size * 2 / 24)
    pen = QPen(QColor(color), 1.65)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    def line(x1, y1, x2, y2): p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
    def rect(x,y,w,h,r=1.5): p.drawRoundedRect(QRectF(x,y,w,h),r,r)
    if name == "lock":
        rect(6,10,12,10,2)
        path=QPainterPath(QPointF(8,10));path.lineTo(8,7);path.cubicTo(8,1,16,1,16,7);path.lineTo(16,10);p.drawPath(path)
    elif name == "copy":
        rect(8,8,12,13,2);p.drawPolyline([QPointF(15,8),QPointF(15,3),QPointF(3,3),QPointF(3,16),QPointF(8,16)])
    elif name == "plus": line(12,5,12,19);line(5,12,19,12)
    elif name == "close": line(6,6,18,18);line(18,6,6,18)
    elif name == "search": p.drawEllipse(QRectF(4,3,12,12));line(14,14,21,21)
    elif name == "folder":
        path=QPainterPath(QPointF(3,7));path.lineTo(3,20);path.lineTo(21,20);path.lineTo(21,7);path.lineTo(12,7);path.lineTo(10,4);path.lineTo(3,4);path.closeSubpath();p.drawPath(path)
    elif name == "grid":
        for x in (4,14):
            for y in (4,14): rect(x,y,6,6,1)
    elif name == "shield":
        path=QPainterPath(QPointF(12,2));path.lineTo(20,6);path.lineTo(19,15);path.quadTo(17,20,12,22);path.quadTo(7,20,5,15);path.lineTo(4,6);path.closeSubpath();p.drawPath(path);line(8,12,11,15);line(11,15,16,9)
    elif name == "download": line(12,3,12,16);line(7,11,12,16);line(17,11,12,16);line(4,17,4,21);line(4,21,20,21);line(20,21,20,17)
    elif name == "edit":
        path=QPainterPath(QPointF(4,20));path.lineTo(5,14);path.lineTo(16,3);path.lineTo(21,8);path.lineTo(10,19);path.closeSubpath();p.drawPath(path);line(13,6,18,11)
    elif name == "qr":
        for x,y in ((3,3),(14,3),(3,14)): rect(x,y,7,7,0)
        line(14,14,18,14);line(18,14,18,18);line(14,18,14,21);line(18,21,21,21);line(21,14,21,17)
    elif name == "screen":
        rect(2,4,20,13,2);line(12,17,12,21);line(8,21,16,21)
    elif name == "clipboard":
        rect(8,2,8,5,1.5);p.drawPolyline([QPointF(8,5),QPointF(5,5),QPointF(5,21),QPointF(19,21),QPointF(19,5),QPointF(16,5)])
        line(9,12,15,12);line(9,16,13,16)
    elif name == "camera": rect(3,7,18,14,2);p.drawEllipse(QRectF(8,10,8,8));p.drawPolyline([QPointF(7,7),QPointF(9,3),QPointF(15,3),QPointF(17,7)])
    elif name == "image": rect(3,3,18,18,2);p.drawEllipse(QRectF(6,6,4,4));p.drawPolyline([QPointF(4,19),QPointF(11,12),QPointF(15,16),QPointF(18,13),QPointF(21,16)])
    elif name == "back": line(15,5,8,12);line(8,12,15,19)
    elif name == "arrow": line(4,12,20,12);line(14,6,20,12);line(14,18,20,12)
    elif name == "check": line(5,12,10,17);line(10,17,20,6)
    elif name in ("eye","eyeOff"):
        path=QPainterPath(QPointF(2,12))
        path.cubicTo(6,2.4,18,2.4,22,12)
        path.cubicTo(18,21.6,6,21.6,2,12)
        p.drawPath(path);p.drawEllipse(QRectF(8.7,8.7,6.6,6.6))
        if name=="eyeOff":
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            p.setPen(QPen(Qt.GlobalColor.black,5));line(2,2,22,22)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            p.setPen(pen);line(3,3,21,21)
    elif name == "star":
        path=QPainterPath(QPointF(12,2))
        for point in ((15,8),(22,9),(17,14),(18,21),(12,18),(6,21),(7,14),(2,9),(9,8)):path.lineTo(*point)
        path.closeSubpath();p.drawPath(path)
    elif name=="starFilled":
        path=QPainterPath(QPointF(12,2))
        for point in ((15,8),(22,9),(17,14),(18,21),(12,18),(6,21),(7,14),(2,9),(9,8)):path.lineTo(*point)
        path.closeSubpath();p.fillPath(path,QColor(color));p.drawPath(path)
    elif name=="info":
        p.drawEllipse(QRectF(3,3,18,18));line(12,10,12,17);line(12,6,12,7)
    elif name in ("clock","refresh"):
        p.drawEllipse(QRectF(3,3,18,18));line(12,6,12,12);line(12,12,17,15)
    elif name == "settings":
        p.drawEllipse(QRectF(4,4,16,16));p.drawEllipse(QRectF(9,9,6,6))
        for angle in range(0,360,45):
            rad=math.radians(angle);line(12+8*math.cos(rad),12+8*math.sin(rad),12+11*math.cos(rad),12+11*math.sin(rad))
    elif name == "more":
        p.setBrush(QColor(color))
        for y in (5,12,19):p.drawEllipse(QRectF(11,y-1,2,2))
    elif name == "trash":
        line(4,6,20,6);line(9,3,15,3);line(9,3,9,6);line(15,3,15,6)
        p.drawPolyline([QPointF(6,6),QPointF(7,21),QPointF(17,21),QPointF(18,6)])
        line(10,10,10,17);line(14,10,14,17)
    elif name == "select":
        rect(3,3,18,18,4);line(7,12,10,15);line(10,15,17,8)
    elif name == "sort":
        line(7,3,7,21);line(3,7,7,3);line(7,3,11,7)
        line(17,3,17,21);line(13,17,17,21);line(17,21,21,17)
    else: rect(5,5,14,14,3)
    p.end()
    pix.setDevicePixelRatio(2)
    return QIcon(pix)


def label(text="", role=None, wrap=False):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    if role:w.setObjectName(role)
    w.setWordWrap(wrap)
    return w


def button(text, callback=None, role=None, icon=None):
    w = GlassButton(text)
    if role:w.setObjectName(role)
    w.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon:
        w.setIcon(outline_icon(icon, TOKENS["on_action"] if role=="primary" else TOKENS["muted"]))
        w.toggled.connect(lambda checked:w.setIcon(outline_icon(icon,TOKENS["on_action"] if checked else TOKENS["muted"])))
    if callback:w.clicked.connect(callback)
    if role=="primary":
        glow=QGraphicsDropShadowEffect(w);glow.setBlurRadius(22);glow.setOffset(0,3);glow.setColor(QColor(55,120,255,95));w.setGraphicsEffect(glow)
    return w


class IconButton(GlassButton):
    def __init__(self, name, title, callback=None, size=34):
        super().__init__()
        self.setObjectName("iconButton")
        self.setIcon(outline_icon(name))
        self.setIconSize(QSize(18,18))
        self.setFixedSize(size,size)
        self.setToolTip(title)
        self.setAccessibleName(title)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if callback:self.clicked.connect(callback)


class PasswordField(QLineEdit):
    def __init__(self, placeholder=None, *, secret=False):
        super().__init__()
        self.setProperty('passwordField',True)
        self.setEchoMode(QLineEdit.EchoMode.Password)
        self.setPlaceholderText(placeholder if placeholder is not None else tr('Мастер-пароль'))
        self.setMaxLength(1024)
        self._labels=(tr('Показать ключ'),tr('Скрыть ключ')) if secret else (tr('Показать пароль'),tr('Скрыть пароль'))
        self._icons=(outline_icon("eye",TOKENS["muted"],22),outline_icon("eyeOff",TOKENS["focus"],22))
        self.reveal=QAction(self)
        self.reveal.setCheckable(True)
        self.eye=QToolButton(self)
        self.eye.setObjectName("visibilityToggle")
        self.eye.setDefaultAction(self.reveal)
        self.eye.setIconSize(QSize(22,22))
        self.eye.setFixedSize(34,34)
        self.eye.setCursor(Qt.CursorShape.PointingHandCursor)
        self.eye.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setTextMargins(0,0,36,0)
        self.reveal.toggled.connect(self._display_mode)
        self._display_mode(False)
        self.textChanged.connect(self._mask_if_empty)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.eye.move(self.width()-self.eye.width()-9,(self.height()-self.eye.height())//2)

    def _display_mode(self,visible):
        self.setEchoMode(QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password)
        title=self._labels[visible]
        self.reveal.setText(title)
        self.reveal.setToolTip(title)
        self.reveal.setIcon(self._icons[visible])
        self.eye.setAccessibleName(title)

    def _mask_if_empty(self,text):
        if not text:self.reveal.setChecked(False)

    def toggle_visibility(self):
        self.reveal.trigger()

    def clear(self):
        super().clear()
        self.reveal.setChecked(False)


class SearchField(QLineEdit):
    def __init__(self):
        super().__init__();self.setPlaceholderText(tr('Поиск'));self.setFixedHeight(48)
        self.hint=label("Ctrl+K","small");self.hint.setParent(self)
        self.hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.textChanged.connect(self.position_hint)
    def resizeEvent(self,event):super().resizeEvent(event);self.position_hint()
    def position_hint(self,*args):
        visible=not bool(self.text());self.hint.setVisible(visible)
        self.hint.setGeometry(self.width()-68,0,52,self.height())
        self.setTextMargins(0,0,65 if visible else 0,0)


class GlassMenu(QMenu):
    def __init__(self,parent=None):
        super().__init__(parent)
        prepare_popup(self)
        self._glass=GlassPanel("popup",14,self);self._glass.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents);self._glass.lower()
        self._background=QPixmap()
    def sizeHint(self):
        result=super().sizeHint();metrics=QFontMetrics(font("body"))
        required=max((metrics.horizontalAdvance(a.text()) for a in self.actions() if a.isVisible() and not a.isSeparator()),default=0)+76
        return QSize(max(result.width(),required),result.height())
    def anchor_position(self,anchor):
        self.ensurePolished();size=self.sizeHint();rect=QRectF(anchor.mapToGlobal(QPoint()),anchor.size()).toRect()
        screen=anchor.screen().availableGeometry();gap=5
        if rect.right()+gap+size.width()<=screen.right():x=rect.right()+gap;y=rect.top()
        else:
            x=rect.right()-size.width()+1;y=rect.bottom()+gap
            if y+size.height()>screen.bottom():y=rect.top()-gap-size.height()
        x=max(screen.left()+4,min(x,screen.right()-size.width()-3))
        y=max(screen.top()+4,min(y,screen.bottom()-size.height()-3))
        return QPoint(x,y)
    def exec_at(self,anchor):return self.exec(self.anchor_position(anchor))
    def popup_at(self,anchor):self.popup(self.anchor_position(anchor))
    def showEvent(self,event):
        super().showEvent(event)
        self._glass.setGeometry(self.rect());self._glass.show();self._glass.refreshBackdrop()
        self._background=self._glass.grab();self._glass.hide()
    def paintEvent(self,event):
        painter=QPainter(self)
        if not self._background.isNull():painter.drawPixmap(0,0,self._background)
        for action in self.actions():
            if not action.isVisible():continue
            option=QStyleOptionMenuItem();self.initStyleOption(option,action)
            option.rect=self.actionGeometry(action)
            actual_icon=QIcon(option.icon);actual_text=option.text
            option.icon=QIcon();option.text="";option.checked=False
            self.style().drawControl(QStyle.ControlElement.CE_MenuItem,option,painter,self)
            if action.isSeparator():continue
            rect=option.rect;icon_box=rect.adjusted(14,0,0,0)
            if action.isCheckable() and action.isChecked():
                outline_icon("check",TOKENS["text"] if action.isEnabled() else TOKENS["disabled"]).paint(painter,icon_box.x(),rect.center().y()-8,16,16)
            elif not actual_icon.isNull():actual_icon.paint(painter,icon_box.x(),rect.center().y()-8,16,16,Qt.AlignmentFlag.AlignCenter,QIcon.Mode.Normal if action.isEnabled() else QIcon.Mode.Disabled)
            painter.setFont(font("body"));painter.setPen(color("disabled" if not action.isEnabled() else "danger" if action.property("danger") else "text"))
            painter.drawText(rect.adjusted(42,0,-14,0),Qt.AlignmentFlag.AlignVCenter,actual_text)
        painter.end()


def prepare_popup(popup):
    # Windows requires a frameless surface for per-pixel alpha. Configure it
    # before the native handle exists, including Qt's private combo container.
    popup.setWindowFlags(Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.NoDropShadowWindowHint)
    popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    popup.setAutoFillBackground(False)
    for effect in (Qt.UIEffect.UI_AnimateCombo, Qt.UIEffect.UI_AnimateMenu, Qt.UIEffect.UI_FadeMenu):
        QApplication.setEffectEnabled(effect, False)


class SelectDelegate(QStyledItemDelegate):
    row_height=38
    def sizeHint(self,option,index):return QSize(120,self.row_height)
    def paint(self,painter,option,index):
        painter.save()
        enabled=bool(option.state & QStyle.StateFlag.State_Enabled)
        active=bool(option.state & (QStyle.StateFlag.State_Selected|QStyle.StateFlag.State_MouseOver))
        surface(painter,QRectF(option.rect).adjusted(1,1,-1,-1),9,"quiet",hover=active,
                enabled=enabled,focus=bool(option.state & QStyle.StateFlag.State_HasFocus) and keyboard_focus(self.parent().view()))
        painter.setFont(option.font);painter.setPen(color("text" if enabled else "disabled"))
        text=option.fontMetrics.elidedText(str(index.data() or ""),Qt.TextElideMode.ElideRight,option.rect.width()-48)
        painter.drawText(option.rect.adjusted(12,0,-34,0),Qt.AlignmentFlag.AlignVCenter,text)
        combo=self.parent()
        if index.row()==combo.currentIndex():
            x=option.rect.right()-20;y=option.rect.center().y()
            painter.setPen(QPen(color("text" if enabled else "disabled"),1.6))
            painter.drawPolyline([QPointF(x-4,y),QPointF(x-1,y+3),QPointF(x+5,y-4)])
        painter.restore()


class Select(QComboBox):
    def __init__(self,parent=None):
        super().__init__(parent);self.setView(QListView(self));self.setItemDelegate(SelectDelegate(self))
        self.view().setObjectName("selectView")
        self.view().setMouseTracking(True)
        self.view().setSelectionMode(QListView.SelectionMode.SingleSelection)
        self.view().setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.setCursor(Qt.CursorShape.PointingHandCursor);self.setMouseTracking(True)
        self.setMaxVisibleItems(9)
        # A long group name must not determine a whole form's minimum width.
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        self.view().setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.currentTextChanged.connect(self.update_hint)
        self._popup=self.view().window();self._popup.setObjectName("selectPopup")
        prepare_popup(self._popup)
        self._popup.setFrameShape(QFrame.Shape.NoFrame)
        self.view().viewport().setAutoFillBackground(False)
        self._popup.installEventFilter(self)
        self._list_area=self.view().viewport()
        self._list_area.installEventFilter(self)
        self._pressed_row=None
    def update_hint(self,*args):
        text=self.currentText()
        self.setToolTip(text if self.fontMetrics().horizontalAdvance(text)>self.width()-50 else "")
    def resizeEvent(self,event):
        super().resizeEvent(event);self.update_hint()
    def eventFilter(self,obj,event):
        if obj is getattr(self,"_list_area",None):
            # Qt on Windows can suppress releases during the initial double-click
            # interval. Accept a full fresh click, never the opening release alone.
            if event.type()==QEvent.Type.MouseButtonPress and event.button()==Qt.MouseButton.LeftButton:
                index=self.view().indexAt(event.position().toPoint())
                allowed=Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                if index.isValid() and index.flags() & allowed == allowed:
                    self._pressed_row=index.row()
                    self.view().setCurrentIndex(index)
                    return True
            elif (event.type()==QEvent.Type.MouseButtonRelease and event.button()==Qt.MouseButton.LeftButton
                  and self._pressed_row is not None):
                row=self._pressed_row
                self._pressed_row=None
                index=self.view().indexAt(event.position().toPoint())
                if index.row()==row and index.flags() & Qt.ItemFlag.ItemIsEnabled:
                    title=self.itemText(row)
                    self.hidePopup()
                    self.setCurrentIndex(row)
                    self.activated.emit(row)
                    self.textActivated.emit(title)
                return True
            elif event.type()==QEvent.Type.Hide:
                self._pressed_row=None
        if obj is getattr(self,"_popup",None):
            if event.type()==QEvent.Type.Show:
                # The native container has sized the view but isn't mapped yet.
                self.position_popup()
            elif event.type()==QEvent.Type.Paint:
                painter=QPainter(obj)
                surface(painter,obj.rect(),12,"popup")
                painter.end()
                return True
        return super().eventFilter(obj,event)
    def showPopup(self):
        if not self.count() or not self.isEnabled():return
        available=self.screen().availableGeometry()
        width=max(self.fontMetrics().horizontalAdvance(self.itemText(i)) for i in range(self.count()))+62
        width=min(max(self.width(),width),560,available.width()-16)
        self._popup_width=width
        self.view().setMinimumWidth(width)
        super().showPopup()
    def position_popup(self):
        view=self.view()
        popup=self._popup
        width=self._popup_width
        available=self.screen().availableGeometry()
        anchor=self.mapToGlobal(QPoint())
        below=anchor.y()+self.height()+5
        above=anchor.y()-5
        bottom=available.bottom()-3
        top=available.top()+4
        height=min(self.count(),self.maxVisibleItems())*SelectDelegate.row_height+12
        downward=below+height<=bottom or bottom-below>=above-top
        height=min(height,max(50,bottom-below if downward else above-top))
        x=max(available.left()+4,min(anchor.x(),available.right()-width-3))
        popup.setGeometry(x,below if downward else above-height,width,height)
        view.scrollTo(self.model().index(self.currentIndex(),self.modelColumn()))
    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        surface(painter,self.rect(),12,"input",hover=self.underMouse(),enabled=self.isEnabled(),focus=self.hasFocus())
        painter.setPen(color("text" if self.isEnabled() else "disabled"));painter.setFont(self.font())
        text=self.fontMetrics().elidedText(self.currentText(),Qt.TextElideMode.ElideRight,max(0,self.width()-50))
        painter.drawText(self.rect().adjusted(14,0,-36,0),Qt.AlignmentFlag.AlignVCenter,text)
        painter.setPen(QPen(color("muted" if self.isEnabled() else "disabled"),1.5))
        x=self.width()-21;y=self.height()/2
        painter.drawPolyline([QPointF(x-4,y-2),QPointF(x,y+2),QPointF(x+4,y-2)]);painter.end()


class NumberField(QSpinBox):
    def __init__(self,parent=None):
        super().__init__(parent);self.setMouseTracking(True);self.lineEdit().setTextMargins(12,0,0,0)
    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        surface(painter,self.rect(),12,"input",hover=self.underMouse(),enabled=self.isEnabled(),focus=self.hasFocus() or self.lineEdit().hasFocus())
        option=QStyleOptionSpinBox();self.initStyleOption(option)
        for control,flag,up in ((QStyle.SubControl.SC_SpinBoxUp,QAbstractSpinBox.StepEnabledFlag.StepUpEnabled,True),
                                (QStyle.SubControl.SC_SpinBoxDown,QAbstractSpinBox.StepEnabledFlag.StepDownEnabled,False)):
            rect=self.style().subControlRect(QStyle.ComplexControl.CC_SpinBox,option,control,self)
            enabled=self.isEnabled() and bool(self.stepEnabled() & flag)
            if enabled and option.activeSubControls & control:
                surface(painter,QRectF(rect).adjusted(1,1,-2,-1),6,"quiet",hover=True,
                        pressed=bool(option.state & QStyle.StateFlag.State_Sunken))
            painter.setPen(QPen(color("muted" if enabled else "disabled"),1.4))
            x=rect.center().x();y=rect.center().y();dy=-2 if up else 2
            painter.drawPolyline([QPointF(x-3,y-dy/2),QPointF(x,y+dy),QPointF(x+3,y-dy/2)])
        painter.setPen(QPen(color("text",22),1));painter.drawLine(self.width()-33,9,self.width()-33,self.height()-9);painter.end()


class CheckBox(QCheckBox):
    def __init__(self,text="",parent=None):
        super().__init__(text,parent);self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
    def hitButton(self,point):return self.rect().contains(point)
    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text())+32,max(30,self.fontMetrics().height()+8))
    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        checked=self.checkState()!=Qt.CheckState.Unchecked
        box=QRectF(2,(self.height()-20)/2,20,20)
        surface(painter,box,6,"primary" if checked else "input",hover=self.underMouse(),pressed=self.isDown(),
                enabled=self.isEnabled(),focus=self.hasFocus())
        if checked:
            painter.setPen(QPen(color("on_action" if self.isEnabled() else "disabled"),1.8))
            x=box.center().x();y=box.center().y()
            if self.checkState()==Qt.CheckState.PartiallyChecked:painter.drawLine(QPointF(x-4,y),QPointF(x+4,y))
            else:painter.drawPolyline([QPointF(x-4,y),QPointF(x-1,y+3),QPointF(x+5,y-4)])
        painter.setFont(self.font());painter.setPen(color("text" if self.isEnabled() else "disabled"))
        painter.drawText(self.rect().adjusted(33,0,0,0),Qt.AlignmentFlag.AlignVCenter,self.text());painter.end()


class Switch(QCheckBox):
    def __init__(self,title=None):
        super().__init__();self.setAccessibleName(title if title is not None else tr('Плотный список'));self.setFixedSize(48,30)
        self.setCursor(Qt.CursorShape.PointingHandCursor);self.setMouseTracking(True)
    def hitButton(self,point):return self.rect().contains(point)
    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        surface(painter,QRectF(1,2,46,26),13,"primary" if self.isChecked() else "input",
                hover=self.underMouse(),pressed=self.isDown(),enabled=self.isEnabled(),focus=self.hasFocus())
        thumb=QRectF(25 if self.isChecked() else 5,6,18,18)
        painter.setPen(QPen(color("on_action",70) if self.isChecked() else color("text",90),.7))
        painter.setBrush(color("on_action" if self.isChecked() else "muted") if self.isEnabled() else color("disabled"))
        painter.drawEllipse(thumb);painter.end()


class Field(QWidget):
    def __init__(self, text, control):
        super().__init__()
        self.control = control
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(7)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self.caption=label(text,"fieldLabel");self.caption.setBuddy(control)
        layout.addWidget(self.caption);layout.addWidget(control)
        self.error=label("","error",True);self.error.hide();layout.addWidget(self.error)

    def set_error(self, message):
        if message==self.error.text():return
        self.error.setText(message);self.error.setVisible(bool(message))
        self.control.setProperty("invalid",bool(message))
        self.control.style().unpolish(self.control);self.control.style().polish(self.control)


class Modal(QDialog):
    def __init__(self,parent,title,kicker="KEYLOCK",description="",width=620,scrollable=True):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.preferred_width=width
        self._dimmer=None
        self._return_focus=QApplication.focusWidget();self._dimmer_host=None
        self.setMinimumWidth(330)
        outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0)
        self.shell=GlassPanel("frosted",22);self.shell.setObjectName("modalShell");outer.addWidget(self.shell)
        shell=QVBoxLayout(self.shell);shell.setContentsMargins(0,0,0,0);shell.setSpacing(0)
        header=QFrame();self.header=header;header.setObjectName("modalHeader");row=QHBoxLayout(header);row.setContentsMargins(26,22,20,20)
        titles=QVBoxLayout();titles.setSpacing(6)
        titles.addWidget(label(title,"modalTitle",True))
        if description:titles.addWidget(label(description,"small",True))
        row.addLayout(titles,1);row.addWidget(IconButton("close",tr('Закрыть'),self.reject),0,Qt.AlignmentFlag.AlignTop)
        shell.addWidget(header)
        body=QWidget();self.content=body;self.body=QVBoxLayout(body);self.body.setContentsMargins(24,18,24,18);self.body.setSpacing(16);self.body.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroller=None
        if scrollable:
            self.scroller=QScrollArea();self.scroller.setWidgetResizable(True);self.scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.scroller.setWidget(body);shell.addWidget(self.scroller,1)
        else:shell.addWidget(body,1)
        foot=QFrame();self.foot=foot;foot.setObjectName("modalFooter");self.footer=QHBoxLayout(foot);self.footer.setContentsMargins(26,16,26,18);self.footer.setSpacing(10)
        self.footer.addStretch();shell.addWidget(foot)

    def fit_content(self):
        screen=self.screen().availableGeometry()
        parent=self.parentWidget()
        width=min(self.preferred_width,screen.width()-40, parent.width()-40 if parent else self.preferred_width)
        self.resize(max(330,width),self.height());self.content.layout().activate()
        body_height=self.content.heightForWidth(int(width)) if self.content.hasHeightForWidth() else self.content.sizeHint().height()
        header_height=self.header.heightForWidth(int(width)) if self.header.hasHeightForWidth() else self.header.sizeHint().height()
        natural=max(body_height,self.content.minimumSizeHint().height())+header_height+self.foot.sizeHint().height()+2
        height=min(natural,screen.height()-48,parent.height()-40 if parent else natural)
        self.resize(max(330,width),max(180,height))
        if parent:self.move(parent.mapToGlobal(parent.rect().center())-self.rect().center())
    def showEvent(self,event):
        super().showEvent(event)
        self.fit_content()
        parent=self.parentWidget()
        if parent is not None and self._dimmer is None:
            host=parent.centralWidget() if hasattr(parent,"centralWidget") else parent
            self._dimmer_host=host;host.installEventFilter(self)
            self._dimmer=QFrame(host);self._dimmer.setObjectName('modalShade')
            self._dimmer.setGeometry(host.rect());self.style_dimmer();self._dimmer.show();self._dimmer.raise_()
        inputs=[w for w in self.content.findChildren(QLineEdit) if w.isVisible() and w.isEnabled()]
        if inputs:inputs[0].setFocus()

    def style_dimmer(self):
        host=self._dimmer_host.window()
        radius=0 if host.isMaximized() or host.isFullScreen() else 22
        self._dimmer.setStyleSheet(f"QFrame#modalShade {{background:rgba(0,0,0,150);border-radius:{radius}px;}}")

    def eventFilter(self,obj,event):
        if obj is self._dimmer_host and event.type()==QEvent.Type.Resize and self._dimmer is not None:
            self._dimmer.setGeometry(obj.rect());self.style_dimmer()
        return super().eventFilter(obj,event)

    def done(self,result):
        if self._dimmer_host is not None:self._dimmer_host.removeEventFilter(self);self._dimmer_host=None
        if self._dimmer is not None:
            self._dimmer.hide();self._dimmer.deleteLater();self._dimmer=None
        super().done(result)
        from shiboken6 import isValid
        target=self._return_focus
        if target is not None and isValid(target) and target.isVisible() and target.isEnabled():
            target.window().activateWindow();target.setFocus(Qt.FocusReason.OtherFocusReason)


class MessageBox:
    """Local notices use the same modal, focus and safe cancellation contracts."""
    StandardButton=NativeMessageBox.StandardButton
    @staticmethod
    def warning(parent,title,message):
        dialog=Modal(parent,title,tr('УВЕДОМЛЕНИЕ'),width=500)
        dialog.body.addWidget(label(message,"muted",True));dialog.footer.addWidget(button(tr('Понятно'),dialog.accept,"primary"))
        dialog.exec();dialog.deleteLater()
        return MessageBox.StandardButton.Ok
    @staticmethod
    def question(parent,title,message,buttons=None,default=None):
        dialog=Modal(parent,title,tr('ПОДТВЕРЖДЕНИЕ'),width=460,scrollable=False)
        dialog.body.setContentsMargins(24,4,24,20)
        dialog.body.addWidget(label(message,"muted",True))
        cancel=button(tr('Отмена'),dialog.reject);cancel.setDefault(True)
        dialog.footer.addWidget(cancel);dialog.footer.addWidget(button(tr('Удалить'),dialog.accept,"danger","trash"))
        QTimer.singleShot(0,cancel.setFocus)
        accepted=dialog.exec()==QDialog.DialogCode.Accepted;dialog.deleteLater()
        return MessageBox.StandardButton.Yes if accepted else MessageBox.StandardButton.No


class Countdown(QWidget):
    def __init__(self,size=42):
        super().__init__();self.setFixedSize(size,size);self.seconds=0;self.period=30
    def set_time(self,seconds,period):self.seconds=seconds;self.period=period;self.update()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box=QRectF(3,3,self.width()-6,self.height()-6)
        p.setPen(QPen(color("progress",35),3));p.drawEllipse(box)
        pen=QPen(color("progress"),3);pen.setCapStyle(Qt.PenCapStyle.RoundCap);p.setPen(pen)
        p.drawArc(box,90*16,-int(self.seconds/self.period*360*16))
        p.setPen(color("text"));p.setFont(font("countdown"))
        p.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,str(math.ceil(self.seconds)));p.end()


class Avatar(QLabel):
    def __init__(self,text,size=40):
        super().__init__();self.setFixedSize(size,size);self.setAlignment(Qt.AlignmentFlag.AlignCenter);self.setObjectName("avatar");self.bind(text)
    def bind(self,text):
        palettes=[("#3a485b","#bfd3ec"),("#403b54","#c9bce8"),("#2d4945","#abd7cb"),("#454651","#d5d1e2")]
        self.bg,self.fg=palettes[hashlib.sha256(text.encode()).digest()[0]%len(palettes)]
        self.setText(text[:1].upper());self.update()
    def paintEvent(self,event):
        from PySide6.QtGui import QLinearGradient
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        face=QLinearGradient(0,0,self.width(),self.height());face.setColorAt(0,QColor(self.bg).lighter(120));face.setColorAt(1,QColor(self.bg).darker(110))
        p.setBrush(face);p.setPen(QPen(color("text",35),1));p.drawRoundedRect(QRectF(self.rect()).adjusted(1,1,-1,-1),self.width()/3.8,self.height()/3.8)
        p.setPen(QColor(self.fg));p.setFont(font("avatar",self.width()//2))
        p.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,self.text());p.end()


class ElidedLabel(QLabel):
    def __init__(self,text="",role=None):
        super().__init__();self.full_text="";self.setTextFormat(Qt.TextFormat.PlainText)
        if role:self.setObjectName(role)
        self.setMinimumWidth(0);self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred);self.setText(text)
    def setText(self,text):
        self.full_text=text
        visible=self.fontMetrics().elidedText(text,Qt.TextElideMode.ElideRight,max(1,self.width()))
        self.setToolTip(text if visible!=text else "");super().setText(visible)
    def resizeEvent(self,event):super().resizeEvent(event);self.setText(self.full_text)


class CopyLabel(QLabel):
    clicked=Signal()
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            self.clicked.emit();event.accept()
        else:super().mousePressEvent(event)


class AccountRow(GlassRow):
    def __init__(self,window,entry):
        # Preserve QWidget.window(): the focus painter calls that Qt method.
        super().__init__();self.host=window;self.entry=entry;self.copied_until=0
        self.setObjectName("accountRow");self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._press_pos=None;self._drag_started=False
        self.row=QHBoxLayout(self);self.row.setContentsMargins(18,14,14,14);self.row.setSpacing(18)
        self.selector=CheckBox();self.selector.setFixedWidth(24);self.selector.setAccessibleName(tr('Выбрать запись'))
        self.selector.clicked.connect(lambda:self.host.select_entry(self.entry.id) if self.entry else None);self.selector.hide();self.row.addWidget(self.selector)
        self.avatar=Avatar(entry.issuer or entry.account,52);self.row.addWidget(self.avatar)
        text=QVBoxLayout();text.setSpacing(5);text.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.title=ElidedLabel(entry.issuer or entry.account,"service")
        self.account=ElidedLabel(entry.account,"muted")
        # A visible unparented label becomes a native window during each rebuild.
        if not (entry.issuer and entry.account and entry.issuer!=entry.account):
            self.account.hide()
        self.group=ElidedLabel(entry.group or tr('Без группы'),"small")
        group_row=QHBoxLayout();group_row.setSpacing(6);group_icon=label()
        group_icon.setPixmap(outline_icon("folder",TOKENS["muted"],13).pixmap(13,13));group_icon.setFixedWidth(14)
        group_row.addWidget(group_icon);group_row.addWidget(self.group,1)
        text.addWidget(self.title);text.addWidget(self.account);text.addLayout(group_row);self.row.addLayout(text,1)
        self.otp=QWidget();otp=QVBoxLayout(self.otp);otp.setContentsMargins(0,0,0,0);otp.setSpacing(10)
        numbers=QHBoxLayout();numbers.setSpacing(12)
        self.code=CopyLabel();self.code.setTextFormat(Qt.TextFormat.PlainText);self.code.setObjectName("code")
        self.code.setToolTip(tr('Скопировать код'));self.code.setAccessibleName(tr('Код: нажмите, чтобы скопировать'))
        self.code.setCursor(Qt.CursorShape.PointingHandCursor);self.code.clicked.connect(self.copy_current);numbers.addWidget(self.code,1)
        self.remaining=label("","small");self.remaining.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter);numbers.addWidget(self.remaining)
        otp.addLayout(numbers)
        self.progress=QProgressBar();self.progress.setFixedHeight(4);self.progress.setRange(0,entry.period*100);self.progress.setTextVisible(False);otp.addWidget(self.progress)
        self.row.addWidget(self.otp)
        self.copy=IconButton("copy",tr('Скопировать код'),self.copy_current,38);self.copy.setObjectName("copyButton");self.row.addWidget(self.copy)
        self.favorite=IconButton("star",tr('В избранное'),self.toggle_favorite,38);self.favorite.setObjectName("favoriteButton");self.row.addWidget(self.favorite);self.update_favorite()
        self.more=IconButton("more",tr('Действия с записью'),self.menu,28);self.row.addWidget(self.more)
        self.configure(window.prefs.dense,window.list_pane.width())
        self.tick(__import__("time").time())
    def configure(self,dense,width):
        narrow=width<760
        self.setFixedHeight(82 if dense else 98)
        avatar_size=32 if narrow else 38 if dense else 54;self.avatar.setFixedSize(avatar_size,avatar_size)
        if self.entry:self.avatar.bind(self.entry.issuer or self.entry.account)
        self.row.setSpacing(6 if narrow else 14);self.row.setContentsMargins(10 if narrow else 18,10,10,10)
        for control in (self.copy,self.favorite):control.setFixedSize(32 if narrow else 38,32 if narrow else 38)
        self.code.setStyleSheet(css("code"));self.code.setFont(font("code"))
        sample="0000 0000" if self.entry and self.entry.digits==8 else "000 000"
        self.code.ensurePolished();code_width=self.code.fontMetrics().horizontalAdvance(sample)+2
        self.code.setMinimumWidth(code_width)
        self.remaining.ensurePolished()
        timer_width=self.remaining.fontMetrics().horizontalAdvance(tr('{0} с','8'*len(str(self.entry.period))))+2
        self.otp_width=max(code_width+max(42,12+timer_width),min(340,int(width*.32)))
        self.title.setStyleSheet(css("service"))
        self.account.setStyleSheet(css("secondary")+f'color:{TOKENS["muted"]};')
        self.update_favorite()
        self.show_avatar=width>=560
        self.avatar.setVisible(self.show_avatar and not (self.host.selection_mode and narrow))
    def set_bulk_state(self,enabled,checked):
        self.selector.setVisible(enabled);self.selector.blockSignals(True);self.selector.setChecked(checked);self.selector.blockSignals(False)
        self.favorite.setVisible(not enabled);self.more.setVisible(not enabled)
        self.avatar.setVisible(self.show_avatar and not (enabled and self.host.list_pane.width()<760))
        if bool(self.property("bulk"))!=enabled:
            self.code.setToolTip(tr('Выбрать запись') if enabled else tr('Скопировать код'))
            self.code.setAccessibleName(tr('Выбрать запись') if enabled else tr('Код: нажмите, чтобы скопировать'))
            self.setProperty("bulk",enabled)
            self.update()
        self.copy.setVisible(not enabled)
        self.set_selected(checked if enabled else bool(self.entry and self.entry.id==self.host.selected_id))
    def update_favorite(self):
        active=self.entry is not None and self.entry.id in self.host.prefs.favorites
        self.favorite.setIcon(outline_icon("starFilled" if active else "star",TOKENS["focus"] if active else TOKENS["muted"]))
        self.favorite.setToolTip(tr('Убрать из избранного') if active else tr('В избранное'));self.favorite.setAccessibleName(self.favorite.toolTip())
        self.favorite.setProperty("favorite",active)
    def toggle_favorite(self):
        if self.entry is not None and self.host.vault.unlocked:self.host.toggle_favorite(self.entry)
    def copy_current(self):
        if self.entry is not None and self.host.vault.unlocked:
            if self.host.selection_mode:self.host.select_entry(self.entry.id)
            else:self.host.copy_code(self.entry)
    def mark_copied(self):
        self.copied_until=__import__("time").monotonic()+2
        self.copy.setIcon(outline_icon("check",TOKENS["success"]));self.copy.setToolTip(tr('Скопировано'))
        self.group.setText(tr('Скопировано'));self.group.setStyleSheet(css("small")+f'color:{TOKENS["success"]};')
        self.setProperty("copied",True);self.update()
    def set_selected(self,value):
        if bool(self.property('selected'))==bool(value):return
        self.setProperty('selected',bool(value));self.update()
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self.entry:
            self._press_pos=event.position().toPoint();self._drag_started=False
            self.host.select_entry(self.entry.id,event.modifiers())
        super().mousePressEvent(event)
    def mouseMoveEvent(self,event):
        if self.entry and self._press_pos is not None and not self._drag_started and event.buttons() & Qt.MouseButton.LeftButton and not self.host.selection_mode:
            if (event.position().toPoint()-self._press_pos).manhattanLength()>=QApplication.startDragDistance():
                self._drag_started=True;self.host.start_entry_drag(self.entry.id,self);self._press_pos=None;return
        super().mouseMoveEvent(event)
    def mouseReleaseEvent(self,event):
        self._press_pos=None;super().mouseReleaseEvent(event)
    def mouseDoubleClickEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self.entry and not self.host.selection_mode:
            self.host.open_details(self.entry.id);event.accept()
        else:super().mouseDoubleClickEvent(event)
    def keyPressEvent(self,event):
        if event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter,Qt.Key.Key_Space):self.copy_current();event.accept()
        elif event.key()==Qt.Key.Key_Down:self.host.move_selection(1);event.accept()
        elif event.key()==Qt.Key.Key_Up:self.host.move_selection(-1);event.accept()
        elif event.key()==Qt.Key.Key_Escape:self.host.escape_main();event.accept()
        else:super().keyPressEvent(event)
    def menu(self):
        if self.entry and self.host.vault.unlocked and not self.host.selection_mode:self.host.entry_menu(self.entry,self.more)
    def contextMenuEvent(self,event):self.menu()
    def tick(self,now):
        if self.entry is None:return
        raw=self.entry.code(now);middle=len(raw)//2;display=raw[:middle]+" "+raw[middle:]
        if self.code.text()!=display:self.code.setText(display)
        left=self.entry.period-now%self.entry.period;self.remaining.setText(tr('{0} с', math.ceil(left)));self.progress.setValue(round(left*100))
        if self.copied_until and __import__("time").monotonic()>=self.copied_until:
            self.copied_until=0;self.copy.setIcon(outline_icon("copy"));self.copy.setToolTip(tr('Скопировать код'))
            self.group.setStyleSheet("");self.group.setText(self.entry.group or tr('Без группы'))
            self.setProperty("copied",False);self.update()
    def clear(self):
        self.code.clear();self.remaining.clear();self.title.setText("");self.account.setText("");self.group.setText("");self.avatar.clear();self.entry=None;self.copied_until=0


class DetailPane(QFrame):
    def __init__(self,window):
        super().__init__(window);self.host=window;self.entry=None;self.setObjectName("detailPane");self.setMinimumWidth(0)
        self.inner=QVBoxLayout(self);self.inner.setContentsMargins(24,18,24,18);self.inner.setSpacing(12)
        identity=QHBoxLayout();identity.setSpacing(14);self.avatar=Avatar("",40);identity.addWidget(self.avatar)
        texts=QVBoxLayout();texts.setSpacing(4);self.title=ElidedLabel("","detailTitle");self.account=ElidedLabel("","muted");texts.addWidget(self.title);texts.addWidget(self.account);identity.addLayout(texts,1)
        self.inner.addLayout(identity)
        self.code_block=QWidget();code_row=QHBoxLayout(self.code_block);code_row.setContentsMargins(0,0,0,0)
        self.code=label("","largeCode");code_row.addWidget(self.code,1);self.copy=IconButton("copy",tr('Скопировать код'),self.copy_current,38);code_row.addWidget(self.copy);self.inner.addWidget(self.code_block)
        self.time_block=QWidget();timer=QHBoxLayout(self.time_block);timer.setContentsMargins(0,0,0,0);timer.setSpacing(10)
        self.countdown=Countdown(30);timer.addWidget(self.countdown);timertext=QVBoxLayout();timertext.setSpacing(2);self.remaining=label();self.period_text=label("","small");timertext.addWidget(self.remaining);timertext.addWidget(self.period_text);timer.addLayout(timertext,1);self.inner.addWidget(self.time_block)
        rule=QFrame();rule.setObjectName("rule");rule.setFixedHeight(1);self.inner.addWidget(rule)
        parameters=QGridLayout();parameters.setHorizontalSpacing(22);parameters.setVerticalSpacing(9);parameters.setColumnStretch(1,1);self.values={}
        for row,(key,title) in enumerate((("group",tr('Группа')),("algorithm",tr('Параметры')))):
            parameters.addWidget(label(title,"small"),row,0);value=ElidedLabel();value.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter);parameters.addWidget(value,row,1);self.values[key]=value
        self.inner.addLayout(parameters)
        actions=QHBoxLayout();actions.setSpacing(10);actions.addWidget(button(tr('Изменить'),self.edit,None,"edit"));actions.addWidget(button(tr('Экспорт QR'),self.export,None,"qr"));actions.addWidget(button(tr('Удалить'),self.delete,"danger","trash"));self.inner.addLayout(actions);self.clear()

    def set_compact(self,compact):
        self.code_block.setVisible(not compact);self.time_block.setVisible(not compact)

    def bind(self,entry):
        self.entry=entry;self.avatar.bind(entry.issuer or entry.account);self.title.setText(entry.issuer or entry.account);self.account.setText(entry.account)
        for key,value in {"group":entry.group or tr('Без группы'),"algorithm":tr('{0} · {1} цифр · {2} с', entry.algorithm, entry.digits, entry.period)}.items():self.values[key].setText(value)
        self.account.setVisible(bool(entry.issuer and entry.account and entry.issuer!=entry.account))
        self.period_text.setText(tr('Автообновление каждые {0} с', entry.period));self.adjust_code_font();self.tick(__import__("time").time())
    def adjust_code_font(self):
        self.code.setStyleSheet(css("code"));self.code.setFont(font("code"))
    def resizeEvent(self,event):super().resizeEvent(event);self.adjust_code_font()
    def tick(self,now):
        if self.entry is None:return
        raw=self.entry.code(now);middle=len(raw)//2;value=raw[:middle]+" "+raw[middle:]
        if value!=self.code.text():self.code.setText(value)
        left=self.entry.period-now%self.entry.period;self.countdown.set_time(left,self.entry.period);self.remaining.setText(tr('Новый код через {0} с', math.ceil(left)))
    def copy_current(self):
        if self.entry is not None and self.host.vault.unlocked:self.host.copy_code(self.entry)
    def edit(self):
        if self.entry is not None and self.host.vault.unlocked:self.host.edit_entry(self.entry)
    def export(self):
        if self.entry is not None and self.host.vault.unlocked:self.host.export_entry(self.entry)
    def delete(self):
        if self.entry is not None and self.host.vault.unlocked:self.host.delete_entry(self.entry)
    def menu(self):
        if self.entry is not None and self.host.vault.unlocked:self.host.entry_menu(self.entry,self)
    def clear(self):
        self.entry=None;self.code.clear();self.title.setText("");self.account.setText("");self.avatar.clear();self.remaining.clear();self.period_text.clear();self.countdown.set_time(0,30)
        for value in self.values.values():value.setText("")


class GroupDelegate(QStyledItemDelegate):
    def sizeHint(self,option,index):return QSize(180,34 if self.parent().property("compact") else 42)
    def paint(self,painter,option,index):
        p=painter;p.save();box=QRectF(option.rect).adjusted(0,2,0,-2)
        kind=index.data(Qt.ItemDataRole.UserRole+2)
        if kind=="heading":
            p.setPen(QColor(TOKENS["dim"]));p.setFont(font("eyebrow"))
            p.drawText(option.rect.adjusted(12,5,0,0),Qt.AlignmentFlag.AlignVCenter,tr('ГРУППЫ'));p.restore();return
        if option.state & QStyle.StateFlag.State_Selected:
            surface(p,box,13,"regular",selected=True,focus=keyboard_focus(self.parent()))
        elif (option.state & QStyle.StateFlag.State_MouseOver and
              option.rect.contains(self.parent().viewport().mapFromGlobal(QCursor.pos()))):
            surface(p,box,13,"quiet",hover=True)
        icon=outline_icon({"all":"grid","favorites":"star","recent":"clock"}.get(kind,"folder"))
        icon.paint(p,option.rect.x()+12,option.rect.center().y()-8,16,16)
        title=index.data(Qt.ItemDataRole.DisplayRole) or "";count=index.data(Qt.ItemDataRole.UserRole+1)
        p.setPen(color("text"));p.setFont(font("navigation"))
        badge_width=max(23,p.fontMetrics().horizontalAdvance(str(count))+10)
        text_rect=option.rect.adjusted(40,0,-badge_width-15,0)
        text=p.fontMetrics().elidedText(title,Qt.TextElideMode.ElideRight,max(10,text_rect.width()))
        p.drawText(text_rect,Qt.AlignmentFlag.AlignVCenter,text)
        if count is not None:
            badge=QRectF(option.rect.right()-7-badge_width,option.rect.center().y()-12,badge_width,24)
            p.setPen(Qt.PenStyle.NoPen);p.setBrush(color("action_bottom",45 if option.state & QStyle.StateFlag.State_Selected else 22));p.drawRoundedRect(badge,8,8)
            p.setPen(color("text" if option.state & QStyle.StateFlag.State_Selected else "muted"));p.drawText(badge,Qt.AlignmentFlag.AlignCenter,str(count))
        p.restore()

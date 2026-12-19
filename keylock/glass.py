"""Qt Custom Widgets material integration. Background sampling is decorative-only."""
from __future__ import annotations
import math
from PySide6.QtCore import Qt,QRectF,QPointF,QPoint,QRect,QEvent,QTimer,QObject,QVariantAnimation,QEasingCurve
from PySide6.QtGui import QColor,QLinearGradient,QRadialGradient,QConicalGradient,QPainterPath,QPen,QPainter,QImage,QPixmap
from PySide6.QtWidgets import QFrame,QPushButton,QStyle,QStyleOptionButton
from .theme import TOKENS
from .vendor.qcustomglassframe import QCustomGlassFrame, _blur_image


def color(token,alpha=None):
    result=QColor(TOKENS.get(token,token))
    if alpha is not None:result.setAlpha(alpha)
    return result


def keyboard_focus(widget):
    return widget.hasFocus() and widget.window().testAttribute(Qt.WidgetAttribute.WA_KeyboardFocusChange)


def surface(painter,rect,radius=16,material="regular",hover=False,pressed=False,
            selected=False,enabled=True,focus=False):
    """Premium Dark Glass tokens shared by every small control and state."""
    r=QRectF(rect).adjusted(.7,.7,-.7,-.7)
    if r.isEmpty():return
    painter.save();painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    shape=QPainterPath();shape.addRoundedRect(r,radius,radius)
    quiet=material=="quiet"
    if quiet and not (hover or pressed or selected or focus):painter.restore();return
    amount=float(hover)
    if material=="action":
        # A deeper blue keeps white labels legible even at the light end.
        fill=QLinearGradient(r.topLeft(),r.bottomRight())
        for stop,token in ((0,"button_start"),(1,"button_end")):
            ink=color(token)
            fill.setColorAt(stop,ink.darker(115) if pressed else ink.lighter(round(100+amount*6)))
    elif material=="primary":
        fill=QLinearGradient(r.topLeft(),r.bottomRight())
        fill.setColorAt(0,color("action").lighter(110 if amount else 100));fill.setColorAt(1,color("action_bottom").lighter(110 if amount else 100))
        if pressed:
            fill.setColorAt(0,color("action").darker(115));fill.setColorAt(1,color("action_bottom").darker(115))
    elif material=="input":fill=QColor(9,15,29,175 if enabled else 75)
    elif material=="danger":fill=color("danger",44 if hover else 27)
    elif material=="popup":fill=QColor(17,27,48)
    elif selected:
        fill=QLinearGradient(r.topLeft(),r.bottomRight());fill.setColorAt(0,QColor(60,86,130,72));fill.setColorAt(.5,QColor(34,48,72,60));fill.setColorAt(1,QColor(44,68,108,82))
    elif material=="row":fill=QColor(15,21,32,110+round(amount*20))
    else:fill=QColor(150,170,205,round(13+amount*12) if not quiet else round(amount*15))
    if not enabled:fill=QColor(110,145,200,10)
    painter.fillPath(shape,fill)
    if material=="input":
        painter.setPen(QPen(color("focus",230) if focus else color("muted",70 if enabled else 25),1.4 if focus else 1));painter.drawPath(shape)
    else:
        rim=QLinearGradient(r.topLeft(),r.bottomRight())
        strength=(.22 if material=="row" and not selected and not hover else .45 if quiet else 1) if enabled else .3
        for stop,alpha in ((0,180 if selected or material=="primary" else 60),(.35,65 if selected else 23),(.7,35 if selected else 20),(1,180 if selected else 60)):
            rim.setColorAt(stop,color("danger",round(alpha*strength)) if material=="danger" else QColor(150,190,255,round(alpha*strength)))
        painter.setPen(QPen(color("focus",230) if focus else rim,1.4 if focus else 1));painter.setBrush(Qt.BrushStyle.NoBrush);painter.drawPath(shape)
        if material=="primary":
            sheen=QRadialGradient(QPointF(r.left()+r.width()*.16,r.top()),max(40,r.width()*.7))
            sheen.setColorAt(0,QColor(105,197,255,65 if selected else 40));sheen.setColorAt(.5,QColor(80,145,255,14));sheen.setColorAt(1,QColor(80,145,255,0));painter.fillPath(shape,sheen)
    painter.restore()


def reduced_motion():
    import os,sys,ctypes
    if os.environ.get("KEYLOCK_REDUCED_MOTION")=="1":return True
    if sys.platform=="win32":
        enabled=ctypes.c_int(1)
        if ctypes.windll.user32.SystemParametersInfoW(0x1042,0,ctypes.byref(enabled),0):return not enabled.value
    return False


class HoverMotion(QObject):
    """Finite 150ms transitions; no background animation timer or layout movement."""
    def __init__(self,widget):
        super().__init__(widget);self.widget=widget;widget._hover_amount=0.
        self.animation=QVariantAnimation(self);self.animation.setDuration(TOKENS["motion_ms"])
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.valueChanged.connect(self.changed);widget.installEventFilter(self)
    def changed(self,value):self.widget._hover_amount=float(value);self.widget.update()
    def eventFilter(self,obj,event):
        if event.type() in (QEvent.Type.Enter,QEvent.Type.Leave):
            target=1. if event.type()==QEvent.Type.Enter else 0.
            self.animation.stop()
            if reduced_motion():self.changed(target)
            else:
                self.animation.setStartValue(obj._hover_amount);self.animation.setEndValue(target);self.animation.start()
        return False


class AmbientBackdrop(QFrame):
    """Owned, non-sensitive scene; never contains account widgets or their pixels."""
    def __init__(self,parent=None):
        super().__init__(parent);self.unlocked=False;self.sidebar_width=250;self.squared=False;self._snapshot_key=None;self._snapshot=None
        self._scene_key=None;self._scene=None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setObjectName("ambientBackdrop")
    def configure(self,unlocked,sidebar_width,squared=False):
        if (self.unlocked,self.sidebar_width,self.squared)!=(unlocked,sidebar_width,squared):
            self.unlocked=unlocked;self.sidebar_width=sidebar_width;self.squared=squared;self.update()
    def snapshot(self,dpr):
        key=(self.width(),self.height(),round(dpr,3),self.unlocked,self.sidebar_width,self.squared)
        if key!=self._snapshot_key:
            image=QImage(round(self.width()*dpr),round(self.height()*dpr),QImage.Format.Format_ARGB32_Premultiplied)
            image.setDevicePixelRatio(dpr);image.fill(0)
            painter=QPainter(image)
            try:self.render(painter,QPoint())
            finally:painter.end()
            image.setDevicePixelRatio(1)
            self._snapshot=image;self._snapshot_key=key
        return self._snapshot
    def paintEvent(self,event):
        key=(self.width(),self.height(),self.devicePixelRatioF(),self.unlocked,self.sidebar_width,self.squared)
        if self._scene_key!=key:
            dpr=self.devicePixelRatioF();image=QPixmap(max(1,round(self.width()*dpr)),max(1,round(self.height()*dpr)))
            image.setDevicePixelRatio(dpr);image.fill(Qt.GlobalColor.transparent)
            painter=QPainter(image);self._paint_scene(painter);painter.end();self._scene=image;self._scene_key=key
        p=QPainter(self);p.drawPixmap(0,0,self._scene);p.end()
    def _paint_scene(self,p):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        def scene():
            gradient=QLinearGradient(0,0,self.width(),self.height())
            gradient.setColorAt(0,QColor("#101a2e" if self.unlocked else "#151d2b"));gradient.setColorAt(.5,color("canvas"));gradient.setColorAt(1,QColor("#0c1527" if self.unlocked else "#10141d"))
            p.fillRect(self.rect(),gradient)
            for x,y,r,alpha in ((.12,.02,.56,42),(.98,.30,.42,30),(.48,1.06,.52,26)):
                glow=QRadialGradient(QPointF(self.width()*x,self.height()*y),self.width()*r)
                if not self.unlocked:alpha=round(alpha*.55)
                glow.setColorAt(0,QColor(51,107,220,alpha));glow.setColorAt(.4,QColor(38,77,160,alpha//3));glow.setColorAt(1,QColor(20,45,95,0));p.fillRect(self.rect(),glow)
            # Soft static arcs, drawn from broad faint light to a delicate inner edge.
            for mirror in (False,True):
                path=QPainterPath();path.moveTo(-self.width()*.2,self.height()*(.15 if mirror else .82))
                path.cubicTo(self.width()*.30,self.height()*(1.15 if mirror else .25),self.width()*.76,self.height()*(1.05 if mirror else .2),self.width()*1.15,self.height()*(.15 if mirror else .88))
                for width,alpha in ((110,2),(64,3),(32,4),(14,5),(4,6),(1,10)):
                    p.setPen(QPen(QColor(92,148,255,alpha),width));p.drawPath(path)
        # The app scene is opaque: other desktop windows never show through navigation.
        scene()
        if not self.squared:
            # Antialiased alpha cutout in the cached scene. A region mask
            # would quantize these corners to whole logical pixels.
            outside=QPainterPath();outside.addRect(QRectF(self.rect()).adjusted(-1,-1,1,1))
            outside.addRoundedRect(QRectF(self.rect()),22,22)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
            p.fillPath(outside,Qt.GlobalColor.black)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)


def owned_backdrop(widget):
    from shiboken6 import isValid
    current=widget
    seen=set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        source=getattr(current,"ambient_backdrop",None)
        if source is not None and isValid(source) and isinstance(source,AmbientBackdrop):return source
        current=current.parentWidget()
    return None


class GlassPanel(QCustomGlassFrame):
    """The upstream glass container with an explicit non-sensitive source policy."""
    def __init__(self,material="regular",radius=22,parent=None):
        super().__init__(parent);self.material=material;self.radius=radius
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setProperty("cornerRadius",radius);self.setProperty("noiseOpacity",.015)
        # One outline per panel. The sidebar and dialogs use a gradient rim
        # below, all other surfaces use the glass renderer's hairline.
        self.setProperty("liquidEdge",False)
        self.setProperty("borderWidth",0. if material in ("sidebar","frosted") else 1.)
        self.setProperty("borderColor",QColor(150,190,255,65 if material!="main" else 34))
        self.setProperty("blurRadius",40 if material in ("sidebar","frosted","popup") else 28)
        self.setProperty("downsample",3);self.setProperty("liveBackdrop",False)
        alpha={"sidebar":218,"main":118,"frosted":185,"popup":225}.get(material,150)
        self.setProperty("tintColor",QColor(18,24,36,alpha))
        self.refresh_count=0
        self._material_cache=None;self._material_key=None;self.material_paint_count=0
    def sizeHint(self):return QFrame.sizeHint(self)
    def _schedule_refresh(self):
        # The callback must die with this panel during language/layout rebuilds.
        if getattr(self,'_refresh_queued',False):return
        self._refresh_queued=True
        if not hasattr(self,'_refresh_timer'):
            self._refresh_timer=QTimer(self);self._refresh_timer.setSingleShot(True)
            self._refresh_timer.timeout.connect(self.refreshBackdrop)
        self._refresh_timer.start(0)
    def _resolve_source(self):
        # Never fall back to window.render(): it could cache secrets behind a dialog.
        return owned_backdrop(self)
    def _watch_source(self,source):
        # Only geometry changes affect this static scene. A normal repaint is not
        # a reason to blur again, particularly on each TOTP tick.
        previous=getattr(self,"_watched_source",None)
        if previous is source:return
        if previous is not None:
            from shiboken6 import isValid
            if isValid(previous):previous.removeEventFilter(self)
        self._watched_source=source
        self.setBackdropWidget(source)
        if source is not None:source.installEventFilter(self)
    def eventFilter(self,obj,event):
        if obj is getattr(self,"_watched_source",None) and event.type() in (QEvent.Type.Resize,QEvent.Type.Move):
            self._schedule_refresh()
        return QFrame.eventFilter(self,obj,event)
    def refreshBackdrop(self):
        if not self.isVisible():
            self._refresh_queued=False;return
        if self._resolve_source() is None:
            self._backdrop_pix=None;self._refresh_queued=False;self.update();return
        source=self._resolve_source();self._watch_source(source)
        self._refresh_queued=False
        if self._grabbing:return
        self._grabbing=True
        try:
            dpr=self.devicePixelRatioF();image=source.snapshot(dpr)
            origin=source.mapFromGlobal(self.mapToGlobal(QPoint()))
            width=round(self.width()*dpr);height=round(self.height()*dpr)
            padding=math.ceil((self._blur_radius*2+6)*dpr)
            region=QRect(round(origin.x()*dpr)-padding,round(origin.y()*dpr)-padding,width+padding*2,height+padding*2)
            clipped=region.intersected(image.rect())
            if clipped.isEmpty():self._backdrop_pix=None;return
            base=QImage(region.size(),QImage.Format.Format_ARGB32_Premultiplied)
            base.fill(image.pixelColor(clipped.center()))
            painter=QPainter(base);painter.drawImage(clipped.topLeft()-region.topLeft(),image.copy(clipped));painter.end()
            # Blur outside the visible panel too, then crop. The upstream edge
            # otherwise fades to transparent black, creating dark rectangular bands.
            ds=max(1,self._downsample)
            small=base.scaled(max(1,base.width()//ds),max(1,base.height()//ds),Qt.AspectRatioMode.IgnoreAspectRatio,Qt.TransformationMode.SmoothTransformation)
            blurred=_blur_image(small,self._blur_radius*dpr/ds).scaled(base.size(),Qt.AspectRatioMode.IgnoreAspectRatio,Qt.TransformationMode.SmoothTransformation)
            result=blurred.copy(padding,padding,width,height);result.setDevicePixelRatio(dpr)
            self._backdrop_pix=QPixmap.fromImage(result);self.refresh_count+=1;self.update()
        finally:self._grabbing=False
    def paintEvent(self,event):
        if self._backdrop_pix is None:
            painter=QPainter(self)
            surface(painter,self.rect(),self.radius,"popup" if self.material in ("frosted","popup") else "regular")
            painter.end()
        else:
            # Child code/progress repaints must not rebuild the full material stack.
            dpr=self.devicePixelRatioF()
            key=(self._backdrop_pix.cacheKey(),self.width(),self.height(),dpr,
                 self._tint.rgba(),self._brightness,self._noise_opacity,self._radius,
                 self._border_color.rgba(),self._border_width,self._liquid_edge,self._edge_intensity)
            if key!=self._material_key:
                cached=QPixmap(max(1,round(self.width()*dpr)),max(1,round(self.height()*dpr)))
                cached.setDevicePixelRatio(dpr);cached.fill(Qt.GlobalColor.transparent)
                self.paintMaterial(cached)
                if self.material in ("sidebar","frosted"):
                    painter=QPainter(cached);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                    shape=QPainterPath();shape.addRoundedRect(QRectF(self.rect()).adjusted(.5,.5,-.5,-.5),self.radius-.5,self.radius-.5)
                    for x,y,alpha in ((0,0,14 if self.material=="sidebar" else 30),(1,1,8 if self.material=="sidebar" else 22)):
                        glint=QRadialGradient(QPointF(self.width()*x,self.height()*y),max(self.width(),self.height())*.7)
                        glint.setColorAt(0,QColor(100,168,255,alpha));glint.setColorAt(.5,QColor(80,130,220,alpha//5));glint.setColorAt(1,QColor(80,130,220,0));painter.fillPath(shape,glint)
                    rim=QLinearGradient(0,0,self.width(),self.height());rim.setColorAt(0,QColor(155,207,255,105));rim.setColorAt(.3,QColor(135,170,220,24));rim.setColorAt(.7,QColor(135,170,220,24));rim.setColorAt(1,QColor(118,180,255,70))
                    painter.setPen(QPen(rim,1));painter.setBrush(Qt.BrushStyle.NoBrush);painter.drawPath(shape);painter.end()
                self._material_cache=cached;self._material_key=key;self.material_paint_count+=1
            painter=QPainter(self);painter.drawPixmap(0,0,self._material_cache);painter.end()
    def clear_backdrop(self):
        self._live_timer.stop();self._backdrop_pix=None;self._noise_pm=None
        if hasattr(self,'_refresh_timer'):self._refresh_timer.stop()
        self._material_cache=None;self._material_key=None
        self._refresh_queued=False


class GlassCanvas(GlassPanel):
    def __init__(self,parent=None):super().__init__("main",24,parent)


class GlassRow(QFrame):
    """Reading rows stay calm; glass is a navigation/material layer, not a tile effect."""
    def __init__(self,parent=None):
        super().__init__(parent);self.setAttribute(Qt.WidgetAttribute.WA_Hover);self._motion=HoverMotion(self)
    def event(self,event):
        if event.type() in (QEvent.Type.Enter,QEvent.Type.Leave,QEvent.Type.FocusIn,QEvent.Type.FocusOut):self.update()
        return super().event(event)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        try:
            active=bool(self.property("selected") or (self.property("copied") and not self.property("bulk")))
            surface(p,self.rect(),15,"row",hover=self._hover_amount,selected=active,focus=keyboard_focus(self))
        finally:p.end()


class GlassButton(QPushButton):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.setAttribute(Qt.WidgetAttribute.WA_Hover);self._motion=HoverMotion(self)
    def sizeHint(self):
        size=super().sizeHint()
        if self.text() and (self.objectName()=="quiet" or not self.icon().isNull()):
            size.setWidth(max(size.width(),self.fontMetrics().horizontalAdvance(self.text())+(56 if self.objectName()=="quiet" else 58)))
        return size
    def event(self,event):
        if event.type() in (QEvent.Type.Enter,QEvent.Type.Leave,QEvent.Type.FocusIn,QEvent.Type.FocusOut):self.update()
        if event.type()==QEvent.Type.EnabledChange and self.graphicsEffect() is not None:self.graphicsEffect().setEnabled(self.isEnabled())
        return super().event(event)
    def paintEvent(self,event):
        p=QPainter(self);option=QStyleOptionButton();self.initStyleOption(option)
        role=self.objectName();primary=role=="primary"
        material="action" if primary else "danger" if role=="danger" else "quiet" if role in ("quiet","iconButton","favoriteButton","copyButton") else "regular"
        radius=12 if role in ("quiet","iconButton","copyButton","favoriteButton") else 14
        surface(p,self.rect(),min(radius,self.height()/2),material,hover=self._hover_amount,pressed=self.isDown(),
                selected=self.isChecked(),enabled=self.isEnabled(),focus=keyboard_focus(self))
        ink=color("disabled" if not self.isEnabled() else "on_action" if primary else "danger" if role=="danger" else "text")
        option.palette.setColor(option.palette.ColorRole.ButtonText,ink)
        if role=="quiet":
            if not self.icon().isNull():self.icon().paint(p,14,(self.height()-18)//2,18,18)
            p.setPen(ink);p.setFont(self.font());left=42 if not self.icon().isNull() else 14
            text=self.fontMetrics().elidedText(self.text(),Qt.TextElideMode.ElideRight,max(0,self.width()-left-14))
            p.drawText(self.rect().adjusted(left,0,-14,0),Qt.AlignmentFlag.AlignVCenter,text)
        elif self.text() and not self.icon().isNull():
            text=self.fontMetrics().elidedText(self.text(),Qt.TextElideMode.ElideRight,max(0,self.width()-58))
            width=self.fontMetrics().horizontalAdvance(text)+26;x=(self.width()-width)//2
            self.icon().paint(p,x,(self.height()-18)//2,18,18)
            p.setPen(ink);p.setFont(self.font());p.drawText(self.rect().adjusted(x+26,0,-12,0),Qt.AlignmentFlag.AlignVCenter,text)
        else:self.style().drawControl(QStyle.ControlElement.CE_PushButtonLabel,option,p,self)
        p.end()

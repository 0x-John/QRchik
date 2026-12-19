"""Presentation ordering and private, same-window drag/drop. No secret payloads."""
import json
from PySide6.QtCore import Qt,QTimer,QPoint,QCollator,QLocale
from PySide6.QtGui import QPainter,QPen,QColor
from PySide6.QtWidgets import QWidget
from .i18n import get_language
from .theme import TOKENS

ENTRY_MIME='application/x-keylock-entry'

def sorted_entries(entries,all_entries,mode,prefs):
    positions={entry.id:i for i,entry in enumerate(all_entries)}
    if mode in ('newest','oldest'):
        return sorted(entries,key=lambda e:positions[e.id],reverse=mode=='newest')
    if mode=='manual':
        order=list(dict.fromkeys([*prefs.order,*positions]));rank={entry_id:i for i,entry_id in enumerate(order)}
        return sorted(entries,key=lambda e:rank[e.id])
    if mode=='used':return sorted(entries,key=lambda e:-prefs.recent.get(e.id,0))
    collator=QCollator(QLocale('ru_RU' if get_language()=='ru' else 'en_US'))
    collator.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive);collator.setNumericMode(True)
    return sorted(entries,key=lambda e:(collator.sortKey(e.issuer or e.account),collator.sortKey(e.account)),reverse=mode=='name_desc')

def moved_order(all_ids,manual_order,visible_ids,source_id,before_id):
    """Reorder only visible slots; hidden records retain their relative positions."""
    if source_id not in visible_ids or (before_id is not None and before_id not in visible_ids):return None
    if source_id==before_id:return None
    displayed=[i for i in visible_ids if i!=source_id]
    displayed.insert(displayed.index(before_id) if before_id is not None else len(displayed),source_id)
    if displayed==visible_ids:return None
    known=set(all_ids);base=list(dict.fromkeys([i for i in manual_order if i in known]+list(all_ids)))
    visible=set(visible_ids);iterator=iter(displayed)
    return [next(iterator) if i in visible else i for i in base]

class AccountList(QWidget):
    def __init__(self,window):
        super().__init__();self.host=window;self.setAcceptDrops(True)
        self._point=None;self._line=None
        self._auto_scroll=QTimer(self);self._auto_scroll.setInterval(45);self._auto_scroll.timeout.connect(self.scroll_drag)
    def drag_entry(self,mime):
        w=self.host
        if not w.vault.unlocked or w.selection_mode or not mime.hasFormat(ENTRY_MIME):return None
        raw=bytes(mime.data(ENTRY_MIME))
        if len(raw)>512:return None
        try:data=json.loads(raw)
        except (ValueError,UnicodeError):return None
        if not isinstance(data,dict) or data.get('token')!=w.drag_token:return None
        return next((c.entry.id for c in w.cards if c.entry is not None and c.entry.id==data.get('id')),None)
    def insertion(self,point):
        for card in self.host.cards:
            if point.y()<card.y()+card.height()/2:return card.entry.id,card.y()-3
        cards=self.host.cards
        return None,cards[-1].geometry().bottom()+3 if cards else 0
    def dragEnterEvent(self,event):
        if self.drag_entry(event.mimeData()):event.setDropAction(Qt.DropAction.MoveAction);event.accept();self._auto_scroll.start()
        else:event.ignore()
    def dragMoveEvent(self,event):
        if not self.drag_entry(event.mimeData()):self.clear_drag();event.ignore();return
        self._point=event.position().toPoint();_,self._line=self.insertion(self._point);self.update()
        event.setDropAction(Qt.DropAction.MoveAction);event.accept()
    def dragLeaveEvent(self,event):self.clear_drag();event.accept()
    def dropEvent(self,event):
        source=self.drag_entry(event.mimeData());before,_=self.insertion(event.position().toPoint());self.clear_drag()
        if source:
            event.setDropAction(Qt.DropAction.MoveAction);event.accept()
            # Finish the native drag before rebuilding row widgets.
            token=self.host.drag_token
            QTimer.singleShot(0,lambda:self.host.reorder_entry(source,before) if self.host.drag_token==token else None)
        else:event.ignore()
    def clear_drag(self):self._auto_scroll.stop();self._point=None;self._line=None;self.update()
    def scroll_drag(self):
        if self._point is None:return
        viewport=self.host.scroll.viewport();point=self.mapTo(viewport,self._point)
        delta=-22 if point.y()<36 else 22 if point.y()>viewport.height()-36 else 0
        if delta:
            scroll=self.host.scroll.verticalScrollBar();before=scroll.value();scroll.setValue(before+delta)
            self._point+=QPoint(0,scroll.value()-before);_,self._line=self.insertion(self._point);self.update()
    def paintEvent(self,event):
        super().paintEvent(event)
        if self._line is not None:
            painter=QPainter(self);painter.setPen(QPen(QColor(TOKENS['focus']),2));margins=self.layout().contentsMargins()
            painter.drawLine(margins.left()+5,self._line,self.width()-margins.right()-5,self._line);painter.end()

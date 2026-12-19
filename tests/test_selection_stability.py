"""Regression: focused cards must preserve Qt APIs and repaint on every toggle."""
import pytest
from PySide6.QtCore import Qt,QObject,QEvent,QPoint
from PySide6.QtTest import QTest
from keylock.otp import Entry
from keylock.components import DetailPane
from keylock.glass import keyboard_focus
from test_ui import app,window

def seed(window,count=40,dense=True):
    window.vault.save([Entry.make(f'Public Service {i:03}','example.invalid','JBSWY3DPEHPK3PXP') for i in range(count)])
    window.prefs.dense=dense;window.refresh();window.resize(1280,800);window.show();QTest.qWait(40)

class PaintObserver(QObject):
    def __init__(self,parent):super().__init__(parent);self.regions=[]
    def eventFilter(self,obj,event):
        if event.type()==QEvent.Type.Paint:self.regions.append(event.region())
        return False

def test_focused_card_and_detail_preserve_qt_top_level_window_contract(window,app):
    seed(window,5);row=window.cards[0];detail=DetailPane(window)
    # In 1.1.0 an instance field replaced QWidget.window(), crashing the focus painter.
    assert callable(row.window) and row.window() is window
    assert callable(detail.window) and detail.window() is window
    window.set_selection_mode(True);row.setFocus();QTest.qWait(40)
    assert row.hasFocus();keyboard_focus(row)
    assert not row.grab().isNull() and window.vault.unlocked
    detail.deleteLater()

@pytest.mark.parametrize('dense',[False,True])
def test_body_checkbox_labels_and_code_each_toggle_entire_card_once(window,app,dense,monkeypatch):
    monkeypatch.setenv('KEYLOCK_REDUCED_MOTION','1');seed(window,40,dense)
    window.timer.stop();window.set_selection_mode(True);row=window.cards[0];row.setFocus();QTest.qWait(30)
    observer=PaintObserver(row);row.installEventFilter(observer)
    targets=[(row,QPoint(row.width()//2,row.height()//2)),(row.selector,row.selector.rect().center()),
             (row.title,row.title.rect().center()),(row.account,row.account.rect().center()),
             (row.otp,QPoint(4,row.otp.height()-6)),(row.code,row.code.rect().center())]
    for target,point in targets*2:
        before=row.entry.id in window.selected_ids;observer.regions.clear()
        QTest.mouseClick(target,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,point);QTest.qWait(5)
        assert (row.entry.id in window.selected_ids)!=before
        assert row.selector.isChecked()==bool(row.property('selected'))==(not before)
        # Inspect delivered paint damage, without grab() forcing a fresh render.
        far=QPoint(row.width()//2,row.height()//2)
        assert any(region.contains(far) for region in observer.regions),(target,observer.regions)
    assert window.vault.unlocked and not window.isMinimized()

def test_many_mixed_clicks_keep_selection_and_paint_in_sync(window,app,monkeypatch):
    monkeypatch.setenv('KEYLOCK_REDUCED_MOTION','1');seed(window,40);window.prefs.auto_lock_seconds=0
    window.set_selection_mode(True);expected=set()
    for i in range(180):
        row=window.cards[i%6]
        if row.entry.id in expected:expected.remove(row.entry.id)
        else:expected.add(row.entry.id)
        if i%2:QTest.mouseClick(row.selector,Qt.MouseButton.LeftButton)
        else:QTest.mouseClick(row,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,QPoint(row.width()//2,row.height()//2))
        app.processEvents()
        assert window.selected_ids==expected
        assert all(c.selector.isChecked()==bool(c.property('selected'))==(c.entry.id in expected) for c in window.cards)
    QTest.qWait(300)
    assert window.vault.unlocked and window.isVisible() and not window.isMinimized()

@pytest.mark.parametrize('fullscreen',[False,True])
def test_maximized_panels_keep_gutters_without_rounding_outer_window(window,app,fullscreen):
    seed(window,5)
    window.showFullScreen() if fullscreen else window.showMaximized();QTest.qWait(50)
    page=window.sidebar.parentWidget();margins=window.home_layout.contentsMargins()
    assert (margins.left(),margins.right(),margins.bottom())==(16,16,16)
    assert window.sidebar.x()==16
    assert page.width()-window.list_pane.geometry().right()-1==16
    assert page.height()-window.sidebar.geometry().bottom()-1==16
    assert window.list_pane.x()-window.sidebar.geometry().right()-1==14
    assert window.sidebar.radius==window.list_pane.radius==24 and window.ambient_backdrop.squared
    assert window.grab().toImage().pixelColor(0,0).alpha()==255
    window.showNormal()

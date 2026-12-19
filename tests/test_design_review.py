"""Visual bounds and interaction checks on synthetic accounts."""
import pytest
from PySide6.QtCore import Qt,QPoint,QPointF,QRect
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QLabel,QPushButton
from PySide6.QtTest import QTest
from keylock.i18n import set_language
from keylock.dialogs import EntryDialog,ImportDialog,SettingsDialog
from keylock.components import GlassMenu
from keylock.otp import Entry
from test_ui import window,app

LONG='Ш'*64

def prepare(w,lang='ru',size=(760,420)):
    w.timer.stop()
    w.vault.save([Entry.make('Alpha','Alpha','JBSWY3DPEHPK3PXP'),
                  Entry.make('Beta','demo@example.com','GEZDGNBVGY3TQOJQ',digits=8,period=86400)])
    set_language(lang);w.rebuild_language();w.resize(*size);w.show();QTest.qWait(50)

@pytest.fixture(autouse=True)
def reset_language():
    yield
    set_language('ru')

@pytest.mark.parametrize('lang',['ru','en'])
def test_minimum_size_codes_search_and_actions(window,app,lang):
    prepare(window,lang)
    assert window.width()==760
    brand='КуАрчик' if lang=='ru' else 'QRchik'
    assert window.windowTitle().startswith(brand) and window.sidebar.findChild(QLabel,'brand').text()==brand
    assert window.lock_action.sizeHint().width()<=window.lock_action.width()
    a,b=window.cards
    assert a.account.isHidden() and not b.account.isHidden()
    for c in (a,b):c.tick(0)
    QTest.qWait(20)
    assert a.otp.x()==b.otp.x()
    for c in (a,b):
        assert c.code.width()>=c.code.sizeHint().width()
        assert c.remaining.x()-c.code.geometry().right()>=10
        assert c.remaining.width()>=c.remaining.sizeHint().width()
        assert c.otp.rect().contains(c.remaining.geometry())
    window.search.setText('missing');QTest.qWait(40)
    assert window.scroll.verticalScrollBar().maximum()==0
    clear=window.empty_state.findChild(QPushButton)
    assert window.scroll.viewport().rect().contains(clear.mapTo(window.scroll.viewport(),clear.rect().bottomRight()))
    QTest.mouseClick(clear,Qt.MouseButton.LeftButton)
    assert not window.search.text() and window.select_button.isEnabled()

@pytest.mark.parametrize('lang',['ru','en'])
def test_popup_symmetric_padding_choice_reopen_and_cancel(window,app,lang):
    prepare(window,lang,(1120,730))
    combo=window.sort_control
    combo.setCurrentIndex(combo.findData('manual'));QTest.qWait(50)
    assert combo.isVisible() and combo.isEnabled() and combo.currentData()=='manual'
    QTest.mouseMove(combo,combo.rect().center())
    QTest.mouseClick(combo,Qt.MouseButton.LeftButton);QTest.qWait(60)
    view=combo.view();pop=view.window();vp=view.viewport()
    assert pop.isVisible() and pop.mask().isEmpty(),(pop.geometry(),combo.currentData(),app.activePopupWidget())
    assert pop.y()>=combo.mapToGlobal(QPoint(0,combo.height())).y()
    left=vp.mapTo(pop,QPoint()).x()
    assert left==pop.width()-vp.width()-left==6
    pt=view.visualRect(combo.model().index(0,0)).center()
    QTest.mouseMove(vp,pt);QTest.qWait(20)
    QTest.mouseClick(vp,Qt.MouseButton.LeftButton,pos=pt);QTest.qWait(20)
    assert not pop.isVisible() and combo.currentData()==window.prefs.sort_modes['all']=='name_asc'
    combo.showPopup();QTest.qWait(20)
    assert view.currentIndex().row()==0
    QTest.keyClick(view,Qt.Key.Key_Down);QTest.keyClick(view,Qt.Key.Key_Escape)
    assert not pop.isVisible() and combo.currentData()=='name_asc'
    assert window.vault.unlocked

def test_popup_flips_near_screen_edge(window,app):
    prepare(window,size=(900,640))
    from keylock.dialogs import group_combo
    combo=group_combo([str(i) for i in range(40)])
    screen=combo.screen().availableGeometry()
    combo.resize(200,42);combo.move(screen.right()-220,screen.bottom()-60)
    combo.show();QTest.qWait(30);combo.showPopup();QTest.qWait(40)
    popup=combo.view().window()
    assert popup.frameGeometry().bottom()<combo.mapToGlobal(QPoint()).y()
    assert screen.contains(popup.frameGeometry())
    combo.hidePopup();combo.close();combo.deleteLater()

@pytest.mark.parametrize('lang',['ru','en'])
def test_group_popup_long_list_field_and_wheel(window,app,lang):
    prepare(window,lang,(1100,740))
    groups=[f'Group {i}' for i in range(32)]+[LONG]
    for d in (EntryDialog(window,groups),ImportDialog(window,groups,service=True)):
        d.show();QTest.qWait(25)
        if isinstance(d,ImportDialog):d.scan(window.cards[0].entry.uri())
        QTest.qWait(30)
        assert d.content.width()<=d.scroller.viewport().width()
        assert d.scroller.verticalScrollBar().maximum()==0
        combo=d.group;combo.showPopup();QTest.qWait(25)
        view=combo.view();vp=view.viewport()
        assert view.window().height()<=9*38+14
        assert view.verticalScrollBar().maximum()>0
        pos=vp.rect().center()
        wheel=QWheelEvent(QPointF(pos),QPointF(vp.mapToGlobal(pos)),QPoint(),QPoint(0,-120),Qt.MouseButton.NoButton,Qt.KeyboardModifier.NoModifier,Qt.ScrollPhase.ScrollUpdate,False)
        app.sendEvent(vp,wheel);app.processEvents()
        assert view.verticalScrollBar().value()>0
        QTest.keyClick(view,Qt.Key.Key_End);QTest.qWait(25)
        last=view.visualRect(combo.model().index(combo.count()-1,0))
        assert vp.rect().contains(last.center())
        QTest.mouseClick(vp,Qt.MouseButton.LeftButton,pos=last.center());QTest.qWait(20)
        assert combo.currentData()==LONG and combo.toolTip()==LONG and not view.isVisible()
        assert d.content.width()<=d.scroller.viewport().width()
        d.reject();d.deleteLater();app.processEvents()

def test_popup_and_dialog_edges(window,app):
    prepare(window,size=(1100,740))
    screen=window.screen().availableGeometry()
    window.move(screen.right()-window.width()-1,screen.bottom()-window.height()-1)
    dialog=SettingsDialog(window,auto_lock_seconds=0);dialog.show();QTest.qWait(35)
    assert dialog.scroller.verticalScrollBar().maximum()==0
    for combo in (dialog.language,dialog.auto_lock,dialog.clipboard_timeout):
        assert all(combo.fontMetrics().horizontalAdvance(combo.itemText(i))<=combo.width()-50 for i in range(combo.count()))
    combo=dialog.clipboard_timeout
    combo.showPopup();QTest.qWait(30)
    assert screen.contains(combo.view().window().frameGeometry())
    combo.hidePopup()
    for widget in (window,dialog):
        image=widget.grab().toImage()
        assert image.pixelColor(0,0).alpha()==0
        assert any(0<image.pixelColor(x,y).alpha()<255 for x in range(22) for y in range(22))
    dialog.reject();dialog.deleteLater()
    menu=GlassMenu(window);menu.addAction('Edit');menu.popup(window.mapToGlobal(QPoint(300,160)))
    QTest.qWait(25)
    assert menu.mask().isEmpty() and menu.grab().toImage().pixelColor(0,0).alpha()==0
    menu.close();menu.deleteLater()

def test_bulk_keyboard_and_copy_hint(window,app):
    prepare(window,size=(1100,740))
    a,b=window.cards;a.mark_copied()
    QTest.mouseClick(window.select_button,Qt.MouseButton.LeftButton);QTest.qWait(30)
    assert a.hasFocus() and 'Enter' not in window.keyboard_hint.text()
    assert a.property('bulk') and 'копировать' not in a.code.toolTip().lower()
    QTest.keyClick(a,Qt.Key.Key_Down)
    assert b.hasFocus()
    QTest.keyClick(b,Qt.Key.Key_Space)
    assert window.selected_ids=={b.entry.id}
    QTest.keyClick(b,Qt.Key.Key_Escape)
    assert not window.selection_mode and 'Enter' in window.keyboard_hint.text()

def test_single_error_at_the_right_field(window,app):
    prepare(window)
    d=EntryDialog(window,[LONG]);d.show();QTest.qWait(40)
    d.secret.setText('!');d.submit();QTest.qWait(50)
    assert d.error is d.secret_field.error and d.error.isVisible()
    assert len([l for l in d.findChildren(QLabel,'error') if l.isVisible()])==1
    assert d.scroller.viewport().rect().contains(d.error.mapTo(d.scroller.viewport(),d.error.rect().center()))
    d.secret.setText('JBSWY3DPEHPK3PXP');d.submit();app.processEvents()
    assert d.error is d.issuer_field.error and d.error.isVisible()
    d.issuer.setText('Example');assert d.save_button.isEnabled() and not d.error.isVisible()
    d.reject();d.deleteLater()

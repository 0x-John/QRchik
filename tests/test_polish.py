import pytest
from PySide6.QtCore import Qt,QPoint,QTimer
from PySide6.QtGui import QFont,QFontMetricsF
from PySide6.QtWidgets import QScrollArea,QPushButton,QLabel
from PySide6.QtTest import QTest
from keylock.ui import Window
from keylock.components import GlassMenu,MessageBox,DetailPane
from keylock.otp import Entry
from test_ui import app,window,seed_redesign

@pytest.mark.parametrize('size',[(760,420),(853,480),(900,640),(1440,900)])
def test_unlock_fits_entirely_without_scrolling(window,app,size):
    window.lock();window.resize(*size);window.show();app.processEvents()
    assert not window.lock_page.findChildren(QScrollArea)
    assert window.lock_page.rect().contains(window.lock_card.geometry())
    assert window.lock_card.rect().contains(window.unlock_button.geometry())
    window.lock_error.setText('Неверный мастер-пароль.');window.lock_error.show();window.update_lock_layout();app.processEvents()
    assert window.lock_page.rect().contains(window.lock_card.geometry())

def test_first_setup_fits_small_window(app,tmp_path):
    w=Window(tmp_path/'new.kvault');w.resize(760,420);w.show();app.processEvents()
    assert w.lock_page.rect().contains(w.lock_card.geometry())
    assert w.confirm.isVisible() and w.recover_button.isVisible()
    w.close();w.deleteLater()

@pytest.mark.parametrize('size',[(760,420),(900,640)])
def test_compact_sidebar_pins_actions_and_hides_secondary_text(window,app,size):
    seed_redesign(window);window.resize(*size);window.show();app.processEvents()
    assert not window.brand_subtitle.isVisible()
    assert not window.sidebar.findChildren(QScrollArea)
    assert window.groups.verticalScrollBarPolicy()==Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    for action in [*window.side_actions,window.lock_action]:
        assert action.isVisible() and window.sidebar.rect().contains(action.geometry())
    assert window.groups.height()>=102

@pytest.mark.parametrize('size',[(760,420),(1280,800)])
def test_sidebar_command_spacing_and_uncovered_status_rim(window,app,size):
    seed_redesign(window)
    window.resize(*size)
    window.show()
    QTest.qWait(70)
    first,second,third=window.side_actions
    for a,b in ((first,second),(second,third)):
        assert 3<=b.y()-a.geometry().bottom()-1<=4
        assert a.height()>=30 and a.width()>=a.fontMetrics().horizontalAdvance(a.text())+56
    assert window.lock_action.y()-third.geometry().bottom()-1>=5
    panel=window.list_pane
    status=window.status_bar.geometry()
    assert status.left()==panel.width()-1-status.right()==panel.height()-1-status.bottom()==1
    image=panel.grab().toImage()
    y=round(status.center().y()*image.devicePixelRatio())
    x=image.width()//2
    # The glass border should remain visible along both sides and under the footer.
    for px,py,dx,dy in ((0,y,1,0),(image.width()-1,y,-1,0),(x,image.height()-1,0,-1)):
        edge=max(image.pixelColor(px+i*dx,py+i*dy).blue() for i in (0,1))
        assert edge>image.pixelColor(px+5*dx,py+5*dy).blue()+8

def test_last_row_scrolls_fully_above_separate_status(window,app):
    entries=[Entry.make(f'Service {i:03}','public@example.com','JBSWY3DPEHPK3PXP') for i in range(50)]
    window.vault.save(entries,[]);window.refresh();window.resize(853,480);window.show();app.processEvents()
    window.scroll.verticalScrollBar().setValue(window.scroll.verticalScrollBar().maximum());app.processEvents()
    last=window.cards[-1]
    assert window.scroll.viewport().rect().contains(last.mapTo(window.scroll.viewport(),last.rect().bottomRight()))
    assert window.status_bar.parentWidget() is window.list_pane
    assert window.scroll.geometry().bottom()<window.status_bar.y()

def test_inline_favorite_button_persists_and_is_removed_from_menu(window,app):
    entry=seed_redesign(window)[0];window.show();app.processEvents()
    QTest.mouseClick(window.cards[0].favorite,Qt.MouseButton.LeftButton);app.processEvents()
    assert entry.id in window.prefs.favorites and window.cards[0].favorite.property('favorite')
    inspected=[]
    def inspect():
        menu=app.activePopupWidget();actions=[a.text() for a in menu.actions() if not a.isSeparator()]
        assert actions==['Показать детали','Редактировать','Экспорт QR','Переместить в группу','Удалить запись']
        assert menu.screen().availableGeometry().contains(menu.frameGeometry())
        inspected.append(True);menu.close()
    QTimer.singleShot(20,inspect);window.entry_menu(entry,window.cards[0].more)
    assert inspected
    window.lock();window.password.setText('test horse battery staple');window.unlock()
    assert entry.id in window.prefs.favorites

def test_menu_anchor_flips_at_screen_edges(window,app):
    seed_redesign(window);window.resize(760,500);window.move(0,0);window.show();app.processEvents()
    anchor=window.cards[0].more;menu=GlassMenu(window)
    for text in ('Показать детали','Редактировать','Экспорт QR','Переместить в группу','Удалить запись'):menu.addAction(text)
    screen=anchor.screen().availableGeometry();position=menu.anchor_position(anchor);size=menu.sizeHint()
    from PySide6.QtCore import QRect
    assert screen.contains(QRect(position,size))
    point=anchor.mapToGlobal(anchor.rect().bottomRight())
    assert abs(position.x()+size.width()-1-point.x())<=6 or abs(position.x()-point.x())<=6
    menu.deleteLater()

def test_maximized_background_is_square_and_caption_has_no_tooltips(window,app):
    window.resize(900,640);window.show();app.processEvents()
    assert window.grab().toImage().pixelColor(0,0).alpha()==0
    window.showMaximized();app.processEvents();QTest.qWait(25)
    assert window.ambient_backdrop.squared and window.sidebar.radius==24 and window.list_pane.radius==24
    assert window.grab().toImage().pixelColor(0,0).alpha()==255
    assert all(not b.toolTip() for b in (window.titlebar.minimize,window.titlebar.maximize,window.titlebar.close_button))
    window.showNormal();app.processEvents();assert not window.ambient_backdrop.squared

def test_no_results_has_relevant_copy_and_clear_action(window,app):
    seed_redesign(window);window.search.setText('nothing matches');window.show();app.processEvents()
    texts=[l.text() for l in window.list_widget.findChildren(QLabel)]
    assert 'Попробуйте изменить запрос' in texts
    clear=next(b for b in window.list_widget.findChildren(QPushButton) if b.text()=='Очистить поиск')
    QTest.mouseClick(clear,Qt.MouseButton.LeftButton);assert not window.search.text() and len(window.cards)==2

def test_details_do_not_repeat_account_fields_and_delete_is_compact(window,app):
    entry=seed_redesign(window)[0];panel=DetailPane(window);panel.bind(entry)
    assert set(panel.values)=={'group','algorithm'}
    window.show();app.processEvents();checked=[]
    def inspect():
        dialog=app.activeModalWidget();assert dialog.scroller is None and dialog.height()<270
        danger=next(b for b in dialog.findChildren(QPushButton) if b.text()=='Удалить')
        assert danger.objectName()=='danger';checked.append(True);dialog.reject()
    QTimer.singleShot(30,inspect);window.delete_entry(entry);assert checked

def test_menu_icon_is_visible_with_space_inside_selection(window,app):
    from keylock.components import outline_icon
    window.show();app.processEvents();menu=GlassMenu(window)
    action=menu.addAction(outline_icon('info'),'Показать детали');menu.popup(window.mapToGlobal(QPoint(300,150)));menu.setActiveAction(action);app.processEvents()
    rect=menu.actionGeometry(action);image=menu.grab().toImage()
    bright=sum(image.pixelColor(x,y).lightness()>110 for x in range(rect.x()+14,rect.x()+30) for y in range(rect.center().y()-8,rect.center().y()+8))
    assert bright>12
    menu.close();menu.deleteLater()

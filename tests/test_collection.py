import json
from dataclasses import replace
import pytest
from PySide6.QtCore import Qt,QTimer,QPoint,QPointF,QMimeData
from PySide6.QtGui import QDragEnterEvent,QDragMoveEvent,QDropEvent
from PySide6.QtWidgets import QLabel,QLineEdit
from PySide6.QtTest import QTest
from keylock.collection import ENTRY_MIME
from keylock.otp import Entry
from keylock.i18n import set_language
from keylock.components import MessageBox,GlassMenu,outline_icon
from keylock.dialogs import ImportDialog
from test_ui import app,window

def seed(window):
    entries=[replace(Entry.make(title,f'{i}@example.invalid','JBSWY3DPEHPK3PXP'),group='Work' if i%2==0 else 'Personal') for i,title in enumerate(('Zulu','Alpha','Beta','Delta','Echo'))]
    window.vault.save(entries,['Work','Personal']);window.refresh();return entries
def ids(window):return [c.entry.id for c in window.cards]
def choose_sort(window,mode):window.sort_control.setCurrentIndex(window.sort_control.findData(mode))

def test_all_sort_modes_and_manual_order_persist_without_rewriting_vault(window,app):
    entries=seed(window);original=window.vault.path.read_bytes();original_ids=[e.id for e in entries]
    choose_sort(window,'oldest');assert ids(window)==original_ids
    choose_sort(window,'newest');assert ids(window)==original_ids[::-1]
    choose_sort(window,'name_asc');assert [c.entry.issuer for c in window.cards]==['Alpha','Beta','Delta','Echo','Zulu']
    choose_sort(window,'name_desc');assert [c.entry.issuer for c in window.cards]==['Zulu','Echo','Delta','Beta','Alpha']
    first=ids(window)[0];last=ids(window)[-1]
    assert window.reorder_entry(last,first) and window.sort_control.currentData()=='manual'
    expected=ids(window);assert expected[0]==last
    assert window.vault.path.read_bytes()==original
    window.lock();window.password.setText('test horse battery staple');window.unlock()
    assert window.sort_control.currentData()=='manual' and ids(window)==expected
    assert window.vault.path.read_bytes()==original

def test_filtered_reorder_preserves_hidden_records_and_newest_still_means_added(window):
    entries=seed(window);window.current_group='Work';window.refresh();choose_sort(window,'oldest')
    visible=ids(window);assert window.reorder_entry(visible[-1],visible[0])
    order=window.prefs.order
    assert [i for i in order if i in {entries[1].id,entries[3].id}]==[entries[1].id,entries[3].id]
    assert order[1]==entries[1].id and order[3]==entries[3].id
    window.current_group=None;window.refresh();choose_sort(window,'newest');assert ids(window)==[e.id for e in entries][::-1]

def test_recent_default_and_sort_preferences_are_separate(window):
    entries=seed(window);window.prefs.recent={entries[0].id:10,entries[1].id:30};window.filter_selected('recent')
    assert window.sort_control.currentData()=='used' and ids(window)==[entries[1].id,entries[0].id]
    choose_sort(window,'oldest');assert ids(window)==[entries[0].id,entries[1].id]
    window.filter_selected('all');assert window.sort_control.currentData()=='name_asc'

def test_reorder_disk_failure_does_not_claim_success(window,monkeypatch):
    seed(window);original=list(ids(window));previous=dict(window.prefs.sort_modes)
    monkeypatch.setattr(window,'save_preferences',lambda:False)
    assert not window.reorder_entry(original[-1],original[0])
    assert ids(window)==original and not window.prefs.order and window.prefs.sort_modes==previous

def test_ctrl_shift_checkboxes_and_escaping_selection(window,app):
    seed(window);window.show();app.processEvents();visible=ids(window)
    QTest.mouseClick(window.cards[0],Qt.MouseButton.LeftButton,Qt.KeyboardModifier.ControlModifier)
    assert window.selection_mode and window.selected_ids=={visible[0]} and window.cards[0].selector.isChecked()
    QTest.mouseClick(window.cards[2],Qt.MouseButton.LeftButton,Qt.KeyboardModifier.ShiftModifier)
    assert window.selected_ids==set(visible[:3])
    QTest.mouseClick(window.cards[1].selector,Qt.MouseButton.LeftButton)
    assert window.selected_ids=={visible[0],visible[2]}
    # A rerender must never silently toggle the active row.
    window.refresh();assert window.selected_ids=={visible[0],visible[2]}
    window.escape_main();assert not window.selection_mode and not window.selected_ids

def test_select_all_only_applies_to_visible_results_and_clears_on_filter(window,app):
    seed(window);window.show();window.search.setText('Alpha');window.select_all_visible()
    assert len(window.selected_ids)==1 and window.select_all.checkState()==Qt.CheckState.Checked
    window.search.clear();assert not window.selected_ids and not window.bulk_delete.isEnabled()
    window.select_all_visible();assert len(window.selected_ids)==5
    window.current_group='Work';window.refresh();assert not window.selected_ids

def test_ctrl_a_selects_rows_but_preserves_native_text_selection(window,app):
    seed(window);window.show();app.processEvents();window.cards[0].setFocus()
    QTest.keyClick(window.cards[0],Qt.Key.Key_A,Qt.KeyboardModifier.ControlModifier)
    assert len(window.selected_ids)==5
    window.set_selection_mode(False);window.search.setText('Alpha');window.search.setFocus()
    QTest.keyClick(window.search,Qt.Key.Key_A,Qt.KeyboardModifier.ControlModifier)
    assert window.search.selectedText()=='Alpha' and not window.selection_mode

def test_bulk_move_is_single_write_and_preserves_keys(window,app,monkeypatch):
    seed(window);chosen=set(ids(window)[:2]);window.set_selection_mode(True);window.selected_ids=chosen;window.update_selection_ui()
    fingerprints={e.id:e.fingerprint for e in window.vault.entries};saves=[];original=window.vault.save
    def save(entries,*args):saves.append(len(entries));return original(entries,*args)
    monkeypatch.setattr(window.vault,'save',save)
    def confirm():
        d=app.activeModalWidget();from keylock.components import Select
        combo=d.findChildren(Select)[0];combo.setCurrentIndex(combo.findData('Personal'));d.accept()
    QTimer.singleShot(0,confirm);window.move_selected()
    assert saves==[5] and not window.selection_mode
    assert all(e.fingerprint==fingerprints[e.id] for e in window.vault.entries)
    assert all(e.group=='Personal' for e in window.vault.entries if e.id in chosen)

def test_bulk_delete_cancel_then_accept_removes_only_selected(window,monkeypatch):
    entries=seed(window);window.select_all_visible();window.selected_ids={entries[0].id,entries[2].id};window.update_selection_ui()
    original=window.vault.path.read_bytes();monkeypatch.setattr(MessageBox,'question',lambda *args:MessageBox.StandardButton.No)
    window.delete_selected();assert window.vault.path.read_bytes()==original and len(window.vault.entries)==5
    monkeypatch.setattr(MessageBox,'question',lambda *args:MessageBox.StandardButton.Yes);window.delete_selected()
    assert {e.id for e in window.vault.entries}=={entries[1].id,entries[3].id,entries[4].id}
    assert not window.selection_mode and not window.selected_ids

def test_bulk_operations_recheck_lock_and_keep_selection_on_write_failure(window,app,monkeypatch):
    from keylock.vault import VaultError
    seed(window);window.select_all_visible();errors=[];monkeypatch.setattr(window,'error',errors.append)
    monkeypatch.setattr(MessageBox,'question',lambda *args:MessageBox.StandardButton.Yes)
    def fail(*args):raise VaultError('test failure')
    monkeypatch.setattr(window.vault,'save',fail);window.delete_selected()
    assert len(window.selected_ids)==5 and len(window.vault.entries)==5 and errors
    def lock_confirm(*args):window.lock();return MessageBox.StandardButton.Yes
    monkeypatch.setattr(MessageBox,'question',lock_confirm);window.delete_selected()
    assert not window.vault.unlocked and not window.selected_ids

def test_drag_has_no_code_key_or_uri_and_rejects_external_stale_data(window,app,monkeypatch):
    import keylock.ui as ui
    entries=seed(window);captured=[]
    def exec_drag(drag,*args):captured.append(drag.mimeData());return Qt.DropAction.IgnoreAction
    monkeypatch.setattr(ui.QDrag,'exec',exec_drag)
    window.start_entry_drag(entries[0].id,window.cards[0]);mime=captured[0];raw=bytes(mime.data(ENTRY_MIME))
    assert set(json.loads(raw))=={'id','token'} and not mime.hasText() and not mime.hasImage()
    assert entries[0].secret.encode() not in raw and b'otpauth' not in raw
    assert window.list_widget.drag_entry(mime)==entries[0].id
    foreign=QMimeData();foreign.setData(ENTRY_MIME,json.dumps({'id':entries[0].id,'token':'other'}).encode())
    assert window.list_widget.drag_entry(foreign) is None
    window.lock();window.password.setText('test horse battery staple');window.unlock();assert window.list_widget.drag_entry(mime) is None

def test_qt_drop_event_reorders_and_updates_sort_control(window,app):
    seed(window);window.show();app.processEvents();visible=ids(window);mime=QMimeData()
    mime.setData(ENTRY_MIME,json.dumps({'id':visible[-1],'token':window.drag_token}).encode())
    widget=window.list_widget;point=QPoint(30,window.cards[0].y()+2)
    enter=QDragEnterEvent(point,Qt.DropAction.MoveAction,mime,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier)
    app.sendEvent(widget,enter);assert enter.isAccepted()
    move=QDragMoveEvent(point,Qt.DropAction.MoveAction,mime,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier);app.sendEvent(widget,move)
    assert move.isAccepted();widget.grab() # exercise the insertion line painter
    drop=QDropEvent(QPointF(point),Qt.DropAction.MoveAction,mime,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier)
    app.sendEvent(widget,drop);app.processEvents();assert drop.isAccepted()
    assert ids(window)[0]==visible[-1] and window.sort_control.currentData()=='manual'

@pytest.mark.parametrize('language',['ru','en'])
def test_backup_menu_labels_fit_painted_text_area(window,app,language):
    set_language(language);window.rebuild_language();window.show();app.processEvents();seen=[]
    def inspect():
        menu=app.activePopupWidget()
        for action in menu.actions():
            assert menu.actionGeometry(action).width()-56>=menu.fontMetrics().horizontalAdvance(action.text()),(action.text(),menu.size())
        seen.append(True);menu.close()
    QTimer.singleShot(20,inspect);window.backup_menu();assert seen
    set_language('ru')

@pytest.mark.parametrize('size',[(760,420),(900,640),(1440,900)])
def test_setup_password_fields_have_matching_fonts_and_unclipped_bounds(app,tmp_path,size):
    from keylock.ui import Window
    w=Window(tmp_path/'setup.kvault');w.resize(*size);w.show();app.processEvents()
    for control in (w.password,w.confirm):
        control.setText('public password');assert control.font().pixelSize()==14
        assert control.parentWidget().rect().contains(control.geometry())
        assert w.lock_card.rect().contains(control.mapTo(w.lock_card,control.rect().bottomRight()))
    assert w.lock_page.rect().contains(w.lock_card.geometry())
    w.close();w.deleteLater()

def test_import_has_no_fake_steps_and_manual_action_fits(window,app):
    set_language('en');dialog=ImportDialog(window,[],service=True);dialog.show();app.processEvents()
    assert not hasattr(dialog,'steps')
    assert dialog.manual_button.width()>=dialog.manual_button.fontMetrics().horizontalAdvance(dialog.manual_button.text())+56
    dialog.reject();dialog.deleteLater();set_language('ru')

@pytest.mark.parametrize('size',[(760,420),(853,480),(1440,900)])
def test_collection_toolbar_keeps_complete_button_bounds(window,app,size):
    seed(window);window.resize(*size);window.show();QTest.qWait(30);app.processEvents()
    for bulk in (False,True):
        window.set_selection_mode(bulk);app.processEvents()
        for button in ((window.bulk_move,window.bulk_delete,window.cancel_selection) if bulk else (window.select_button,)):
            assert button.parentWidget().rect().contains(button.geometry()),(size,button.text(),button.geometry(),button.parentWidget().rect())
            assert button.height()<=window.collection_tools.height()-2

def test_language_rebuild_tracks_actual_root_size(window,app):
    seed(window);window.resize(1440,900);window.show();QTest.qWait(30)
    set_language('en');window.rebuild_language();QTest.qWait(80);app.processEvents()
    assert window.ambient_backdrop.size()==window.chrome_root.size()
    assert window.cards[0].avatar.width()==54
    set_language('ru')

def test_sort_labels_fit_in_both_languages_including_recent(window,app):
    seed(window)
    for language in ('ru','en'):
        set_language(language);window.rebuild_language();window.filter_selected('recent');window.show();QTest.qWait(25)
        for i in range(window.sort_control.count()):
            assert window.sort_control.fontMetrics().horizontalAdvance(window.sort_control.itemText(i))<=window.sort_control.width()-48
    set_language('ru')

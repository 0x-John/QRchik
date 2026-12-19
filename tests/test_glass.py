"""Behavior checks for the actual Qt controls and QR-first entry flow."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import Qt, QPoint, QTimer
from PySide6.QtWidgets import (QDialog,QWidget,QVBoxLayout,QPushButton,QStyle,
    QStyleOptionSpinBox,QApplication,QMenu,QFileDialog)
from PySide6.QtTest import QTest
from keylock.components import Select,NumberField,CheckBox,Switch,Modal,MessageBox,button
from keylock.dialogs import ImportDialog,EntryDialog,SettingsDialog
from keylock.otp import Entry
from test_ui import app,window,seed_redesign


def test_select_popup_keyboard_and_mouse_preserve_data(app):
    combo=Select();combo.addItem("Без группы","");combo.addItem("Работа","work")
    combo.addItem("Недоступно","disabled");combo.model().item(2).setEnabled(False)
    combo.resize(260,44);combo.show();combo.setFocus();app.processEvents()
    QTest.keyClick(combo,Qt.Key.Key_Down);assert combo.currentData()=="work"
    combo.showPopup();app.processEvents()
    assert combo.view().isVisible() and combo.view().window().objectName()=="selectPopup"
    index=combo.model().index(0,0);point=combo.view().visualRect(index).center()
    QTest.mouseClick(combo.view().viewport(),Qt.MouseButton.LeftButton,pos=point)
    assert combo.currentData()=="" and not combo.view().isVisible()
    combo.setEnabled(False);QTest.keyClick(combo,Qt.Key.Key_Down);assert combo.currentData()==""
    combo.close();combo.deleteLater()


def test_number_stepper_hit_targets_limits_and_keyboard(app):
    number=NumberField();number.setRange(1,3);number.setValue(2);number.resize(230,44);number.show();app.processEvents()
    option=QStyleOptionSpinBox();number.initStyleOption(option)
    up=number.style().subControlRect(QStyle.ComplexControl.CC_SpinBox,option,QStyle.SubControl.SC_SpinBoxUp,number)
    down=number.style().subControlRect(QStyle.ComplexControl.CC_SpinBox,option,QStyle.SubControl.SC_SpinBoxDown,number)
    assert not up.intersects(down) and up.height()>=20 and down.height()>=20
    QTest.mouseClick(number,Qt.MouseButton.LeftButton,pos=up.center());assert number.value()==3
    QTest.mouseClick(number,Qt.MouseButton.LeftButton,pos=up.center());assert number.value()==3
    QTest.mouseClick(number,Qt.MouseButton.LeftButton,pos=down.center());assert number.value()==2
    QTest.keyClick(number,Qt.Key.Key_Down);assert number.value()==1
    number.setEnabled(False);QTest.mouseClick(number,Qt.MouseButton.LeftButton,pos=up.center());assert number.value()==1
    number.close();number.deleteLater()


def test_checkbox_label_space_partial_and_disabled(app):
    checkbox=CheckBox("Импортировать прочитанные записи");checkbox.resize(400,38);checkbox.show();app.processEvents()
    QTest.mouseClick(checkbox,Qt.MouseButton.LeftButton,pos=QPoint(220,19));assert checkbox.isChecked()
    QTest.keyClick(checkbox,Qt.Key.Key_Space);assert not checkbox.isChecked()
    checkbox.setTristate(True);checkbox.setCheckState(Qt.CheckState.PartiallyChecked)
    assert not checkbox.grab().isNull()
    checkbox.setEnabled(False);QTest.mouseClick(checkbox,Qt.MouseButton.LeftButton)
    assert checkbox.checkState()==Qt.CheckState.PartiallyChecked
    checkbox.close();checkbox.deleteLater()


def test_modal_returns_focus_and_dimmer_tracks_parent(window,app):
    window.show();window.search.setFocus();app.processEvents()
    dialog=Modal(window,"Проверка");dialog.body.addWidget(button("Действие"))
    dialog.show();app.processEvents();window.resize(1100,700);app.processEvents()
    assert dialog._dimmer.geometry()==window.centralWidget().rect()
    dialog.reject();app.processEvents()
    assert window.search.hasFocus() and dialog._dimmer is None
    dialog.deleteLater()


def test_settings_routes_password_change_after_dialog(window,app,monkeypatch):
    requested=[]
    def choose(dialog):
        dialog.dense.setChecked(True);dialog.request_password_change();return QDialog.DialogCode.Accepted
    monkeypatch.setattr(SettingsDialog,"exec",choose)
    monkeypatch.setattr(window,"change_password",lambda:requested.append(True))
    window.settings();assert requested==[True] and window.prefs.dense
    assert not any(b.text()=="Изменить пароль" for b in window.sidebar.findChildren(QPushButton))


def test_add_opens_qr_first_and_cancel_never_opens_manual(window,monkeypatch):
    seen=[]
    def cancel(dialog):
        assert dialog.service and dialog.manual_button.text()=="Ввести ключ вручную"
        assert not dialog.commit.isEnabled();seen.append(True)
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(ImportDialog,"exec",cancel)
    monkeypatch.setattr(EntryDialog,"exec",lambda _:__import__("pytest").fail("manual form opened before explicit choice"))
    window.add_entry();assert seen==[True] and not window.vault.entries


def test_add_manual_requires_explicit_choice_and_respects_lock(window,monkeypatch):
    calls=[]
    def manual(dialog):dialog.request_manual();return QDialog.DialogCode.Rejected
    monkeypatch.setattr(ImportDialog,"exec",manual)
    monkeypatch.setattr(window,"add_manual_entry",lambda:calls.append(True))
    window.add_entry();assert calls==[True]
    def lock(dialog):dialog.manual_requested=True;window.lock();return QDialog.DialogCode.Rejected
    monkeypatch.setattr(ImportDialog,"exec",lock)
    window.add_entry();assert calls==[True]


def test_qr_image_add_and_duplicate_use_real_decoder(window,app,tmp_path,monkeypatch):
    import qrcode
    entry=Entry.make("Public QR test","alice@example.com","JBSWY3DPEHPK3PXP")
    image=tmp_path/"synthetic.png";qrcode.make(entry.uri()).save(image)
    monkeypatch.setattr(QFileDialog,"getOpenFileNames",lambda *args:([str(image)],""))
    def add(dialog):
        dialog.image();assert dialog.commit.isEnabled()
        dialog.submit();return QDialog.DialogCode.Accepted
    monkeypatch.setattr(ImportDialog,"exec",add)
    window.add_entry();window.add_entry()
    assert len(window.vault.entries)==1 and window.vault.entries[0].issuer=="Public QR test"


def test_menu_keyboard_details_and_lock_rejects_action(window,app,monkeypatch):
    entry=seed_redesign(window)[0];window.show();app.processEvents();copied=[]
    monkeypatch.setattr(window,"open_details",lambda entry_id:copied.append(entry_id))
    def choose():
        menu=app.activePopupWidget();assert isinstance(menu,QMenu)
        QTest.keyClick(menu,Qt.Key.Key_Down);QTest.keyClick(menu,Qt.Key.Key_Return)
    QTimer.singleShot(0,choose);window.entry_menu(entry,window.cards[0].more)
    assert copied==[entry.id]
    QTimer.singleShot(0,window.lock);window.entry_menu(entry,window.cards[0].more)
    assert copied==[entry.id] and not window.vault.unlocked


def test_delete_confirmation_defaults_to_cancel(window,app):
    entry=seed_redesign(window)[0];window.show();app.processEvents()
    def cancel():
        dialog=app.activeModalWidget()
        QTest.keyClick(dialog,Qt.Key.Key_Return)
    QTimer.singleShot(20,cancel);window.delete_entry(entry)
    assert len(window.vault.entries)==2


def test_sidebar_filters_are_the_only_navigation(window,app):
    seed_redesign(window)
    item=window.groups.item(1);window.prefs.favorites={window.vault.entries[0].id}
    window.groups.setCurrentItem(item);app.processEvents()
    assert window.quick_filter=="favorites" and len(window.cards)==1
    assert not hasattr(window,"filter_buttons")

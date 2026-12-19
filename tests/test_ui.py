import os
import time
from dataclasses import replace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit
from keylock.otp import Entry
from keylock.ui import Window, STYLE, ImportDialog, EntryDialog, QRDialog, PasswordDialog


@pytest.fixture(scope="module")
def app():
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    return app


@pytest.fixture
def window(app, tmp_path):
    window = Window(tmp_path / "vault.kvault")
    window.password.setText("test horse battery staple")
    window.confirm.setText("test horse battery staple")
    window.unlock()
    yield window
    window.close()
    app.processEvents()


def test_setup_group_search_lock_unlock(window, app):
    assert window.vault.unlocked and window.stack.currentIndex() == 1
    personal = replace(Entry.make("Google", "alice@example.com", "JBSWY3DPEHPK3PXP"), group="Личное")
    work = replace(Entry.make("GitHub", "work@example.com", "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"), group="Работа")
    window.vault.merge([personal, work])
    window.refresh()
    assert window.groups.count() == 7  # navigation, section heading, ungrouped, two groups
    assert len(window.cards) == 2
    window.search.setText("WORK@")
    assert len(window.cards) == 1 and window.cards[0].entry.issuer == "GitHub"
    window.search.clear()
    window.current_group = "Личное"
    window.refresh()
    assert len(window.cards) == 1 and window.cards[0].entry.issuer == "Google"
    window.lock()
    app.processEvents()
    assert not window.vault.unlocked and not window.cards and window.stack.currentIndex() == 0
    assert not window.password.text() and not window.confirm.text()
    window.password.setText("test horse battery staple")
    window.unlock()
    assert len(window.cards) == 2 and window.vault.groups == ["Личное", "Работа"]


def test_idle_lock_closes_and_clears_sensitive_dialogs(window, app):
    entry = Entry.make("Test", "account", "JBSWY3DPEHPK3PXP")
    dialog = QRDialog(window, entry)
    dialog.show()
    app.processEvents()
    assert not dialog.qr.pixmap().isNull()
    window.last_activity = time.monotonic() - 121
    window.tick()
    app.processEvents()
    assert not dialog.isVisible() and dialog.qr.pixmap().isNull()
    assert not window.vault.unlocked
    dialog.deleteLater()


def test_import_preview_then_commit(window, app):
    dialog = ImportDialog(window, ["Работа"], "Работа")
    dialog.scan("otpauth://totp/Test:alice?secret=JBSWY3DPEHPK3PXP&issuer=Test")
    assert dialog.commit.isEnabled() and dialog.preview.count() == 1
    assert window.vault.entries == []
    dialog.submit()
    assert dialog.result() == QDialog.DialogCode.Accepted
    window.vault.merge(dialog.result_entries)
    assert window.vault.entries[0].group == "Работа"
    dialog.result_entries = []
    dialog.deleteLater()


def test_entry_group_edit_preserves_key(window, app):
    entry = Entry.make("Google", "alice", "JBSWY3DPEHPK3PXP")
    dialog = EntryDialog(window, ["Работа"], entry)
    dialog.account.setText("bob")
    dialog.group.setCurrentIndex(1)
    dialog.submit()
    result = dialog.result_entry
    assert result.account == "bob" and result.group == "Работа"
    assert result.fingerprint == entry.fingerprint
    assert result.id == entry.id
    dialog.result_entry = dialog.entry = None
    dialog.deleteLater()


def test_password_dialog_rejection_clears_fields(window, app):
    dialog = PasswordDialog(window, "Test", "Test", True)
    dialog.password.setText("test password value")
    dialog.confirm.setText("test password value")
    dialog.reject()
    assert dialog.take() == ""
    dialog.deleteLater()


def test_sleep_gap_locks_even_with_activity(window, app):
    window.last_tick = time.monotonic() - 11
    window.last_activity = time.monotonic()
    window.tick()
    assert not window.vault.unlocked


def test_qr_image_import_decodes_locally(window, app, tmp_path, monkeypatch):
    import qrcode
    from PySide6.QtWidgets import QFileDialog
    uri = "otpauth://totp/Google:alice?secret=JBSWY3DPEHPK3PXP&issuer=Google"
    image_path = tmp_path / "public-test-qr.png"
    qrcode.make(uri).save(image_path)
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a: ([str(image_path)], ""))
    dialog = ImportDialog(window, [])
    dialog.image()
    assert dialog.commit.isEnabled()
    dialog.submit()
    assert len(dialog.result_entries) == 1 and dialog.result_entries[0].issuer == "Google"
    dialog.result_entries = []
    dialog.deleteLater()


def test_google_version_2_qr_image_import_requires_rest_of_batch(window, app, tmp_path, monkeypatch):
    import qrcode
    from PySide6.QtWidgets import QFileDialog
    from test_core import migration
    image_path = tmp_path / "public-google-v2.png"
    qrcode.make(migration(version=2, size=29)).save(image_path)
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a: ([str(image_path)], ""))
    dialog = ImportDialog(window, [])
    dialog.image()
    assert dialog.error.text() == "" and dialog.preview.count() == 1
    assert not dialog.commit.isEnabled()
    assert "1 из 29" in dialog.status.text()
    dialog.reject()
    dialog.deleteLater()


def test_partial_google_import_requires_explicit_selection(window, app):
    from test_core import migration
    dialog = ImportDialog(window, [])
    dialog.scan(migration(version=2, size=29))
    assert not dialog.commit.isEnabled()
    dialog.allow_partial.setChecked(True)
    assert dialog.commit.isEnabled()
    dialog.submit()
    assert len(dialog.result_entries) == 1
    assert window.vault.entries == []
    dialog.result_entries = []
    dialog.deleteLater()


def test_complete_batch_clears_partial_selection(window, app):
    from test_core import migration
    dialog = ImportDialog(window, [])
    dialog.scan(migration(version=2, size=2))
    dialog.allow_partial.setChecked(True)
    dialog.scan(migration(version=2, size=2, index=1))
    assert not dialog.allow_partial.isChecked() and dialog.commit.isEnabled()
    dialog.submit()
    assert len(dialog.result_entries) == 2
    dialog.result_entries = []
    dialog.deleteLater()


def test_import_multiple_google_version_2_qr_files_at_once(window, app, tmp_path, monkeypatch):
    import qrcode
    from PySide6.QtWidgets import QFileDialog
    from test_core import migration
    paths = []
    for index in (1, 0):
        path = tmp_path / f"public-part-{index}.png"
        qrcode.make(migration(version=2, size=2, index=index)).save(path)
        paths.append(str(path))
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a: (paths, ""))
    dialog = ImportDialog(window, [])
    dialog.image()
    assert dialog.error.text() == "" and dialog.preview.count() == 2
    assert dialog.commit.isEnabled() and "2 из 2" in dialog.status.text()
    dialog.submit()
    assert len(dialog.result_entries) == 2
    assert [e.account for e in dialog.result_entries] == ["alice0", "alice1"]
    dialog.result_entries = []
    dialog.deleteLater()


@pytest.mark.skipif(os.name != "nt", reason="Windows native event")
def test_windows_session_lock_message_clears_vault(window, app):
    import ctypes
    from ctypes import wintypes
    message = wintypes.MSG()
    message.message = 0x02B1
    message.wParam = 7
    window.native_events.nativeEventFilter(None, ctypes.addressof(message))
    assert not window.vault.unlocked


def seed_redesign(window):
    entries = [Entry.make("Alpha", "alice", "JBSWY3DPEHPK3PXP"),
               Entry.make("Beta", "bob", "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", "SHA256", 8, 45)]
    window.vault.merge(entries)
    window.refresh()
    return list(window.vault.entries)


def test_selection_and_boundary_update_share_same_time(window, app, monkeypatch):
    import keylock.ui as ui
    from PySide6.QtWidgets import QLabel
    from keylock.components import DetailPane
    entries = seed_redesign(window)
    window.select_entry(entries[1].id)
    assert not hasattr(window, "detail")
    detail = DetailPane(window); detail.bind(entries[1])
    class OpenDetails:
        panel = detail
    window.detail_dialog = OpenDetails()
    assert [c.entry.id for c in window.cards if c.property("selected")] == [entries[1].id]
    for stamp in (134.9, 135.1):
        window.last_wall = stamp
        window.last_tick = window.last_activity = 80.0
        monkeypatch.setattr(ui.time, "time", lambda: stamp)
        monkeypatch.setattr(ui.time, "monotonic", lambda: 80.1)
        window.tick()
        for row in window.cards:
            assert row.code.text().replace(" ", "") == row.entry.code(stamp)
        assert detail.code.text() == window.cards[1].code.text()
        assert detail.countdown.seconds == pytest.approx(45 - stamp % 45)
    assert detail.code.text().replace(" ", "") == entries[1].code(135.1)
    window.detail_dialog = None
    for secret in (e.secret for e in entries):
        assert all(secret not in label.text() for label in window.findChildren(QLabel))


@pytest.mark.parametrize("physical,scale", [((w, h), scale) for w, h in
    ((1280, 720), (1440, 900), (1920, 1080)) for scale in (1, 1.25, 1.5)])
def test_responsive_copy_stays_visible(window, app, monkeypatch, physical, scale):
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    seed_redesign(window)
    window.resize(round(physical[0] / scale), round(physical[1] / scale))
    window.show(); app.processEvents()
    assert not hasattr(window, "detail")
    assert window.list_pane.width() >= window.width() - window.sidebar.width() - 46
    copied = []
    monkeypatch.setattr(window, "copy_code", lambda entry: copied.append(entry.id))
    row = window.cards[0]
    position = row.copy.mapTo(window.scroll.viewport(), QPoint(0, 0))
    assert window.scroll.viewport().rect().contains(position)
    assert window.scroll.viewport().rect().contains(position + row.copy.rect().bottomRight())
    QTest.mouseClick(row.copy, Qt.MouseButton.LeftButton)
    assert copied == [row.entry.id] and window.detail_dialog is None
    for item in window.cards:
        assert item.code.fontMetrics().horizontalAdvance(item.code.text()) <= item.code.width()


def test_lock_removes_detail_and_all_open_secret_inputs(window, app):
    from keylock.components import DetailPane
    entries = seed_redesign(window)
    window.show(); window.select_entry(entries[1].id)
    old_rows = list(window.cards)
    add = EntryDialog(window, []); add.secret.setText(entries[0].secret); add.secret.toggle_visibility(); add.show()
    imported = ImportDialog(window, []); imported.scan(entries[1].uri()); imported.text.setText(entries[0].uri()); imported.show()
    qr = QRDialog(window, entries[0]); qr.show(); app.processEvents()
    window.lock()
    assert window.selected_id is None
    assert all(row.entry is None and not row.code.text() for row in old_rows)
    assert all(pane.entry is None and not pane.code.text() for pane in window.findChildren(DetailPane))
    assert not add.secret.text() and add.secret.echoMode() == QLineEdit.EchoMode.Password
    assert not imported.text.text() and imported.preview.count() == 0 and not imported.collector.parts
    assert qr.qr.pixmap().isNull() and not qr.expiry.isActive()
    assert not any(dialog.isVisible() for dialog in (add, imported, qr))
    for dialog in (add, imported, qr): dialog.deleteLater()


def test_narrow_detail_closes_and_clears_on_lock(window, app):
    from PySide6.QtCore import QTimer
    entry = seed_redesign(window)[0]
    window.resize(900, 640); window.show(); app.processEvents()
    panels = []
    def lock_while_open():
        panels.append(window.detail_dialog.panel)
        assert panels[0].entry == entry
        window.lock()
    QTimer.singleShot(0, lock_while_open)
    window.open_details(entry.id)
    assert panels and panels[0].entry is None and not panels[0].code.text()
    assert window.detail_dialog is None and not window.vault.unlocked


def test_qr_export_needs_authorization_and_rechecks_lock(window, app, monkeypatch):
    import keylock.ui as ui
    from keylock.vault import VaultError
    entry = seed_redesign(window)[0]
    calls = []
    def denied(title): calls.append(title); return False
    monkeypatch.setattr(window, "authorize", denied)
    monkeypatch.setattr(ui, "QRDialog", lambda *args: pytest.fail("QR opened without authorization"))
    window.export_entry(entry)
    assert len(calls) == 1
    def lock_during_authorization(title): window.lock(); return True
    monkeypatch.setattr(window, "authorize", lock_during_authorization)
    window.export_entry(entry)
    with pytest.raises(VaultError): QRDialog(window, entry)


def test_qr_preview_expires_and_clears(window, app):
    dialog = QRDialog(window, seed_redesign(window)[0]); dialog.show(); app.processEvents()
    assert dialog.expiry.interval() == 90000 and not dialog.qr.pixmap().isNull()
    dialog.expiry.timeout.emit()
    assert not dialog.isVisible() and dialog.qr.pixmap().isNull() and not dialog.expiry.isActive()
    dialog.deleteLater()


def test_new_entry_validation_and_explicit_secret_visibility(window, app):
    dialog = EntryDialog(window, [])
    assert not dialog.save_button.isEnabled() and dialog.secret.echoMode() == QLineEdit.EchoMode.Password
    dialog.issuer.setText("Test"); dialog.account.setText("alice"); dialog.secret.setText("INVALID!!!")
    dialog.submit()
    assert dialog.secret_field.error.text() and not dialog.save_button.isEnabled()
    dialog.secret.setText("JBSWY3DPEHPK3PXP")
    assert dialog.save_button.isEnabled() and not dialog.secret_field.error.text()
    dialog.secret.reveal.trigger()
    assert dialog.secret.echoMode() == QLineEdit.EchoMode.Normal
    dialog.reject()
    assert not dialog.secret.text() and dialog.secret.echoMode() == QLineEdit.EchoMode.Password
    dialog.deleteLater()


def test_short_window_import_keeps_footer_and_scrolls(window, app):
    from test_core import migration
    window.resize(853, 480); window.show(); app.processEvents()
    dialog = ImportDialog(window, []); dialog.scan(migration(version=2, size=3)); dialog.show(); app.processEvents()
    assert dialog.height() <= window.height() - 40
    assert dialog.commit.isVisible() and dialog.foot.geometry().bottom() <= dialog.height()
    assert dialog.scroller.verticalScrollBar().maximum() > 0
    assert not dialog.commit.isEnabled()
    dialog.allow_partial.setChecked(True)
    assert dialog.commit.isEnabled()
    dialog.reject(); dialog.deleteLater()


def test_list_keyboard_and_code_click_copy_without_details(window, app, monkeypatch):
    from PySide6.QtTest import QTest
    entries=seed_redesign(window);window.show();app.processEvents()
    copied=[];monkeypatch.setattr(window,"copy_code",lambda entry:copied.append(entry.id))
    window.search.setFocus();QTest.keyClick(window.search,Qt.Key.Key_Down)
    assert window.selected_id==entries[1].id and window.detail_dialog is None
    QTest.keyClick(window.search,Qt.Key.Key_Return)
    assert copied==[entries[1].id]
    QTest.mouseClick(window.cards[0].code,Qt.MouseButton.LeftButton)
    QTest.mouseClick(window.cards[0],Qt.MouseButton.LeftButton)
    assert copied==[entries[1].id,entries[0].id] and window.selected_id==entries[0].id
    assert window.detail_dialog is None
    window.search.setText("Alpha");QTest.keyClick(window.search,Qt.Key.Key_Escape)
    assert not window.search.text()


def test_favorites_recent_density_persist_through_unlock(window, app, monkeypatch):
    import keylock.ui as ui
    entries=seed_redesign(window)
    window.toggle_favorite(entries[1]);window.filter_selected("favorites")
    assert [row.entry.id for row in window.cards]==[entries[1].id]
    window.filter_selected("recent");assert not window.cards
    # Avoid touching the user's Windows clipboard during this UI test.
    monkeypatch.setattr(ui,"private_clipboard",lambda *args:True)
    monkeypatch.setattr(ui,"clipboard_sequence",lambda:None)
    window.filter_selected("all");window.copy_code(entries[0])
    assert window.cards[0].group.text()=="Скопировано"
    assert entries[0].code() not in window.toast_text.text()
    window.filter_selected("recent");assert [r.entry.id for r in window.cards]==[entries[0].id]
    window.prefs.dense=True;window.save_preferences();window.refresh()
    assert window.cards[0].height()==82
    window.lock();assert not window.prefs.favorites and not window.prefs.recent
    window.password.setText("test horse battery staple");window.unlock()
    assert window.prefs.favorites=={entries[1].id} and entries[0].id in window.prefs.recent and window.prefs.dense


def test_removed_expiring_filter_cannot_be_activated(window, app):
    seed_redesign(window)
    assert not hasattr(window,"filter_buttons")
    assert not any(b.objectName()=="filter" for b in window.findChildren(__import__("PySide6.QtWidgets",fromlist=["QPushButton"]).QPushButton))
    window.filter_selected("expiring")
    assert window.quick_filter=="all" and len(window.cards)==2


def test_double_click_opens_temporary_details_and_settings_apply(window, app):
    from PySide6.QtCore import QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QCheckBox
    entries=seed_redesign(window);window.show();app.processEvents()
    observed=[]
    def inspect_details():
        dialog=window.detail_dialog
        assert dialog.panel.entry.id==entries[0].id
        assert dialog.panel.values["algorithm"].full_text=="SHA1 · 6 цифр · 30 с"
        observed.append(dialog.panel);dialog.reject()
    QTimer.singleShot(0,inspect_details)
    QTest.mouseDClick(window.cards[0],Qt.MouseButton.LeftButton)
    assert observed and observed[0].entry is None and window.detail_dialog is None
    def apply_settings():
        dialog=app.activeModalWidget()
        checkbox=dialog.findChild(QCheckBox);checkbox.setChecked(True);dialog.accept()
    QTimer.singleShot(0,apply_settings);window.settings()
    assert window.prefs.dense and all(row.height()==82 for row in window.cards)


def test_password_change_reencrypts_ui_preferences(window, app, monkeypatch):
    entries=seed_redesign(window);window.toggle_favorite(entries[0])
    before=window.prefs.path.read_bytes()
    monkeypatch.setattr(window,"authorize",lambda *args:True)
    def accept_new_password(dialog):
        dialog.password.setText("new test horse battery staple")
        dialog.confirm.setText("new test horse battery staple")
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(PasswordDialog,"exec",accept_new_password)
    window.change_password();assert window.prefs.path.read_bytes()!=before
    window.lock();window.password.setText("new test horse battery staple");window.unlock()
    assert window.vault.unlocked and window.prefs.favorites=={entries[0].id}


@pytest.mark.parametrize("size",[(1280,720),(1440,900),(853,480)])
def test_details_fit_without_any_scrollbars(window, app, size):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QScrollArea
    entry=seed_redesign(window)[0];window.resize(*size);window.show();app.processEvents()
    inspected=[]
    def inspect():
        dialog=window.detail_dialog;app.processEvents()
        assert dialog.scroller is None and not dialog.findChildren(QScrollArea)
        assert dialog.height()<=window.height()
        assert all(value.isVisible() for value in dialog.panel.values.values())
        assert dialog.content.rect().contains(dialog.panel.geometry().bottomRight())
        inspected.append(True);dialog.reject()
    QTimer.singleShot(0,inspect);window.open_details(entry.id)
    assert inspected


def test_navigation_backdrop_and_codes_are_opaque(window, app):
    seed_redesign(window);window.resize(1280,720);window.show();app.processEvents()
    image=window.grab().toImage();ratio=window.devicePixelRatioF()
    side=image.pixelColor(round(4*ratio),round((window.height()-95)*ratio))
    main=image.pixelColor(round((window.list_pane.x()+16+8)*ratio),round((window.height()-95)*ratio))
    assert side.alpha()==255 and main.alpha()==255
    assert window.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)


def test_quiet_button_hover_does_not_turn_yellow(window, app):
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QPushButton
    seed_redesign(window);window.show();app.processEvents()
    target=next(b for b in window.sidebar.findChildren(QPushButton) if b.text()=="Настройки")
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    QApplication.sendEvent(target,QEvent(QEvent.Type.Enter));QTest.qWait(180)
    pixel=target.grab().toImage().pixelColor(target.width()-8,target.height()//2)
    assert pixel.blue()>pixel.red() and pixel.blue()>pixel.green()


def test_settings_switch_has_clear_mouse_and_keyboard_state(window, app):
    from keylock.dialogs import SettingsDialog
    from PySide6.QtTest import QTest
    dialog=SettingsDialog(window);dialog.show();app.processEvents()
    assert not dialog.dense.isChecked()
    QTest.mouseClick(dialog.dense,Qt.MouseButton.LeftButton);assert dialog.dense.isChecked()
    QTest.keyClick(dialog.dense,Qt.Key.Key_Space);assert not dialog.dense.isChecked()
    dialog.reject();dialog.deleteLater()

"""Short-lived windows, tooltip geometry and first-frame checks."""
from pathlib import Path
from PySide6.QtCore import QEvent, QObject, Qt, QPoint
from PySide6.QtGui import QHelpEvent
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtTest import QTest
from keylock.dialogs import SettingsDialog
from keylock.demo import demo_entries
from keylock.components import GlassMenu
from test_ui import app, window


class Shows(QObject):
    def __init__(self):
        super().__init__()
        self.windows = []
        self.frames = []

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow():
            self.windows.append(type(obj).__name__)
        if event.type() == QEvent.Type.Paint and obj.objectName() == "selectPopup":
            self.frames.append(obj.geometry())
        return False


def prepare(w):
    w.resize(1140, 760)
    w.show()
    w.vault.save(demo_entries(), ["Личное", "Работа", "Финансы"])
    w.refresh()
    QTest.qWait(30)


def test_card_rebuild_never_shows_top_level_labels(window, app):
    prepare(window)
    watch = Shows()
    app.installEventFilter(watch)
    try:
        for query in ("ex", "", "AWS", ""):
            window.search.setText(query)
            app.processEvents()
        assert not watch.windows
        assert all(c.account.isVisible() for c in window.cards)
    finally:
        app.removeEventFilter(watch)


def help_at(widget):
    pt = widget.rect().center()
    QApplication.sendEvent(widget, QHelpEvent(QEvent.Type.ToolTip, pt, widget.mapToGlobal(pt)))
    QApplication.processEvents()


def test_hint_owned_by_host_not_code_font_or_desktop(window, app):
    prepare(window)
    for widget in (window.cards[0].copy, window.cards[0].code, window.cards[0].favorite):
        help_at(widget)
        hint = window.active_hint
        assert hint.isVisible() and not hint.isWindow() and hint.window() is window
        assert hint.face.pixelSize() == 12 and 25 <= hint.height() <= 30
        assert window.rect().contains(hint.geometry())
        bar = window.cards[0].progress
        assert not hint.geometry().intersects(bar.rect().translated(bar.mapTo(window, QPoint())))
        assert hint.text == widget.toolTip()
        app.sendEvent(widget, QEvent(QEvent.Type.Leave))
        assert not hint.isVisible() and not hint.text
    help_at(window.cards[0].code)
    window.lock()
    assert not hint.isVisible() and not hint.text
    help_at(window.password.eye)
    assert window.active_hint.owner is window.password.eye


def test_nav_single_selection_and_no_redundant_help(window, app):
    prepare(window)
    nav = window.groups
    for row in (1, 2, 0, 2):
        pt = nav.visualItemRect(nav.item(row)).center()
        QTest.mouseMove(nav.viewport(), pt)
        QTest.mouseClick(nav.viewport(), Qt.MouseButton.LeftButton, pos=pt)
        app.processEvents()
        assert nav.selectedItems() == [nav.item(row)]
        assert not nav.item(row).toolTip()
        help_at(nav.viewport())
        assert window.active_hint is None
    QTest.mouseMove(window.search)
    app.processEvents()
    assert not nav.viewport().underMouse()
    for button in window.side_actions + [window.lock_action]:
        help_at(button)
        assert window.active_hint is None


def check_alpha(widget):
    assert widget.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    assert widget.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert widget.windowFlags() & Qt.WindowType.NoDropShadowWindowHint
    if QApplication.platformName() == "windows":
        from ctypes import windll, c_void_p
        # WS_EX_LAYERED is required for translucent window corners on Windows.
        assert windll.user32.GetWindowLongW(c_void_p(int(widget.winId())), -20) & 0x80000
    image = widget.grab().toImage()
    r = image.rect()
    for point in (r.topLeft(), r.topRight(), r.bottomLeft(), r.bottomRight()):
        assert image.pixelColor(point).alpha() == 0
    assert image.pixelColor(r.center()).alpha() >= 240


def test_immediate_click_commits_once_without_hover(window, app):
    prepare(window)
    combo = window.sort_control
    combo.setCurrentIndex(combo.findData('manual'))
    activated = []
    combo.activated.connect(activated.append)
    QTest.mouseClick(combo, Qt.MouseButton.LeftButton)
    app.processEvents()
    view = combo.view()
    pt = view.visualRect(combo.model().index(0, 0)).center()
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=pt)
    assert not view.isVisible() and combo.currentData() == 'name_asc'
    assert activated == [0]
    combo.showPopup()
    QTest.keyClick(view, Qt.Key.Key_Down)
    QTest.keyClick(view, Qt.Key.Key_Return)
    assert not view.isVisible() and combo.currentData() == 'name_desc'
    assert activated == [0, 1]


def test_first_popup_frame_and_escape(window, app):
    prepare(window)
    dialog = SettingsDialog(window)
    dialog.show()
    QTest.qWait(30)
    watch = Shows()
    app.installEventFilter(watch)
    try:
        for combo in (dialog.language, dialog.auto_lock, dialog.clipboard_timeout, window.sort_control):
            if combo is window.sort_control:
                dialog.reject()
            for _ in range(2):
                watch.frames.clear()
                combo.showPopup()
                QTest.qWait(25)
                popup = combo.view().window()
                assert watch.frames and all(frame == popup.geometry() for frame in watch.frames)
                assert not QApplication.isEffectEnabled(Qt.UIEffect.UI_AnimateCombo)
                check_alpha(popup)
                QTest.keyClick(combo.view(), Qt.Key.Key_Escape)
                assert not popup.isVisible()
        menu = GlassMenu(window)
        menu.addAction("Edit")
        menu.popup(window.mapToGlobal(QPoint(250, 200)))
        QTest.qWait(15)
        check_alpha(menu)
        menu.close()
        window.sort_control.showPopup()
        window.lock()
        assert not window.sort_control.view().isVisible()
    finally:
        app.removeEventFilter(watch)
        dialog.deleteLater()


def test_installer_and_process_use_same_shell_identity():
    src = Path(__file__).resolve().parents[1]
    setup = (src / "installer/Keylock.iss").read_text(encoding="utf-8")
    assert setup.count('AppUserModelID: "QRchik.Desktop"') == 2
    assert setup.count('IconFilename: "{app}\\QRchik.ico"') == 2
    assert 'DestName: "QRchik.ico"' in setup
    assert 'c_wchar_p("QRchik.Desktop")' in (src / "keylock/ui.py").read_text(encoding="utf-8")


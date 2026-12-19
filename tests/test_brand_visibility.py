"""Visible feedback, input semantics, and Windows icon coverage."""
import pytest
from PySide6.QtCore import Qt, QSize
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLineEdit
from keylock.components import PasswordField
from keylock.i18n import set_language
from keylock.ui import icon
from test_ui import app, window


@pytest.mark.parametrize('lang,secret,show,hide', [
    ('ru', False, 'Показать пароль', 'Скрыть пароль'),
    ('en', False, 'Show password', 'Hide password'),
    ('ru', True, 'Показать ключ', 'Скрыть ключ'),
    ('en', True, 'Show secret key', 'Hide secret key'),
])
def test_visibility_feedback_when_empty_and_filled(app, lang, secret, show, hide):
    set_language(lang)
    field = PasswordField(secret=secret)
    try:
        field.resize(320, 42)
        field.show()
        field.setFocus()
        app.processEvents()
        eye = field.eye
        assert field.rect().contains(eye.geometry())
        assert eye.height() >= 32 and field.width() - eye.geometry().right() - 1 >= 8
        assert eye.toolTip() == eye.accessibleName() == show
        before = eye.grab().toImage()
        QTest.mouseClick(eye, Qt.MouseButton.LeftButton)
        assert field.hasFocus() and eye.isChecked()
        assert eye.toolTip() == eye.accessibleName() == hide
        assert field.echoMode() == QLineEdit.EchoMode.Normal
        assert before != eye.grab().toImage()
        field.setText('demo' * 24)
        QTest.mouseClick(eye, Qt.MouseButton.LeftButton)
        assert field.echoMode() == QLineEdit.EchoMode.Password and not eye.isChecked()
        assert field.text() == 'demo' * 24
        QTest.keyClick(field, Qt.Key.Key_Tab)
        assert eye.hasFocus()
        QTest.keyClick(eye, Qt.Key.Key_Space)
        assert eye.isChecked() and field.displayText() == field.text()
        field.selectAll()
        QTest.keyClick(field, Qt.Key.Key_Backspace)
        assert not eye.isChecked() and field.echoMode() == QLineEdit.EchoMode.Password
        field.toggle_visibility()
        field.clear()
        assert not eye.isChecked() and eye.toolTip() == show
    finally:
        field.close()
        field.deleteLater()
        set_language('ru')


def test_mascot_icon_and_lock_reset(window, app):
    artwork = icon()
    for size in (16, 20, 24, 32, 48, 64, 128, 256):
        assert QSize(size, size) in artwork.availableSizes()
        image = artwork.pixmap(QSize(size, size), 1.0).toImage()
        assert image.pixelColor(0, 0).alpha() == 0
        center = image.pixelColor(size // 2, size // 2)
        assert center.red() > 235 and center.green() > 140 and center.blue() < 130
    window.resize(1150, 790)
    window.show()
    app.processEvents()
    assert window.brand_logo.pixmap().deviceIndependentSize().width() == pytest.approx(56, abs=1)
    window.lock()
    app.processEvents()
    assert window.lock_symbol.pixmap().deviceIndependentSize().width() == pytest.approx(84, abs=1)
    window.password.eye.click()
    window.password.setText('test horse battery staple')
    window.unlock()
    window.lock()
    assert not window.password.text()
    assert not window.password.eye.isChecked()
    assert window.password.echoMode() == QLineEdit.EchoMode.Password


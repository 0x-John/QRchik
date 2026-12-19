"""Camera geometry and real QR decoding without touching a physical device."""
import cv2
import numpy as np
import pytest
import qrcode
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton, QScrollArea
from keylock.dialogs import ImportDialog, CameraDialog
from keylock.i18n import set_language, tr
from keylock.typography import load_fonts
from test_ui import app, window


class FakeCapture:
    released = False
    opened = True

    def isOpened(self):
        return self.opened

    def set(self, *args):
        return True

    def read(self):
        return True, self.data

    def release(self):
        self.released = True


@pytest.mark.parametrize('lang', ['ru', 'en'])
@pytest.mark.parametrize('size', [(760,420), (1240,820)])
def test_camera_fits_nested_modal(app, window, monkeypatch, lang, size):
    load_fonts()
    set_language(lang)
    capture = FakeCapture()
    monkeypatch.setattr(cv2, 'VideoCapture', lambda *args: capture)
    window.resize(*size)
    window.show()
    parent = ImportDialog(window, [], service=True)
    parent.show()
    dialog = CameraDialog(parent, parent.scan)
    try:
        dialog.show()
        for _ in range(100):
            if dialog.capture is capture:
                break
            QTest.qWait(20)
        assert dialog.capture is capture
        dialog.timer.stop()
        assert not dialog.findChildren(QScrollArea)
        initial = dialog.geometry()
        assert dialog.height() <= parent.height()
        for width, height in [(960,720), (1920,1080), (480,800)]:
            capture.data = np.zeros((height,width,3), dtype=np.uint8)
            dialog.frame()
            app.processEvents()
            assert dialog.geometry() == initial
            target = dialog.preview.frame_rect()
            assert dialog.preview.rect().contains(target)
            assert abs(target.width() - width * target.height()/height) < 2
            assert dialog.preview.geometry().bottom() < dialog.status.y()
            assert dialog.content.rect().contains(dialog.status.geometry())
            assert dialog.content.geometry().bottom() < dialog.foot.y()
        uri = 'otpauth://totp/Preview:demo?secret=JBSWY3DPEHPK3PXP&issuer=Preview'
        capture.data = np.array(qrcode.make(uri).get_image().convert('RGB'))
        dialog.frame()
        app.processEvents()
        assert parent.preview.count() == 1
        assert dialog.status.text() == parent.status.text()
        dialog.status.setText('Test message ' * 14)
        QTest.qWait(30)
        assert dialog.status.height() >= dialog.status.heightForWidth(dialog.status.width())
        assert dialog.preview.geometry().bottom() < dialog.status.y()
        assert dialog.content.rect().contains(dialog.status.geometry())
        done = dialog.foot.findChild(QPushButton)
        assert done.text() == tr('Готово') and dialog.foot.rect().contains(done.geometry())
        if lang == 'en':
            QTest.mouseClick(done, Qt.MouseButton.LeftButton)
        else:
            QTest.keyClick(dialog, Qt.Key.Key_Escape)
        assert not dialog.isVisible() and capture.released and dialog.preview.image.isNull()
    finally:
        dialog.reject()
        parent.reject()
        dialog.deleteLater()
        parent.deleteLater()
        set_language('ru')


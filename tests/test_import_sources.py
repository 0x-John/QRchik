"""Only generated QR images and simulated desktop/clipboard, even on a real PC."""
import io
import pytest
import qrcode
from test_ui import app, window
from test_core import migration
from PySide6.QtCore import QMimeData, QPoint, Qt, QTimer, QUrl, QRect
from PySide6.QtGui import QImage, QDragEnterEvent, QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from keylock import screen_qr
from keylock.dialogs import ImportDialog
from keylock.i18n import set_language
from keylock.typography import load_fonts

URI='otpauth://totp/Public:demo?secret=JBSWY3DPEHPK3PXP&issuer=Public'
LEFT=Qt.MouseButton.LeftButton
CTRL=Qt.KeyboardModifier.ControlModifier


def qr(text):
    stream=io.BytesIO()
    qrcode.make(text).save(stream,format='PNG')
    return QImage.fromData(stream.getvalue())


class Clipboard:
    def __init__(self):
        self.data=QMimeData()
        self.reads=0
    def mimeData(self):
        self.reads+=1
        return self.data
    def image(self):
        return self.data.imageData()


@pytest.fixture
def view(window,app,monkeypatch):
    load_fonts()
    window.show()
    clip=Clipboard()
    monkeypatch.setattr(QApplication,'clipboard',lambda:clip)
    dialog=ImportDialog(window,['Work'],'Work',service=True)
    dialog.show()
    QTest.qWait(35)
    yield dialog,clip
    dialog.reject()
    dialog.deleteLater()
    app.processEvents()


def test_explicit_paste_preview_and_group(view,window):
    dialog,clip=view
    assert clip.reads==0
    clip.data.setImageData(qr(URI))
    QTest.keyClick(dialog.text,Qt.Key.Key_V,CTRL)
    assert dialog.preview.count()==1 and dialog.commit.isEnabled()
    assert not window.vault.entries and dialog.text.text()==''
    QTest.mouseClick(dialog.clipboard_button,LEFT)
    assert dialog.preview.count()==1
    dialog.submit()
    assert [(e.account,e.group) for e in dialog.result_entries]==[('demo','Work')]


def test_empty_and_malformed_then_link(view):
    dialog,clip=view
    QTest.mouseClick(dialog.clipboard_button,LEFT)
    assert dialog.error.isVisible() and not dialog.commit.isEnabled()
    blank=QImage(100,100,QImage.Format.Format_RGB32)
    blank.fill(Qt.GlobalColor.white)
    clip.data.setImageData(blank)
    QTest.keyClick(dialog.screen_button,Qt.Key.Key_V,CTRL)
    assert 'QR' in dialog.error.text() and not dialog.commit.isEnabled()
    clip.data.clear()
    clip.data.setText('part')
    QTest.keyClick(dialog.text,Qt.Key.Key_V,CTRL)
    assert dialog.text.text()=='part'
    clip.data.setText(URI)
    QTest.keyClick(dialog.text,Qt.Key.Key_V,CTRL)
    assert dialog.preview.count()==1 and dialog.error.isHidden() and not dialog.text.text()


def test_transparent_image_pasted_on_button(view):
    dialog,clip=view
    mask=qr(URI).convertToFormat(QImage.Format.Format_Grayscale8)
    mask.invertPixels()
    image=QImage(mask.size(),QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.black)
    image.setAlphaChannel(mask)
    image.setDevicePixelRatio(1.5)
    clip.data.setImageData(image)
    QTest.keyClick(dialog.screen_button,Qt.Key.Key_V,CTRL)
    assert dialog.preview.count()==1 and dialog.commit.isEnabled()


def test_native_pointer_hit_message_for_other_window(window):
    from ctypes import wintypes
    from keylock.chrome import resize_hit
    message=wintypes.MSG()
    message.message=0x84
    assert resize_hit(window,message) is None


def drop(dialog,urls):
    data=QMimeData()
    data.setUrls(urls)
    pos=dialog.rect().center()
    args=(Qt.DropAction.CopyAction,data,LEFT,Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(dialog,QDragEnterEvent(pos,*args))
    event=QDropEvent(pos,*args)
    QApplication.sendEvent(dialog,event)
    return event.isAccepted()


def test_mixed_three_part_transfer_and_drop(view,tmp_path,monkeypatch):
    dialog,clip=view
    parts=[qr(migration(version=2,size=3,index=i)) for i in range(3)]
    path=tmp_path/'part.png'
    assert parts[2].save(str(path))
    assert not drop(dialog,[QUrl('https://example.invalid/ignore.png')])
    assert not dialog.commit.isEnabled()
    assert drop(dialog,[QUrl.fromLocalFile(str(path))])
    assert dialog.preview.count()==1 and not dialog.commit.isEnabled()
    clip.data.setImageData(parts[0])
    QTest.keyClick(dialog.preview,Qt.Key.Key_V,CTRL)
    assert dialog.preview.count()==2 and not dialog.commit.isEnabled()
    monkeypatch.setattr('keylock.dialogs.pick_region',lambda _:parts[1])
    QTest.mouseClick(dialog.screen_button,LEFT)
    assert dialog.preview.count()==3 and dialog.commit.isEnabled()
    dialog.submit()
    assert [entry.account for entry in dialog.result_entries]==['alice0','alice1','alice2']


@pytest.mark.parametrize('action',['drag','escape','right','lock','failure'])
def test_region_selection(view,window,app,monkeypatch,action):
    dialog,clip=view
    captured=[]
    def grab(screen,rect):
        captured.append(rect)
        return QImage() if action=='failure' else qr(URI)
    monkeypatch.setattr(screen_qr,'grab_region',grab)
    visible=[]
    def interact():
        picker=dialog.findChild(screen_qr.RegionPicker)
        shade=picker.shades[0]
        visible.append(shade.isVisible())
        if action=='escape':
            QTest.keyClick(shade,Qt.Key.Key_Escape)
        elif action=='right':
            QTest.mouseClick(shade,Qt.MouseButton.RightButton)
        else:
            QTest.mousePress(shade,LEFT,pos=QPoint(320,300))
            QTest.mouseMove(shade,QPoint(35,12))
            QTest.mouseRelease(shade,LEFT,pos=QPoint(35,12))
            if action=='lock':window.lock()
    timer=QTimer(dialog)
    timer.setSingleShot(True)
    timer.timeout.connect(interact)
    timer.start(50)
    guard=QTimer(dialog)
    guard.setSingleShot(True)
    guard.timeout.connect(window.lock)
    guard.start(1800)
    QTest.mouseClick(dialog.screen_button,LEFT)
    guard.stop()
    assert visible==[True]
    assert captured==([QRect(35,12,286,289)] if action in ('drag','failure') else [])
    assert dialog.commit.isEnabled()==(action=='drag')
    assert dialog.isVisible()==window.vault.unlocked==(action!='lock')
    assert window.windowOpacity()==dialog.windowOpacity()==1
    assert clip.reads==0 and not window.vault.entries
    if action=='failure':assert dialog.error.isVisible()


@pytest.mark.parametrize('lang,size',[('ru',(760,420)),('en',(760,420)),('ru',(1400,850)),('en',(1400,850))])
def test_source_controls_fit(window,app,lang,size):
    load_fonts()
    set_language(lang)
    window.resize(*size)
    window.show()
    dialog=ImportDialog(window,[],service=True)
    try:
        dialog.show()
        dialog.scan(migration(version=2,size=3,index=0))
        QTest.qWait(50)
        for b in (dialog.screen_button,dialog.clipboard_button,dialog.camera_button,dialog.file_button,dialog.manual_button,dialog.commit):
            assert b.width()>=b.fontMetrics().horizontalAdvance(b.text())+56
            assert b.parentWidget().rect().contains(b.geometry())
        assert dialog.content.width()<=dialog.scroller.viewport().width()
        assert dialog.height()<=window.height()
        bar=dialog.scroller.verticalScrollBar()
        bar.setValue(bar.maximum())
        assert dialog.group.mapTo(dialog.scroller.viewport(),QPoint()).y()>=0
    finally:
        dialog.reject()
        dialog.deleteLater()
        set_language('ru')


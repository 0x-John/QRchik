"""Material boundary and cache tests, using synthetic accounts only."""
import numpy as np
from PySide6.QtCore import Qt,QPoint
from PySide6.QtWidgets import QFrame,QVBoxLayout
from PySide6.QtTest import QTest
from keylock.glass import GlassPanel,AmbientBackdrop
from keylock.components import GlassMenu
from test_ui import app,window,seed_redesign

def matrix(pixmap):
    image=pixmap.toImage().convertToFormat(__import__("PySide6.QtGui",fromlist=["QImage"]).QImage.Format.Format_RGBA8888)
    return np.frombuffer(image.bits(),np.uint8).reshape(image.height(),image.bytesPerLine()//4,4).copy()

def test_glass_never_falls_back_to_account_window_render(window,app,monkeypatch):
    seed_redesign(window);window.show();app.processEvents();QTest.qWait(30)
    def forbidden(*args):raise AssertionError("Sensitive window must never be captured for a material")
    monkeypatch.setattr(window,"render",forbidden)
    panel=window.list_pane
    assert panel._resolve_source() is window.ambient_backdrop
    panel.refreshBackdrop();assert panel._backdrop_pix is not None

def test_unbound_glass_does_not_sample_its_parent(app,monkeypatch):
    parent=QFrame();layout=QVBoxLayout(parent);panel=GlassPanel();layout.addWidget(panel)
    parent.show();app.processEvents()
    monkeypatch.setattr(parent,"render",lambda *args:(_ for _ in ()).throw(AssertionError("Unexpected capture")))
    panel.refreshBackdrop();assert panel._resolve_source() is None and panel._backdrop_pix is None
    parent.close();parent.deleteLater()

def test_totp_ticks_reuse_blurred_material(window,app):
    seed_redesign(window);window.show();app.processEvents();QTest.qWait(40)
    panel=window.list_pane;before=panel.refresh_count
    paints=panel.material_paint_count
    assert before>0 and not panel._live_timer.isActive()
    for _ in range(5):window.tick();panel.update();app.processEvents()
    assert panel.refresh_count==before
    assert paints>0 and panel.material_paint_count==paints

def test_material_cache_invalidates_on_tint_change(window,app):
    seed_redesign(window);window.show();app.processEvents();QTest.qWait(40)
    from PySide6.QtGui import QColor
    panel=window.list_pane;before=panel.material_paint_count
    panel.setProperty("tintColor",QColor(40,45,50,160));app.processEvents();panel.grab()
    assert panel.material_paint_count==before+1

def test_glass_blur_changes_real_decorative_pixels(window,app):
    seed_redesign(window);window.resize(1280,720);window.show();app.processEvents()
    panel=window.list_pane
    panel.setProperty("blurRadius",0);panel.refreshBackdrop();sharp=matrix(panel._backdrop_pix)
    panel.setProperty("blurRadius",40);panel.refreshBackdrop();blurred=matrix(panel._backdrop_pix)
    assert np.abs(sharp[20:-20,20:-20,:3].astype(float)-blurred[20:-20,20:-20,:3]).mean()>.2
    assert panel._backdrop_pix.devicePixelRatio()==panel.devicePixelRatioF()

def test_menu_material_does_not_cover_action_text(window,app):
    window.show();app.processEvents()
    menu=GlassMenu(window);menu.addAction("Скопировать код");menu.addAction("Показать детали")
    menu.popup(window.mapToGlobal(QPoint(400,220)));app.processEvents();QTest.qWait(10)
    assert not menu._background.isNull() and not menu._glass.isVisible()
    image=matrix(menu.grab());assert (image[12:35,20:-20,:3].mean(axis=2)>215).sum()>10
    menu.close();menu.deleteLater()

def test_scrolling_large_vault_refreshes_newly_visible_codes(window,app,monkeypatch):
    import time
    from keylock.otp import Entry
    entries=[Entry.make(f"Service {i:03}","public@example.com","JBSWY3DPEHPK3PXP") for i in range(150)]
    window.timer.stop();window.vault.save(entries,[]);window.refresh();window.resize(1280,720);window.show();app.processEvents()
    last=window.cards[-1];previous=last.code.text()
    stamp=time.time()+31
    while last.entry.code(stamp)==previous.replace(" ",""):stamp+=30
    monkeypatch.setattr(time,"time",lambda:stamp)
    window.scroll.verticalScrollBar().setValue(window.scroll.verticalScrollBar().maximum());app.processEvents()
    raw=last.entry.code(stamp)
    assert last.code.text()==raw[:3]+" "+raw[3:]
    assert last.code.text()!=previous
    window.search.setText("Service 149");app.processEvents()
    assert len(window.cards)==1 and window.cards[0].entry.issuer=="Service 149"

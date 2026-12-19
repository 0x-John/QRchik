import os,time,json
import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog
from keylock.preferences import MAGIC,Preferences
from keylock.vault import canonical,wipe,VaultError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from test_preferences import prefs
from test_ui import app,window,seed_redesign

def test_previous_preferences_keep_favorites_and_gain_safe_defaults(prefs):
    entry=prefs.vault.entries[0];payload=canonical({'favorites':[entry.id],'recent':{entry.id:123},'dense':True})
    key=prefs._key();nonce=os.urandom(12)
    try:prefs.path.write_bytes(MAGIC+nonce+AESGCM(bytes(key)).encrypt(nonce,payload,MAGIC+prefs.vault.salt))
    finally:wipe(key)
    assert prefs.load() and prefs.favorites=={entry.id} and prefs.recent=={entry.id:123} and prefs.dense
    assert prefs.auto_lock_seconds==120 and prefs.clipboard_seconds==15

def test_protection_intervals_are_encrypted_without_rewriting_vault(prefs):
    original=prefs.vault.path.read_bytes();prefs.auto_lock_seconds=300;prefs.clipboard_seconds=5;prefs.save()
    assert b'auto_lock_seconds' not in prefs.path.read_bytes()
    prefs.clear();assert prefs.load() and (prefs.auto_lock_seconds,prefs.clipboard_seconds)==(300,5)
    assert prefs.vault.path.read_bytes()==original

@pytest.mark.parametrize('invalid',[True,-1,999,'120'])
def test_invalid_interval_cannot_be_saved(prefs,invalid):
    prefs.auto_lock_seconds=invalid
    with pytest.raises(VaultError):prefs.save()

def test_settings_save_cancel_and_reunlock(window,app):
    def accept():
        d=app.activeModalWidget();d.auto_lock.setCurrentIndex(d.auto_lock.findData(300));d.clipboard_timeout.setCurrentIndex(d.clipboard_timeout.findData(5));d.accept()
    QTimer.singleShot(0,accept);window.settings()
    assert (window.prefs.auto_lock_seconds,window.prefs.clipboard_seconds)==(300,5)
    def cancel():
        d=app.activeModalWidget();d.auto_lock.setCurrentIndex(d.auto_lock.findData(30));d.reject()
    QTimer.singleShot(0,cancel);window.settings()
    assert window.prefs.auto_lock_seconds==300
    window.lock();window.password.setText('test horse battery staple');window.unlock()
    assert (window.prefs.auto_lock_seconds,window.prefs.clipboard_seconds)==(300,5)

def test_custom_auto_lock_threshold_is_used(window,app,monkeypatch):
    import keylock.ui as ui
    window.timer.stop();window.prefs.auto_lock_seconds=300
    now=1000.;wall=1700000000.
    monkeypatch.setattr(ui.time,'monotonic',lambda:now);monkeypatch.setattr(ui.time,'time',lambda:wall)
    window.last_activity=now-299;window.last_tick=now;window.last_wall=wall
    window.tick();assert window.vault.unlocked
    window.last_activity=now-300;window.tick();assert not window.vault.unlocked

def test_copy_and_pending_deadline_use_configured_clipboard_interval(window,app,monkeypatch):
    import keylock.ui as ui
    entry=seed_redesign(window)[0];window.timer.stop();window.prefs.clipboard_seconds=5
    monkeypatch.setattr(ui,'private_clipboard',lambda *args:True);monkeypatch.setattr(ui,'clipboard_sequence',lambda:7)
    monkeypatch.setattr(ui.time,'monotonic',lambda:100.)
    window.copy_code(entry);assert window.clipboard_deadline==105.
    cleared=[]
    def clear():cleared.append(True);window.clipboard_id=None
    monkeypatch.setattr(window,'clear_clipboard',clear)
    window.last_activity=100.;window.last_tick=100.;window.last_wall=ui.time.time()
    monkeypatch.setattr(ui.time,'monotonic',lambda:105.1);window.tick()
    assert cleared and window.vault.unlocked

def test_settings_disk_failure_retains_old_intervals(window,app,monkeypatch):
    monkeypatch.setattr(window,'save_preferences',lambda:False)
    def accept():
        d=app.activeModalWidget();d.auto_lock.setCurrentIndex(d.auto_lock.findData(600));d.clipboard_timeout.setCurrentIndex(d.clipboard_timeout.findData(30));d.accept()
    QTimer.singleShot(0,accept);window.settings()
    assert (window.prefs.auto_lock_seconds,window.prefs.clipboard_seconds)==(120,15)

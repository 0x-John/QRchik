import ast,json,os,time
from pathlib import Path
from dataclasses import replace
import pytest
from PySide6.QtCore import QTimer,Qt
from PySide6.QtWidgets import QDialog,QLabel,QPushButton
from keylock.i18n import tr,set_language,get_language,save_language,load_language,language_path
from keylock.translations import EN
from keylock.dialogs import EntryDialog,ImportDialog,SettingsDialog,PasswordDialog
from keylock.ui import Window
from keylock.storage import vault_path
from keylock.preferences import MAGIC
from keylock.vault import canonical,wipe
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from test_ui import app,window,seed_redesign
from test_preferences import prefs

@pytest.fixture(autouse=True)
def language_reset():
    set_language('ru');yield;set_language('ru')

def test_language_save_cancel_restart_keeps_user_content(window,app):
    from keylock.otp import Entry
    entry=replace(Entry.make('Настройки','Все записи','JBSWY3DPEHPK3PXP'),group='Без группы')
    window.vault.merge([entry]);window.refresh();window.search.setText('Настройки')
    window.toggle_favorite(entry);original=window.vault.path.read_bytes()
    def change(language,accept):
        def choose():
            d=app.activeModalWidget();d.language.setCurrentIndex(d.language.findData(language));d.accept() if accept else d.reject()
        QTimer.singleShot(0,choose);window.settings();app.processEvents()
    change('en',False);assert get_language()=='ru' and not language_path(window.vault.path).exists()
    change('en',True)
    assert get_language()=='en' and window.heading.full_text=='All accounts'
    assert window.search.text()=='Настройки' and len(window.cards)==1
    row=window.cards[0];assert row.title.full_text=='Настройки' and row.account.full_text=='Все записи' and row.group.full_text=='Без группы'
    assert entry.id in window.prefs.favorites and window.vault.path.read_bytes()==original
    assert json.loads(language_path(window.vault.path).read_text())=={'language':'en'}
    window.lock();assert window.lock_title.text()=='Vault locked'
    window.password.setText('test horse battery staple');window.unlock()
    assert window.vault.unlocked and window.heading.full_text=='All accounts'
    restarted=Window(window.vault.path)
    try:assert restarted.lock_title.text()=='Vault locked' and restarted.password.placeholderText()=='Enter master password'
    finally:restarted.close()
    change('ru',True);assert window.heading.full_text=='Все записи'

def test_english_add_import_validation_and_pluralization(window,app):
    from test_core import migration
    seed_redesign(window);set_language('en');window.rebuild_language();app.processEvents()
    assert window.subtitle.text()=='2 accounts · 0 groups'
    manual=EntryDialog(window,[]);assert manual.secret.placeholderText()=='Enter or paste the secret key'
    manual.issuer.setText('Example');manual.secret.setText('!');manual.submit()
    assert manual.error.text()=='The key must use Base32: letters A–Z and digits 2–7.'
    manual.reject();manual.deleteLater()
    imported=ImportDialog(window,[],service=True);imported.scan(migration(version=2,size=29))
    assert imported.status.text()=='QR codes scanned: 1 of 29. Accounts: 1.'
    assert imported.commit.text()=='Add (1)' and not imported.commit.isEnabled()
    imported.reject();imported.deleteLater()
    settings=SettingsDialog(window)
    assert settings.auto_lock.itemText(0)=='Never' and settings.dense.accessibleName()=='Compact list'
    assert settings.clipboard_timeout.itemData(settings.clipboard_timeout.count()-1)==30
    settings.reject();settings.deleteLater()
    assert tr('Неподдерживаемая версия переноса Google: 8. Поддерживаются версии 1 и 2.')=='Unsupported Google transfer version: 8. Versions 1 and 2 are supported.'

def test_language_write_failure_keeps_current_ui(window,app,monkeypatch):
    import keylock.ui as ui
    def fail(*args):raise OSError('denied')
    monkeypatch.setattr(ui,'save_language',fail);errors=[];monkeypatch.setattr(window,'error',errors.append)
    def choose():
        d=app.activeModalWidget();d.language.setCurrentIndex(d.language.findData('en'));d.accept()
    QTimer.singleShot(0,choose);window.settings()
    assert errors and get_language()=='ru' and window.heading.full_text=='Все записи'

@pytest.mark.parametrize('payload',[b'{}',b'[]',b'{"language":"xx"}',b'x'*257])
def test_malformed_language_is_safe_default(tmp_path,payload):
    path=tmp_path/'vault.kvault';language_path(path).write_bytes(payload);set_language('en')
    assert load_language(path)=='ru'

def test_never_idle_lock_still_locks_on_sleep(window,monkeypatch):
    import keylock.ui as ui
    now=10000.;wall=1700000000.;window.timer.stop();window.prefs.auto_lock_seconds=0
    monkeypatch.setattr(ui.time,'monotonic',lambda:now);monkeypatch.setattr(ui.time,'time',lambda:wall)
    window.last_activity=0;window.last_tick=now;window.last_wall=wall
    window.tick();assert window.vault.unlocked
    window.last_tick=now-11;window.tick();assert not window.vault.unlocked

def test_never_and_clipboard_migration_preserve_encrypted_metadata(prefs):
    entry=prefs.vault.entries[0];original=prefs.vault.path.read_bytes()
    payload=canonical({'favorites':[entry.id],'recent':{entry.id:123},'dense':True,'auto_lock_seconds':0,'clipboard_seconds':60})
    key=prefs._key();nonce=os.urandom(12)
    try:prefs.path.write_bytes(MAGIC+nonce+AESGCM(bytes(key)).encrypt(nonce,payload,MAGIC+prefs.vault.salt))
    finally:wipe(key)
    assert prefs.load() and prefs.auto_lock_seconds==0 and prefs.clipboard_seconds==30
    assert prefs.favorites=={entry.id} and prefs.recent=={entry.id:123} and prefs.dense
    prefs.save();prefs.clear();assert prefs.load() and prefs.auto_lock_seconds==0
    assert prefs.vault.path.read_bytes()==original

def test_installed_storage_is_separate_from_binaries(tmp_path,monkeypatch):
    base=tmp_path/'program';base.mkdir();local=tmp_path/'user';monkeypatch.setenv('LOCALAPPDATA',str(local))
    assert vault_path(base)==base/'data'/'vault.kvault'
    (base/'installed.marker').touch()
    assert vault_path(base)==local/'Keylock'/'data'/'vault.kvault'
    assert not (local/'Keylock').exists() # resolving a path does not create a vault

def test_sidebar_does_not_duplicate_add_and_has_no_device_caption(window):
    assert [b.text() for b in window.side_actions]==['Создать группу','Резервные копии','Настройки']
    assert not hasattr(window,'device_hint')

def test_catalog_covers_every_explicit_ui_message():
    import re
    root=Path(__file__).parents[1]/'keylock'
    for name in ('ui.py','dialogs.py','components.py','chrome.py'):
        for node in ast.walk(ast.parse((root/name).read_text(encoding='utf-8'))):
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='tr' and node.args and isinstance(node.args[0],ast.Constant):
                source=node.args[0].value
                assert not re.search('[А-Яа-яЁё]',source) or source in EN,(name,source)
    for source,target in EN.items():
        assert sorted(re.findall(r'\{\d+[^}]*\}',source))==sorted(re.findall(r'\{\d+[^}]*\}',target))

def test_standard_qt_controls_follow_language(app):
    from PySide6.QtCore import QCoreApplication
    set_language('ru');assert QCoreApplication.translate('QLineEdit','&Copy')=='&Копировать'
    set_language('en');assert QCoreApplication.translate('QLineEdit','&Copy')=='&Copy'

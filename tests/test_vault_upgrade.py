"""Only synthetic local data. Exercise both supported formats and interrupted commits."""
import json
import os
from dataclasses import replace
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from nacl.pwhash import argon2id
from keylock import vault as storage
from keylock.vault import Vault, VaultError, b64, canonical, unpack, wipe, password_advice
from keylock.otp import Entry
from keylock.preferences import Preferences
from test_ui import app

PASS = "Прежний тестовый пароль 123!"
NEW = "new unrelated password for tests"


def old_file(entries, salt, key):
    header = {"format":"keylock","version":1,"kdf":{
        "name":"argon2id","opslimit":3,"memlimit":67108864,"salt":b64(salt)}}
    plain = canonical({"schema":1,"entries":[e.to_dict() for e in entries],
                       "groups":["Работа","Пустая"]})
    nonce = os.urandom(12)
    encrypted = AESGCM(bytes(key)).encrypt(nonce, plain, b"Keylock vault\x00" + canonical(header))
    return canonical({**header,"nonce":b64(nonce),"ciphertext":b64(encrypted)})


@pytest.fixture
def profile(tmp_path):
    v = Vault(tmp_path / "vault.kvault")
    v.salt = os.urandom(16)
    v.key = bytearray(argon2id.kdf(32, PASS.encode(), v.salt, opslimit=3, memlimit=67108864))
    entries = [replace(Entry.make("Service","demo","JBSWY3DPEHPK3PXP"), group="Работа"),
               Entry.make("Тест", "user", "GEZDGNBVGY3TQOJQ", "SHA512", 8, 60)]
    v.entries = entries
    v.path.write_bytes(old_file(entries, v.salt, v.key))
    backup = v.path.with_suffix(".kvault.bak")
    backup.write_bytes(old_file(entries[:1], v.salt, v.key))
    prefs = Preferences(v)
    prefs.favorites = {entries[0].id}
    prefs.recent = {entries[1].id:123}
    prefs.order = [entries[1].id, entries[0].id]
    prefs.sort_modes["all"] = "manual"
    prefs.dense = True
    prefs.auto_lock_seconds = 0
    prefs.clipboard_seconds = 5
    prefs.save()
    v.lock()
    return v, entries, backup, prefs


def assert_v2(path):
    doc = json.loads(path.read_bytes())
    assert doc["version"] == 2 and doc["kdf"]["opslimit"] == 3
    assert doc["kdf"]["memlimit"] == 268435456


def verify_profile(profile):
    v, entries, backup, prefs = profile
    assert v.entries == entries and sorted(v.groups) == ["Пустая","Работа"]
    assert prefs.load() and prefs.favorites == {entries[0].id} and prefs.dense
    assert prefs.order == [entries[1].id,entries[0].id] and prefs.sort_modes["all"] == "manual"
    assert prefs.recent == {entries[1].id:123}
    assert (prefs.auto_lock_seconds,prefs.clipboard_seconds) == (0,5)
    assert_v2(v.path)
    assert_v2(backup)
    assert not Path(str(prefs.path)+".next").exists()
    prior, key, _, _ = unpack(backup.read_bytes(), PASS)
    wipe(key)
    assert prior == entries[:1]


def test_upgrade_preserves_every_field_and_legacy_import(profile, tmp_path):
    v, entries, backup, prefs = profile
    old = v.path.read_bytes()
    old_ui = prefs.path.read_bytes()
    exported = tmp_path / "export.kvault"
    exported.write_bytes(old)
    assert v.unlock(PASS)
    verify_profile(profile)
    assert v.verify(PASS) and not v.verify(NEW)
    assert old_ui != prefs.path.read_bytes()
    assert json.loads(old)["kdf"]["salt"] != json.loads(v.path.read_bytes())["kdf"]["salt"]
    v.lock()
    snapshots = {p:p.read_bytes() for p in (v.path,backup,prefs.path)}
    assert not v.unlock(PASS)
    assert all(p.read_bytes()==raw for p,raw in snapshots.items())
    restored,key,_,groups = unpack(exported.read_bytes(), PASS)
    wipe(key)
    assert restored == entries and set(groups)==set(v.groups) and exported.read_bytes()==old
    fresh = tmp_path / "new.kvault"
    v.export(fresh, NEW)
    assert_v2(fresh)
    assert json.loads(fresh.read_bytes())["kdf"]["salt"] != json.loads(v.path.read_bytes())["kdf"]["salt"]
    restored,key,_,_ = unpack(fresh.read_bytes(), NEW)
    wipe(key)
    assert restored == entries
    for target in (prefs.path, Path(str(prefs.path)+".next"), Path(str(v.path)+".language.json")):
        with pytest.raises(VaultError):
            v.export(target, NEW)


@pytest.mark.parametrize("target",["vault.kvault.ui.next","vault.kvault.bak","vault.kvault","vault.kvault.ui"])
def test_failed_replace_can_resume_after_restart(profile, monkeypatch, target):
    v, entries, backup, prefs = profile
    real = os.replace
    def fail(src, dst):
        if Path(dst).name == target:
            raise OSError("simulated storage error")
        return real(src,dst)
    with monkeypatch.context() as m:
        m.setattr(os,"replace",fail)
        with pytest.raises((OSError,VaultError)):
            v.unlock(PASS)
    assert not v.unlocked and not v.entries
    reopened = Vault(v.path)
    reopened.unlock(PASS)
    verify_profile((reopened,entries,backup,Preferences(reopened)))


@pytest.mark.parametrize("failure",["password","memory","settings","tamper","backup"])
def test_no_profile_writes_on_failure(profile, monkeypatch, failure):
    v, _, backup, prefs = profile
    if failure=="memory":
        kdf = argon2id.kdf
        def fail(*a, **kwargs):
            if kwargs["memlimit"] > 67108864:
                raise RuntimeError("allocation failed")
            return kdf(*a, **kwargs)
        monkeypatch.setattr(argon2id,"kdf",fail)
    if failure=="settings":
        prefs.path.write_bytes(b"bad")
    if failure=="backup":
        backup.write_bytes(b"bad")
    if failure=="tamper":
        doc=json.loads(v.path.read_bytes())
        doc["version"]=2
        doc["kdf"]["memlimit"]=268435456
        v.path.write_bytes(canonical(doc))
    snapshots={p:p.read_bytes() for p in v.path.parent.iterdir()}
    with pytest.raises(VaultError):
        v.unlock(NEW if failure=="password" else PASS)
    assert not v.unlocked
    assert snapshots=={p:p.read_bytes() for p in v.path.parent.iterdir()}


def test_header_allows_only_fixed_profiles(profile, monkeypatch):
    v,_,_,_=profile
    doc=json.loads(v.path.read_bytes())
    monkeypatch.setattr(storage,"derive",lambda *a:pytest.fail("unexpected derivation"))
    for ver,mem in [(2,67108864),(1,268435456),(True,67108864),(3,268435456),(2,2**60)]:
        doc["version"]=ver
        doc["kdf"]["memlimit"]=mem
        with pytest.raises(VaultError):
            unpack(canonical(doc),PASS)


def test_gui_first_unlock_preserves_language_and_credentials(profile, app):
    from keylock.ui import Window
    from keylock.i18n import set_language
    v,entries,backup,_=profile
    path = Path(str(v.path)+".language.json")
    path.write_bytes(b'{"language":"en"}')
    w = Window(v.path)
    try:
        w.show()
        w.password.setText(PASS)
        w.unlock_button.click()
        app.processEvents()
        verify_profile((w.vault, entries, backup, w.prefs))
        assert w.heading.full_text == "All accounts"
        assert [c.entry for c in w.cards]==entries[::-1]
        assert "upgraded" in w.notice.full_text
        assert not w.password.text()
        assert path.read_bytes()==b'{"language":"en"}'
    finally:
        w.close()
        set_language("ru")


def test_password_hints_do_not_require_new_password():
    assert "12" in password_advice("abc")
    assert "шаблон" in password_advice("password123456")
    assert "16" in password_advice("public demo12")
    assert "шаблон" in password_advice(PASS)
    assert "уникален" in password_advice("яблоня марка компас листок")


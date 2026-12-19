from dataclasses import replace
import pytest
from keylock.otp import Entry
from keylock.vault import Vault, VaultError
from keylock.preferences import Preferences, MAX_SIZE


@pytest.fixture
def prefs(tmp_path):
    vault=Vault(tmp_path/"vault.kvault");vault.create("public preferences password")
    vault.save([Entry.make("Public Service","public-account","JBSWY3DPEHPK3PXP")])
    result=Preferences(vault)
    yield result
    vault.lock();result.clear()


def test_metadata_encrypted_roundtrip_never_rewrites_vault(prefs):
    original=prefs.vault.path.read_bytes();entry=prefs.vault.entries[0]
    prefs.favorites.add(entry.id);prefs.recent[entry.id]=1234567890;prefs.dense=True;prefs.save()
    raw=prefs.path.read_bytes()
    assert prefs.vault.path.read_bytes()==original
    for value in (entry.id,entry.issuer,entry.account,entry.secret,"1234567890"):
        assert value.encode() not in raw
    prefs.clear();assert prefs.load()
    assert prefs.favorites=={entry.id} and prefs.recent=={entry.id:1234567890} and prefs.dense
    prefs.save();assert prefs.path.read_bytes()!=raw


def test_damaged_metadata_resets_only_ui(prefs):
    entry=prefs.vault.entries[0];prefs.favorites.add(entry.id);prefs.save()
    raw=bytearray(prefs.path.read_bytes());raw[-1]^=1;prefs.path.write_bytes(raw)
    assert not prefs.load() and not prefs.favorites and not prefs.recent
    assert prefs.vault.unlocked and prefs.vault.entries==[entry]


def test_metadata_password_rotation_and_old_key_denial(prefs):
    entry=prefs.vault.entries[0];prefs.favorites.add(entry.id);prefs.save()
    original=prefs.path.read_bytes()
    prefs.vault.change_password("new public preferences password")
    # UI calls save after successful vault password rotation, using the new key.
    prefs.save();new=prefs.path.read_bytes();assert new!=original
    prefs.clear();assert prefs.load() and prefs.favorites=={entry.id}
    prefs.path.write_bytes(original)
    assert not prefs.load() and prefs.vault.unlocked


def test_metadata_locked_guard_and_removed_entries(prefs):
    entry=prefs.vault.entries[0];prefs.favorites.add(entry.id);prefs.recent[entry.id]=123;prefs.save()
    prefs.vault.save([]);prefs.clear();assert prefs.load()
    assert not prefs.favorites and not prefs.recent
    prefs.vault.lock()
    with pytest.raises(VaultError):prefs.save()


def test_oversized_metadata_does_not_block_vault(prefs):
    prefs.path.write_bytes(b"x"*(MAX_SIZE+1))
    assert not prefs.load() and prefs.vault.unlocked


def test_atomic_metadata_write_failure_retains_old_preferences(prefs,monkeypatch):
    import keylock.preferences as module
    entry=prefs.vault.entries[0];prefs.save();original=prefs.path.read_bytes()
    def fail(*args):raise OSError("test disk failure")
    monkeypatch.setattr(module,"atomic_write",fail);prefs.favorites.add(entry.id)
    with pytest.raises(OSError):prefs.save()
    assert prefs.path.read_bytes()==original and prefs.vault.unlocked

import base64
import json
from dataclasses import replace

import pytest

from keylock.otp import Entry, InputError, parse_uri, parse_import, ImportCollector
from keylock.vault import Vault, VaultError, unpack, wipe, canonical, read_bytes

PASSWORD = "correct horse battery staple"
OTHER = "another independent passphrase"


def sample(**changes):
    return replace(Entry.make("Example", "alice@example.com", "JBSWY3DPEHPK3PXP"), **changes)


@pytest.mark.parametrize("timestamp,expected", [
    (59, ("94287082", "46119246", "90693936")),
    (1111111109, ("07081804", "68084774", "25091201")),
    (1111111111, ("14050471", "67062674", "99943326")),
    (1234567890, ("89005924", "91819424", "93441116")),
    (2000000000, ("69279037", "90698825", "38618901")),
    (20000000000, ("65353130", "77737706", "47863826")),
])
def test_rfc6238_all_algorithms(timestamp, expected):
    seeds = [b"12345678901234567890", b"12345678901234567890123456789012",
             b"1234567890123456789012345678901234567890123456789012345678901234"]
    for algorithm, seed, code in zip(("SHA1", "SHA256", "SHA512"), seeds, expected):
        entry = Entry.make("RFC", "vector", base64.b32encode(seed).decode(), algorithm, 8)
        assert entry.code(timestamp) == code


def test_uri_roundtrip_unicode_reserved_characters():
    entry = sample(issuer="Мой сервис + &", account="почта+tag@example.com", digits=8, algorithm="SHA512", period=60)
    other = parse_uri(entry.uri())
    assert replace(other, id=entry.id) == entry
    assert other.code(1234567890) == entry.code(1234567890)


@pytest.mark.parametrize("uri", [
    "https://example.com/", "otpauth://hotp/X?secret=JBSWY3DPEHPK3PXP&counter=1",
    "otpauth://totp/X?secret=1234567890", "otpauth://totp/X?secret=A",
    "otpauth://totp/X?secret=JBSWY3DPEHPK3PXP&digits=7",
    "otpauth://totp/X?secret=JBSWY3DPEHPK3PXP&period=0",
    "otpauth://totp/X?secret=JBSWY3DPEHPK3PXP&secret=JBSWY3DPEHPK3PXP",
    "otpauth://totp/Google:alice?issuer=Evil&secret=JBSWY3DPEHPK3PXP",
])
def test_reject_invalid_uri(uri):
    with pytest.raises(InputError):
        parse_uri(uri)


def varint(value):
    result = bytearray()
    while value > 127:
        result.append((value & 127) | 128)
        value >>= 7
    result.append(value)
    return bytes(result)


def field(number, value):
    if isinstance(value, bytes):
        return varint(number * 8 + 2) + varint(len(value)) + value
    return varint(number * 8) + varint(value)


def migration(index=0, size=1, batch=42, kind=2, algorithm=1, digits=1, version=1):
    token = b"".join([field(1, b"12345678901234567890"), field(2, f"Google:alice{index}".encode()),
                       field(3, b"Google"), field(4, algorithm), field(5, digits), field(6, kind)])
    data = b"".join([field(1, token), field(2, version), field(3, size), field(4, index), field(5, batch)])
    from urllib.parse import quote
    return "otpauth-migration://offline?data=" + quote(base64.b64encode(data).decode(), safe="")


def test_google_batch_requires_all_parts_and_handles_out_of_order():
    collector = ImportCollector()
    assert collector.add(migration(1, 2)) == (1, 2)
    with pytest.raises(InputError):
        _ = collector.entries
    assert collector.add(migration(1, 2)) == (1, 2)
    with pytest.raises(InputError):
        collector.add(migration(0, 2, 77))
    assert collector.add(migration(0, 2)) == (2, 2)
    assert [e.account for e in collector.entries] == ["alice0", "alice1"]
    assert all(e.code(59) == "287082" for e in collector.entries)


def test_google_version_2_uses_the_same_otp_wire_fields():
    part = parse_import(migration(version=2))
    assert len(part.entries) == 1 and part.entries[0].code(59) == "287082"
    assert part.entries[0].issuer == "Google" and part.entries[0].account == "alice0"


def test_google_version_2_retains_multi_qr_batch_checks():
    collector = ImportCollector()
    assert collector.add(migration(version=2, size=29)) == (1, 29)
    with pytest.raises(InputError, match="все QR"):
        _ = collector.entries
    for index in range(28, 0, -1):
        collector.add(migration(version=2, size=29, index=index))
    assert len(collector.entries) == 29
    assert collector.entries[-1].account == "alice28"


@pytest.mark.parametrize("version", [0, 3, 999])
def test_google_unknown_version_reports_only_safe_metadata(version):
    with pytest.raises(InputError) as error:
        parse_import(migration(version=version))
    assert f": {version}." in str(error.value)
    assert "alice" not in str(error.value) and "GEZDGNBVGY3TQOJQ" not in str(error.value)


def test_google_bad_batch_size_has_specific_error():
    with pytest.raises(InputError, match="количество QR-кодов"):
        parse_import(migration(size=0, version=2))


def test_google_bad_batch_index_has_specific_error():
    with pytest.raises(InputError, match="номер QR-кода"):
        parse_import(migration(size=2, index=2, version=2))


@pytest.mark.parametrize("kwargs", [{"kind": 1}, {"algorithm": 4}, {"digits": 99}, {"size": 2, "index": 2}])
def test_reject_unsupported_google_entries(kwargs):
    with pytest.raises(InputError):
        parse_import(migration(**kwargs))


def test_reject_truncated_protobuf():
    for payload in (b"\x0a\x7f", b"\x80", b"\x00", b"\x0f"):
        uri = "otpauth-migration://offline?data=" + base64.b64encode(payload).decode()
        with pytest.raises(InputError):
            parse_import(uri)


def test_encrypted_vault_lock_reopen_groups(tmp_path):
    vault = Vault(tmp_path / "vault.kvault")
    vault.create(PASSWORD)
    entry = sample(group="Работа")
    vault.merge([entry])
    vault.save(vault.entries, ["Работа", "Личное"])
    assert vault.verify(PASSWORD)
    assert not vault.verify(OTHER)
    data = vault.path.read_bytes()
    for sensitive in (entry.secret, entry.account, "Работа", PASSWORD):
        assert sensitive.encode() not in data
    key = vault.key
    vault.lock()
    assert bytes(key) == bytes(32)
    assert not vault.entries and not vault.groups
    vault.unlock(PASSWORD)
    assert vault.entries[0].fingerprint == entry.fingerprint
    assert set(vault.groups) == {"Работа", "Личное"}


def test_wrong_password_and_tampering_fail_closed(tmp_path):
    vault = Vault(tmp_path / "vault.kvault")
    vault.create(PASSWORD)
    with pytest.raises(VaultError):
        vault.unlock(OTHER)
    assert not vault.unlocked
    obj = json.loads(vault.path.read_bytes())
    encrypted = bytearray(base64.b64decode(obj["ciphertext"]))
    encrypted[0] ^= 1
    obj["ciphertext"] = base64.b64encode(encrypted).decode()
    with pytest.raises(VaultError):
        unpack(canonical(obj), PASSWORD)
    obj["nonce"] = base64.b64encode(bytes(12)).decode()
    with pytest.raises(VaultError):
        unpack(canonical(obj), PASSWORD)


def test_malicious_kdf_parameters_rejected_before_derivation(tmp_path, monkeypatch):
    vault = Vault(tmp_path / "vault.kvault")
    vault.create(PASSWORD)
    obj = json.loads(vault.path.read_bytes())
    obj["kdf"]["memlimit"] = 2**62
    monkeypatch.setattr("keylock.vault.derive", lambda *a: pytest.fail("KDF must not run"))
    with pytest.raises(VaultError):
        unpack(canonical(obj), PASSWORD)


def test_atomic_failure_preserves_current_file_and_memory(tmp_path, monkeypatch):
    vault = Vault(tmp_path / "vault.kvault")
    vault.create(PASSWORD)
    original = vault.path.read_bytes()
    from keylock import vault as module
    original_write = module.atomic_write
    def failed_write(path, data):
        if path == vault.path:
            raise OSError("simulated disk full")
        original_write(path, data)
    monkeypatch.setattr(module, "atomic_write", failed_write)
    with pytest.raises(OSError):
        vault.merge([sample()])
    assert vault.path.read_bytes() == original
    assert vault.entries == []
    assert not list(tmp_path.glob("*.tmp"))


def test_external_modification_not_overwritten(tmp_path):
    vault = Vault(tmp_path / "vault.kvault")
    vault.create(PASSWORD)
    vault.path.write_bytes(b"external change")
    with pytest.raises(VaultError):
        vault.merge([sample()])
    assert vault.path.read_bytes() == b"external change"
    assert vault.entries == []


def test_backup_independent_password_and_duplicate_merge(tmp_path):
    vault = Vault(tmp_path / "vault.kvault")
    vault.create(PASSWORD)
    vault.merge([sample(group="Личное")])
    backup = tmp_path / "backup.kvault"
    vault.export(backup, OTHER)
    with pytest.raises(VaultError):
        unpack(backup.read_bytes(), PASSWORD)
    entries, key, salt, groups = unpack(backup.read_bytes(), OTHER)
    wipe(key)
    assert groups == ["Личное"]
    assert vault.merge(entries) == 0
    with pytest.raises(VaultError):
        vault.export(vault.path, OTHER)
    assert len(vault.entries) == 1


def test_password_change_rotates_salt_and_rolling_backup(tmp_path):
    vault = Vault(tmp_path / "vault.kvault")
    vault.create(PASSWORD)
    vault.merge([sample(group="Работа")])
    salt = vault.salt
    vault.change_password(OTHER)
    assert vault.salt != salt
    for path in (vault.path, vault.path.with_suffix(".kvault.bak")):
        with pytest.raises(VaultError):
            unpack(path.read_bytes(), PASSWORD)
        entries, key, new_salt, groups = unpack(path.read_bytes(), OTHER)
        wipe(key)
        assert len(entries) == 1 and groups == ["Работа"]
    vault.lock()
    vault.unlock(OTHER)
    assert len(vault.entries) == 1


@pytest.mark.parametrize("password", ["1234", "12345678901234567890", "short", " " * 15])
def test_weak_pin_rejected(tmp_path, password):
    vault = Vault(tmp_path / "vault.kvault")
    with pytest.raises(VaultError):
        vault.create(password)
    assert not vault.path.exists()


def test_nonce_fresh_each_save_and_empty_groups_preserved(tmp_path):
    vault = Vault(tmp_path / "vault.kvault")
    vault.create(PASSWORD)
    before = json.loads(vault.path.read_bytes())["nonce"]
    vault.save([], ["Пустая группа"])
    after = json.loads(vault.path.read_bytes())["nonce"]
    assert before != after
    vault.lock()
    vault.unlock(PASSWORD)
    assert vault.groups == ["Пустая группа"]

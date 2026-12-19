"""Versioned Argon2id / AES-256-GCM vault with transactional atomic saves."""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import os
import tempfile
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from nacl.pwhash import argon2id

from .otp import Entry, InputError

MAX_FILE = 16 * 1024 * 1024
OPS = 3
VERSION = 2
MEM = 256 * 1024 * 1024
# Only these authenticated profiles are supported. Never take resource
# limits directly from an untrusted file.
PROFILES = {1: 64 * 1024 * 1024, VERSION: MEM}
AAD_PREFIX = b"Keylock vault\x00"


class VaultError(ValueError):
    pass


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def b64(value):
    return base64.b64encode(value).decode("ascii")


def unb64(value):
    if not isinstance(value, str):
        raise VaultError("Повреждённый формат хранилища.")
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        raise VaultError("Повреждённый формат хранилища.") from None


def password_policy(password):
    if not isinstance(password, str) or len(password) < 12:
        raise VaultError("Используйте пароль от 12 символов. Лучше несколько случайных слов.")
    if len(password.encode("utf-8")) > 1024:
        raise VaultError("Пароль слишком длинный: максимум 1024 байта UTF-8.")
    if password.isdecimal() or not password.strip():
        raise VaultError("Используйте парольную фразу, а не цифровой PIN.")


def password_advice(password):
    """Local advisory checks for new passwords only, never a strength guarantee."""
    if not password:
        return ""
    if len(password.encode("utf-8")) > 1024:
        return "Пароль слишком длинный: максимум 1024 байта UTF-8."
    if len(password) < 12:
        return "Минимум 12 символов"
    text = password.strip().casefold()
    if (text.isdecimal() or len(set(text)) < 6
            or any(t in text for t in ("123456", "qwerty", "password", "пароль", "йцукен"))
            or any(text == (text[:n] * (len(text)//n)) for n in range(1, len(text)//2 + 1)
                   if len(text) % n == 0)):
        return "Простой шаблон — лучше сменить пароль"
    if len(text) < 16:
        return "Лучше использовать от 16 символов"
    return "Проверьте, что этот пароль уникален"


def derive(password: str, salt: bytes, version=VERSION):
    if len(password.encode("utf-8")) > 1024:
        raise VaultError("Слишком длинный пароль.")
    try:
        return bytearray(argon2id.kdf(32, password.encode("utf-8"), salt,
                                      opslimit=OPS, memlimit=PROFILES[version]))
    except (MemoryError, RuntimeError):
        raise VaultError("Не удалось вычислить ключ. Освободите память и повторите попытку.") from None


def wipe(value):
    if isinstance(value, bytearray):
        value[:] = b"\x00" * len(value)


def read_bytes(path):
    with Path(path).open("rb") as stream:
        data = stream.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise VaultError("Файл хранилища слишком большой.")
    return data


def atomic_write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".keylock-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def validate_groups(groups):
    if not isinstance(groups, list) or len(groups) > 1000 or any(
        not isinstance(g, str) or not g.strip() or g != g.strip() or len(g) > 64
        or any(ord(c) < 32 for c in g) for g in groups
    ) or len(set(groups)) != len(groups):
        raise VaultError("Некорректный список групп.")
    return groups


def pack(entries, key, salt, groups=None):
    header = {"format": "keylock", "version": VERSION, "kdf": {
        "name": "argon2id", "opslimit": OPS, "memlimit": MEM, "salt": b64(salt)}}
    nonce = os.urandom(12)
    groups = sorted(set(groups or []) | {e.group for e in entries if e.group}, key=str.casefold)
    validate_groups(groups)
    plain = canonical({"schema": 1, "entries": [e.to_dict() for e in entries], "groups": groups})
    encrypted = AESGCM(bytes(key)).encrypt(nonce, plain, AAD_PREFIX + canonical(header))
    result = canonical({**header, "nonce": b64(nonce), "ciphertext": b64(encrypted)})
    if len(result) > MAX_FILE:
        raise VaultError("Хранилище слишком большое.")
    return result


def unpack(data, password):
    """Read an export without migrating or modifying the source file."""
    entries, key, salt, groups, _ = _open(data, password)
    return entries, key, salt, groups


def _open(data, password):
    key = None
    try:
        if len(data) > MAX_FILE:
            raise VaultError("Файл хранилища слишком большой.")
        obj = json.loads(data)
        if not isinstance(obj, dict) or set(obj) != {"format", "version", "kdf", "nonce", "ciphertext"}:
            raise VaultError("Неизвестный формат хранилища.")
        version = obj["version"]
        if obj["format"] != "keylock" or type(version) is not int or version not in PROFILES:
            raise VaultError("Неподдерживаемая версия хранилища.")
        kdf = obj["kdf"]
        if not isinstance(kdf, dict) or set(kdf) != {"name", "opslimit", "memlimit", "salt"}:
            raise VaultError("Некорректные параметры защиты.")
        if (kdf["name"] != "argon2id" or type(kdf["opslimit"]) is not int
                or type(kdf["memlimit"]) is not int or kdf["opslimit"] != OPS
                or kdf["memlimit"] != PROFILES[version]):
            raise VaultError("Неподдерживаемые параметры защиты.")
        salt, nonce, ciphertext = unb64(kdf["salt"]), unb64(obj["nonce"]), unb64(obj["ciphertext"])
        if len(salt) != 16 or len(nonce) != 12 or len(ciphertext) < 16:
            raise VaultError("Файл хранилища повреждён.")
        header = {k: obj[k] for k in ("format", "version", "kdf")}
        key = derive(password, salt, version)
        try:
            plain = AESGCM(bytes(key)).decrypt(nonce, ciphertext, AAD_PREFIX + canonical(header))
        except InvalidTag:
            raise VaultError("Неверный пароль или файл хранилища повреждён.") from None
        payload = json.loads(plain)
        if not isinstance(payload, dict) or payload.get("schema") != 1 or not isinstance(payload.get("entries"), list):
            raise VaultError("Некорректное содержимое хранилища.")
        if len(payload["entries"]) > 10000:
            raise VaultError("Слишком много записей в хранилище.")
        entries = [Entry(**e).validated() for e in payload["entries"]]
        if len({e.id for e in entries}) != len(entries):
            raise VaultError("Повторяющиеся идентификаторы записей.")
        groups = validate_groups(payload.get("groups", []))
        groups = sorted(set(groups) | {e.group for e in entries if e.group}, key=str.casefold)
        return entries, key, salt, groups, version
    except Exception as exc:
        wipe(key)
        if isinstance(exc, (VaultError, OSError, MemoryError)):
            raise
        raise VaultError("Файл хранилища повреждён или имеет неверный формат.") from None


class Vault:
    def __init__(self, path):
        self.path = Path(path)
        self.key = None
        self.salt = None
        self.entries = []
        self.groups = []
        self.revision = None

    @property
    def unlocked(self):
        return self.key is not None

    def create(self, password):
        if self.path.exists():
            raise VaultError("Хранилище уже существует.")
        password_policy(password)
        salt = os.urandom(16)
        key = derive(password, salt)
        try:
            data = pack([], key, salt)
            # Reserve the file exclusively. Never overwrite an existing vault at setup.
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("xb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        except Exception:
            wipe(key)
            raise
        self.key, self.salt, self.entries = key, salt, []
        self.revision = hashlib.sha256(data).digest()

    def unlock(self, password):
        """Upgrade only the local profile, after authentication. Return True once."""
        from .preferences import finish_rotation
        self.lock()
        data = read_bytes(self.path)
        entries, key, salt, groups, version = _open(data, password)
        self.entries, self.key, self.salt = entries, key, salt
        self.groups = groups
        self.revision = hashlib.sha256(data).digest()
        try:
            finish_rotation(self.path, key, salt)
            if version != VERSION:
                self._rotate(password, upgrade=True)
                return True
            return False
        except Exception:
            self.lock()
            raise

    def lock(self):
        wipe(self.key)
        self.key = self.salt = self.revision = None
        self.entries = []
        self.groups = []

    def verify(self, password):
        if not self.unlocked:
            return False
        candidate = derive(password, self.salt)
        try:
            return hmac.compare_digest(candidate, self.key)
        finally:
            wipe(candidate)

    def save(self, entries, groups=None):
        if not self.unlocked:
            raise VaultError("Хранилище заблокировано.")
        entries = [e.validated() for e in entries]
        if len(entries) > 10000 or len({e.id for e in entries}) != len(entries):
            raise VaultError("Некорректный список записей.")
        previous = read_bytes(self.path)
        if hashlib.sha256(previous).digest() != self.revision:
            raise VaultError("Файл изменён другой программой. Заблокируйте и откройте хранилище заново.")
        groups = sorted(set(self.groups if groups is None else groups) | {e.group for e in entries if e.group}, key=str.casefold)
        validate_groups(groups)
        data = pack(entries, self.key, self.salt, groups)
        atomic_write(self.path.with_suffix(".kvault.bak"), previous)
        atomic_write(self.path, data)
        self.entries = entries
        self.groups = groups
        self.revision = hashlib.sha256(data).digest()

    def merge(self, incoming, groups=None):
        existing = {e.fingerprint for e in self.entries}
        entries, count = list(self.entries), 0
        for entry in incoming:
            entry.validated()
            if entry.fingerprint not in existing:
                import uuid
                from dataclasses import replace
                entries.append(replace(entry, id=str(uuid.uuid4())))
                existing.add(entry.fingerprint)
                count += 1
        merged_groups = sorted(set(self.groups) | set(groups or []) | {e.group for e in entries if e.group}, key=str.casefold)
        if count or merged_groups != self.groups:
            self.save(entries, merged_groups)
        return count

    def export(self, path, password):
        if not self.unlocked:
            raise VaultError("Хранилище заблокировано.")
        target = Path(path).resolve()
        protected = {self.path.resolve(), self.path.with_suffix(".kvault.bak").resolve(),
                     self.path.with_suffix(".lock").resolve()}
        protected.update(Path(str(self.path) + suffix).resolve()
                         for suffix in (".ui", ".ui.next", ".language.json"))
        if target in protected:
            raise VaultError("Сохраните резервную копию в отдельный файл.")
        password_policy(password)
        salt = os.urandom(16)
        key = derive(password, salt)
        try:
            atomic_write(target, pack(self.entries, key, salt, self.groups))
        finally:
            wipe(key)
        return target

    def change_password(self, password):
        password_policy(password)
        return self._rotate(password, upgrade=False)

    def _rotate(self, password, *, upgrade):
        from .preferences import prepare_rotation, finish_rotation
        if not self.unlocked:
            raise VaultError("Хранилище заблокировано.")
        salt = os.urandom(16)
        key = derive(password, salt)
        try:
            data = pack(self.entries, key, salt, self.groups)
            # Validate the full new password-to-file round trip before committing.
            entries, check, check_salt, groups = unpack(data, password)
            try:
                if (entries != self.entries or set(groups) != set(self.groups)
                        or check_salt != salt or not hmac.compare_digest(check, key)):
                    raise VaultError("Не удалось проверить обновлённое хранилище.")
            finally:
                wipe(check)
            backup = self.path.with_suffix(".kvault.bak")
            recovery = data
            if upgrade and backup.exists():
                # Preserve the previous revision, including deleted entries.
                try:
                    prior, old_key, _, old_groups = unpack(read_bytes(backup), password)
                except VaultError as exc:
                    raise VaultError("Не удалось проверить локальную копию. Обновление защиты остановлено.") from exc
                try:
                    recovery = pack(prior, key, salt, old_groups)
                finally:
                    wipe(old_key)
            if hashlib.sha256(read_bytes(self.path)).digest() != self.revision:
                raise VaultError("Файл изменён другой программой. Откройте его заново.")
            # The active vault is the commit point. Before it changes, the old
            # settings are authoritative. After it changes, the authenticated
            # staged settings can be promoted even if the process was killed.
            staged = prepare_rotation(self.path, self.key, self.salt, key, salt)
            if hashlib.sha256(read_bytes(self.path)).digest() != self.revision:
                raise VaultError("Файл изменён другой программой. Откройте его заново.")
            atomic_write(backup, recovery)
            atomic_write(self.path, data)
            if staged:
                try:
                    finish_rotation(self.path, key, salt, required=True)
                except (VaultError, OSError) as exc:
                    self.lock()
                    raise VaultError("Хранилище обновлено. Войдите снова для переноса настроек.") from exc
        except Exception:
            wipe(key)
            raise
        wipe(self.key)
        self.key, self.salt = key, salt
        self.revision = hashlib.sha256(data).digest()
        return True

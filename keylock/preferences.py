"""Optional encrypted presentation metadata; never modifies the TOTP vault format."""
from __future__ import annotations
import json
import os
import uuid
from pathlib import Path
from cryptography.hazmat.primitives import hashes
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from .vault import VaultError, atomic_write, canonical, wipe

MAGIC = b"Keylock UI\x00\x01"
MAX_SIZE = 1024 * 1024
AUTO_LOCK_OPTIONS=(0,30,60,120,300,600,900,1800)
CLIPBOARD_OPTIONS=(5,10,15,30)
SORT_MODES=('name_asc','name_desc','newest','oldest','manual','used')
SORT_DEFAULTS={'all':'name_asc','favorites':'name_asc','recent':'used','group':'name_asc'}


def _settings_key(master):
    return bytearray(HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                          info=b"Keylock presentation metadata v1").derive(bytes(master)))


def _read_settings(path, master, salt):
    with path.open("rb") as stream:
        data = stream.read(MAX_SIZE + 1)
    if not len(MAGIC) + 28 <= len(data) <= MAX_SIZE or not data.startswith(MAGIC):
        raise ValueError("Invalid metadata")
    key = _settings_key(master)
    try:
        return AESGCM(bytes(key)).decrypt(data[len(MAGIC):len(MAGIC)+12],
                                          data[len(MAGIC)+12:], MAGIC + salt)
    finally:
        wipe(key)


def prepare_rotation(path, old_key, old_salt, new_key, new_salt):
    """Rewrap the original bytes, preserving even fields unknown to this UI."""
    current = Path(str(path) + ".ui")
    staged = Path(str(path) + ".ui.next")
    try:
        plain = _read_settings(current, old_key, old_salt)
    except FileNotFoundError:
        return False
    except (InvalidTag, ValueError):
        raise VaultError("Не удалось проверить настройки. Обновление защиты остановлено.") from None
    key = _settings_key(new_key)
    try:
        nonce = os.urandom(12)
        encrypted = AESGCM(bytes(key)).encrypt(nonce, plain, MAGIC + new_salt)
        atomic_write(staged, MAGIC + nonce + encrypted)
        if _read_settings(staged, new_key, new_salt) != plain:
            raise VaultError("Не удалось проверить обновлённые настройки.")
    except (InvalidTag, ValueError):
        raise VaultError("Не удалось проверить обновлённые настройки.") from None
    finally:
        wipe(key)
    return True


def finish_rotation(path, key, salt, *, required=False):
    current = Path(str(path) + ".ui")
    staged = Path(str(path) + ".ui.next")
    try:
        _read_settings(staged, key, salt)
    except FileNotFoundError:
        if required:
            raise
        return
    except (InvalidTag, ValueError):
        # A crash before vault commit leaves a staged file under the *next*
        # salt. Never install it over the still-current settings.
        if not required:
            try:
                _read_settings(current, key, salt)
                return
            except (InvalidTag, ValueError, OSError):
                pass
        raise VaultError("Не удалось проверить обновлённые настройки.") from None
    os.replace(staged, current)


class Preferences:
    def __init__(self, vault):
        self.vault = vault
        self.path = Path(str(vault.path) + ".ui")
        self.clear()

    def clear(self):
        self.favorites = set()
        self.recent = {}
        self.dense = False
        self.auto_lock_seconds=120
        self.clipboard_seconds=15
        self.order=[]
        self.sort_modes=dict(SORT_DEFAULTS)

    def _key(self):
        if not self.vault.unlocked:
            raise VaultError("Хранилище заблокировано.")
        return _settings_key(self.vault.key)

    def load(self):
        """Return False for damaged/stale optional metadata; leave the vault usable."""
        self.clear()
        if not self.path.exists():
            return True
        if not self.vault.unlocked:
            raise VaultError("Хранилище заблокировано.")
        try:
            payload = json.loads(_read_settings(self.path, self.vault.key, self.vault.salt))
            required={"favorites","recent","dense"};allowed=required|{"auto_lock_seconds","clipboard_seconds","order","sort_modes"}
            if not isinstance(payload, dict) or not required<=set(payload)<=allowed:
                raise ValueError("Invalid metadata")
            auto_lock=payload.get("auto_lock_seconds",120);clipboard=payload.get("clipboard_seconds",15)
            if type(clipboard) is int and clipboard==60:clipboard=30
            if type(auto_lock) is not int or auto_lock not in AUTO_LOCK_OPTIONS or type(clipboard) is not int or clipboard not in CLIPBOARD_OPTIONS:
                raise ValueError("Invalid protection preferences")
            favorites, recent, dense = payload["favorites"], payload["recent"], payload["dense"]
            order=payload.get('order',[]);sort_modes=payload.get('sort_modes',dict(SORT_DEFAULTS))
            if not isinstance(order,list) or len(order)>10000 or any(not isinstance(i,str) for i in order) or len(set(order))!=len(order):
                raise ValueError('Invalid manual order')
            if not isinstance(sort_modes,dict) or set(sort_modes)!=set(SORT_DEFAULTS) or any(v not in SORT_MODES for v in sort_modes.values()):
                raise ValueError('Invalid sort modes')
            if not isinstance(favorites, list) or not isinstance(recent, dict) or len(favorites)>10000 or len(recent)>10000 or type(dense) is not bool:
                raise ValueError("Invalid metadata")
            for entry_id in [*favorites, *recent, *order]:
                uuid.UUID(entry_id)
            if any(type(stamp) is not int or not 0 <= stamp < 2**53 for stamp in recent.values()):
                raise ValueError("Invalid metadata")
            known = {e.id for e in self.vault.entries}
            self.favorites = set(favorites) & known
            self.recent = {entry_id: stamp for entry_id, stamp in recent.items() if entry_id in known}
            self.dense = dense
            self.auto_lock_seconds=auto_lock;self.clipboard_seconds=clipboard
            self.order=[i for i in order if i in known];self.sort_modes=dict(sort_modes)
            return True
        except (ValueError, TypeError, AttributeError, OSError, InvalidTag):
            # InvalidTag and malformed optional data must not prevent access to codes.
            self.clear()
            return False

    def save(self):
        if type(self.auto_lock_seconds) is not int or self.auto_lock_seconds not in AUTO_LOCK_OPTIONS or type(self.clipboard_seconds) is not int or self.clipboard_seconds not in CLIPBOARD_OPTIONS:
            raise VaultError("Некорректные интервалы защиты.")
        if not isinstance(self.order,list) or len(self.order)>10000 or any(not isinstance(i,str) for i in self.order) or len(set(self.order))!=len(self.order) or not isinstance(self.sort_modes,dict) or set(self.sort_modes)!=set(SORT_DEFAULTS) or any(v not in SORT_MODES for v in self.sort_modes.values()):
            raise VaultError("Некорректный порядок записей.")
        try:
            for entry_id in self.order:uuid.UUID(entry_id)
        except (ValueError,AttributeError):raise VaultError("Некорректный порядок записей.") from None
        key = self._key()
        try:
            known = {e.id for e in self.vault.entries}
            payload = canonical({"favorites": sorted(self.favorites & known),
                "recent": {entry_id: stamp for entry_id, stamp in self.recent.items() if entry_id in known},
                "dense": self.dense,"auto_lock_seconds":self.auto_lock_seconds,"clipboard_seconds":self.clipboard_seconds,
                "order":[i for i in self.order if i in known],"sort_modes":self.sort_modes})
            nonce = os.urandom(12)
            data = MAGIC + nonce + AESGCM(bytes(key)).encrypt(nonce, payload, MAGIC + self.vault.salt)
            if len(data)>MAX_SIZE:
                raise VaultError("Слишком много настроек интерфейса.")
            atomic_write(self.path, data)
        finally:
            wipe(key)

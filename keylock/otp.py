"""Strict OTP URI and Google migration parsing; no network or logging."""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import struct
import time
import uuid
from dataclasses import dataclass, asdict, replace
from urllib.parse import parse_qs, quote, urlencode, urlparse

MAX_INPUT = 128 * 1024


class InputError(ValueError):
    pass


def decode_secret(value: str) -> bytes:
    if not isinstance(value, str) or len(value) > 2048:
        raise InputError("Некорректный секретный ключ.")
    value = "".join(value.split()).upper().rstrip("=")
    if not value or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567" for c in value):
        raise InputError("Ключ должен быть в формате Base32: буквы A–Z и цифры 2–7.")
    try:
        raw = base64.b32decode(value + "=" * (-len(value) % 8))
    except (ValueError, binascii.Error):
        raise InputError("Некорректная длина ключа Base32.") from None
    if len(raw) < 10 or len(raw) > 1024:
        raise InputError("Некорректная длина секретного ключа.")
    return raw


@dataclass(frozen=True)
class Entry:
    id: str
    issuer: str
    account: str
    secret: str
    algorithm: str = "SHA1"
    digits: int = 6
    period: int = 30
    group: str = ""

    @classmethod
    def make(cls, issuer: str, account: str, secret: str, algorithm="SHA1", digits=6, period=30):
        raw = decode_secret(secret)
        return cls(str(uuid.uuid4()), issuer.strip(), account.strip(),
                   base64.b32encode(raw).decode().rstrip("="), algorithm, digits, period).validated()

    def validated(self):
        if not isinstance(self.group, str) or len(self.group) > 64 or any(ord(c) < 32 for c in self.group):
            raise InputError("Название группы должно содержать до 64 символов.")
        try:
            uuid.UUID(self.id)
        except (ValueError, TypeError, AttributeError):
            raise InputError("Некорректный идентификатор записи.") from None
        if not isinstance(self.issuer, str) or not isinstance(self.account, str):
            raise InputError("Некорректное имя записи.")
        if not (self.issuer or self.account) or max(len(self.issuer), len(self.account)) > 256:
            raise InputError("Укажите сервис или аккаунт длиной до 256 символов.")
        if any(ord(c) < 32 for c in self.issuer + self.account):
            raise InputError("В имени недопустимы управляющие символы.")
        decode_secret(self.secret)
        if self.algorithm not in ("SHA1", "SHA256", "SHA512"):
            raise InputError("Поддерживаются SHA1, SHA256 и SHA512.")
        if type(self.digits) is not int or self.digits not in (6, 8):
            raise InputError("Поддерживаются коды из 6 или 8 цифр.")
        if type(self.period) is not int or not 1 <= self.period <= 86400:
            raise InputError("Период должен быть от 1 до 86400 секунд.")
        return self

    @property
    def fingerprint(self):
        # Same key under different labels is still a duplicate.
        return (decode_secret(self.secret), self.algorithm, self.digits, self.period)

    def to_dict(self):
        return asdict(self)

    def uri(self):
        label = f"{self.issuer}:{self.account}" if self.issuer else self.account
        return "otpauth://totp/" + quote(label, safe="") + "?" + urlencode({
            "secret": self.secret, "issuer": self.issuer, "algorithm": self.algorithm,
            "digits": self.digits, "period": self.period,
        }, quote_via=quote)

    def code(self, timestamp: float | None = None):
        timestamp = time.time() if timestamp is None else timestamp
        counter = int(timestamp) // self.period
        if not 0 <= counter < 2**64:
            raise InputError("Некорректное системное время.")
        digest = hmac.new(decode_secret(self.secret), struct.pack(">Q", counter),
                          getattr(hashlib, self.algorithm.lower())).digest()
        offset = digest[-1] & 15
        number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7fffffff
        return str(number % 10**self.digits).zfill(self.digits)


def parse_uri(text: str) -> Entry:
    if not isinstance(text, str) or len(text) > MAX_INPUT:
        raise InputError("Слишком большой QR-код или текст.")
    parsed = urlparse(text.strip())
    if parsed.scheme != "otpauth" or parsed.netloc != "totp" or parsed.fragment:
        raise InputError("Нужен otpauth://totp/. Счётчиковые HOTP-коды не поддерживаются.")
    query = parse_qs(parsed.query, keep_blank_values=True)
    if any(len(v) != 1 for v in query.values()):
        raise InputError("Повторяющиеся параметры в QR-коде.")
    from urllib.parse import unquote
    label = unquote(parsed.path.lstrip("/"))
    prefix, sep, account = label.partition(":")
    issuer = query.get("issuer", [prefix if sep else ""])[0]
    account = account.strip() if sep else label
    if sep and prefix.strip() != issuer.strip():
        raise InputError("Название сервиса в QR-коде не совпадает с параметром issuer.")
    try:
        return Entry.make(issuer, account, query.get("secret", [""])[0],
                          query.get("algorithm", ["SHA1"])[0].upper(),
                          int(query.get("digits", ["6"])[0]), int(query.get("period", ["30"])[0]))
    except (ValueError, TypeError) as exc:
        if isinstance(exc, InputError):
            raise
        raise InputError("Некорректные параметры кода.") from None


def _varint(data: bytes, pos: int):
    result = 0
    for shift in range(0, 70, 7):
        if pos >= len(data):
            raise InputError("Обрезанные данные переноса Google.")
        item = data[pos]
        pos += 1
        result |= (item & 127) << shift
        if not item & 128:
            if result >= 2**64:
                break
            return result, pos
    raise InputError("Некорректное число в данных переноса.")


def _fields(data: bytes):
    pos = 0
    while pos < len(data):
        tag, pos = _varint(data, pos)
        number, wire = tag >> 3, tag & 7
        if number == 0:
            raise InputError("Некорректный формат переноса Google.")
        if wire == 0:
            value, pos = _varint(data, pos)
        elif wire in (1, 2, 5):
            if wire == 2:
                length, pos = _varint(data, pos)
            else:
                length = 8 if wire == 1 else 4
            if length > len(data) - pos:
                raise InputError("Обрезанные данные переноса Google.")
            value = data[pos:pos + length]
            pos += length
        else:
            raise InputError("Неподдерживаемый формат переноса Google.")
        yield number, wire, value


@dataclass
class ImportPart:
    entries: list[Entry]
    batch_id: int = 0
    batch_size: int = 1
    batch_index: int = 0
    migration: bool = False
    version: int = 0


def parse_import(text: str) -> ImportPart:
    if len(text) > MAX_INPUT:
        raise InputError("Слишком большой QR-код.")
    parsed = urlparse(text.strip())
    if parsed.scheme != "otpauth-migration":
        return ImportPart([parse_uri(text)])
    if parsed.netloc != "offline" or parsed.fragment:
        raise InputError("Неизвестный формат переноса Google.")
    query = parse_qs(parsed.query)
    if set(query) != {"data"} or len(query["data"]) != 1:
        raise InputError("В QR-коде отсутствуют данные переноса.")
    try:
        # Some QR producers leave literal '+' unescaped in the query.
        encoded = query["data"][0].replace(" ", "+")
        data = base64.b64decode(encoded + "=" * (-len(encoded) % 4), validate=True)
    except (ValueError, binascii.Error):
        raise InputError("Некорректные данные Base64 в QR-коде.") from None
    entries, metadata = [], {}
    for number, wire, value in _fields(data):
        if number == 1:
            if wire != 2:
                raise InputError("Некорректная запись Google.")
            fields = {}
            for n, w, v in _fields(value):
                if n in fields:
                    raise InputError("Повторяющиеся поля записи Google.")
                if n in (1, 2, 3) and w != 2 or n in (4, 5, 6, 7) and w != 0:
                    raise InputError("Некорректное поле записи Google.")
                fields[n] = v
            if fields.get(6, 0) != 2:
                raise InputError("В переносе есть HOTP или неизвестный тип. Выберите только TOTP-записи.")
            algorithms = {0: "SHA1", 1: "SHA1", 2: "SHA256", 3: "SHA512"}
            lengths = {0: 6, 1: 6, 2: 8}
            if fields.get(4, 0) not in algorithms or fields.get(5, 0) not in lengths:
                raise InputError("Неподдерживаемый алгоритм или длина кода Google.")
            try:
                secret = base64.b32encode(fields.get(1, b"")).decode().rstrip("=")
                name = fields.get(2, b"").decode("utf-8")
                issuer = fields.get(3, b"").decode("utf-8")
            except (UnicodeError, TypeError):
                raise InputError("Некорректное имя в переносе Google.") from None
            if issuer and name.startswith(issuer + ":"):
                name = name[len(issuer) + 1:].strip()
            entries.append(Entry.make(issuer, name, secret, algorithms[fields.get(4, 0)],
                                      lengths[fields.get(5, 0)]))
        elif number in (2, 3, 4, 5):
            if wire != 0 or number in metadata:
                raise InputError("Некорректная информация о серии QR-кодов.")
            metadata[number] = value
    version = metadata.get(2, 0)
    size, index = metadata.get(3, 1), metadata.get(4, 0)
    if not entries:
        raise InputError("QR переноса Google не содержит записей. Выберите аккаунты для экспорта на телефоне.")
    # Version 2 is emitted by current Google Authenticator exports. Its OTP
    # fields use the same wire schema; validate every field as for version 1.
    if version not in (1, 2):
        value = str(version) if 2 in metadata else "не указана"
        raise InputError(f"Неподдерживаемая версия переноса Google: {value}. Поддерживаются версии 1 и 2.")
    if not 1 <= size <= 100:
        raise InputError(f"Некорректное количество QR-кодов в серии Google: {size}. Допустимо от 1 до 100.")
    if not 0 <= index < size:
        raise InputError(f"Некорректный номер QR-кода Google: индекс {index}, всего частей {size}.")
    if len(entries) > 1000:
        raise InputError("Слишком много записей в одном QR-коде.")
    return ImportPart(entries, metadata.get(5, 0), size, index, True, version)


class ImportCollector:
    """Commit a migration batch only when all its QR codes have arrived."""
    def __init__(self):
        self.parts = {}
        self.identity = None

    def add(self, text: str):
        part = parse_import(text)
        identity = (part.migration, part.batch_id, part.batch_size, part.version)
        if self.identity is not None and self.identity != identity:
            raise InputError("Этот QR-код из другого переноса. Завершите текущую серию или откройте импорт заново.")
        if part.batch_index in self.parts:
            before = [e.fingerprint for e in self.parts[part.batch_index]]
            if before != [e.fingerprint for e in part.entries]:
                raise InputError("Данные повторного QR-кода не совпадают.")
        self.identity = identity
        self.parts[part.batch_index] = part.entries
        return len(self.parts), part.batch_size

    @property
    def entries(self):
        if self.identity is None or len(self.parts) != self.identity[2]:
            raise InputError("Сначала отсканируйте все QR-коды серии.")
        return self.available_entries

    @property
    def available_entries(self):
        """Validated entries so far, for an explicitly selected partial import."""
        if not self.parts:
            raise InputError("Сначала прочитайте QR-код.")
        return [entry for i in sorted(self.parts) for entry in self.parts[i]]

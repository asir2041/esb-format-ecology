"""Шифрование отдельных полей БД (Fernet/AES-128-CBC + HMAC).

Требование методических указаний: конфиденциальные данные должны храниться
в зашифрованном виде. Ключ выводится из ENCRYPTION_KEY (или SECRET_KEY)
через SHA-256, поэтому отдельный файл ключа для демонстрации не требуется.
"""
from __future__ import annotations

import base64
import hashlib
import os

from cryptography.fernet import Fernet
from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator

from config import Config


def _fernet() -> Fernet:
    raw = os.environ.get("ENCRYPTION_KEY") or Config.SECRET_KEY
    key = base64.urlsafe_b64encode(hashlib.sha256(raw.encode("utf-8")).digest())
    return Fernet(key)


class EncryptedString(TypeDecorator):
    """Прозрачно шифрует строковое значение при записи и расшифровывает при чтении."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):  # noqa: D102
        if value is None or value == "":
            return value
        return _fernet().encrypt(str(value).encode("utf-8")).decode("ascii")

    def process_result_value(self, value, dialect):  # noqa: D102
        if value is None or value == "":
            return value
        try:
            return _fernet().decrypt(value.encode("ascii")).decode("utf-8")
        except Exception:  # повреждённое/старое значение — не роняем приложение
            return "<не удалось расшифровать>"

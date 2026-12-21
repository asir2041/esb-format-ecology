"""Конфигурация приложения.

Все пути вычисляются относительно каталога проекта, поэтому приложение
запускается без дополнительной настройки. Секретный ключ и ключ шифрования
могут быть переопределены переменными окружения (см. README).
"""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
SOURCE_DIR = DATA_DIR / "source"
UPLOAD_DIR = DATA_DIR / "uploads"
BACKUP_DIR = DATA_DIR / "backups"
INSTANCE_DIR = BASE_DIR / "instance"
REPORT_DIR = BASE_DIR / "docs"

for _p in (DATA_DIR, SOURCE_DIR, UPLOAD_DIR, BACKUP_DIR, INSTANCE_DIR, REPORT_DIR):
    _p.mkdir(parents=True, exist_ok=True)


class Config:
    # --- пути ---
    BASE_DIR = Path(__file__).resolve().parent
    DATA_DIR = DATA_DIR
    SOURCE_DIR = SOURCE_DIR
    BACKUP_DIR = BACKUP_DIR
    INSTANCE_DIR = INSTANCE_DIR

    # --- безопасность ---
    SECRET_KEY = os.environ.get(
        "SECRET_KEY", "dev-secret-change-me-in-production-9f2c1a7b"
    )
    ENCRYPTION_KEY = os.environ.get("ENCRYPTION_KEY", "")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 8  # 8 часов
    MAX_CONTENT_LENGTH = 32 * 1024 * 1024

    # --- хранилища ---
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{(INSTANCE_DIR / 'ecology.db').as_posix()}"
    )
    NOSQL_PATH = str(DATA_DIR / "nosql" / "benchmarks.json")
    NOSQL_BACKEND = os.environ.get("NOSQL_BACKEND", "tinydb")  # tinydb | memory

    # --- предметная область ---
    ESB_NAME = "Интеграционная шина предприятия (ESB)"
    DEFAULT_RETENTION_DAYS = 365
    DARK_DATA_DAYS = 180

    # --- сведения об авторе (заполняются в .env или напрямую) ---
    AUTHOR_NAME = os.environ.get("AUTHOR_NAME", "Асир Фойсал Фахим М. Д.")
    AUTHOR_GROUP = os.environ.get("AUTHOR_GROUP", "ИД23-3")
    AUTHOR_EMAIL = os.environ.get("AUTHOR_EMAIL", "student@example.ru")
    AUTHOR_GITHUB = os.environ.get("AUTHOR_GITHUB", "https://github.com/asir2041/esb-format-ecology")
    AUTHOR_SUPERVISOR = os.environ.get("AUTHOR_SUPERVISOR", "Эбрахим А.")
    AUTHOR_FACULTY = os.environ.get(
        "AUTHOR_FACULTY", "Факультет информационных технологий и анализа больших данных"
    )
    AUTHOR_DEPARTMENT = os.environ.get(
        "AUTHOR_DEPARTMENT", "Департамент анализа данных и машинного обучения"
    )
    AUTHOR_CITY = os.environ.get("AUTHOR_CITY", "Москва")
    PROJECT_START = os.environ.get("PROJECT_START", "01.09.2026")
    PROJECT_END = os.environ.get("PROJECT_END", "20.12.2026")

    # --- параметры эксперимента ---
    BENCHMARK_REPEATS = int(os.environ.get("BENCHMARK_REPEATS", "40"))
    BENCHMARK_WARMUP = 5
    GZIP_LEVEL = 6

    # --- экономика хранения (обосновано в ПЗ) ---
    STORAGE_COST_RUB_PER_GB_MONTH = 2.4       # руб./ГБ·мес (облачный диск, РФ)
    ENERGY_KWH_PER_GB_YEAR = 0.18             # кВт·ч/ГБ·год (PUE ≈ 1.5)
    MESSAGES_PER_MONTH = 1_000_000            # расчётный поток шины

    # --- веса интегрального индекса экологичности формата ---
    # сумма = 1.0, обоснование — в пояснительной записке (таблица 2, раздел 1.4)
    INDEX_WEIGHTS = {
        "compactness": 0.20,      # компактность сообщения
        "compressibility": 0.08,  # сжимаемость
        "ser_speed": 0.16,        # скорость сериализации
        "deser_speed": 0.16,      # скорость десериализации
        "cpu": 0.10,              # процессорное время
        "memory": 0.08,           # пиковая память
        "type_safety": 0.10,      # типизация и схема
        "readability": 0.06,      # человекочитаемость
        "tooling": 0.06,          # зрелость инструментов
    }
    assert abs(sum(INDEX_WEIGHTS.values()) - 1.0) < 1e-9

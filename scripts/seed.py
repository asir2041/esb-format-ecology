"""Наполнение системы демонстрационными данными и первичными измерениями.

Запуск:  python scripts/seed.py
Скрипт идемпотентен: повторный запуск не создаёт дубликаты пользователей и
наборов, но выполняет новые прогоны оценки (история метрик пополняется).
"""
from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from app import create_app
from app.auth import hash_password
from app.db import Session
from app.models import Dataset, User, utcnow
from app.services import audit, benchmark, backup as backup_service, inventory, lifecycle

DEMO_USERS = [
    ("steward", "Степанова Анна Викторовна", "steward", "steward123"),
    ("owner", "Иванов Пётр Сергеевич", "owner", "owner12345"),
    ("auditor", "Аудиторова Мария Игоревна", "auditor", "auditor123"),
]


def ensure_user(db, username, full_name, role, password):
    user = db.query(User).filter(User.username == username).first()
    if user:
        return user
    user = User(
        username=username,
        full_name=full_name,
        email=f"{username}@example.ru",
        role=role,
        password_hash=hash_password(password),
    )
    db.add(user)
    db.commit()
    return user


def ensure_dataset(db, **kwargs):
    existing = db.query(Dataset).filter(Dataset.name == kwargs["name"]).first()
    if existing:
        return existing, False
    dataset = inventory.register_dataset(db, **kwargs)
    return dataset, True


def main() -> None:
    app = create_app()
    with app.app_context():
        db = Session()
        users = {u[0]: ensure_user(db, *u) for u in DEMO_USERS}
        admin = db.query(User).filter(User.username == "admin").first()
        owner = users["owner"]
        steward = users["steward"]

        specs = [
            dict(
                name="Заказы интернет-магазина (JSON)",
                folder="data/source/orders_json",
                source_format="json",
                business_process="orders",
                category="Интеграционные сообщения",
                description="Сообщения о заказах из веб-витрины, публикуемые в интеграционную шину.",
                owner_id=owner.id,
                retention_days=365,
            ),
            dict(
                name="Счета поставщиков (XML)",
                folder="data/source/invoices_xml",
                source_format="xml",
                business_process="invoices",
                category="Интеграционные сообщения",
                description="Счета, поступающие от поставщиков по протоколу SOAP (legacy-контур).",
                owner_id=owner.id,
                retention_days=365,
            ),
            dict(
                name="Справочник клиентов (CSV)",
                folder="data/source/customers_csv",
                source_format="csv",
                business_process="customers",
                category="Справочники",
                description="Выгрузка мастер-данных клиентов из учётной системы.",
                owner_id=owner.id,
                retention_days=730,
            ),
            dict(
                name="Архив заказов 2025 (копия)",
                folder="data/source/orders_legacy_json",
                source_format="json",
                business_process="orders",
                category="Журналы обмена",
                description="Резервная копия набора заказов; совпадает по контрольной сумме с рабочим набором.",
                owner_id=owner.id,
                retention_days=180,
            ),
        ]

        created = []
        for spec in specs:
            ds, is_new = ensure_dataset(db, **spec)
            if is_new:
                created.append(ds)
                audit.log(db, admin, "dataset_create", "dataset", ds.id,
                          f"Демонстрационный источник {ds.source_path}")

        print("Пользователи:")
        print("  admin    / admin12345  (администратор)")
        print("  steward  / steward123  (дата-стюард)")
        print("  owner    / owner12345  (владелец данных)")
        print("  auditor  / auditor123  (аудитор)")

        # первичные измерения
        for ds in db.query(Dataset).all():
            if ds.name.startswith(("Заказы", "Счета", "Справочник")):
                print(f"Оценка форматов: {ds.name} …")
                try:
                    run = benchmark.run_benchmark(ds.id, steward.id, repeats=40)
                    print(f"  прогон #{run.id}: {run.records} сообщений, "
                          f"{len(run.results)} форматов")
                except Exception as exc:
                    print(f"  ОШИБКА: {exc}")

        # «состарим» часть наборов для демонстрации тёмных данных и retention
        customers = db.query(Dataset).filter(Dataset.name.like("Справочник%")).first()
        if customers:
            customers.last_accessed_at = utcnow() - timedelta(days=240)
        legacy = db.query(Dataset).filter(Dataset.name.like("Архив заказов%")).first()
        if legacy:
            legacy.last_accessed_at = utcnow() - timedelta(days=400)
        db.commit()

        # заявка на архивирование устаревшего набора
        if legacy:
            try:
                lifecycle.request_action(
                    db, legacy, owner, "archive",
                    "Дубликат рабочего набора; обращений более 400 дней",
                )
                print("Создана заявка на архивирование устаревшего набора.")
            except Exception as exc:
                print(f"Заявка не создана: {exc}")

        # полная копия и проверка целостности
        try:
            rec = backup_service.create_backup(db, admin.id, "full")
            result = backup_service.verify_backup(db, rec)
            print(f"Резервная копия {rec.filename}: "
                  f"{'целостность подтверждена' if result['ok'] else 'ошибка проверки'}")
        except Exception as exc:
            print(f"Резервное копирование не выполнено: {exc}")

        print("\nГотово. Запустите: python run.py  →  http://127.0.0.1:5000")


if __name__ == "__main__":
    main()
